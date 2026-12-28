"""Bibliotecas locales (carpetas escaneadas), playlists y estado persistente."""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .config import DATA_DIR, read_json, write_json_atomic
from .models import LOCAL, Track, youtube_id
from .sync import Change, Sync, compare, merge, playlist_ref
from .transitions import Shared, Transition, find, read_all, song_id

AUDIO_EXTS = {
    ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".wma",
    ".aiff", ".aif", ".alac", ".ape", ".wv", ".mka", ".webm",
}


# ------------------------------------------------------------------ metadatos
def _first(tags, *keys: str) -> str:
    if not tags:
        return ""
    for k in keys:
        try:
            v = tags.get(k)
        except Exception:
            v = None
        if v:
            v = v[0] if isinstance(v, list) else v
            return str(v).strip()
    return ""


def read_tags(path: Path) -> dict:
    title = artist = album = ""
    duration = None
    track_no = None
    try:
        import mutagen

        f = mutagen.File(str(path), easy=True)
        if f is not None:
            duration = float(getattr(f.info, "length", 0) or 0) or None
            title = _first(f.tags, "title")
            artist = _first(f.tags, "artist", "albumartist")
            album = _first(f.tags, "album")
            tn = _first(f.tags, "tracknumber")
            if tn:
                m = re.match(r"\d+", tn)
                track_no = int(m.group()) if m else None
    except Exception:
        pass
    if not title:
        stem = path.stem
        stem = re.sub(r"^\d{1,3}[\s._-]+", "", stem)  # "01 - Canción"
        if " - " in stem and not artist:
            artist, title = (s.strip() for s in stem.split(" - ", 1))
        else:
            title = stem
    if not album and path.parent.name:
        album = path.parent.name
    return {"title": title, "artist": artist, "album": album,
            "duration": duration, "track_no": track_no}


def track_from_file(path: Path, meta: dict | None = None) -> Track:
    meta = meta or read_tags(path)
    return Track(source=LOCAL, path=str(path), **{k: meta.get(k) for k in
                 ("title", "artist", "album", "duration", "track_no")})


