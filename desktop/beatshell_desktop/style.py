"""Colores y hoja de estilo. Cada tema: neutros + un acento (y un segundo para degradados)."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette


from .look import LOOK

@dataclass
class Theme:
    dark: bool
    bg: str
    side: str         # superficies opacas (sin cristal)
    hover: str
    selected: str
    border: str
    text: str
    muted: str
    faint: str
    accent: str
    accent2: str
    accent_text: str
    error: str
    solid: str = "#1e1e27"          # el cristal sin transparencia
    lights: tuple[str, ...] = ()    # luces del fondo, de arriba abajo
    on_cover: str = "#ffffff"       # acento vivo para dibujar sobre una portada oscurecida

    # --- cristal: colores con alfa que salen de los anteriores
    def glass(self, strong: bool = False) -> QColor:
        c = QColor(_mix(self.bg, self.solid, 0.6) if self.dark else _mix(self.bg, "#ffffff", 0.7))
        c.setAlphaF((0.74 if strong else 0.44) if self.dark else (0.78 if strong else 0.50))
        return c

    def frost(self, k: float = 1.0) -> QColor:
        """Tarjetas, botones y filas dentro del contenido: translúcidas, sin desenfocar nada."""
        c = QColor(self.text if self.dark else "#ffffff")
        c.setAlphaF(min(1.0, (0.075 if self.dark else 0.58) * k))
        return c

    def hairline(self) -> QColor:
        c = QColor(self.text)
        c.setAlphaF(0.12 if self.dark else 0.09)
        return c


def _mix(a: str, b: str, t: float) -> str:
    ca, cb = QColor(a), QColor(b)
    return "#{:02x}{:02x}{:02x}".format(*(round(x + (y - x) * t) for x, y in (
        (ca.red(), cb.red()), (ca.green(), cb.green()), (ca.blue(), cb.blue()))))


def _dark(bg: str, solid: str, text: str, muted: str, faint: str, accent: str, accent_text: str,
          *lights: str) -> Theme:
    return Theme(dark=True, bg=bg, side=_mix(bg, solid, 0.45), hover=_mix(bg, solid, 0.75), selected=solid,
                 border=_mix(bg, text, 0.10), text=text, muted=muted, faint=faint, accent=accent,
                 accent2=lights[1], accent_text=accent_text, error="#ff7a92", solid=solid, lights=lights,
                 on_cover=accent)


def _light(bg: str, hover: str, text: str, muted: str, faint: str, accent: str, on_cover: str,
           *lights: str) -> Theme:
    return Theme(dark=False, bg=bg, side=_mix(bg, "#ffffff", 0.6), hover=hover, selected=_mix(hover, text, 0.05),
                 border=_mix(bg, text, 0.10), text=text, muted=muted, faint=faint, accent=accent,
                 accent2=_mix(lights[1], text, 0.25), accent_text="#ffffff", error="#c62347", solid="#ffffff",
                 lights=lights, on_cover=on_cover)


NEON_DARK = _dark("#0b0b10", "#1e1e27", "#f5f5f8", "#b4b4c0", "#8e8e9b", "#ff4fd8", "#16060f",
                  "#ff4fd8", "#5ee7ff", "#7a5cff")
NEON_LIGHT = _light("#f6f5fa", "#e9e8f0", "#131318", "#55555f", "#6a6a76", "#c916a8", "#ff4fd8",
                    "#ff4fd8", "#5ee7ff", "#7a5cff")

# Las mismas paletas que la app de Android (ui/Theme.kt), con su versión oscura y clara, más la
# violeta de la terminal. (nombre, oscura, clara)
PALETTES: dict[str, tuple[str, Theme, Theme]] = {
    "gameboy": ("Game Boy",
                _dark("#0a170a", "#1b2f1b", "#ebf7dc", "#b7cca2", "#91a97e", "#9bbc0f", "#0d1a0d",
                      "#9bbc0f", "#c4dc8c", "#4c8a3c"),
                _light("#edf5df", "#dce8c8", "#14240f", "#42563a", "#576a4d", "#3d6711", "#9bbc0f",
                       "#9bbc0f", "#c4dc8c", "#4c8a3c")),
    "neon": ("Neón", NEON_DARK, NEON_LIGHT),
    "sunset": ("Sunset",
               _dark("#160b0e", "#2c191e", "#fff3e6", "#dbc1b6", "#b0948a", "#ff8a3d", "#241006",
                     "#ff8a3d", "#ffe066", "#ff4f6d"),
               _light("#fff5ec", "#f6e4d6", "#2a1410", "#694a3f", "#7a5d52", "#b0450a", "#ff8a3d",
                      "#ff8a3d", "#ffe066", "#ff4f6d")),
    "ice": ("Ice",
            _dark("#080e1c", "#17223b", "#eaf3ff", "#b3c3db", "#899bb7", "#5ab8ff", "#04182b",
                  "#5ab8ff", "#7ff0d8", "#a78bfa"),
            _light("#eff5fd", "#dde8f6", "#0b1830", "#43536d", "#596983", "#0b62b2", "#5ab8ff",
                   "#5ab8ff", "#7ff0d8", "#a78bfa")),
    "mono": ("Mono",
             _dark("#0b0b0d", "#1f1f23", "#f5f5f7", "#b6b6be", "#8f8f98", "#ffffff", "#0b0b0d",
                   "#9a9aa6", "#6c6c78", "#83838f"),
             _light("#f6f6f7", "#e8e8ea", "#131316", "#55555c", "#6a6a72", "#1b1b1f", "#ffffff",
                    "#a5a5af", "#c5c5cd", "#8e8e9b")),
    "beatshell": ("BeatShell",
                  _dark("#0f0b1e", "#241b48", "#ece6ff", "#b9afd8", "#958bb8", "#ff4fd8", "#16060f",
                        "#7a5cff", "#ff4fd8", "#5ee7ff"),
                  _light("#f3effd", "#e4ddf6", "#1b1236", "#51476e", "#665c83", "#a3149a", "#ff4fd8",
                         "#7a5cff", "#ff4fd8", "#5ee7ff")),
    "light": ("Claro", NEON_LIGHT, NEON_LIGHT),  # clara siempre
}
MODES = {"auto": "Automático", "dark": "Oscuro", "light": "Claro"}
DEFAULT_PALETTE = "gameboy"

#: Los temas de antes (y `BEATSHELL_THEME`) → (paleta, modo)
OLD_THEMES = {"auto": (DEFAULT_PALETTE, "auto"), "dark": ("neon", "dark"), "light": ("neon", "light"),
              "beatshell": ("beatshell", "dark"), "gameboy": ("gameboy", "dark"),
              "sunset": ("sunset", "dark"), "ice": ("ice", "dark"), "neon": ("neon", "dark"),
              "mono": ("mono", "dark")}


def system_is_light() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
    except Exception:  # noqa: BLE001 - Qt antiguo
        return False


def current(palette_key: str = DEFAULT_PALETTE, mode: str = "auto") -> Theme:
    """Una copia del tema (la app la modifica en el sitio al cambiar de tema en vivo)."""
    _name, dark, light = PALETTES.get(palette_key, PALETTES[DEFAULT_PALETTE])
    use_light = mode == "light" or (mode != "dark" and system_is_light())
    return replace(light if use_light else dark)


def assign(target: Theme, source: Theme) -> None:
    """Copia los colores de `source` en `target`: todo lo que usa `target` cambia a la vez."""
    for f in fields(Theme):
        setattr(target, f.name, getattr(source, f.name))


def palette(t: Theme) -> QPalette:
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: t.bg, QPalette.ColorRole.Base: t.bg,
        QPalette.ColorRole.AlternateBase: t.hover, QPalette.ColorRole.Text: t.text,
        QPalette.ColorRole.WindowText: t.text, QPalette.ColorRole.Button: t.hover,
        QPalette.ColorRole.ButtonText: t.text, QPalette.ColorRole.Highlight: t.selected,
        QPalette.ColorRole.HighlightedText: t.text, QPalette.ColorRole.ToolTipBase: t.selected,
        QPalette.ColorRole.ToolTipText: t.text, QPalette.ColorRole.PlaceholderText: t.faint,
        QPalette.ColorRole.Link: t.accent,
    }
    for role, color in roles.items():
        p.setColor(role, QColor(color))
    return p


def _arrow(color: str) -> str:
    """Flecha de los desplegables como imagen (QSS no sabe dibujar triángulos)."""
    from BeatShell.config import CACHE_DIR

    from . import icons

    base = CACHE_DIR / f"arrow-{color.lstrip('#')}"
    try:
        if not Path(f"{base}.png").exists():
            for suffix, size in (("", 12), ("@2x", 24)):
                px = icons.pixmap("chevron", color, size)
                px.setDevicePixelRatio(1.0)
                px.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).save(f"{base}{suffix}.png")
        return Path(f"{base}.png").as_posix()
    except Exception:  # noqa: BLE001
        return ""


def rgba(c: QColor) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"


def qss(t: Theme) -> str:
    """Casi todo el dibujo (fondo, cristal, listas) lo hacen los widgets; aquí, lo demás.

    Las superficies son translúcidas: lo que se ve detrás es siempre el fondo ambiental."""
    arrow, k = _arrow(t.muted), LOOK
    frost, frost2, line = rgba(t.frost()), rgba(t.frost(1.9 if t.dark else 1.35)), rgba(t.hairline())
    menu = t.solid
    tint, tint_line = QColor(t.accent), QColor(t.accent)
    tint.setAlphaF(0.15)
    tint_line.setAlphaF(0.35)
    menu_sel = _mix(t.solid, t.text, 0.09)
    return f"""
