"""El logo de BeatShell en pixel art (una terminal con cascos), en los colores de cada paleta.

El mismo dibujo y los mismos colores que la app de Android (android/tools/make_icons.py).
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

# P: prompt · C: almohadillas · W: diadema
ART = """
......WWWWWWWW......
....WWWWWWWWWWWW....
...WWW........WWW...
..WWW..........WWW..
..WW............WW..
.CCC............CCC.
CCCC.PP.........CCCC
CCCC.PPPP.......CCCC
CCCC...PPPP.....CCCC
CCCC.....PP.....CCCC
CCCC...PPPP.....CCCC
CCCC.PPPP.......CCCC
CCCC.PP..PPPPPP.CCCC
.CCC.....PPPPPP.CCC.
""".split()

#: paleta → prompt, almohadillas, diadema, fondo
COLORS: dict[str, tuple[str, str, str, str]] = {
    "gameboy": ("#9BBC0F", "#E0F8D0", "#C4DC8C", "#10260F"),
    "neon": ("#FF4FD8", "#5EE7FF", "#FFFFFF", "#1A1430"),
    "beatshell": ("#FF4FD8", "#5EE7FF", "#ECE6FF", "#241B48"),
    "sunset": ("#FF8A3D", "#FFE066", "#FFF1E0", "#2A1218"),
    "ice": ("#5AB8FF", "#7FF0D8", "#E6F1FF", "#0D1830"),
    "mono": ("#FFFFFF", "#8E8E9B", "#FFFFFF", "#0E0E11"),
    "light": ("#C916A8", "#0A9CC2", "#2A2440", "#F6F5FA"),
}


def paint(p: QPainter, rect: QRectF, key: str, radius: float = 0.0, art_fraction: float = 20 / 28) -> None:
    """Dibuja el logo con su fondo. Los píxeles caen en píxeles enteros de la pantalla: sin costuras."""
    prompt, pads, band, bg = COLORS.get(key, COLORS["gameboy"])
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(rect, radius, radius)
    paint_art(p, rect, {"P": prompt, "C": pads, "W": band}, art_fraction)
    p.restore()


def paint_art(p: QPainter, rect: QRectF, colors: dict[str, str], art_fraction: float = 1.0) -> None:
    ratio = p.transform().m11() * (p.device().devicePixelRatioF() if p.device() else 1.0) or 1.0
    cell = max(1, int(rect.width() * ratio * art_fraction / len(ART[0]))) / ratio
    ox = rect.center().x() - cell * len(ART[0]) / 2
    oy = rect.center().y() - cell * len(ART) / 2
    ox, oy = round(ox * ratio) / ratio, round(oy * ratio) / ratio
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setPen(Qt.PenStyle.NoPen)
    for y, row in enumerate(ART):
        x = 0
        while x < len(row):
            ch, start = row[x], x
            while x < len(row) and row[x] == ch:
                x += 1
            if ch != ".":
                p.fillRect(QRectF(ox + start * cell, oy + y * cell, (x - start) * cell, cell), QColor(colors[ch]))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)


def pixmap(key: str, size: int, ratio: float = 2.0, margin: float = 0.0, radius: float = 0.235) -> QPixmap:
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.setDevicePixelRatio(ratio)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    m = size * margin
    r = QRectF(m, m, size - 2 * m, size - 2 * m)
    paint(p, r, key, r.width() * radius)
    p.end()
    return px


def app_icon(key: str) -> QIcon:
    """Icono de la ventana (y del Dock, en macOS) con los colores de la paleta."""
    ic = QIcon()
    for s in (16, 32, 48, 64, 128, 256, 512):
        ic.addPixmap(pixmap(key, s, 1.0, margin=0.098 if s >= 64 else 0.0))
    return ic


def glyph(size: int, color: str, ratio: float = 2.0) -> QPixmap:
    """Solo el dibujo, de un color: la barra de menús de macOS lo pinta según su tema."""
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.setDevicePixelRatio(ratio)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    paint_art(p, QRectF(0, 0, size, size), {k: color for k in "PCW"})
    p.end()
    return px


