"""Puente entre la app Android (Kotlin) y el núcleo de BeatShell (src/BeatShell).

Reutiliza tal cual la búsqueda, las playlists de YouTube, la lectura de Spotify y el
emparejado de canciones del núcleo. Lo único propio de Android es cómo se saca el stream
de audio: sin ffmpeg ni motor de JavaScript, con clientes de YouTube que no los necesitan.

Todas las funciones públicas devuelven JSON (texto) para que Kotlin no dependa de objetos
de Python. Los errores se lanzan como excepciones con un mensaje legible en español.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import types
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

_YTDLP_DIR: str | None = None

_NETWORK = re.compile(
    r"Errno|TransportError|timed out|Network is unreachable|Connection (refused|reset|aborted)|"
    r"Temporary failure|getaddrinfo|No address associated|Name or service not known|"
    r"No se pudo conectar|Remote end closed|SSLError|EOF occurred", re.I)


# YouTube frena las conexiones que le parecen automáticas (VPN, redes compartidas…). Es de la red,
# no de la canción: Kotlin lo distingue para parar y explicarlo en vez de ir saltando canciones.
_BLOCKED = re.compile(r"not a bot|HTTP Error 429|Too Many Requests", re.I)
BLOCKED_MSG = ("YouTube está limitando esta conexión y pide verificar que no eres un bot. "
               "Prueba más tarde, con otra red o sin VPN")

# Mensajes de yt-dlp (en inglés) que ve el usuario, en claro. El orden importa.
_FRIENDLY = (
    (r"confirm your age|age.restricted|inappropriate for some users", "Este vídeo tiene restricción de edad"),
    (r"private video|video is private", "Este vídeo es privado"),
    (r"members.only|join this channel", "Este vídeo es solo para miembros del canal"),
    (r"not (made this video )?available in your country|blocked it in your country|geo.?restrict",
     "Este vídeo no está disponible en tu país"),
    (r"live event will begin|premieres? (in|will)", "Este vídeo todavía no se ha estrenado"),
    (r"requested format is not available|no video formats", "YouTube no ofrece audio para este vídeo"),
    (r"video (is )?(unavailable|not available|no longer available)|has been removed|"
     r"account .*terminated|this video isn.t available", "Este vídeo ya no está disponible"),
    (r"playlist does not exist|playlist is private|unviewable", "Esa playlist no existe o es privada"),
)


class BlockedError(RuntimeError):
    """YouTube limita esta red."""


def friendly(msg: str) -> str:
    """Mensaje de error de yt-dlp → una frase en español (si se reconoce)."""
    if _BLOCKED.search(msg):
        return BLOCKED_MSG
    for pattern, text in _FRIENDLY:
        if re.search(pattern, msg, re.I):
            return text
    return re.sub(r"^[A-Za-z0-9_-]{11}: ", "", msg)


def _network(fn):
    """Los fallos de red salen como ConnectionError (Kotlin los distingue: no salta canciones)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ConnectionError, BlockedError):
            raise
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if _BLOCKED.search(msg):
                raise BlockedError(BLOCKED_MSG) from None
            if _NETWORK.search(msg):
                raise ConnectionError("Sin conexión: revisa tu red") from None
            clear = friendly(msg)
            if clear != msg:
                raise RuntimeError(clear) from None
            raise

    return wrapper


# --------------------------------------------------------------------- arranque
def _install_stubs() -> None:
    """El núcleo importa módulos de escritorio (audio con sounddevice, ffmpeg) que en Android
    no existen ni hacen falta: se sustituyen por equivalentes mínimos antes de importarlo."""
    if "BeatShell.audio" not in sys.modules:
        audio = types.ModuleType("BeatShell.audio")

        @dataclass
        class Source:
            input: str
            headers: dict = field(default_factory=dict)
            duration: float | None = None
            available_at: float = 0.0
            fast: bool = False

        audio.Source = Source
        sys.modules["BeatShell.audio"] = audio
    if "BeatShell.ffmpeg" not in sys.modules:
        ff = types.ModuleType("BeatShell.ffmpeg")

        def ffmpeg_exe() -> str:
            raise RuntimeError("ffmpeg no está disponible en Android")

        ff.ffmpeg_exe = ffmpeg_exe
        ff.POPEN_FLAGS = {}
        sys.modules["BeatShell.ffmpeg"] = ff


