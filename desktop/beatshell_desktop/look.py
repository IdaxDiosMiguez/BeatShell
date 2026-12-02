"""La forma de la interfaz según el sistema.

Los colores, el cristal y la disposición son los mismos en todos; cambia lo que hace que una app se
sienta de casa en cada sitio: dónde van los botones de la ventana, cuánto se redondean las piezas,
cómo se marca lo elegido, el orden de los botones de un diálogo y cómo se escriben los atajos.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Look:
    key: str
    gap: int            # aire entre las piezas flotantes y la ventana
    top: int            # dónde empieza el buscador
    top_h: int          # alto del buscador
    full_side: bool     # la barra lateral llega a los bordes de la ventana (si no, flota)
    side_w: int
    nav_h: int
    nav_r: float        # entrada elegida del menú lateral
    nav_mark: bool      # con una marca vertical en el color de la paleta
    control_r: float    # botones, buscador, píldoras: como mucho, media altura
    bar_r: float        # reproductor
    panel_r: float      # hojas, ecualizador, barra lateral flotante
    card_r: float       # tarjetas de ajustes, descargas y perfiles
    row_r: float        # filas de las listas
    menu_r: float
    field_r: float      # campos de texto y desplegables
    ok_first: bool      # en los diálogos, «Aceptar» a la izquierda

    def control(self, height: float) -> float:
        return min(self.control_r, height / 2)


LOOKS = {
    # macOS: barra lateral de arriba abajo con los botones de la ventana dentro, y todo en cápsulas.
    "mac": Look("mac", gap=12, top=8, top_h=36, full_side=True, side_w=248, nav_h=36, nav_r=10, nav_mark=False,
                control_r=99, bar_r=99, panel_r=26, card_r=20, row_r=14, menu_r=14, field_r=12, ok_first=False),
    # Windows 11: esquinas más rectas, marca junto a lo elegido y «Aceptar» primero.
    "win": Look("win", gap=10, top=10, top_h=42, full_side=False, side_w=264, nav_h=40, nav_r=7, nav_mark=True,
                control_r=8, bar_r=14, panel_r=14, card_r=12, row_r=9, menu_r=12, field_r=7, ok_first=True),
    # Linux: los radios de GNOME y KDE modernos, a medio camino.
    "linux": Look("linux", gap=10, top=10, top_h=44, full_side=False, side_w=264, nav_h=40, nav_r=12, nav_mark=False,
                  control_r=14, bar_r=24, panel_r=20, card_r=16, row_r=13, menu_r=15, field_r=11, ok_first=False),
}


def detect() -> Look:
    """El del sistema; `BEATSHELL_LOOK=mac|win|linux` enseña otro (para probar)."""
    forced = LOOKS.get(os.environ.get("BEATSHELL_LOOK", ""))
    return forced or LOOKS["mac" if sys.platform == "darwin" else "win" if sys.platform == "win32" else "linux"]


LOOK = detect()


def keys(text: str) -> str:
    """Los atajos como se escriben en cada sistema: «Ctrl+S» o «⌘S»."""
    return text.replace("Ctrl+", "⌘") if LOOK.key == "mac" else text
