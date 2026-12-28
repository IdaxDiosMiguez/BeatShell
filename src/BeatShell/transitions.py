"""Transiciones a medida entre dos canciones de una playlist: cómo sale una y cómo entra la otra.

Aquí están los datos, lo que se guarda y se comparte, y la automatización de cada estilo (qué hace cada
«plato» en cada instante de la mezcla). Cada app la aplica con su motor de audio: escritorio en
`mixer.py`, Android en `Transitions.kt`, que es una copia de esta parte (una prueba las compara).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Iterable, Sequence

from .models import Track, youtube_id

# clave: (nombre, qué hace)
STYLES: dict[str, tuple[str, str]] = {
    "smooth": ("Suave", "Una baja mientras la otra sube"),
    "blend": ("Mezcla", "Suenan las dos juntas antes de soltar la primera"),
    "bass": ("Graves", "Se solapan y en el cambio se intercambian los bajos, como en una cabina"),
    "filter": ("Filtro", "La que sale se queda sin cuerpo hasta desaparecer"),
    "rise": ("Subida", "La que entra suena apagada y se va abriendo"),
    "echo": ("Eco", "La que sale se corta y queda repitiéndose mientras entra la otra"),
    "cut": ("Corte", "Sin solaparse: de una a otra de golpe"),
}
DEFAULT_STYLE = "smooth"
SECONDS = (1.0, 30.0)
SWAP = (0.15, 0.85)
RATE = (0.92, 1.08)  # más allá de esto, cambiar el tempo se nota
CUT_SECONDS = 0.06   # un corte lleva un fundido mínimo para que no chasquee
HP_OFF, LP_OFF = 20.0, 20000.0


def song_id(t: Track) -> str:
    """Identidad de la canción que no cambia al descargarla ni al pasarla a otro equipo."""
    if t.spotify_uri:
        return "s:" + t.spotify_uri.rsplit(":", 1)[-1]
    if t.source == "youtube" and (vid := youtube_id(t.url)):
        return "y:" + vid
    return "t:" + " ".join(f"{t.artist}|{t.title}".lower().split())


def _num(v: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(hi, max(lo, v)) if math.isfinite(v) else default


@dataclass(frozen=True)
class Transition:
    a: str                        # song_id de la que sale
    b: str                        # y de la que entra
    style: str = DEFAULT_STYLE
    seconds: float = 8.0          # lo que se solapan
    out: float | None = None      # segundo de `a` en que empieza la mezcla (None: al final)
    start: float = 0.0            # segundo de `b` por el que entra
    swap: float = 0.5             # en qué punto de la mezcla manda ya la nueva
    rate: float = 1.0             # a qué velocidad suena `a` en la mezcla, para igualar el ritmo
    beat: float = 0.0             # segundos por golpe (para el eco); 0 si no se sabe
    sync: bool = False            # la mezcla va cuadrada con los golpes de las dos

    @property
    def length(self) -> float:
        return CUT_SECONDS if self.style == "cut" else self.seconds

    def window(self, duration: float) -> tuple[float, float]:
        """(segundo de `a` en que empieza, segundos que dura) con la duración real de `a`."""
        at = self.out if self.out is not None else duration - self.length * self.rate
        at = max(0.0, min(at, duration - CUT_SECONDS))
        return at, max(CUT_SECONDS, min(self.length, (duration - at) / self.rate))

    def to_dict(self) -> dict[str, Any]:
        d = {"from": self.a, "to": self.b, "style": self.style, "seconds": round(self.seconds, 3),
             "in": round(self.start, 3), "swap": round(self.swap, 3), "rate": round(self.rate, 5),
             "beat": round(self.beat, 5)}
        if self.sync:
            d["sync"] = True
        if self.out is not None:
            d["out"] = round(self.out, 3)
        return d

    @classmethod
    def from_dict(cls, d: Any) -> "Transition | None":
        """Lee una guardada o compartida por otra persona: lo que no cuadre se corrige o se descarta."""
        if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d[k] for k in ("from", "to")):
            return None
        return cls(
            a=d["from"], b=d["to"],
            style=d["style"] if d.get("style") in STYLES else DEFAULT_STYLE,
            seconds=_num(d.get("seconds"), 8.0, *SECONDS),
            out=None if d.get("out") is None else _num(d["out"], 0.0, 0.0, 36000.0),
            start=_num(d.get("in"), 0.0, 0.0, 36000.0),
            swap=_num(d.get("swap"), 0.5, *SWAP),
            rate=_num(d.get("rate"), 1.0, *RATE),
            beat=_num(d.get("beat"), 0.0, 0.0, 2.0),
            sync=d.get("sync") is True,
        )


def read_all(raw: Any) -> list[Transition]:
    out: dict[tuple[str, str], Transition] = {}
    for d in raw if isinstance(raw, list) else []:
        if (t := Transition.from_dict(d)) is not None:
            out[t.a, t.b] = t
    return list(out.values())


def find(items: Iterable[Transition], a: Track, b: Track) -> Transition | None:
    ka, kb = song_id(a), song_id(b)
    return next((t for t in items if t.a == ka and t.b == kb), None)


# ------------------------------------------------------------------ ritmo
def match_rate(a: float, b: float) -> float:
    """A qué velocidad hay que poner la que sale (golpe de `a` segundos) para que cuadre con la que entra.

    Vale ir a la mitad o al doble. 0 si los ritmos están demasiado lejos: forzarlo sonaría mal.
    """
    if not a or not b:
        return 0.0
    r = min((a / (b * k) for k in (0.5, 1.0, 2.0)), key=lambda r: abs(math.log(r)))
    return r if RATE[0] <= r <= RATE[1] else 0.0


def fit(t: Transition, wa: Any, wb: Any) -> Transition:
    """Lleva las dos puntas de la mezcla a un golpe y calcula el tempo (`wa` y `wb`: `Waveform`)."""
    at, _ = t.window(wa.duration)
    a, b = wa.beat(at), wb.beat(t.start)
    rate = match_rate(a.period, b.period) if t.sync else 0.0
    if not rate:
        return replace(t, rate=1.0, beat=a.period, sync=False)
    start = b.snap(t.start)
    return replace(t, out=max(0.0, a.snap(at)), start=start if start >= 0 else start + b.period, rate=rate, beat=a.period)


def auto(a: Track, b: Track, wa: Any, wb: Any) -> Transition:
    """Una transición que suele quedar bien: con los ritmos cuadrados si se puede y, si no, un fundido suave."""
    base = Transition(song_id(a), song_id(b), start=wb.first)
    beat = wb.beat(wb.first + 8).period
    if match_rate(wa.beat(wa.last - 12).period, beat):
        seconds = min((n * beat for n in (8, 16, 32)), key=lambda s: abs(s - 8))
        t = fit(replace(base, style="bass", seconds=seconds, out=max(0.0, wa.last - seconds), sync=True), wa, wb)
        if t.sync:
            while t.out + t.seconds * t.rate > wa.last + 0.1 and t.out > t.beat:
                t = replace(t, out=t.out - t.beat)
            return t
    return replace(base, seconds=6.0, out=max(0.0, wa.last - 6))


# ------------------------------------------------------------------ automatización
@dataclass(frozen=True)
class Deck:
    """Mandos de un plato en un instante de la mezcla."""

    gain: float = 1.0
    low: float = 1.0         # nivel de los graves (por debajo de LOW_HZ)
    hp: float = HP_OFF       # quita lo que hay por debajo de esta frecuencia
    lp: float = LP_OFF       # y lo que hay por encima de esta
    echo: float = 0.0        # nivel de las repeticiones


LOW_HZ = 180.0
ECHO_FEEDBACK = 0.58
ECHO_SECONDS = 0.375      # entre repeticiones, si no hay un ritmo claro


def _ramp(x: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if x >= b else 0.0
    return min(1.0, max(0.0, (x - a) / (b - a)))


def _up(u: float) -> float:
    return math.sin(u * math.pi / 2)  # igual potencia: la suma suena siempre igual de fuerte


def _down(u: float) -> float:
    return math.cos(u * math.pi / 2) if u < 1 else 0.0


def automation(style: str, x: float, swap: float = 0.5) -> tuple[Deck, Deck]:
    """Los dos platos en el punto `x` (0 a 1) de la mezcla: (la que sale, la que entra)."""
    x = min(1.0, max(0.0, x))
    s = min(SWAP[1], max(SWAP[0], swap))
    change = _ramp(x, s - 0.05, s + 0.05)
    if style == "blend":
        return Deck(gain=_down(_ramp(x, s, 1))), Deck(gain=_up(_ramp(x, 0, s)))
    if style == "bass":
        return (Deck(gain=_down(_ramp(x, s, 1)), low=1 - change),
                Deck(gain=_up(_ramp(x, 0, s * 0.6)), low=change))
    if style == "filter":
        return (Deck(gain=_down(_ramp(x, 0.6, 1)), hp=HP_OFF * (5000 / HP_OFF) ** _ramp(x, 0, 0.9)),
                Deck(gain=_up(_ramp(x, 0, s)), low=change))
    if style == "rise":
        return (Deck(gain=_down(_ramp(x, s, 1)), low=1 - change),
                Deck(gain=_up(_ramp(x, 0, 0.25)), lp=300 * (LP_OFF / 300) ** _ramp(x, 0, s)))
    if style == "echo":
        return (Deck(gain=1 - _ramp(x, s - 0.02, s), echo=_ramp(x, s - 0.02, s) * _down(_ramp(x, 0.75, 1))),
                Deck(gain=_up(_ramp(x, s - 0.1, s))))
    if style == "cut":
        return Deck(gain=_down(x)), Deck(gain=_up(x))
    u = x ** (math.log(0.5) / math.log(s))  # el cruce cae justo en `swap`
    return Deck(gain=_down(u)), Deck(gain=_up(u))


# ------------------------------------------------------------------ compartir
SHARE_EXT = ".beatshell.json"


def share(name: str, tracks: Sequence[Track], items: Iterable[Transition], **extra: Any) -> dict[str, Any]:
    """Una playlist con sus transiciones, lista para mandar a otra persona: sin rutas de tu equipo."""
    songs = []
    for t in tracks:
        d = t.to_dict()
        for k in ("path", "uid", "mix"):
            d.pop(k, None)
        if not str(d.get("thumb", "")).startswith("http"):
            d.pop("thumb", None)
        songs.append(d)
    ids = {song_id(t) for t in tracks}
    return {"beatshell": "playlist", "version": 1,
            "playlist": {"name": name, **{k: v for k, v in extra.items() if v}, "tracks": songs,
                         "transitions": [t.to_dict() for t in items if t.a in ids and t.b in ids]}}


@dataclass
class Shared:
    name: str
    tracks: list[Track] = field(default_factory=list)
    transitions: list[Transition] = field(default_factory=list)
    source_url: str | None = None
    kind: str = "playlist"
    artist: str = ""
    thumb: str | None = None


def is_shared(doc: Any) -> bool:
    return isinstance(doc, dict) and doc.get("beatshell") == "playlist" and isinstance(doc.get("playlist"), dict)


def read_shared(doc: Any) -> Shared:
    """Lo contrario de `share`. No se fía de nada: el archivo lo ha hecho otra persona."""
    if not is_shared(doc):
        raise ValueError("No es una playlist compartida de BeatShell")
    p = doc["playlist"]

    def text(d: dict, k: str) -> str:
        return d[k].strip()[:500] if isinstance(d.get(k), str) else ""

    def web(d: dict, k: str) -> str | None:
        return text(d, k) if text(d, k).startswith(("https://", "http://")) else None

    tracks = []
    for d in p.get("tracks") if isinstance(p.get("tracks"), list) else []:
        if not isinstance(d, dict) or not text(d, "title"):
            continue
        uri = text(d, "spotify_uri")
        url = web(d, "url")
        dur = _num(d.get("duration"), 0.0, 0.0, 360000.0)
        tracks.append(Track(
            title=text(d, "title"), artist=text(d, "artist"), album=text(d, "album"), duration=dur or None,
            source=d["source"] if d.get("source") in ("youtube", "spotify", "local") else "youtube",
            url=url if youtube_id(url) else None,
            spotify_uri=uri if uri.startswith("spotify:track:") else None, thumb=web(d, "thumb")))
    if not tracks:
        raise ValueError("Esa playlist no tiene canciones")
    return Shared(name=text(p, "name") or "Playlist", tracks=tracks, transitions=read_all(p.get("transitions")),
                  source_url=web(p, "source_url"), kind="album" if p.get("kind") == "album" else "playlist",
                  artist=text(p, "artist"), thumb=web(p, "thumb"))