def init(files_dir: str) -> str:
    """Prepara rutas (yt-dlp actualizado desde la app, si lo hay) y precarga el núcleo."""
    global _YTDLP_DIR
    _YTDLP_DIR = os.path.join(files_dir, "yt-dlp")
    _use_updated_ytdlp(os.path.join(_YTDLP_DIR, "yt_dlp.whl"))
    _no_subprocesses()
    _install_stubs()
    from BeatShell.sources import spotify, youtube  # noqa: F401  (precarga)

    # En Android no hay deno/node/bun: sin esto yt-dlp intenta ejecutarlos para ver si existen.
    youtube._js_runtimes = lambda: {}
    return ytdlp_version()


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _bundled_version() -> str:
    from importlib import metadata

    try:
        return metadata.version("yt-dlp")
    except Exception:  # noqa: BLE001
        return ""


def _wheel_version(wheel: str) -> str:
    import zipfile

    with zipfile.ZipFile(wheel) as z:
        m = re.search(r"__version__ = ['\"]([^'\"]+)", z.read("yt_dlp/version.py").decode())
    return m.group(1) if m else ""


def _use_updated_ytdlp(wheel: str) -> bool:
    """Usa el yt-dlp descargado desde Ajustes, salvo que esté roto o el del APK sea más nuevo
    (tras actualizar la app): en esos casos se borra y se vuelve al que viene incluido."""
    if not os.path.exists(wheel):
        return False
    if wheel in sys.path:
        return True
    try:
        if _version_key(_wheel_version(wheel)) < _version_key(_bundled_version()):
            raise RuntimeError("el del APK es más nuevo")
        sys.path.insert(0, wheel)
        import yt_dlp  # noqa: F401  (si el archivo está dañado, falla aquí)

        return True
    except Exception:  # noqa: BLE001
        if wheel in sys.path:
            sys.path.remove(wheel)
        for name in [n for n in sys.modules if n == "yt_dlp" or n.startswith("yt_dlp.")]:
            del sys.modules[name]
        try:
            os.remove(wheel)
        except OSError:
            pass
        return False


def _no_subprocesses() -> None:
    """Hacer fork() dentro del proceso de una app Android es peligroso y aquí no hay binarios
    que lanzar (ni ffmpeg ni motores JS): cualquier intento falla al momento como "no existe"."""
    import subprocess

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise FileNotFoundError("No se pueden lanzar programas en Android")

    subprocess.Popen.__init__ = refuse  # type: ignore[method-assign]
    subprocess.Popen._child_created = False  # para que __del__ no se queje
    os.fork = refuse  # type: ignore[assignment]


def _yt():
    _install_stubs()
    from BeatShell.sources import youtube

    return youtube


def ytdlp_version() -> str:
    import yt_dlp

    return yt_dlp.version.__version__


# --------------------------------------------------------------------- pistas
def _track(t: Any) -> dict:
    return t.to_dict()


def _collection(col: Any) -> dict:
    return {
        "name": col.name,
        "kind": col.kind,
        "source": col.source,
        "owner": col.owner,
        "thumb": col.thumb,
        "url": col.url,
        "total": getattr(col, "total", 0),  # más que las leídas: la app completa el resto con la web
        "tracks": [_track(t) for t in col.tracks],
    }


@_network
def search(query: str, limit: int = 25) -> str:
    yt = _yt()
    tracks = yt.search(query, limit)
    return json.dumps({"name": query, "kind": "search", "source": "youtube", "owner": "",
                       "thumb": None, "url": None, "tracks": [_track(t) for t in tracks]})


_URL_RE = re.compile(r"(https?://\S+|spotify:(?:track|album|playlist):[A-Za-z0-9]+|spotify:user:[^\s/?#]+)")


