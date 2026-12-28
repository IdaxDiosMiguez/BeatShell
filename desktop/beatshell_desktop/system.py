"""Lo que cambia de un sistema a otro: la barra de título y la prioridad de los procesos."""

from __future__ import annotations

import ctypes
import os
import shutil
import sys
from pathlib import Path

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

if TYPE_CHECKING:
    from .app import MainWindow

MAC, WIN = sys.platform == "darwin", sys.platform == "win32"


def _native() -> bool:
    """¿Las ventanas son de verdad del sistema? (en las pruebas, sin pantalla, no lo son)"""
    return QGuiApplication.platformName() in ("cocoa", "windows")


# ====================================================================== barra de título
def unify_titlebar(win: QWidget) -> bool:
    """macOS: el contenido llega hasta arriba y los botones de la ventana flotan sobre el cristal.

    Devuelve si se ha podido (hace falta Qt 6.9). Hay que llamarla antes de enseñar la ventana."""
    if not (MAC and _native()):
        return False
    expanded = getattr(Qt.WindowType, "ExpandedClientAreaHint", None)
    plain = getattr(Qt.WindowType, "NoTitleBarBackgroundHint", None)
    if expanded is None or plain is None:
        return False
    win.setWindowFlag(expanded, True)
    win.setWindowFlag(plain, True)
    win.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
    return True


def _objc():  # noqa: ANN202
    """Para hablar con AppKit sin añadir dependencias: `send(objeto, "selector:", tipos, args, devuelve)`."""
    import ctypes.util

    lib = ctypes.CDLL(ctypes.util.find_library("objc"))
    lib.objc_getClass.restype = lib.sel_registerName.restype = ctypes.c_void_p
    lib.objc_getClass.argtypes = lib.sel_registerName.argtypes = [ctypes.c_char_p]

    def send(obj, sel: str, types: tuple = (), args: tuple = (), ret=ctypes.c_void_p):  # noqa: ANN001, ANN202
        fn = ctypes.CFUNCTYPE(ret, ctypes.c_void_p, ctypes.c_void_p, *types)(("objc_msgSend", lib))
        return fn(obj, lib.sel_registerName(sel.encode()), *args)

    return lib, send


def inset_window_buttons(win: QWidget) -> None:
    """macOS: mete un poco los botones de la ventana para que queden dentro del panel lateral.

    Es lo mismo que hacen las apps de Apple: una barra de herramientas vacía y unificada. A pantalla
    completa se esconde: allí macOS la pinta opaca, encima del buscador."""
    if not (MAC and _native()):
        return
    try:
        lib, send = _objc()
        window = send(ctypes.c_void_p(int(win.winId())), "window")
        if not window:
            return
        if bar := send(window, "toolbar"):
            send(bar, "setVisible:", (ctypes.c_bool,), (not win.isFullScreen(),), None)
            return
        name = send(lib.objc_getClass(b"NSString"), "stringWithUTF8String:", (ctypes.c_char_p,), (b"beatshell",))
        bar = send(send(lib.objc_getClass(b"NSToolbar"), "alloc"), "initWithIdentifier:", (ctypes.c_void_p,), (name,))
        send(window, "setTitleVisibility:", (ctypes.c_long,), (1,), None)  # si no, el título tapa el buscador
        send(bar, "setVisible:", (ctypes.c_bool,), (not win.isFullScreen(),), None)
        send(window, "setToolbar:", (ctypes.c_void_p,), (bar,), None)
        send(window, "setToolbarStyle:", (ctypes.c_long,), (3,), None)         # unificada
        send(window, "setTitlebarSeparatorStyle:", (ctypes.c_long,), (1,), None)  # sin línea debajo
    except Exception:  # noqa: BLE001 - es solo estética
        pass