def _norm(s: str) -> str:
    import unicodedata

    s = "".join(c for c in unicodedata.normalize("NFKD", (s or "").lower())
                if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", s).strip()


# ------------------------------------------------------------------ biblioteca
@dataclass
class Folder:
    name: str
    path: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


class Library:
    """Varias bibliotecas (carpetas) con un índice cacheado de metadatos."""

    PATH = DATA_DIR / "library.json"

    def __init__(self) -> None:
        raw = read_json(self.PATH, {})
        self.folders: list[Folder] = [Folder(**f) for f in raw.get("folders", [])]
        # ruta → {mtime, meta}
        self._index: dict[str, dict] = raw.get("index", {})
        self._lock = threading.RLock()
        self._version = 0
        self._cache: list[Track] = []
        self._cache_sig: tuple | None = None

    def save(self) -> None:
        with self._lock:
            self._version += 1
            write_json_atomic(self.PATH, {
                "folders": [f.__dict__ for f in self.folders],
                "index": self._index,
            })

    # ------------------------------------------------------------- carpetas
    def add_folder(self, path: str, name: str | None = None) -> Folder:
        p = str(Path(path).expanduser().resolve())
        for f in self.folders:
            if os.path.normcase(f.path) == os.path.normcase(p):
                return f
        folder = Folder(name=name or Path(p).name or p, path=p)
        self.folders.append(folder)
        self.save()
        return folder

    def remove_folder(self, folder_id: str) -> None:
        with self._lock:
            gone = [f for f in self.folders if f.id == folder_id]
            self.folders = [f for f in self.folders if f.id != folder_id]
            for f in gone:
                prefix = os.path.normcase(f.path)
                self._index = {k: v for k, v in self._index.items()
                               if not os.path.normcase(k).startswith(prefix)}
        self.save()

    def rename_folder(self, folder_id: str, name: str) -> None:
        for f in self.folders:
            if f.id == folder_id:
                f.name = name
        self.save()

    def folder(self, folder_id: str) -> Folder | None:
        return next((f for f in self.folders if f.id == folder_id), None)

    # --------------------------------------------------------------- escaneo
    def scan(self, progress: Callable[[int, str], None] | None = None) -> int:
        """Re-escanea todas las carpetas. Solo relee archivos modificados."""
        seen: set[str] = set()
        count = 0
        for folder in list(self.folders):
            root = Path(folder.path)
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                for fn in filenames:
                    if fn.startswith(".") or Path(fn).suffix.lower() not in AUDIO_EXTS:
                        continue
                    full = os.path.join(dirpath, fn)
                    seen.add(full)
                    try:
                        mtime = os.path.getmtime(full)
                    except OSError:
                        continue
                    cached = self._index.get(full)
                    if not cached or cached.get("mtime") != mtime:
                        meta = read_tags(Path(full))
                        entry = {"mtime": mtime, **meta}
                        if cached and cached.get("source_key"):
                            entry["source_key"] = cached["source_key"]
                        with self._lock:
                            self._index[full] = entry
                    count += 1
                    if progress and count % 25 == 0:
                        progress(count, fn)
        with self._lock:
            self._index = {k: v for k, v in self._index.items() if k in seen}
        self.save()
        return count

    def add_file(self, path: str, source_key: str | None = None) -> Track:
        p = Path(path)
        meta = read_tags(p)
        with self._lock:
            try:
                entry = {"mtime": os.path.getmtime(p), **meta}
                if source_key:
                    entry["source_key"] = source_key
                self._index[str(p)] = entry
            except OSError:
                pass
        self.save()
        return track_from_file(p, meta)

    def local_for(self, track: Track) -> str | None:
        """¿Tenemos ya esta canción en disco? Por su origen exacto o por artista + título."""
        key = track.key
        title = _norm(track.title)
        artist = _norm((track.artist or "").split(",")[0])
        with self._lock:
            items = list(self._index.items())
        best = None
        for path, meta in items:
            if meta.get("source_key") == key:
                best = path
                break
            if best is None and title and _norm(meta.get("title", "")) == title and artist and \
                    artist in _norm(meta.get("artist", "")):
                best = path
        return best if best and os.path.exists(best) else None

    # --------------------------------------------------------------- consulta
    def _all_sorted(self) -> list[Track]:
        """Todas las canciones ordenadas, en caché hasta que cambie el índice."""
        sig = (id(self._index), len(self._index), self._version)
        if self._cache_sig != sig:
            with self._lock:
                items = list(self._index.items())
            tracks = [track_from_file(Path(k), v) for k, v in items]
            tracks.sort(key=lambda t: ((t.artist or "~").lower(), (t.album or "").lower(),
                                       t.track_no or 0, t.title.lower()))
            self._cache, self._cache_sig = tracks, sig
        return self._cache

    def _prefix(self, folder_id: str) -> str | None:
        f = self.folder(folder_id)
        return os.path.normcase(os.path.join(f.path, "")) if f else None

    def tracks(self, folder_id: str | None = None) -> list[Track]:
        tracks = self._all_sorted()
        if folder_id:
            prefix = self._prefix(folder_id)
            if prefix is None:
                return []
            tracks = [t for t in tracks if os.path.normcase(t.path or "").startswith(prefix)]
        return list(tracks)

    def count(self, folder_id: str | None = None) -> int:
        if folder_id is None:
            return len(self._index)
        prefix = self._prefix(folder_id)
        if prefix is None:
            return 0
        with self._lock:
            return sum(1 for k in self._index if os.path.normcase(k).startswith(prefix))


# ------------------------------------------------------------------ colección
PLAYLIST, ALBUM, ARTIST, FOLDER = "playlist", "album", "artist", "folder"
LIKED_NAME, LIKED_URL = "Me gusta", "beatshell:liked"  # la playlist de los corazones se reconoce por su dirección
KIND_ICON = {PLAYLIST: "☰", ALBUM: "◉", ARTIST: "★", FOLDER: "◫"}
KIND_LABEL = {PLAYLIST: "Playlist", ALBUM: "Álbum", ARTIST: "Artista", FOLDER: "Carpeta"}
_KIND_ORDER = {FOLDER: 0, PLAYLIST: 1, ALBUM: 2, ARTIST: 3}


@dataclass
class Playlist:
    """Un elemento guardado en la biblioteca: playlist, álbum, artista o carpeta."""

    name: str
    tracks: list[Track] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created: float = field(default_factory=time.time)
    source_url: str | None = None  # si se importó de YouTube/Spotify
    kind: str = PLAYLIST
    parent: str | None = None  # id de la carpeta que lo contiene
    artist: str = ""  # para álbumes
    thumb: str | None = None
    custom_thumb: str | None = None  # foto elegida por ti (archivo); manda sobre `thumb`
    transitions: list[Transition] = field(default_factory=list)  # entre pares de canciones
    sync: Sync | None = None  # si se mantiene igual que la de Spotify

    @property
    def image(self) -> str | None:
        """La portada que se enseña: tu foto si existe en este equipo; si no, la original."""
        c = self.custom_thumb
        if c:
            path = c[7:] if c.startswith("file://") else c
            if os.path.exists(path):
                return path
        return self.thumb

    @property
    def syncable(self) -> bool:
        return self.kind == PLAYLIST and playlist_ref(self.source_url) is not None

    @property
    def liked(self) -> bool:
        """La de los me gusta."""
        return self.source_url == LIKED_URL

    def only_here(self, t: Track) -> bool:
        """En una sincronizada con Spotify, ¿la has añadido tú?"""
        return self.sync is not None and song_id(t) not in self.sync.ids

    @property
    def duration(self) -> float:
        return sum(t.duration or 0 for t in self.tracks)

    @property
    def icon(self) -> str:
        return KIND_ICON.get(self.kind, "☰")


class PlaylistStore:
    """Tu colección: playlists, álbumes y artistas guardados, organizados en carpetas."""

    PATH = DATA_DIR / "playlists.json"

    def __init__(self) -> None:
        raw = read_json(self.PATH, [])
        self.items: list[Playlist] = []
        for p in raw:
            try:
                self.items.append(Playlist(
                    name=p["name"], id=p["id"], created=p.get("created", time.time()),
                    source_url=p.get("source_url"), kind=p.get("kind", PLAYLIST),
                    parent=p.get("parent"), artist=p.get("artist", ""), thumb=p.get("thumb"),
                    custom_thumb=p.get("custom_thumb"),
                    tracks=[Track.from_dict(t) for t in p.get("tracks", [])],
                    transitions=read_all(p.get("transitions")),
                    sync=Sync.from_dict(p.get("sync")),
                ))
            except (KeyError, TypeError):
                continue
        self._lock = threading.Lock()
        self._version = 0
        self._liked_keys: tuple[int, set[str]] = (-1, set())

    def save(self) -> None:
        self._version += 1
        with self._lock:
            write_json_atomic(self.PATH, [
                {"name": p.name, "id": p.id, "created": p.created, "source_url": p.source_url,
                 "kind": p.kind, "parent": p.parent, "artist": p.artist, "thumb": p.thumb,
                 "custom_thumb": p.custom_thumb,
                 "tracks": [{k: v for k, v in t.to_dict().items() if k != "mix"} for t in p.tracks],
                 **({"transitions": [t.to_dict() for t in p.transitions]} if p.transitions else {}),
                 **({"sync": p.sync.to_dict()} if p.sync else {})}
                for p in self.items
            ])

    # ------------------------------------------------------------- consultas
    def get(self, pid: str | None) -> Playlist | None:
        return next((p for p in self.items if p.id == pid), None)

    @property
    def playlists(self) -> list[Playlist]:
        return [p for p in self.items if p.kind == PLAYLIST]

    @property
    def folders(self) -> list[Playlist]:
        return [p for p in self.items if p.kind == FOLDER]

    def by_name(self, name: str, kind: str = PLAYLIST) -> Playlist | None:
        return next((p for p in self.items
                     if p.kind == kind and p.name.lower() == name.lower()), None)

    def find(self, kind: str, name: str, artist: str = "") -> Playlist | None:
        return next((p for p in self.items if p.kind == kind
                     and p.name.lower() == name.lower()
                     and (not artist or p.artist.lower() == artist.lower())), None)

    def children(self, parent: str | None) -> list[Playlist]:
        items = [p for p in self.items if p.parent == parent]
        return sorted(items, key=lambda p: (_KIND_ORDER.get(p.kind, 9), p.name.lower()))

    def descendants(self, pid: str) -> list[Playlist]:
        out: list[Playlist] = []
        for c in self.children(pid):
            out.append(c)
            if c.kind == FOLDER:
                out.extend(self.descendants(c.id))
        return out

    def folder_tracks(self, pid: str) -> list[Track]:
        return [t for c in self.descendants(pid) if c.kind != FOLDER for t in c.tracks]

    def path_of(self, pid: str | None) -> str:
        names = []
        p = self.get(pid)
        while p is not None:
            names.append(p.name)
            p = self.get(p.parent)
        return " / ".join(reversed(names))

    def unique_name(self, base: str, kind: str = PLAYLIST) -> str:
        name, n = base, 2
        while self.by_name(name, kind):
            name, n = f"{base} ({n})", n + 1
        return name

    # ------------------------------------------------------------- cambios
    def create(self, name: str, tracks: Iterable[Track] = (), source_url: str | None = None,
               kind: str = PLAYLIST, parent: str | None = None, artist: str = "",
               thumb: str | None = None) -> Playlist:
        default = {FOLDER: "Nueva carpeta", PLAYLIST: "Nueva playlist"}.get(kind, "Sin nombre")
        p = Playlist(name=self.unique_name(name.strip() or default, kind),
                     tracks=[t.copy() for t in tracks], source_url=source_url, kind=kind,
                     parent=parent if self.get(parent) else None, artist=artist, thumb=thumb)
        self.items.append(p)
        self.save()
        return p

    def by_url(self, url: str | None, kind: str | None = None) -> Playlist | None:
        return next((p for p in self.items if url and p.source_url == url
                     and (kind is None or p.kind == kind)), None)

    def import_collections(self, cols: Iterable, parent: str | None = None,
                           folder: str | None = None, folder_url: str | None = None,
                           folder_thumb: str | None = None, sync: str | None = None,
                           ) -> tuple[Playlist | None, int, int]:
        """Guarda playlists/álbumes importados (objetos `Collection`).

        Si una ya estaba (mismo enlace), se actualizan sus canciones en vez de duplicarla; las
        que ya se habían descargado siguen usando el archivo. Con `folder`, todo va dentro de
        esa carpeta (la misma si ya se importó antes desde `folder_url`). `sync` es el modo de
        sincronización con Spotify que se les pone (None: el que tuvieran).
        Devuelve (carpeta o el elemento si solo hay uno, nuevas, actualizadas).
        """
        box = None
        if folder:
            box = self.by_url(folder_url, FOLDER)
            if box is None:
                box = self.create(folder, kind=FOLDER, parent=parent, source_url=folder_url)
            box.thumb = folder_thumb or box.thumb
            parent = box.id
        created = updated = 0
        last = None
        for col in cols:
            kind = ALBUM if col.kind == "album" else PLAYLIST
            p = self.by_url(col.url, kind)
            if p is None:
                p = Playlist(name=self.unique_name(col.name.strip() or "Playlist", kind),
                             tracks=[t.copy() for t in col.tracks], source_url=col.url, kind=kind,
                             parent=parent if self.get(parent) else None,
                             artist=col.owner, thumb=col.thumb)  # en playlists: su autor
                self.items.append(p)
                created += 1
            elif p.sync:  # conserva lo que has añadido tú
                self._apply(p, col)
                updated += 1
            else:
                # `key` cambia al tener archivo: se compara por el enlace de origen.
                def ident(t: Track) -> str:
                    return t.spotify_uri or t.url or f"{t.artist}|{t.title}".lower()
                old = {ident(t): t for t in p.tracks}
                p.tracks = [t.copy() for t in col.tracks]
                for t in p.tracks:
                    if prev := old.get(ident(t)):
                        t.path = t.path or prev.path
                        t.url = t.url or prev.url
                p.thumb = col.thumb or p.thumb
                p.artist = col.owner or p.artist
                updated += 1
            if sync is not None and p.syncable:
                p.sync = self._synced(col, sync) if sync else None
            last = p
        self.save()
        return (box or last), created, updated

    def delete(self, pid: str) -> None:
        """Borra un elemento. Si es una carpeta, su contenido sube un nivel (no se pierde)."""
        p = self.get(pid)
        if not p:
            return
        for c in self.children(pid):
            c.parent = p.parent
        self.items = [x for x in self.items if x.id != pid]
        self.save()

    COVERS_DIR = DATA_DIR / "covers"

    def set_custom_thumb(self, pid: str, path: str | None) -> None:
        """Pone (o quita, con None) la foto propia de un elemento. La anterior se borra si era
        una de las que guarda BeatShell en su carpeta de portadas."""
        p = self.get(pid)
        if p is None:
            return
        old = p.custom_thumb
        p.custom_thumb = path
        self.save()
        if old and old != path:
            old_path = Path(old[7:] if old.startswith("file://") else old)
            try:
                if old_path.parent.resolve() == self.COVERS_DIR.resolve():
                    old_path.unlink(missing_ok=True)
            except OSError:
                pass

    def rename(self, pid: str, name: str) -> None:
        if (p := self.get(pid)) and name.strip():
            p.name = name.strip()
            self.save()

    def move_to(self, pid: str, folder_id: str | None) -> bool:
        p = self.get(pid)
        if not p:
            return False
        if folder_id is not None:
            target = self.get(folder_id)
            if target is None or target.kind != FOLDER or folder_id == pid:
                return False
            if p.kind == FOLDER and any(d.id == folder_id for d in self.descendants(pid)):
                return False  # no se puede meter una carpeta dentro de sí misma
        p.parent = folder_id
        self.save()
        return True

    def add(self, pid: str, tracks: Iterable[Track]) -> int:
        p = self.get(pid)
        if not p:
            return 0
        new = [t.copy() for t in tracks]
        if p.liked:  # sin repetidas, y la última arriba
            have = {song_id(t) for t in p.tracks}
            new = [t for t in {song_id(t): t for t in new}.values() if song_id(t) not in have]
            p.tracks[:0] = new
        else:
            p.tracks.extend(new)
        self.save()
        return len(new)

    def remove(self, pid: str, uid: str) -> None:
        if p := self.get(pid):
            p.tracks = [t for t in p.tracks if t.uid != uid]
            self.save()

    def move(self, pid: str, index: int, delta: int) -> int:
        p = self.get(pid)
        if not p or p.liked or not (0 <= index < len(p.tracks)):  # los me gusta van por fecha
            return index
        j = max(0, min(len(p.tracks) - 1, index + delta))
        p.tracks.insert(j, p.tracks.pop(index))
        self.save()
        return j

    # ------------------------------------------------------------- transiciones
    def transition(self, a: Track | None, b: Track | None) -> Transition | None:
        """La transición guardada entre dos canciones de la cola que vienen de la misma playlist."""
        if a is None or b is None or not a.mix or a.mix != b.mix or not (p := self.get(a.mix)):
            return None
        return find(p.transitions, a, b)

    def set_transitions(self, pid: str, items: Iterable[Transition]) -> None:
        """Añade o cambia las de esos pares de canciones; las demás se quedan."""
        if p := self.get(pid):
            new = {(t.a, t.b): t for t in read_all([t.to_dict() for t in items])}  # ya redondeadas
            p.transitions = [t for t in p.transitions if (t.a, t.b) not in new] + list(new.values())
            self.save()

    def clear_transitions(self, pid: str, pair: tuple[Track, Track] | None = None) -> None:
        """Quita la de un par de canciones o, sin `pair`, todas."""
        if p := self.get(pid):
            key = tuple(song_id(t) for t in pair) if pair else None
            p.transitions = [t for t in p.transitions if key and (t.a, t.b) != key]
            self.save()

    def add_shared(self, s: Shared) -> tuple[Playlist, bool]:
        """Guarda una playlist que te han compartido. Si ya la tienes igual, devuelve esa y False."""
        for p in self.items:
            if (p.kind == s.kind and [song_id(t) for t in p.tracks] == [song_id(t) for t in s.tracks]
                    and set(p.transitions) == set(s.transitions)):
                return p, False
        p = self.create(s.name, s.tracks, kind=s.kind, artist=s.artist, thumb=s.thumb,
                        source_url=None if self.by_url(s.source_url) else s.source_url)
        p.transitions = list(s.transitions)
        self.save()
        return p, True

    # ------------------------------------------------------------- sincronizar con Spotify
    @staticmethod
    def _synced(col, mode: str) -> Sync:  # noqa: ANN001
        return Sync(mode, [song_id(t) for t in col.tracks], col.name, time.time())

    def set_sync(self, pid: str, mode: str) -> None:
        """'' deja de sincronizarla. Al activarlo en una que ya tenías, se parte de lo que hay en ella."""
        p = self.get(pid)
        if p is None or not p.syncable:
            return
        if not mode:
            p.sync = None
        elif p.sync:
            p.sync.mode = mode
        else:
            p.sync = Sync(mode, [song_id(t) for t in p.tracks if t.spotify_uri], p.name)
        self.save()

    def check_sync(self, pid: str, col) -> Change:  # noqa: ANN001
        """Apunta lo que ha cambiado en Spotify respecto a lo que hay aquí, sin tocar la playlist."""
        p = self.get(pid)
        if p is None or p.sync is None:
            return Change()
        p.sync.pending = compare(p.sync.ids, [song_id(t) for t in col.tracks])
        p.sync.checked, p.sync.gone = time.time(), False
        self.save()
        return p.sync.pending

    def sync_gone(self, pid: str) -> None:
        if (p := self.get(pid)) and p.sync:
            p.sync.checked, p.sync.gone = time.time(), True
            self.save()

    def apply_sync(self, pid: str, col) -> Change:  # noqa: ANN001
        """Deja la playlist como está en Spotify. Devuelve lo que ha cambiado."""
        p = self.get(pid)
        if p is None or p.sync is None:
            return Change()
        change = self._apply(p, col)
        self.save()
        return change

    def _apply(self, p: Playlist, col) -> Change:  # noqa: ANN001
        ids = [song_id(t) for t in col.tracks]
        change = compare(p.sync.ids, ids)
        p.tracks = merge(p.tracks, p.sync.ids, col.tracks)
        if p.sync.name and p.name == p.sync.name != col.name and col.name.strip():
            p.name = self.unique_name(col.name.strip(), p.kind)
        p.thumb = col.thumb or p.thumb
        p.artist = col.owner or p.artist
        p.sync = self._synced(col, p.sync.mode)
        return change

    # ------------------------------------------------------------- me gusta
    @staticmethod
    def _same(t: Track) -> set[str]:
        """Por qué se reconoce una canción: la de Spotify y su vídeo de YouTube cuentan como la misma."""
        vid = youtube_id(t.url)
        return {song_id(t)} | ({"y:" + vid} if vid else set())

    @property
    def likes(self) -> Playlist | None:
        return self.by_url(LIKED_URL)

    def is_liked(self, t: Track | None) -> bool:
        p = self.likes
        if t is None or p is None:
            return False
        if self._liked_keys[0] != self._version:
            self._liked_keys = self._version, {k for x in p.tracks for k in self._same(x)}
        return bool(self._same(t) & self._liked_keys[1])

    def like(self, t: Track, on: bool | None = None) -> bool:
        """Da o quita el me gusta (sin `on`, lo cambia). Devuelve cómo queda."""
        p = self.likes or self.create(LIKED_NAME, source_url=LIKED_URL)
        now = self.is_liked(t)
        on = not now if on is None else on
        if on and not now:
            self.add(p.id, [t])
        elif now and not on:
            same = self._same(t)
            p.tracks = [x for x in p.tracks if not self._same(x) & same]
            self.save()
        return on

    def link_local(self, key: str, path: str) -> None:
        """Tras descargar una canción, los elementos que la contienen pasan a usar el MP3."""
        changed = False
        for p in self.items:
            for t in p.tracks:
                if t.key == key and t.path != path:
                    t.path = path
                    changed = True
        if changed:
            self.save()


# ------------------------------------------------------------------ M3U8
def export_m3u(playlist: Playlist, path: str | Path) -> Path:
    """Exporta a M3U8 (lo abren VLC, foobar, Winamp, Music…).

    Las canciones locales se guardan con su ruta; las de internet, con su enlace.
    """
    out = Path(path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["#EXTM3U", f"#PLAYLIST:{playlist.name}"]
    for t in playlist.tracks:
        if t.path and os.path.exists(t.path):
            target = t.path
        elif t.url:
            target = t.url
        elif t.spotify_uri:
            target = "https://open.spotify.com/track/" + t.spotify_uri.rsplit(":", 1)[-1]
        else:
            continue
        dur = int(t.duration) if t.duration else -1
        label = f"{t.artist} - {t.title}" if t.artist else t.title
        lines.append(f"#EXTINF:{dur},{label}")
        if t.album:
            lines.append(f"#EXTALB:{t.album}")
        lines.append(target)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def import_m3u(path: str | Path) -> tuple[str, list[Track], int]:
    """Lee un M3U/M3U8. Devuelve (nombre, canciones, entradas que no se encontraron)."""
    from .models import SPOTIFY, YOUTUBE

    src = Path(path).expanduser()
    raw = src.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    name = src.stem
    tracks: list[Track] = []
    missing = 0
    info: tuple[float | None, str] | None = None
    album = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#PLAYLIST:"):
            name = line[10:].strip() or name
            continue
        if line.startswith("#EXTINF:"):
            head, _, label = line[8:].partition(",")
            try:
                dur = float(head.split()[0])
            except (ValueError, IndexError):
                dur = None
            info = (dur if dur and dur > 0 else None, label.strip())
            continue
        if line.startswith("#EXTALB:"):
            album = line[8:].strip()
            continue
        if line.startswith("#"):
            continue
        dur, label = info or (None, "")
        artist, title = "", label
        if " - " in label:
            artist, title = (x.strip() for x in label.split(" - ", 1))
        info = None
        if line.startswith(("http://", "https://")):
            m = re.search(r"open\.spotify\.com/(?:intl-[a-z-]+/)?track/([A-Za-z0-9]+)", line)
            if m:
                tracks.append(Track(title=title or "Canción de Spotify", artist=artist, album=album,
                                    duration=dur, source=SPOTIFY,
                                    spotify_uri=f"spotify:track:{m.group(1)}"))
            else:
                tracks.append(Track(title=title or line, artist=artist, album=album,
                                    duration=dur, source=YOUTUBE, url=line))
        else:
            p = Path(line.replace("file://", ""))
            if not p.is_absolute():
                p = (src.parent / p).resolve()
            if p.exists():
                tracks.append(track_from_file(p))
            else:
                missing += 1
        album = ""
    return name, tracks, missing


# ------------------------------------------------------------------ cachés
class MatchCache:
    """Recuerda qué vídeo de YouTube corresponde a cada canción de Spotify."""

    # v2: los de antes se eligieron con un criterio que colaba directos y otras versiones.
    PATH = DATA_DIR / "matches-v2.json"

    def __init__(self) -> None:
        self._d: dict[str, dict] = read_json(self.PATH, {})
        self._lock = threading.Lock()

    def get(self, key: str) -> dict | None:
        return self._d.get(key)

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self._d[key] = value
            write_json_atomic(self.PATH, self._d)


SESSION_PATH = DATA_DIR / "session.json"


def save_session(tracks: list[Track], index: int) -> None:
    write_json_atomic(SESSION_PATH, {"index": index, "tracks": [t.to_dict() for t in tracks]})


def load_session() -> tuple[list[Track], int]:
    raw = read_json(SESSION_PATH, {})
    tracks = []
    for t in raw.get("tracks", []):
        try:
            tracks.append(Track.from_dict(t))
        except TypeError:
            continue
    return tracks, int(raw.get("index", -1))
