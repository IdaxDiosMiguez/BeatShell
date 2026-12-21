"""Atajos de teclado: qué se puede hacer con ellos, cuáles trae cada cosa y cómo se escriben en cada sistema.

Los que cambies se guardan en `desktop.json` (solo los cambiados); la ventana los aplica en el momento.
En Qt, «Ctrl» es ⌘ en macOS y «Meta» es ⌃.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QKeyCombination, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from .look import LOOK

# (sección, [(id, nombre, teclas de fábrica)…])
GROUPS: tuple[tuple[str, tuple[tuple[str, str, tuple[str, ...]], ...]], ...] = (
    ("Reproducción", (
        ("play", "Reproducir o pausar", ("Space",)),
        ("next", "Canción siguiente", ("Ctrl+Right",)),
        ("prev", "Canción anterior", ("Ctrl+Left",)),
        ("forward", "Avanzar 10 segundos", ("Shift+Right",)),
        ("rewind", "Retroceder 10 segundos", ("Shift+Left",)),
        ("louder", "Subir el volumen", ("Ctrl+Up",)),
        ("quieter", "Bajar el volumen", ("Ctrl+Down",)),
        ("mute", "Silenciar", ("M",)),
        ("shuffle", "Aleatorio", ("Ctrl+S",)),
        ("repeat", "Repetir", ("Ctrl+R",)),
        ("dj", "Modo DJ", ("Ctrl+D",)),
        ("eq", "Ecualizador", ("Ctrl+E",)),
        ("like", "Me gusta", ("Ctrl+I",)),
    )),
    ("Moverse por la app", (
        ("find", "Ir al buscador", ("Ctrl+F", "Ctrl+L", "Ctrl+K", "/")),
        ("home", "Sonando", ("Ctrl+0",)),
        ("search", "Buscar", ("Ctrl+1",)),
        ("queue", "Cola", ("Ctrl+2",)),
        ("songs", "Todas las canciones", ("Ctrl+3",)),
        ("downloads", "Descargas", ("Ctrl+4",)),
        ("settings", "Ajustes", ("Ctrl+,",)),
    )),
    ("Biblioteca y ventana", (
        ("new", "Nueva playlist", ("Ctrl+N",)),
        ("folder", "Añadir carpeta de música", ("Ctrl+O",)),
        ("gaming", "Modo gaming", ("Ctrl+G",)),
        ("background", "Segundo plano", ("Ctrl+B",)),
        ("quit", "Salir de BeatShell", ("Ctrl+Q",)),
    )),
)
NAMES = {i: name for _g, items in GROUPS for i, name, _k in items}
DEFAULTS = {i: keys for _g, items in GROUPS for i, _n, keys in items}

# Las usan los campos de texto, las listas y los diálogos (y en macOS, el sistema).
RESERVED = {"Escape", "Tab", "Shift+Tab", "Return", "Enter", "Up", "Down", "Left", "Right", "Home", "End", "PgUp", "PgDown",
            "Backspace", "Del", "Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Z", "Ctrl+Shift+Z", "Ctrl+Y",
            *(("Ctrl+W", "Ctrl+H", "Ctrl+M", "Ctrl+Tab", "Ctrl+Space") if LOOK.key == "mac" else ("Alt+F4",))}
_MODS = ("Meta", "Ctrl", "Alt", "Shift")
_MAC = {"Meta": "⌃", "Alt": "⌥", "Shift": "⇧", "Ctrl": "⌘"}
_NAMED = {"Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "Space": "Espacio", "PgUp": "Re Pág", "PgDown": "Av Pág",
          "Home": "Inicio", "End": "Fin", "Ins": "Insert", "Del": "Supr", "Backspace": "⌫" if LOOK.key == "mac" else "Retroceso",
          "Return": "↩" if LOOK.key == "mac" else "Intro", "Enter": "Intro"}
_ONLY_MODS = (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock)


def normal(seq: str) -> str:
    """Escrita siempre igual («ctrl+s» → «Ctrl+S»); vacía si no es una combinación."""
    ks = QKeySequence(seq, QKeySequence.SequenceFormat.PortableText)
    if ks.count() != 1 or ks[0].key() in (Qt.Key.Key_unknown, *_ONLY_MODS):
        return ""
    return ks.toString(QKeySequence.SequenceFormat.PortableText)


def _split(seq: str) -> tuple[list[str], str]:
    mods = []
    while (m := next((m for m in _MODS if seq.startswith(m + "+") and len(seq) > len(m) + 1), None)):
        mods.append(m)
        seq = seq[len(m) + 1:]
    return mods, seq


def label(seq: str) -> str:
    """Como se escribe en este sistema: «⇧⌘S» o «Ctrl+Mayús+S»."""
    mods, key = _split(seq)
    key = _NAMED.get(key, key)
    if LOOK.key == "mac":
        return "".join(sign for m, sign in _MAC.items() if m in mods) + (" " if mods and len(key) > 2 else "") + key
    names = {"Ctrl": "Ctrl", "Alt": "Alt", "Shift": "Mayús", "Meta": "Win" if LOOK.key == "win" else "Super"}
    return "+".join([name for m, name in names.items() if m in mods] + [key])


def for_menu(seq: str) -> bool:
    """¿Puede ir en la barra de menús de macOS? Las demás, ahí, se las quitarían a los campos de texto."""
    mods, key = _split(seq)
    return bool({"Ctrl", "Meta"} & set(mods)) and key not in ("Left", "Right", "Up", "Down", "Home", "End", "Backspace", "Del")


class Shortcuts:
    """Los atajos de ahora. `changed` (de los ajustes) solo guarda los que no son los de fábrica."""

    def __init__(self, changed: dict) -> None:
        self.changed: dict[str, list[str]] = changed
        for i in list(changed):
            keys = changed[i] if isinstance(changed[i], list) else None
            good = [n for k in keys or [] if isinstance(k, str) and (n := normal(k)) and n not in RESERVED]
            if i not in DEFAULTS or keys is None or (keys and not good):
                del changed[i]
            else:
                changed[i] = good

    def keys(self, i: str) -> list[str]:
        return list(self.changed.get(i, DEFAULTS[i]))

    def owner(self, seq: str) -> str | None:
        return next((i for i in DEFAULTS if seq in self.keys(i)), None)

    def is_default(self, i: str) -> bool:
        return self.keys(i) == list(DEFAULTS[i])

    def _put(self, i: str, keys: list[str]) -> None:
        if keys == list(DEFAULTS[i]):
            self.changed.pop(i, None)
        else:
            self.changed[i] = keys

    def set(self, i: str, keys: list[str]) -> list[str]:
        """Pone esas teclas. Una combinación solo hace una cosa: devuelve a quiénes se las ha quitado."""
        keys = list(dict.fromkeys(k for k in keys if k))
        robbed = [o for o in DEFAULTS if o != i and set(self.keys(o)) & set(keys)]
        for o in robbed:
            self._put(o, [k for k in self.keys(o) if k not in keys])
        self._put(i, keys)
        return robbed

    def reset(self, i: str | None = None) -> list[str]:
        if i is None:
            self.changed.clear()
            return []
        return self.set(i, list(DEFAULTS[i]))

    def text(self, i: str) -> str:
        """La primera, escrita como en este sistema; vacía si no tiene."""
        keys = self.keys(i)
        return label(keys[0]) if keys else ""

    def tip(self, text: str, i: str) -> str:
        """«Aleatorio (⌘S)»."""
        key = self.text(i)
        return f"{text} ({key})" if key else text


class KeyButton(QAbstractButton):
    """Una tecla dibujada. Al pulsarla se queda escuchando la combinación nueva."""

    recorded = Signal(str)     # la combinación, o vacía para quitarla
    recording = Signal(bool)

    def __init__(self, theme, seq: str, name: str) -> None:  # noqa: ANN001
        super().__init__()
        self.t, self.seq, self._name = theme, seq, name
        self._on, self._mods = False, ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.clicked.connect(lambda: self._listen(not self._on))
        self._describe()

    def _describe(self) -> None:
        self.setToolTip("Esc para dejarlo como estaba, ⌫ para quitarlo" if self._on else "Cambiar el atajo")
        self.setAccessibleName(f"{self._name}: {label(self.seq) if self.seq else 'sin atajo'}")
        self.setFixedSize(self.sizeHint())
        self.update()

    def _text(self) -> str:
        if self._on:
            return self._mods or "Pulsa las teclas…"
        return label(self.seq) if self.seq else "Sin atajo"

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setWeight(QFont.Weight.DemiBold if self.seq or self._on else QFont.Weight.Normal)
        return f

    def sizeHint(self):  # noqa: ANN201, N802
        return QSize(max(44, QFontMetrics(self._font()).horizontalAdvance(self._text()) + 26), 32)

    def _listen(self, on: bool) -> None:
        if on == self._on:
            return
        self._on, self._mods = on, ""
        if on:
            self.setFocus()
        self.recording.emit(on)
        self._describe()

    def focusOutEvent(self, e) -> None:  # noqa: ANN001, N802
        self._listen(False)
        super().focusOutEvent(e)

    def event(self, e) -> bool:  # noqa: ANN001
        if self._on and e.type() == QEvent.Type.ShortcutOverride:
            e.accept()  # ahora manda esta tecla, no lo que hiciera antes
            return True
        if self._on and e.type() == QEvent.Type.KeyPress:
            self._press(e)
            return True
        if self._on and e.type() == QEvent.Type.KeyRelease:
            self._held(e.modifiers())
            return True
        return super().event(e)

    def _held(self, mods) -> None:  # noqa: ANN001
        """Enseña los modificadores mientras se decide la tecla."""
        ks = QKeySequence(QKeyCombination(mods & ~Qt.KeyboardModifier.KeypadModifier, Qt.Key.Key_A))
        text = label(ks.toString(QKeySequence.SequenceFormat.PortableText))[:-1]
        self._mods = text + "…" if text else ""
        self._describe()

    def _press(self, e) -> None:  # noqa: ANN001
        mods = e.modifiers() & ~(Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.GroupSwitchModifier)
        key = Qt.Key(e.key())
        if key in _ONLY_MODS:
            self._held(mods)
            return
        none = mods == Qt.KeyboardModifier.NoModifier
        if none and key == Qt.Key.Key_Escape:
            self._listen(False)
            return
        if none and key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self._listen(False)
            self.recorded.emit("")
            return
        if key == Qt.Key.Key_Backtab:
            key = Qt.Key.Key_Tab
        if e.text() and not e.text().isalnum() and e.text().isprintable() and key != Qt.Key.Key_Space:
            mods &= ~Qt.KeyboardModifier.ShiftModifier  # «/» es Mayús+7 en un teclado español: cuenta el signo
        seq = normal(QKeySequence(QKeyCombination(mods, key)).toString(QKeySequence.SequenceFormat.PortableText))
        if not seq:
            return
        self._listen(False)
        self.recorded.emit(seq)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, p = self.t, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        fill = QColor(t.accent)
        fill.setAlphaF(0.22)
        p.setPen(QPen(QColor(t.accent) if self._on or self.hasFocus() else t.hairline(), 1))
        p.setBrush(fill if self._on else t.frost(1.9 if self.underMouse() else 1.2) if self.seq else Qt.BrushStyle.NoBrush)
        radius = min(8.0, LOOK.control(r.height()))
        p.drawRoundedRect(r, radius, radius)
        p.setFont(self._font())
        p.setPen(QColor(t.accent if self._on else t.text if self.seq else t.faint))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._text())