def extract_link(text: str) -> str | None:
    """Saca el primer enlace de un texto compartido ("Escucha esto: https://…")."""
    m = _URL_RE.search(text or "")
    return m.group(1).rstrip(").,;»\"'") if m else None


@_network
def resolve(text: str) -> str:
    """Lo que escribió o compartió el usuario → colección (búsqueda, vídeo, playlist, Spotify)."""
    _install_stubs()
    from BeatShell.sources import classify, spotify

    link = extract_link(text)
    kind, value = classify(link or text)
    yt = _yt()
    if kind == "spotify":
        col = spotify.fetch(value)
        if not col.tracks:
            raise RuntimeError("Ese enlace de Spotify no tiene canciones disponibles")
        if col.kind == "playlist":
            spotify.fill_covers(col.tracks, workers=16)  # portada de cada canción, como en Spotify
        return json.dumps(_collection(col))
    if kind == "spotify_user":
        raise RuntimeError("Es un perfil de Spotify: impórtalo desde Biblioteca → Importar de Spotify")
    if kind == "youtube_playlist":
        col = yt.playlist(value)
        if not col.tracks:
            raise RuntimeError("La playlist está vacía o es privada")
        return json.dumps(_collection(col))
    if kind == "youtube_video":
        t = video_track(value)
        return json.dumps({"name": t["title"], "kind": "video", "source": "youtube",
                           "owner": t.get("artist", ""), "thumb": t.get("thumb"),
                           "url": t.get("url"), "tracks": [t]})
    if kind == "url":
        raise RuntimeError("Ese enlace no es de YouTube ni de Spotify")
    return search(value)


@_network
def import_spotify(text: str, progress: Any = None) -> str:
    """Enlace de Spotify (playlist, álbum o perfil) → playlists listas para guardar.

    `progress` es un objeto Java con `update(float, String)` (o None).
    """
    _install_stubs()
    from BeatShell.sources import spotify

    def step(i: int, n: int, name: str) -> None:
        if progress is not None:
            progress.update(i / max(n, 1), f"{i + 1}/{n} · {name}")

    res = spotify.import_link(extract_link(text) or text, progress=step)
    return _import_result(res)


@_network
def full_link(text: str) -> str:
    """Un enlace corto (spotify.link/…) → el de verdad."""
    _install_stubs()
    from BeatShell.sources import spotify

    return spotify.full_link(text)


@_network
def spotify_profile(text: str) -> str:
    """Enlace o `spotify:user:…` → quién es y sus playlists públicas, para elegir cuáles añadir."""
    _install_stubs()
    from BeatShell.sources import classify, spotify

    kind, uid = classify(extract_link(text) or text)
    if kind != "spotify_user":
        raise RuntimeError("Eso no es un perfil de Spotify")
    prof = spotify.user_playlists(uid)
    if not prof.playlists:
        raise RuntimeError(f"«{prof.name}» no tiene playlists públicas")
    return json.dumps(_profile(prof))


def _profile(prof: Any) -> dict:
    return {
        "id": prof.id, "name": prof.name, "thumb": prof.thumb, "total": prof.total,
        "playlists": [{"ref": ref, "name": name, "cover": prof.covers.get(ref),
                       "url": "https://open.spotify.com/" + ref.replace(":", "/")} for ref, name in prof.playlists],
    }


@_network
def find_users(name: str, known_json: str = "{}", found_json: str = "[]") -> str:
    """Nombre visible → los perfiles que encajan, con foto y playlists, para reconocer el propio.

    `known_json` son los que ya se abrieron por su enlace, {id: nombre}; `found_json`, los ids que ha
    dado el buscador de Spotify a quien ha iniciado sesión."""
    _install_stubs()
    from BeatShell.sources import spotify

    return json.dumps([_profile(p) for p in spotify.find_users(name, json.loads(known_json), json.loads(found_json))])


