"""En macOS, el icono con el color elegido también fuera de la app: Finder, Launchpad y el Dock.

Qt solo cambia el icono del Dock mientras la app está abierta. Para que se quede en todo el sistema
se le pone a `BeatShell.app` un icono personalizado (como al pegar uno en «Obtener información»).
Con el color de siempre se le quita y vuelve el original. Al actualizar la app (un .app nuevo) se
pone otra vez solo al abrirla.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from BeatShell.config import CACHE_DIR

from . import logo
from .style import DEFAULT_PALETTE

log = logging.getLogger(__name__)

# NSWorkspace desde JavaScript for Automation: sin añadir dependencias a la app.
_SET = """function run(argv) {
    ObjC.import('AppKit');
    const img = argv[1] ? $.NSImage.alloc.initWithContentsOfFile(argv[1]) : $();
    return $.NSWorkspace.sharedWorkspace.setIconForFileOptions(img, argv[0], 0);
}"""


def bundle() -> Path | None:
    """El `BeatShell.app` en el que corre la app empaquetada (None desde el código fuente)."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return None
    app = Path(sys.executable).resolve().parents[2]
    return app if app.suffix == ".app" else None


def has_custom(app: Path) -> bool:
    return (app / "Icon\r").exists()


def apply(key: str, *, changed: bool = True) -> None:
    """Pone a la app el icono de la paleta `key` (o le quita el suyo, con la de siempre).

    `changed=False` (al abrir la app) solo lo hace si falta: si el .app es nuevo o lo quitaron."""
    app = bundle()
    if app is None:
        return
    custom = key != DEFAULT_PALETTE
    if not changed and custom == has_custom(app):
        return
    if not custom and not has_custom(app):
        return
    png = ""
    if custom:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = CACHE_DIR / "app-icon.png"
        if not logo.pixmap(key, 1024, 1.0, margin=0.098).save(str(path), "PNG"):
            return
        png = str(path)
    try:
        # En segundo plano: no hace falta esperar, y no frena la interfaz.
        subprocess.Popen(["/usr/bin/osascript", "-l", "JavaScript", "-e", _SET, str(app), png],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:  # sin osascript o sin permiso: se queda solo el del Dock
        log.warning("No se ha podido cambiar el icono de la app: %s", exc)