* {{ outline: none; }}
QWidget {{ color: {t.text}; font-size: 13px; }}
QMainWindow {{ background: {t.bg}; }}
QToolTip {{ background: {menu}; color: {t.text}; border: 1px solid {t.border}; padding: 6px 10px;
            border-radius: 8px; }}

/* ---------- barra lateral ---------- */
#brand {{ font-size: 16px; font-weight: 800; }}
#sectionTitle {{ color: {t.text}; font-size: 15px; font-weight: 700; padding: 2px 4px; }}
QListWidget#collections {{ background: transparent; border: none; }}

/* ---------- títulos ---------- */
#pageTitle {{ font-size: 34px; font-weight: 800; }}
#pageSub {{ color: {t.muted}; font-size: 14px; }}
#heroTitle {{ font-size: 44px; font-weight: 800; }}
#heroKind {{ font-size: 13px; font-weight: 700; color: {t.accent}; }}

QLineEdit {{ selection-background-color: {t.accent}; selection-color: {t.accent_text}; }}
QLineEdit#search {{ background: transparent; border: none; font-size: {14 if k.key == "mac" else 15}px; }}
QLineEdit#filter {{ background: {frost}; border: 1px solid {line}; border-radius: {k.control(40):.0f}px;
                    padding: 0 14px; min-height: 40px; max-height: 40px; }}