@_network
def import_spotify_playlists(refs_json: str, progress: Any = None) -> str:
    """Las playlists elegidas de un perfil ([[ref, nombre], …]) → listas para guardar."""
    _install_stubs()
    from BeatShell.sources import spotify

    def step(i: int, n: int, name: str) -> None:
        if progress is not None:
            progress.update(i / max(n, 1), f"{i + 1}/{n} · {name}")

    res = spotify.import_playlists([(ref, name) for ref, name in json.loads(refs_json)], progress=step)
    if not res.collections:
        raise RuntimeError("Spotify no ha dejado leer esas playlists: están vacías o hay que esperar un minuto")
    return _import_result(res)


@_network
def spotify_playlist(ref: str, have: int = 0, covers: bool = False) -> str:
    """Una playlist tal como está ahora en Spotify, para sincronizar la copia. null: ya no se puede leer."""
    _install_stubs()
    from BeatShell.sources import spotify

    try:
        return json.dumps(_collection(spotify.current(ref, have, covers=covers, allow_cut=True)))
    except spotify.NotFound:
        return "null"


def _import_result(res: Any) -> str:
    prof = res.profile
    return json.dumps({
        "profile": None if prof is None else {
            "name": prof.name, "url": prof.url, "thumb": prof.thumb,
            "total": prof.total, "read": len(prof.playlists),
        },
        "collections": [_collection(c) for c in res.collections],
        "failed": res.failed,
    })


# --------------------------------------------------------------------- streams
# Comprobado con yt-dlp 2026.11.23 y sin motor de JavaScript:
# - android_music / ios_music: audio puro m4a (AAC 128k) u opus, pero YouTube obliga a
#   esperar ~5 s ("anuncio" previo) antes de servirlo: antes de esa hora responde 403.
# - android: solo el formato 18 (mp4 360p con AAC 96k), pero sin espera. Se usa para que la
#   canción que el usuario pulsa empiece al momento; las siguientes de la cola se resuelven
#   con antelación en alta calidad y la espera no se nota.
HQ_CLIENTS = ["android_music", "ios_music"]
HQ_FORMAT = "140/bestaudio[ext=m4a]/251/bestaudio"
FAST_CLIENTS = ["android"]
FAST_FORMAT = "18/bestaudio/best[height<=480]"


def _video_url(video: str) -> str:
    return video if video.startswith("http") else f"https://www.youtube.com/watch?v={video}"


def _expire(url: str) -> float:
    try:
        return float(parse_qs(urlparse(url).query)["expire"][0])
    except (KeyError, ValueError, IndexError):
        return time.time() + 3 * 3600


def _extract_stream(video: str, fast: bool = False) -> dict:
    yt = _yt()
    url = _video_url(video)
    plan = [(c, FAST_FORMAT) for c in FAST_CLIENTS] if fast else []
    plan += [(c, HQ_FORMAT) for c in HQ_CLIENTS]
    if not fast:
        plan += [(c, FAST_FORMAT) for c in FAST_CLIENTS]  # último recurso
    last: Exception | None = None
    for client, fmt in plan:
        try:
            info = yt._extract(url, format=fmt, noplaylist=True,
                               extractor_args={"youtube": {"player_client": [client]}})
        except yt.YouTubeError as exc:
            if _BLOCKED.search(str(exc)):
                raise BlockedError(BLOCKED_MSG) from None  # con otro cliente pasa lo mismo: no insistir
            last = exc
            continue
        if info.get("is_live"):
            raise RuntimeError("Los directos no se pueden reproducir")
        stream = info.get("url")
        if not stream and info.get("requested_formats"):
            stream = info["requested_formats"][0].get("url")
        if not stream:
            continue
        info["_client"] = client
        info["_stream"] = stream
        return info
    raise RuntimeError(str(last) if last else "No hay un stream de audio para este vídeo")


