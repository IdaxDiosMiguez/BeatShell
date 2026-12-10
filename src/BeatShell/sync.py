"""Playlists que se mantienen iguales a su original de Spotify.

Solo se guarda qué había allí la última vez que se puso al día: comparándolo con lo que hay ahora se
sabe qué ha cambiado en Spotify, y lo que no estaba en ninguno de los dos es que lo has añadido tú
(y se queda). Copia en Kotlin: `core/Sync.kt` (misma lógica y mismo JSON; `tests/sync.json` las compara).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from .models import Track
from .transitions import song_id

ASK, AUTO = "ask", "auto"
MODES = {"": "No", ASK: "Avisarme", AUTO: "Automática"}


@dataclass(frozen=True)
class Change:
    """Qué ha cambiado en Spotify."""

    added: int = 0
    removed: int = 0
    moved: bool = False

    def __bool__(self) -> bool:
        return bool(self.added or self.removed or self.moved)

    @property
    def text(self) -> str:
        out = []
        if self.added:
            out.append(f"{self.added} nueva{'s' * (self.added > 1)}")
        if self.removed:
            out.append(f"{self.removed} menos")
        return " y ".join(out) or ("otro orden" if self.moved else "")


@dataclass
class Sync:
    mode: str = ASK
    ids: list[str] = field(default_factory=list)  # canciones de Spotify al ponerse al día
    name: str = ""  # cómo se llamaba allí: si no la has renombrado tú, sigue su nombre
    checked: float = 0.0  # última vez que se miró
    pending: Change = field(default_factory=Change)  # cambios vistos y sin aplicar
    gone: bool = False  # ya no se puede leer: la han borrado o es privada

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"mode": self.mode, "ids": self.ids, "name": self.name, "checked": round(self.checked)}
        if self.pending:
            d["pending"] = [self.pending.added, self.pending.removed, self.pending.moved]
        if self.gone:
            d["gone"] = True
        return d

    @classmethod
    def from_dict(cls, d: Any) -> "Sync | None":
        if not isinstance(d, dict) or d.get("mode") not in (ASK, AUTO):
            return None
        try:
            added, removed, moved = d.get("pending") or (0, 0, False)
            return cls(d["mode"], [str(i) for i in d.get("ids") or []], str(d.get("name") or ""),
                       float(d.get("checked") or 0), Change(int(added), int(removed), bool(moved)),
                       d.get("gone") is True)
        except (TypeError, ValueError):
            return cls(d["mode"])


def playlist_ref(url: str | None) -> str | None:
    """'https://open.spotify.com/playlist/ID…' → 'playlist:ID' (None si no es una playlist de Spotify)."""
    m = re.search(r"open\.spotify\.com/(?:intl-[a-z-]+/)?playlist/([A-Za-z0-9]+)", url or "")
    return f"playlist:{m.group(1)}" if m else None


def compare(base: list[str], now: list[str]) -> Change:
    old, new = Counter(base), Counter(now)
    added, removed = new - old, old - new

    def kept(ids: list[str], without: Counter[str]) -> list[str]:
        left, out = Counter(without), []
        for i in reversed(ids):  # de las repetidas, la que sobra es la última
            if left[i]:
                left[i] -= 1
            else:
                out.append(i)
        return out

    return Change(added.total(), removed.total(), kept(base, removed) != kept(now, added))


def merge(mine: list[Track], base: Iterable[str], remote: list[Track]) -> list[Track]:
    """La lista como está en Spotify, conservando lo tuyo: las descargas y versiones elegidas de cada
    canción, y las que añadiste tú, que siguen detrás de la misma canción que antes."""
    have: dict[str, list[Track]] = {}
    for t in mine:
        have.setdefault(song_id(t), []).append(t)
    out: list[Track] = []
    for r in remote:
        prev = have.get(song_id(r))
        if not prev:
            out.append(r.copy())
            continue
        t = prev.pop(0) if len(prev) > 1 else prev[0]
        if any(t is o for o in out):
            t = t.copy()
        t.title, t.artist = r.title, r.artist
        t.album, t.duration, t.thumb = r.album or t.album, r.duration or t.duration, r.thumb or t.thumb
        out.append(t)
    theirs = {*base, *(song_id(r) for r in remote)}
    here = {song_id(t) for t in out}
    before: str | None = None  # la anterior que sigue estando
    for t in mine:
        sid = song_id(t)
        if sid not in theirs:
            out.insert(0 if before is None else next(
                i + 1 for i in range(len(out) - 1, -1, -1) if song_id(out[i]) == before), t)
            here.add(sid)
        if sid in here:
            before = sid
    return out