QLineEdit#filter:focus {{ border-color: {t.accent}; }}

/* ---------- botones ---------- */
QPushButton {{ border: 1px solid {line}; border-radius: {k.control(42):.0f}px; padding: 0 20px; min-height: 40px; max-height: 40px;
               font-weight: 600; font-size: 14px; background: {frost}; color: {t.text}; }}
QPushButton:hover {{ background: {frost2}; }}
QPushButton:pressed {{ background: {frost}; }}
QPushButton:disabled {{ color: {t.faint}; }}
QPushButton:focus {{ border-color: {t.accent}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text}; border-color: {t.accent}; }}
QPushButton#primary:hover {{ background: {_mix(t.accent, t.text, 0.14)}; }}
QPushButton#danger {{ background: {t.error}; color: {'#2a0610' if t.dark else '#ffffff'}; border-color: {t.error}; }}
QToolButton {{ border: none; background: transparent; border-radius: {k.control(36):.0f}px; padding: 8px; }}
QToolButton:hover {{ background: {frost2}; }}
QToolButton:focus {{ background: {frost}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

/* ---------- listas ---------- */
QListView {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 84px 2px 112px 0; }}
QListWidget#collections QScrollBar:vertical, #sheet QScrollBar:vertical {{ margin: 2px 0; width: 7px; }}
QScrollBar::handle:vertical {{ background: {rgba(t.hairline())}; border-radius: 3px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {t.faint}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0; }}

/* ---------- reproductor ---------- */
#nowTitle {{ font-size: 14px; font-weight: 700; }}
#nowArtist {{ color: {t.muted}; }}
#time {{ color: {t.muted}; font-size: 11px; }}

/* ---------- menús ---------- */
QMenu {{ background: transparent; border: none; padding: 7px; }}
QMenu::item {{ padding: {7 if k.key == "mac" else 9}px 26px {7 if k.key == "mac" else 9}px 14px; border-radius: {k.menu_r - 6:.0f}px; font-size: 13px; }}
QMenu::item:selected {{ background: {frost2}; }}
QMenu::item:disabled {{ color: {t.faint}; }}
QMenu::separator {{ height: 1px; background: {line}; margin: 5px 10px; }}
QMenu::indicator {{ width: 0; }}
QMenu#tray {{ background: {menu}; }}

/* ---------- ajustes ---------- */
QScrollArea, #settingsBody {{ background: transparent; border: none; }}
#setSection {{ font-size: 15px; font-weight: 700; color: {t.muted}; padding: 20px 0 2px 16px; }}
#setCard {{ background: {frost}; border: 1px solid {line}; border-radius: {k.card_r:.0f}px; }}
#setLabel {{ font-weight: 600; font-size: 14px; }}
#setHint {{ color: {t.muted}; font-size: 12px; }}
#setRowSep {{ background: {line}; max-height: 1px; min-height: 1px; border: none; }}
QComboBox, QSpinBox, QLineEdit#setField {{
    background: {frost}; border: 1px solid {line}; border-radius: {k.field_r:.0f}px; padding: 7px 14px; min-height: 18px; }}