@_network
def stream(video: str, fast: bool = False) -> str:
    """URL directa del audio, cabeceras que hay que mandar y desde cuándo se puede pedir."""
    info = _extract_stream(video, fast)
    yt = _yt()
    artist, title = yt.split_artist_title(info.get("title") or "", info.get("channel") or
                                         info.get("uploader") or "")
    return json.dumps({
        "url": info["_stream"],
        "headers": dict(info.get("http_headers") or {}),
        "expire": _expire(info["_stream"]),
        "available_at": float(info.get("available_at") or 0),
        "client": info["_client"],
        "format": info.get("format_id"),
        "duration": info.get("duration"),
        "id": info.get("id"),
        "title": title,
        "artist": artist,
    })


def video_track(url: str) -> dict:
    info = _extract_stream(url, fast=True)
    yt = _yt()
    artist, title = yt.split_artist_title(info.get("title") or url, info.get("channel") or
                                         info.get("uploader") or "")
    vid = info.get("id")
    from BeatShell.models import YOUTUBE, Track

    return Track(
        title=title, artist=artist, source=YOUTUBE,
        duration=float(info["duration"]) if info.get("duration") else None,
        url=f"https://www.youtube.com/watch?v={vid}" if vid else url,
        thumb=yt.thumb_for(vid),
    ).to_dict()


@_network
def match(track_json: str, exclude: str = "") -> str:
    """Busca en YouTube la misma grabación de una canción (p. ej. de Spotify).

    `exclude`: id de un vídeo que no vale (porque ya no está disponible).
    """
    _install_stubs()
    from BeatShell.models import Track

    found = _yt().find_match(Track.from_dict(json.loads(track_json)), [exclude] if exclude else ())
    return json.dumps(found.to_dict())


@_network
def match_candidates(track_json: str) -> str:
    """Versiones posibles de una canción para elegir a mano (la más parecida, primero)."""
    _install_stubs()
    from BeatShell.models import Track

    tracks = _yt().match_candidates(Track.from_dict(json.loads(track_json)))
    return json.dumps({"name": "", "tracks": [_track(t) for t in tracks]})


@_network
def radio(video: str, limit: int = 25) -> str:
    """Canciones parecidas a un vídeo (la «radio» de YouTube), para el modo DJ."""
    col = _yt().playlist(f"https://www.youtube.com/watch?v={video}&list=RD{video}")
    return json.dumps({"name": col.name, "tracks": [_track(t) for t in col.tracks[:limit]]})


# --------------------------------------------------------------------- descargas
@_network
def download(video: str, out_base: str, meta_json: str, progress: Any) -> str:
    """Descarga el audio en M4A (sin recodificar: no hay ffmpeg) y le pone etiquetas.

    `progress` es un objeto Java con `update(float, String)`.
    """
    import yt_dlp

    yt = _yt()
    meta = json.loads(meta_json)

    def hook(d: dict) -> None:
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            progress.update(0.95 * done / total if total else 0.0, "Descargando")
        elif d.get("status") == "finished":
            progress.update(0.96, "Guardando")

    info: dict | None = None
    last: Exception | None = None
    for client in HQ_CLIENTS:
        opts = yt.base_opts(
            skip_download=False, format="140/bestaudio[ext=m4a]", noplaylist=True,
            outtmpl={"default": out_base + ".%(ext)s"}, overwrites=True,
            progress_hooks=[hook], fixup="never", http_chunk_size=10 * 1024 * 1024,
            extractor_args={"youtube": {"player_client": [client]}},
        )
        opts.pop("ffmpeg_location", None)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(_video_url(video), download=True)
            break
        except yt_dlp.utils.DownloadError as exc:
            if _BLOCKED.search(str(exc)):
                raise BlockedError(BLOCKED_MSG) from None
            last = exc
    if not info:
        msg = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", str(last or "Error desconocido"))
        raise RuntimeError(msg.split("\n")[0][:240])
    path = out_base + "." + (info.get("ext") or "m4a")
    try:
        _tag_m4a(path, meta, info)
    except Exception:  # noqa: BLE001 - las etiquetas son un extra; el audio ya está
        pass
    return path