def menu_bar(win: "MainWindow", commands: dict) -> dict:
    """macOS: los comandos de la app en la barra de menús de arriba. Devuelve {atajo: su `QAction`} (los pone la ventana)."""
    if not (MAC and _native()):
        return {}
    from PySide6.QtGui import QAction, QKeySequence

    made: dict = {}
    menus = {
        "Archivo": [("Nueva playlist…", "new"), ("Añadir carpeta de música…", "folder"),
                    ("Importar de Spotify…", win._import_spotify_dialog), ("Importar playlist…", win._import_playlist), None,
                    ("Cerrar ventana", win.close)],
        "Visualización": [("Sonando", "home"), ("Buscar", "search"), ("Cola", "queue"), ("Todas las canciones", "songs"),
                          ("Descargas", "downloads"), None, ("Ir al buscador", "find"), ("Ecualizador", "eq")],
        "Reproducción": [("Reproducir o pausar", "play"), ("Siguiente", "next"), ("Anterior", "prev"), None,
                         ("Aleatorio", "shuffle"), ("Repetir", "repeat"), ("Modo DJ", "dj"), ("Me gusta", "like"), None,
                         ("Modo gaming", "gaming"), ("Segundo plano", "background")],
    }
    bar = win.menuBar()

    def add(menu, text: str, what, role=None) -> None:  # noqa: ANN001
        action = QAction(text, win)
        if role is not None:
            action.setMenuRole(role)
        if isinstance(what, str):
            made[what] = action
            what = commands[what]
        elif text == "Cerrar ventana":
            action.setShortcut(QKeySequence("Ctrl+W"))
        action.triggered.connect(lambda _=False, fn=what: fn())
        menu.addAction(action)

    for title, items in menus.items():
        menu = bar.addMenu(title)
        for item in items:
            menu.addSeparator() if item is None else add(menu, *item)
    first = bar.actions()[0].menu()  # el sistema se los lleva al menú «BeatShell»
    add(first, "Ajustes…", "settings", QAction.MenuRole.PreferencesRole)
    add(first, "Salir de BeatShell", "quit", QAction.MenuRole.QuitRole)
    return made


def copy_file(path: Path) -> None:
    """Copia el archivo, como en el explorador, para pegarlo en otra app.

    Los datos los crea Qt y no Python: el portapapeles los suelta al cerrarse el proceso, cuando
    Python ya no está, y con un `QMimeData()` de aquí la app se caía al salir."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QStandardItem, QStandardItemModel

    model = QStandardItemModel()
    model.appendRow(QStandardItem())
    data = model.mimeData([model.index(0, 0)])
    data.clear()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    QGuiApplication.clipboard().setMimeData(data)


def paint_titlebar(win: QWidget, dark: bool, bg: str, text: str) -> None:
    """Windows 11: la barra de título, del color del fondo. En los demás no hace nada."""
    if not (WIN and _native()):
        return
    try:
        dwm, hwnd = ctypes.windll.dwmapi, int(win.winId())

        def put(attr: int, value: int) -> None:
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        def colorref(c: str) -> int:  # 0x00BBGGRR
            return int(c[5:7] + c[3:5] + c[1:3], 16)

        put(20, 1 if dark else 0)      # DWMWA_USE_IMMERSIVE_DARK_MODE
        put(35, colorref(bg))          # DWMWA_CAPTION_COLOR
        put(36, colorref(text))        # DWMWA_TEXT_COLOR
    except Exception:  # noqa: BLE001 - Windows 10 no las tiene todas
        pass


def spotify_installed() -> bool:
    """¿Está la app de Spotify? (si no, se usa su web)"""
    if MAC:
        return any((base / "Spotify.app").exists() for base in (Path("/Applications"), Path.home() / "Applications"))
    if WIN:
        return any(Path(os.environ.get(var, ""), sub, "Spotify.exe").is_file()
                   for var, sub in (("APPDATA", "Spotify"), ("LOCALAPPDATA", "Microsoft/WindowsApps")))
    return bool(shutil.which("spotify"))


# ====================================================================== prioridad (modo gaming)
def yield_to_games(on: bool) -> bool:
    """Este proceso (la interfaz) cede el paso a lo que tengas delante. Se puede deshacer.

    - macOS: pasa a «segundo plano» para el sistema, que lo lleva a los núcleos de eficiencia.
    - Windows: prioridad por debajo de lo normal y modo de eficiencia (EcoQoS).
    - Linux: no se toca; bajar la prioridad no se podría deshacer sin permisos de administrador, y
      aquí la interfaz ya no gasta.

    El proceso de audio se queda como está: es el que evita los cortes y apenas usa procesador.
    """
    try:
        if MAC:
            PRIO_DARWIN_PROCESS, PRIO_DARWIN_BG = 4, 0x1000
            libc = ctypes.CDLL(None, use_errno=True)
            return libc.setpriority(PRIO_DARWIN_PROCESS, 0, PRIO_DARWIN_BG if on else 0) == 0
        if WIN:
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            me = ctypes.c_void_p(k32.GetCurrentProcess())
            ok = bool(k32.SetPriorityClass(me, 0x4000 if on else 0x20))  # BELOW_NORMAL / NORMAL

            class Throttling(ctypes.Structure):
                _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong),
                            ("StateMask", ctypes.c_ulong)]

            st = Throttling(1, 1 if on else 0, 1 if on else 0)  # EXECUTION_SPEED; 0 = que decida Windows
            k32.SetProcessInformation(me, 4, ctypes.byref(st), ctypes.sizeof(st))
            return ok
    except Exception:  # noqa: BLE001 - es solo una ayuda
        pass
    return False