QComboBox:hover, QSpinBox:hover, QLineEdit#setField:hover {{ background: {frost2}; }}
QComboBox:focus, QSpinBox:focus, QLineEdit#setField:focus {{ border-color: {t.accent}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: 12px; height: 12px; margin-right: 10px; }}
QComboBox QAbstractItemView {{ background: {menu}; border: 1px solid {t.border}; border-radius: {k.field_r:.0f}px;
    padding: 5px; outline: none; selection-background-color: {menu_sel}; selection-color: {t.text}; }}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 0 8px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

#helpTitle {{ font-size: 16px; font-weight: 700; padding-bottom: 4px; }}
#helpStep {{ color: {t.accent}; font-size: 14px; font-weight: 800; }}
#helpText {{ color: {t.muted}; font-size: 14px; }}

#banner {{ background: {rgba(tint)}; border: 1px solid {rgba(tint_line)}; border-radius: {k.card_r:.0f}px; }}
#bannerText {{ font-size: 14px; font-weight: 600; }}
#mixAt {{ font-size: 13px; font-weight: 600; }}
#setGroup {{ color: {t.accent}; font-size: 12px; font-weight: 700; padding: 14px 0 4px 0; }}

/* ---------- hojas ---------- */
#sheetTitle {{ font-size: 20px; font-weight: 800; }}
#sheetText {{ color: {t.muted}; font-size: 14px; }}
QLineEdit#sheetField {{ background: {frost}; border: 1px solid {line}; border-radius: {k.field_r + 3:.0f}px; padding: 0 16px;
                        min-height: 44px; font-size: 15px; }}
QLineEdit#sheetField:focus {{ border-color: {t.accent}; }}
"""


# ====================================================================== colores de la portada
def _hsv(c: QColor, s: float | None = None, v: float | None = None) -> str:
    h, s0, v0, _ = c.getHsvF()
    return QColor.fromHsvF(max(h, 0.0), s0 if s is None else s, v0 if v is None else v).name()


def cover_theme(base: Theme, primary: QColor, secondary: QColor) -> Theme:
    """El tema actual teñido con los colores de una portada (pantalla de inicio).

    Los neutros toman el tono del color principal muy apagado, y los acentos son los dos
    colores principales de la portada, ajustados para que se lean sobre el fondo.
    """
    h, s, _v, _ = primary.getHsvF()
    sat = min(max(s, 0.0), 0.5)
    if base.dark:
        bg, side, hover, sel, border = (_hsv(primary, sat, v) for v in (0.11, 0.085, 0.16, 0.21, 0.18))
        acc = [QColor(_hsv(c, max(c.getHsvF()[1], 0.45), max(c.getHsvF()[2], 0.82))) for c in (primary, secondary)]
    else:
        bg, side, hover, sel, border = (_hsv(primary, sat * 0.25, v) for v in (0.985, 0.955, 0.93, 0.895, 0.88))
        acc = [QColor(_hsv(c, max(c.getHsvF()[1], 0.55), min(max(c.getHsvF()[2], 0.42), 0.68)))
               for c in (primary, secondary)]
    lum = 0.2126 * acc[0].redF() + 0.7152 * acc[0].greenF() + 0.0722 * acc[0].blueF()
    return Theme(dark=base.dark, bg=bg, side=side, hover=hover, selected=sel, border=border,
                 text=base.text, muted=_mix(base.text, bg, 0.40), faint=_mix(base.text, bg, 0.62),
                 accent=acc[0].name(), accent2=acc[1].name(),
                 accent_text="#111111" if lum > 0.42 else "#ffffff", error=base.error,
                 solid=sel if base.dark else "#ffffff", lights=(acc[0].name(), acc[1].name(), acc[0].name()),
                 on_cover=_hsv(primary, max(primary.getHsvF()[1], 0.45), 0.95))
