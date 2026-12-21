"""Ajustes propios de la versión de escritorio (desktop.json).

Lo que comparten terminal y escritorio (carpeta de descargas, calidad, modo DJ,
Spotify…) sigue en config.json. Aquí solo va lo que no existe en la terminal:
así ninguna de las dos versiones pisa los ajustes de la otra.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

from BeatShell.config import DATA_DIR, read_json, write_json_atomic

from .style import DEFAULT_PALETTE, MODES, OLD_THEMES, PALETTES

PATH = DATA_DIR / "desktop.json"


@dataclass
class DesktopSettings:
    palette: str = DEFAULT_PALETTE      # clave de style.PALETTES
    mode: str = "auto"                  # auto (como el sistema) | dark | light
    close_action: str = "background"    # background (seguir sonando) | gaming | quit
    background_tip_shown: bool = False  # el aviso de «sigo aquí» se enseña una vez
    animations: bool = True             # fundidos, barritas y espectro
    reduce_glass: bool = False          # superficies opacas en vez de cristal
    low_power: bool = False             # bajo consumo con la ventana abierta
    home_tint: bool = False             # «Sonando»: toda la app con los colores de la portada
    spotify_profiles: dict[str, str] = field(default_factory=dict)  # ya abiertos: id → nombre visible
    shortcuts: dict = field(default_factory=dict)  # los atajos cambiados: acción → [combinaciones]
    geometry: str = ""                  # tamaño y posición de la ventana (base64)

    @classmethod
    def load(cls) -> "DesktopSettings":
        raw = read_json(PATH, {})
        if not isinstance(raw, dict):
            raw = {}
        if "palette" not in raw and raw.get("theme") in OLD_THEMES:  # de antes de las paletas
            raw["palette"], raw["mode"] = OLD_THEMES[raw["theme"]]
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in raw.items() if k in known})
        if s.palette not in PALETTES:
            s.palette = DEFAULT_PALETTE
        if s.mode not in MODES:
            s.mode = "auto"
        if s.close_action not in ("background", "gaming", "quit"):
            s.close_action = "background"
        for key in ("spotify_profiles", "shortcuts"):
            if not isinstance(getattr(s, key), dict):
                setattr(s, key, {})
        return s

    def remember_profile(self, uid: str, name: str) -> None:
        """Los perfiles con un código al azar solo salen por su nombre si ya se han abierto una vez."""
        rest = [(k, v) for k, v in self.spotify_profiles.items() if k != uid]
        self.spotify_profiles = dict([*rest[-19:], (uid, name)])
        self.save()

    def save(self) -> None:
        try:
            write_json_atomic(PATH, asdict(self))
        except OSError:
            pass
