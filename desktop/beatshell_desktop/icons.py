"""Iconos vectoriales dibujados al vuelo (nítidos en cualquier pantalla, sin archivos)."""

from __future__ import annotations

import functools

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_FILL = {
    "play": '<path d="M8 5.6v12.8a1 1 0 0 0 1.52.85l10.2-6.4a1 1 0 0 0 0-1.7L9.52 4.75A1 1 0 0 0 8 5.6z"/>',
    "pause": '<rect x="6" y="5" width="4.2" height="14" rx="1.3"/>'
             '<rect x="13.8" y="5" width="4.2" height="14" rx="1.3"/>',
    "more": '<circle cx="5" cy="12" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="19" cy="12" r="1.9"/>',
    "heart-on": '<path d="M12 20.6C5.6 16.4 2.9 12.8 2.9 9.2A4.9 4.9 0 0 1 12 6.8a4.9 4.9 0 0 1 9.1 2.4c0 3.6-2.7 7.2-9.1 11.4z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2.4"/>',
    "next": '<path d="M4.5 6.3v11.4a.9.9 0 0 0 1.4.75l8.5-5.7a.9.9 0 0 0 0-1.5l-8.5-5.7a.9.9 0 0 0-1.4.75z"/>'
            '<rect x="16.6" y="5" width="2.8" height="14" rx="1.2"/>',
    "prev": '<path d="M19.5 6.3v11.4a.9.9 0 0 1-1.4.75l-8.5-5.7a.9.9 0 0 1 0-1.5l8.5-5.7a.9.9 0 0 1 1.4.75z"/>'
            '<rect x="4.6" y="5" width="2.8" height="14" rx="1.2"/>',
}