def _tag_m4a(path: str, meta: dict, info: dict) -> None:
    from mutagen.mp4 import MP4, MP4Cover

    yt = _yt()
    artist, title = yt.split_artist_title(info.get("title") or "", info.get("channel") or "")
    audio = MP4(path)
    audio["\xa9nam"] = [meta.get("title") or title]
    audio["\xa9ART"] = [meta.get("artist") or artist]
    if meta.get("album"):
        audio["\xa9alb"] = [meta["album"]]
    cover = meta.get("cover") or (f"https://i.ytimg.com/vi/{info['id']}/hqdefault.jpg"
                                  if info.get("id") else None)
    if cover:
        req = urllib.request.Request(cover, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        fmt = MP4Cover.FORMAT_PNG if data[:4] == b"\x89PNG" else MP4Cover.FORMAT_JPEG
        audio["covr"] = [MP4Cover(data, imageformat=fmt)]
    audio.save()


# --------------------------------------------------------------------- actualizar yt-dlp
@_network
def update_ytdlp() -> str:
    """Descarga de PyPI la última versión de yt-dlp (se usa en el próximo arranque).

    YouTube cambia a menudo; así la app puede ponerse al día sin publicar otro APK.
    """
    import hashlib

    if not _YTDLP_DIR:
        raise RuntimeError("Python no se ha inicializado")
    req = urllib.request.Request("https://pypi.org/pypi/yt-dlp/json",
                                 headers={"User-Agent": "BeatShell-Android"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.load(resp)
    latest = data["info"]["version"]
    if latest == ytdlp_version():
        return json.dumps({"version": latest, "updated": False})
    req_py = data["info"].get("requires_python") or ""
    m = re.search(r">=\s*3\.(\d+)", req_py)
    if m and sys.version_info[1] < int(m.group(1)):
        raise RuntimeError(f"yt-dlp {latest} necesita Python {req_py}; actualiza la app")
    wheel = next((f for f in data["urls"]
                  if f["packagetype"] == "bdist_wheel" and f["filename"].endswith("py3-none-any.whl")),
                 None)
    if wheel is None:
        raise RuntimeError("No hay un paquete de yt-dlp compatible")
    req = urllib.request.Request(wheel["url"], headers={"User-Agent": "BeatShell-Android"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        blob = resp.read()
    if hashlib.sha256(blob).hexdigest() != wheel["digests"]["sha256"]:
        raise RuntimeError("La descarga de yt-dlp está corrupta")
    os.makedirs(_YTDLP_DIR, exist_ok=True)
    tmp = os.path.join(_YTDLP_DIR, "yt_dlp.whl.tmp")
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, os.path.join(_YTDLP_DIR, "yt_dlp.whl"))
    return json.dumps({"version": latest, "updated": True})


def reset_ytdlp() -> None:
    """Vuelve al yt-dlp que viene con la app (por si una actualización falla)."""
    if _YTDLP_DIR:
        try:
            os.remove(os.path.join(_YTDLP_DIR, "yt_dlp.whl"))
        except FileNotFoundError:
            pass


# --------------------------------------------------------------------- prueba rápida
def selftest() -> str:
    """Comprueba sin red que el núcleo se importa y que los enlaces se clasifican bien."""
    _install_stubs()
    from BeatShell.sources import classify

    cases = {
        "https://youtu.be/dQw4w9WgXcQ": "youtube_video",
        "https://www.youtube.com/playlist?list=PL123": "youtube_playlist",
        "https://open.spotify.com/intl-es/album/4aawyAB9vmqN3uQ7FjRGTy?si=x": "spotify",
        "Mira esto https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC": "spotify",
        "https://open.spotify.com/user/31abcxyz?si=1": "spotify_user",
        "bad bunny": "search",
    }
    for text, want in cases.items():
        got = classify(extract_link(text) or text)[0]
        if got != want:
            raise AssertionError(f"{text!r}: {got} != {want}")
    if friendly("dQw4w9WgXcQ: Sign in to confirm you're not a bot. Use --cookies") != BLOCKED_MSG:
        raise AssertionError("No se reconoce el bloqueo de YouTube")
    _yt()
    return "ok " + ytdlp_version()
