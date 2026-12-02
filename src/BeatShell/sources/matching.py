"""Elegir en YouTube la misma grabación que una canción de Spotify.

Lo difícil no es encontrar la canción sino la versión: directos, acústicos, remixes, covers o
«sped up» se llaman casi igual. Aquí se puntúa cada candidato; buscar es cosa de `youtube`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from ..models import Track

# Qué convierte una grabación en «otra versión». Se busca en lo que sobra del título tras quitar
# el nombre de la canción y el artista: así «Live Forever» o «Alive» no parecen directos.
_VERSIONS = {
    "directo": r"live|en vivo|ao vivo|dal vivo|en directo|directo|unplugged|en concierto|concierto|in concert|"
               r"concert|tour|gira|tiny desk|festival|performance|actuacion|mtv|bbc|sessions?|sesion(?:es)?",
    "acustico": r"acoustic|acustic[oa]|stripped|piano version|version piano|a capp?ella",
    "remix": r"remix(?:es|ed)?|rmx|rework|bootleg|mashup|(?:club|extended|dub|dance|house|techno) (?:mix|version|edit)|"
             r"(?:version|mix) (?:extendida|club)",
    "otro artista": r"cover(?:s|ed)?|tribute|tributo|homenaje|karaoke|in the style of|made famous|originally performed|"
                    r"version de|as performed",
    "instrumental": r"instrumental|backing track|pista|beat|8 bit|music box|lullaby|orchestra(?:l)?|sinfonic[oa]|symphonic",
    "alterada": r"sped up|speed up|spedup|slowed|reverb|8d|nightcore|daycore|bass boosted|\d+ hours?|\d+ horas?|loop|"
                r"pitched|tiktok version",
    "maqueta": r"demo|maqueta|outtake|rehearsal|ensayo|early version|alternate (?:take|version)|take \d+",
    "no es musica": r"reaction|reaccion|tutorial|lesson|how to play|review|trailer|teaser|behind the scenes|making of|"
                    r"full album|album completo|disco completo|playlist|mix \d{4}|grandes exitos|greatest hits",
}
_VERSION_RE = {tag: re.compile(rf"\b(?:{rx})\b") for tag, rx in _VERSIONS.items()}
_LIVE_ALBUM = re.compile(r"\b(?:live (?:at|in|from|on|as)|en vivo|en directo|unplugged|en concierto|in concert|ao vivo|"
                         r"live$|bbc sessions?)\b")
# Coletillas que no cambian la grabación.
_SUFFIX = re.compile(r"\b(?:remaster(?:ed|izad[oa])?|remasterizacion|mono|stereo|version|edit|deluxe|bonus|album|single|"
                     r"radio|anniversary|aniversario|edition|edicion|explicit|original|feat|ft|con|with|prod|from|de|"
                     r"soundtrack|motion picture)\b")

_FILLER = set("live at in on from the a an and version vivo en de la el directo remix mix acoustic".split())


def norm(text: str) -> str:
    """Minúsculas, sin tildes ni signos: «Corazón Partío!» → «corazon partio»."""
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"['’`´]", "", t).replace("&", " and ")
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def split_title(title: str) -> tuple[str, str]:
    """Nombre de la canción y coletilla, ya normalizados.

    «Hotel California - Live On MTV, 1994» → («hotel california», «live on mtv 1994»)
    """
    extra: list[str] = []

    def drop(m: re.Match) -> str:
        inner = norm(m.group(1))
        # Solo se aparta lo que es una coletilla: «(I Can't Get No) Satisfaction» se queda entero.
        if _SUFFIX.search(inner) or any(rx.search(inner) for rx in _VERSION_RE.values()):
            extra.append(inner)
            return " "
        return m.group(0)

    base = re.sub(r"[\(\[\{]([^\)\]\}]*)[\)\]\}]", drop, title or "")
    head, sep, tail = base.partition(" - ")
    if sep and norm(head):
        base = head
        extra.append(norm(tail))
    m = re.search(r"\s(?:feat|ft)\.?\s.*$", base, re.I)
    if m:
        extra.append(norm(m.group(0)))
        base = base[: m.start()]
    return norm(base) or norm(title), " ".join(e for e in extra if e)


def _minus(text: str, *remove: str) -> str:
    """Quita de `text` cada palabra de `remove` una sola vez."""
    words = text.split()
    for w in " ".join(remove).split():
        if w in words:
            words.remove(w)
    return " ".join(words)


def versions(rest: str, album: str = "") -> set[str]:
    tags = {tag for tag, rx in _VERSION_RE.items() if rx.search(rest)}
    if _LIVE_ALBUM.search(norm(album)):
        tags.add("directo")
    return tags


@dataclass
class Candidate:
    track: Track
    raw_title: str
    channel: str = ""
    rank: int = 0
    #: Del catálogo de YouTube Music: la grabación oficial, sin intros de videoclip.
    song: bool = False


def _artists(target: Track) -> list[str]:
    parts = re.split(r",|&| feat\.? | ft\.? | x ", target.artist or "", flags=re.I)
    return [a for a in (norm(p) for p in parts) if a]


def _has(words: str, text: str) -> bool:
    return f" {words} " in f" {text} "


@dataclass
class Score:
    total: float
    #: Es la misma canción, artista, versión y duración: no hace falta seguir buscando.
    sure: bool


def score(c: Candidate, target: Track) -> Score:
    base, extra = split_title(target.title)
    artists = _artists(target)
    who = norm(f"{c.channel} {c.track.artist}")
    raw = norm(c.raw_title)
    total = -0.8 * c.rank

    # --- la canción: sus palabras tienen que estar, y en el catálogo el nombre es exacto
    want = base.split()
    have = raw.split()
    covered = sum(1 for w in want if w in have) / max(len(want), 1)
    cbase = split_title(c.track.title)[0]
    ratio = max(SequenceMatcher(None, base, cbase).ratio(),
                # «Can t» / «cant», «Part 2» / «Pt2»: se compara también sin espacios
                SequenceMatcher(None, base.replace(" ", ""), cbase.replace(" ", "")).ratio())
    same_title = max(covered, ratio) >= 0.85 and ratio >= (0.8 if c.song else 0.45)
    total += 35 * max(covered, ratio) + 15 * ratio
    if max(covered, ratio) < 0.6:
        total -= 45

    # --- el artista
    if artists:
        # En un vídeo suelto el artista puede ir solo en el título; en el catálogo, no.
        hay = who if c.song else f"{who} {raw}"
        found = [a for a in artists if _has(a, hay) or a.replace(" ", "") in hay.replace(" ", "")]
        main = artists[0] in found
        total += (20 if main else 8 if found else -45) + min(6, 2 * len(found))
        if not c.song and norm(c.channel).replace(" ", "") in (artists[0].replace(" ", ""), artists[0].replace(" ", "") + "oficial"):
            total += 8  # canal del propio artista
        same_artist = bool(found)
    else:
        same_artist = True

    # --- la versión: no puede sobrar ni faltar «en directo», «remix»…
    rest = _minus(raw, base, " ".join(artists), norm(c.track.artist))
    mine = versions(_minus(extra, " ".join(artists)), target.album)
    theirs = versions(rest, "" if norm(c.track.album) == norm(target.album) else c.track.album)
    if norm(c.track.album) and norm(c.track.album) == norm(target.album):
        theirs |= mine & {"directo"}  # mismo disco en directo, aunque el título no lo repita
        total += 10
    total -= 65 * len(theirs - mine) + 50 * len(mine - theirs)
    if mine & theirs:
        # Dos directos distintos: manda el que comparte lugar y año.
        a, b = set(extra.split()) - _FILLER, set(f"{rest} {norm(c.track.album)}".split())
        b |= {w[2:] for w in b if re.fullmatch(r"(?:19|20)\d\d", w)}  # «Wembley '86» = «July 1986»
        total += 12 + (45 * len(a & b) / len(a) if a else 0)
    same_version = mine == theirs

    # --- la duración delata directos y videoclips aunque el título no lo diga
    same_length = True
    if target.duration and c.track.duration:
        diff = abs(c.track.duration - target.duration)
        same_length = diff <= 4
        total += 30 if diff <= 2 else 24 if diff <= 4 else 8 if diff <= 8 else -8 if diff <= 15 else -30 if diff <= 30 else -60

    # --- la fuente
    if c.song:
        total += 18
    elif c.channel.endswith("- Topic"):
        total += 14
    if re.search(r"\b(?:official audio|audio oficial|audio)\b", raw):
        total += 5
    elif re.search(r"\b(?:lyrics?|letra|visuali[sz]er|official video|video oficial|videoclip)\b", raw):
        total -= 4
    return Score(total, same_title and same_artist and same_version and same_length)


def ranked(cands: list[Candidate], target: Track) -> list[tuple[Score, Candidate]]:
    return sorted(((score(c, target), c) for c in cands), key=lambda p: -p[0].total)