_STROKE = {
    "shuffle": '<path d="M16 4h4v4"/><path d="M4 20 20 4"/><path d="M20 16v4h-4"/>'
               '<path d="M14.5 14.5 20 20"/><path d="M4 4l5 5"/>',
    "repeat": '<path d="M17 2.5l3.5 3.5L17 9.5"/><path d="M3.5 11.5v-1a4.5 4.5 0 0 1 4.5-4.5h12.5"/>'
              '<path d="M7 21.5 3.5 18 7 14.5"/><path d="M20.5 12.5v1A4.5 4.5 0 0 1 16 18H3.5"/>',
    "repeat-one": '<path d="M17 2.5l3.5 3.5L17 9.5"/><path d="M3.5 11.5v-1a4.5 4.5 0 0 1 4.5-4.5h12.5"/>'
                  '<path d="M7 21.5 3.5 18 7 14.5"/><path d="M20.5 12.5v1A4.5 4.5 0 0 1 16 18H3.5"/>'
                  '<path d="M11 10.5l1.4-1v5"/>',
    "volume": '<path d="M11 5 6.5 9H3.5v6h3l4.5 4z"/><path d="M15.5 9a4.5 4.5 0 0 1 0 6"/>'
              '<path d="M18.5 6a8.5 8.5 0 0 1 0 12"/>',
    "volume-low": '<path d="M11 5 6.5 9H3.5v6h3l4.5 4z"/><path d="M15.5 9a4.5 4.5 0 0 1 0 6"/>',
    "mute": '<path d="M11 5 6.5 9H3.5v6h3l4.5 4z"/><path d="M16 9.5l5 5"/><path d="M21 9.5l-5 5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20.5 20.5"/>',
    "queue": '<path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h9"/><path d="M17 16v5l3.5-2.5z"/>',
    "library": '<path d="M5 4v16"/><path d="M10 4v16"/><path d="M14.5 4.5l4.5 15"/>',
    "download": '<path d="M12 4v11"/><path d="M7 10.5l5 5 5-5"/><path d="M5 20h14"/>',
    "eq": '<path d="M5 20v-6"/><path d="M5 10V4"/><path d="M12 20v-8"/><path d="M12 8V4"/>'
          '<path d="M19 20v-4"/><path d="M19 12V4"/><path d="M2.5 14h5"/><path d="M9.5 8h5"/>'
          '<path d="M16.5 16h5"/>',
    "chevron": '<path d="M6.5 9.5 12 15l5.5-5.5"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "folder": '<path d="M3.5 6.5a2 2 0 0 1 2-2h4l2 2.5h7a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "note": '<path d="M9 18V5.5l11-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    "list": '<path d="M8 6h12"/><path d="M8 12h12"/><path d="M8 18h12"/>'
            '<path d="M4 6h.01"/><path d="M4 12h.01"/><path d="M4 18h.01"/>',
    "album": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="2.5"/>',
    "artist": '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>',
    "close": '<path d="M6 6l12 12"/><path d="M18 6 6 18"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "trash": '<path d="M4 7h16"/><path d="M9.5 7V4.5h5V7"/><path d="M6.5 7l1 13h9l1-13"/>',
    "settings": '<circle cx="12" cy="12" r="3.2"/>'
                '<path d="M12 2.8v2.6M12 18.6v2.6M2.8 12h2.6M18.6 12h2.6M5.5 5.5l1.85 1.85M16.65 16.65l1.85 1.85'
                'M5.5 18.5l1.85-1.85M16.65 7.35l1.85-1.85"/>',
    "edit": '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    "drop": '<path d="M12 3.5c3.4 4.1 5.6 7.2 5.6 10.1a5.6 5.6 0 0 1-11.2 0c0-2.9 2.2-6 5.6-10.1z"/>',
    "gamepad": '<path d="M7.5 7h9a5 5 0 0 1 4.9 4l.9 4.6a2.6 2.6 0 0 1-4.5 2.2L15.6 15.5H8.4l-2.2 2.3a2.6 2.6 0 0 1-4.5-2.2l.9-4.6a5 5 0 0 1 4.9-4z"/>'
               '<path d="M8 9.8v3.4M6.3 11.5h3.4"/><path d="M15.6 10.4h.01M17.4 12.4h.01"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>',
    "link": '<path d="M10 14a4.2 4.2 0 0 0 6 .3l3-3a4.2 4.2 0 0 0-6-6l-1.2 1.2"/><path d="M14 10a4.2 4.2 0 0 0-6-.3l-3 3a4.2 4.2 0 0 0 6 6l1.2-1.2"/>',
    "leaf": '<path d="M5 19c0-8 5-13.5 14.5-14.5C19.5 14 14 19 8 18.5"/><path d="M5 20c1.5-4 4.5-7 8.5-9"/>',
    "moon": '<path d="M20 14.6A8.2 8.2 0 1 1 9.4 4a6.6 6.6 0 0 0 10.6 10.6z"/>',
    "mix": '<circle cx="8.8" cy="12" r="6"/><circle cx="15.2" cy="12" r="6"/>',
    "sync": '<path d="M19.6 10A8 8 0 0 0 5.4 7.6L3.6 9.6"/><path d="M3.6 4.6v5h5"/>'
            '<path d="M4.4 14a8 8 0 0 0 14.2 2.4l1.8-2"/><path d="M20.4 19.4v-5h-5"/>',
    "wand": '<path d="M4.5 19.5 14 10"/><path d="M17 3.2v3.6M15.2 5h3.6"/><path d="M19.6 10.8v2.8M18.2 12.2H21"/>'
            '<path d="M9.4 4.6v2.8M8 6h2.8"/>',
    "share": '<path d="M12 15V3.8"/><path d="M8 7.6l4-4 4 4"/><path d="M7.5 11H6a1.5 1.5 0 0 0-1.5 1.5v6.5A1.5 1.5 0 0 0 6 20.5h12'
             'a1.5 1.5 0 0 0 1.5-1.5v-6.5A1.5 1.5 0 0 0 18 11h-1.5"/>',
    "undo": '<path d="M8.5 5 4.5 9l4 4"/><path d="M4.5 9h9a5.5 5.5 0 0 1 0 11H9"/>',
    "left": '<path d="M14.5 6.5 9 12l5.5 5.5"/>',
    "right": '<path d="M9.5 6.5 15 12l-5.5 5.5"/>',
    "keyboard": '<rect x="2.8" y="6" width="18.4" height="12" rx="2.4"/><path d="M6.6 10h.01M10.2 10h.01M13.8 10h.01M17.4 10h.01"/>'
                '<path d="M8 14h8"/>',
    "warn": '<path d="M12 4.2 21 19.5H3z"/><path d="M12 10v4"/><path d="M12 16.8h.01"/>',
    "heart": '<path d="M12 19.8C6.2 15.9 3.8 12.5 3.8 9.2A4.1 4.1 0 0 1 12 7.8a4.1 4.1 0 0 1 8.2 1.4c0 3.3-2.4 6.7-8.2 10.6z"/>',
    "cloud-off": '<path d="M9.3 5.7a6 6 0 0 1 8.5 4.6 4.1 4.1 0 0 1 2.5 6.6"/><path d="M6.9 8.2l-.7 1A4.7 4.7 0 0 0 7 18.5h10.2"/><path d="M3.8 3.8l16.4 16.4"/>',
    "dj": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="1.5"/><path d="M12 3.5v3"/>',
}


def _svg(name: str, color: str) -> str:
    if name in _FILL:
        body = f'<g fill="{color}">{_FILL[name]}</g>'
    else:
        body = (f'<g fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
                f'stroke-linejoin="round">{_STROKE[name]}</g>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'


@functools.lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 20) -> QPixmap:
    ratio = 2.0
    app = QGuiApplication.instance()
    if app is not None:
        ratio = max(2.0, QGuiApplication.primaryScreen().devicePixelRatio())
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(_svg(name, color).encode()))
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, px.width(), px.height()))
    p.end()
    px.setDevicePixelRatio(ratio)
    return px


def icon(name: str, color: str, active: str | None = None, size: int = 20) -> QIcon:
    """Icono con un color normal y (opcional) otro para hover/activo."""
    ic = QIcon()
    ic.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal, QIcon.State.Off)
    if active:
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Active, QIcon.State.Off)
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Active, QIcon.State.On)
    return ic
