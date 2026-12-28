"""Lectura de playlists, álbumes y canciones de Spotify.

Sin configuración usa la página pública de "embed" (no necesita cuenta ni API key).
Spotify solo expone ahí las primeras ~100 canciones; para playlists más grandes se
pueden poner `spotify_client_id` y `spotify_client_secret` en la configuración y
se usará la Web API oficial con paginación. Si la API falla se vuelve al embed, y
`Collection.note` dice por qué la lista puede venir cortada.
"""

from __future__ import annotations

import base64
import http.client
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from ..models import SPOTIFY, Track
from . import Collection

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
EMBED_LIMIT = 100


class SpotifyError(RuntimeError):
    pass


class RateLimited(SpotifyError):
    pass


class NotFound(SpotifyError):
    pass


def _get(url: str, headers: dict[str, str] | None = None, data: bytes | None = None,
         retries: int = 2) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": _UA, **(headers or {})})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise NotFound("Spotify no encuentra ese enlace (¿es privado?)") from None
            if exc.code == 429:  # demasiadas peticiones seguidas: esperamos un poco y otra vez
                if attempt < retries:
                    wait = exc.headers.get("Retry-After") if exc.headers else None
                    time.sleep(min(float(wait or 0) or 2.0 * (attempt + 1) ** 2, 10))
                    continue
                raise RateLimited("Spotify está limitando las peticiones: espera un minuto y "
                                  "vuelve a intentarlo") from None
            raise SpotifyError(f"Spotify respondió con error {exc.code}") from None
        except urllib.error.URLError as exc:
            raise SpotifyError(f"No se pudo conectar con Spotify: {exc.reason}") from None
        except (http.client.HTTPException, ConnectionError, TimeoutError):  # se cortó a medias
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise SpotifyError("La conexión con Spotify se cortó a medias: vuelve a intentarlo") from None
    raise SpotifyError("Spotify no respondió")


def _artists(subtitle: str) -> str:
    return ", ".join(a.strip() for a in subtitle.replace("\xa0", " ").split(",") if a.strip())


def _best_image(sources: list[dict[str, Any]] | None) -> str | None:
    if not sources:
        return None
    url = max(sources, key=lambda s: s.get("width") or 0).get("url") or ""
    # El embed da portadas de 300 px; el mismo id con este prefijo es la de 640 px.
    return url.replace("ab67616d00001e02", "ab67616d0000b273") or None


# ------------------------------------------------------------------ embed
def _from_embed(kind: str, sid: str) -> Collection:
    html = _get(f"https://open.spotify.com/embed/{kind}/{sid}").decode("utf-8", "replace")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        raise SpotifyError("Spotify cambió su página; configura credenciales de API")
    try:
        page = json.loads(m.group(1))["props"]["pageProps"]
        if page.get("status") == 404:  # borrada o privada: la página llega igual, pero sin nada
            raise NotFound("Spotify no encuentra ese enlace (¿es privado?)")
        ent = page["state"]["data"]["entity"]
    except (KeyError, ValueError, TypeError):
        raise SpotifyError("No se pudo leer el contenido de Spotify") from None

    name = ent.get("name") or ent.get("title") or "Spotify"
    cover = _best_image((ent.get("coverArt") or {}).get("sources"))
    if not cover and ent.get("visualIdentity"):
        cover = _best_image((ent["visualIdentity"] or {}).get("image"))
    album = name if kind == "album" else ""

    items = ent.get("trackList")
    if items is None:  # una sola canción
        artists = ", ".join(a.get("name", "") for a in ent.get("artists") or [] if a.get("name"))
        items = [{"uri": ent.get("uri"), "title": name,
                  "subtitle": artists or ent.get("subtitle", ""), "duration": ent.get("duration")}]
        album = ""
    tracks = []
    for i, it in enumerate(items, 1):
        if not it.get("title"):
            continue
        dur = it.get("duration")
        tracks.append(
            Track(
                title=it["title"],
                artist=_artists(it.get("subtitle") or ""),
                album=album,
                duration=dur / 1000 if dur else None,
                source=SPOTIFY,
                spotify_uri=it.get("uri"),
                thumb=cover if kind != "playlist" else None,
                track_no=i if kind == "album" else None,
            )
        )
    return Collection(
        name=name,
        tracks=tracks,
        kind="album" if kind == "album" else "playlist",
        source="spotify",
        owner=_artists(ent.get("subtitle") or ""),
        thumb=cover,
        url=f"https://open.spotify.com/{kind}/{sid}",
    )


# ------------------------------------------------------------------ Web API
_TOKEN: tuple[str, float] | None = None


def _token(client_id: str, secret: str) -> str:
    global _TOKEN
    if _TOKEN and _TOKEN[1] > time.time():
        return _TOKEN[0]
    auth = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    raw = _get(
        "https://accounts.spotify.com/api/token",
        headers={"Authorization": f"Basic {auth}",
                 "Content-Type": "application/x-www-form-urlencoded"},
        data=b"grant_type=client_credentials",
    )
    data = json.loads(raw)
    _TOKEN = (data["access_token"], time.time() + data.get("expires_in", 3600) - 60)
    return _TOKEN[0]


def _api(path: str, token: str) -> dict[str, Any]:
    url = path if path.startswith("http") else f"https://api.spotify.com/v1/{path}"
    return json.loads(_get(url, headers={"Authorization": f"Bearer {token}"}))


def _api_track(t: dict[str, Any], album: dict[str, Any] | None = None) -> Track | None:
    if not t or not t.get("name"):
        return None
    alb = album or t.get("album") or {}
    imgs = alb.get("images") or []
    return Track(
        title=t["name"],
        artist=", ".join(a["name"] for a in t.get("artists") or []),
        album=alb.get("name", ""),
        duration=(t.get("duration_ms") or 0) / 1000 or None,
        source=SPOTIFY,
        spotify_uri=t.get("uri"),
        thumb=imgs[0]["url"] if imgs else None,
        track_no=t.get("track_number"),
    )


def _from_api(kind: str, sid: str, client_id: str, secret: str) -> Collection:
    tok = _token(client_id, secret)
    if kind == "track":
        t = _api_track(_api(f"tracks/{sid}", tok))
        return Collection(name=t.title if t else "Canción", tracks=[t] if t else [],
                          kind="playlist", source="spotify", thumb=t.thumb if t else None)
    if kind == "album":
        alb = _api(f"albums/{sid}", tok)
        tracks, page = [], alb.get("tracks") or {}
        while True:
            tracks += [x for t in page.get("items") or [] if (x := _api_track(t, alb))]
            if not page.get("next"):
                break
            page = _api(page["next"], tok)
        imgs = alb.get("images") or []
        return Collection(name=alb.get("name", "Álbum"), tracks=tracks, kind="album",
                          source="spotify", owner=", ".join(a["name"] for a in alb.get("artists", [])),
                          thumb=imgs[0]["url"] if imgs else None,
                          url=f"https://open.spotify.com/album/{sid}")
    pl = _api(f"playlists/{sid}?fields=name,owner(display_name),images", tok)
    # Desde 2026 la lista está en /items y cada fila trae la canción en `item` (`track` queda
    # como alias antiguo). Las playlists editoriales de Spotify dan 404: las lee el embed.
    song = "name,uri,duration_ms,track_number,artists(name),album(name,images)"
    fields = urllib.parse.quote(f"items(item({song}),track({song})),next")
    page = _api(f"playlists/{sid}/items?limit=50&fields={fields}", tok)
    tracks = []
    while True:
        tracks += [x for it in page.get("items") or []
                   if (x := _api_track(it.get("item") or it.get("track")))]
        if not page.get("next"):
            break
        page = _api(page["next"], tok)
    imgs = pl.get("images") or []
    return Collection(name=pl.get("name", "Playlist"), tracks=tracks, kind="playlist",
                      source="spotify", owner=(pl.get("owner") or {}).get("display_name", ""),
                      thumb=imgs[0]["url"] if imgs else None,
                      url=f"https://open.spotify.com/playlist/{sid}")


def fetch(ref: str, client_id: str = "", secret: str = "") -> Collection:
    """`ref` es 'playlist:ID', 'album:ID' o 'track:ID'."""
    kind, sid = ref.split(":", 1)
    failed = ""
    if client_id and secret:
        try:
            return _from_api(kind, sid, client_id, secret)
        except SpotifyError as exc:  # p. ej. playlists editoriales bloqueadas en la API → el embed
            failed = str(exc)
    col = _from_embed(kind, sid)
    if kind == "playlist" and len(col.tracks) >= EMBED_LIMIT:
        try:
            total = playlist_total(sid)
        except SpotifyError:
            total = None
        if total is not None and total <= len(col.tracks):
            return col  # tiene justo 100: está entera
        col.total = total or 0
        of = f" de {total}" if total else ""
        col.note = (f"La API de Spotify no la ha dejado leer ({failed}): solo están las "
                    f"primeras {EMBED_LIMIT}{of} canciones" if failed else
                    f"Sin credenciales de API, Spotify solo da las primeras {EMBED_LIMIT}{of} canciones")
    return col


# La web de Spotify enseña todas las canciones aunque no haya sesión, pero las va pidiendo mientras
# se baja por la lista. Quien tenga un navegador (la app de escritorio, Android) la abre sin
# enseñarla y repite este script: lee las filas que hay pintadas y baja un poco más.
PAGE_STEP_JS = """(() => {
    const rows = {};
    let loading = 0, top = Infinity, end = -Infinity, half = Infinity;  // lo que ocupan las filas pintadas
    // Solo las de la playlist: debajo hay otra lista, de recomendadas, numerada también desde 1.
    const list = document.querySelector('[data-testid="playlist-tracklist"]') || document;
    for (const r of list.querySelectorAll('[data-testid="tracklist-row"]')) {
        const i = +(r.parentElement.getAttribute('aria-rowindex') || 0);
        const link = r.querySelector('a[href*="/track/"]');
        const box = r.getBoundingClientRect();
        if (!i || !link) { loading++; half = Math.min(half, box.top); continue; }
        top = Math.min(top, box.top); end = Math.max(end, box.bottom);
        const cells = [...r.querySelectorAll('[role="gridcell"]')].map(c => c.innerText.trim());
        rows[i] = {
            title: link.innerText.trim(),
            id: link.getAttribute('href').split('/track/')[1].split(/[?#\\/]/)[0],
            artists: [...r.querySelectorAll('a[href*="/artist/"]')].map(a => a.innerText.trim()),
            album: (r.querySelector('a[href*="/album/"]') || {}).innerText || '',
            time: cells.reverse().find(t => /^\\d+:\\d\\d(:\\d\\d)?$/.test(t)) || '',
            img: (r.querySelector('img') || {}).src || '',
        };
    }
    let s = list.querySelector('[data-testid="tracklist-row"]');
    while (s && !(s.scrollHeight > s.clientHeight + 10 && /auto|scroll/.test(getComputedStyle(s).overflowY))) s = s.parentElement;
    const el = s || document.scrollingElement;
    const from = s ? s.getBoundingClientRect().top : 0, page = (s || document.documentElement).clientHeight;
    // Se baja solo hasta la última fila leída. La web pinta tarde las que tocan: bajar una página
    // sin mirar se salta las que aún no han salido. Con filas a medio cargar, hasta la primera.
    // Si lleva rato sin pintar nada (pasa con una página que no se ve) se baja igual.
    const stop = window.__bsWait > 6 ? end : Math.min(end, half);
    const seen = end > from && top < from + page, by = stop - from - 70;
    window.__bsWait = !seen || (loading && by < 1) ? (window.__bsWait || 0) + 1 : 0;
    if (seen && by >= 1) el.scrollTop += by;
    else if (window.__bsWait > 7) { el.scrollTop += page * 0.6; window.__bsWait = 0; }
    rows._scroll = Math.round(el.scrollTop) + '/' + Math.round(el.scrollHeight);
    rows._loading = loading;
    rows._end = el.scrollTop + el.clientHeight >= el.scrollHeight - 4 ? 1 : 0;
    return JSON.stringify(rows);
})()"""
# Lleva la lista a una fracción de su altura (un poco por encima): para volver a un hueco.
PAGE_GOTO_JS = """(() => { let s = document.querySelector('[data-testid="tracklist-row"]');
    while (s && !(s.scrollHeight > s.clientHeight + 10 && /auto|scroll/.test(getComputedStyle(s).overflowY))) s = s.parentElement;
    const el = s || document.scrollingElement;
    el.scrollTop = Math.max(0, el.scrollHeight * %f - el.clientHeight * 0.4); return ''; })()"""


def page_rows(raw: Any) -> dict[int, Track]:
    """Lo que devuelve `PAGE_STEP_JS` → canciones por su posición en la lista."""
    # WebKit da la cadena tal cual; WebView2 (Windows) la devuelve codificada en JSON otra vez.
    rows = raw
    for _ in range(3):
        if not isinstance(rows, str):
            break
        try:
            rows = json.loads(rows)
        except ValueError:
            return {}
    out: dict[int, Track] = {}
    for k, r in (rows or {}).items() if isinstance(rows, dict) else ():
        if not isinstance(r, dict) or not str(k).isdigit():
            continue
        sid, title = str(r.get("id") or ""), str(r.get("title") or "").strip()
        if not title or not re.fullmatch(r"[A-Za-z0-9]{10,}", sid):
            continue
        img = str(r.get("img") or "")
        out[int(k)] = Track(
            title=title,
            artist=", ".join(a for a in r.get("artists") or [] if isinstance(a, str) and a.strip()),
            album=str(r.get("album") or ""),
            duration=_clock(str(r.get("time") or "")),
            source=SPOTIFY,
            spotify_uri=f"spotify:track:{sid}",
            # la miniatura de 64 px; el mismo id con este prefijo es la de 640
            thumb=img.replace("ab67616d00004851", "ab67616d0000b273") if img.startswith("https://") else None,
        )
    return out


def _clock(text: str) -> float | None:
    """'3:41' o '1:02:03' → segundos."""
    parts = text.split(":")
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
        return None
    secs = 0
    for p in parts:
        secs = secs * 60 + int(p)
    return float(secs)


def playlist_total(sid: str) -> int | None:
    """Cuántas canciones tiene de verdad una playlist (el embed se queda en 100). None si no se sabe.

    Lo dice la página pública para móvil, que trae las primeras canciones y el total."""
    html = _get(f"https://open.spotify.com/playlist/{sid}",
                headers={"User-Agent": _MOBILE_UA}).decode("utf-8", "replace")
    m = re.search(r'<script id="initialState"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        raw = m.group(1).strip()
        state = json.loads(raw if raw.startswith("{") else base64.b64decode(raw))
        n = state["entities"]["items"][f"spotify:playlist:{sid}"]["content"]["totalCount"]
    except (KeyError, ValueError, TypeError):
        return None
    return n if isinstance(n, int) and n >= 0 else None


_SHORT_RE = re.compile(r"https?://spotify(?:\.app)?\.link/[^\s\"'»)]+")


def is_short(text: str) -> bool:
    """¿Lleva un enlace corto de Spotify (spotify.link/…)? No dice a qué apunta hasta abrirlo."""
    return bool(_SHORT_RE.search(text or ""))


def full_link(text: str) -> str:
    """El enlace entero al que lleva uno corto; si no lo hay, el texto tal cual."""
    m = _SHORT_RE.search(text or "")
    if m is None:
        return text
    html = _get(m.group(0)).decode("utf-8", "replace")
    full = re.search(r"https://open\.spotify\.com/(?:intl-[a-z-]+/)?(?:track|album|playlist|user|artist)/[^\s\"'&?#<\\]+", html)
    if full is None:
        raise SpotifyError("Ese enlace corto de Spotify ya no lleva a ningún sitio")
    return full.group(0)


def current(ref: str, have: int = 0, client_id: str = "", secret: str = "", covers: bool = False,
            allow_cut: bool = False) -> Collection:
    """Cómo está ahora una playlist, para mantener igual la copia. `have`: canciones que tenía la última vez.

    Nunca devuelve una lista que no se pueda comparar: ni vacía por un fallo, ni cortada por el
    límite de la página pública (parecería que se han borrado las demás). Con `allow_cut` sí la
    devuelve cortada, para quien sabe completarla (Android, con la web de Spotify)."""
    col = fetch(ref, client_id, secret)
    if not col.tracks and have > 1:
        raise SpotifyError("Spotify ha devuelto la playlist vacía")
    if not allow_cut and len(col.tracks) == EMBED_LIMIT < have:
        raise SpotifyError(col.note or f"Spotify solo ha dejado leer {EMBED_LIMIT} canciones")
    if covers:
        fill_covers(col.tracks)
    return col


# ------------------------------------------------------------------ perfiles
# La página pública de un perfil solo trae sus primeras 10 playlists públicas (el resto lo
# carga la web con sesión). Con credenciales de API se leen todas.
PROFILE_LIMIT = 10
_MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)


@dataclass
class Profile:
    id: str
    name: str
    playlists: list[tuple[str, str]] = field(default_factory=list)  # ('playlist:ID', nombre)
    total: int = 0  # playlists públicas que tiene (puede ser más de las que se leyeron)
    thumb: str | None = None  # foto de perfil
    covers: dict[str, str] = field(default_factory=dict)  # 'playlist:ID' → portada

    @property
    def url(self) -> str:
        return f"https://open.spotify.com/user/{urllib.parse.quote(self.id)}"


def _profile_page(uid: str) -> Profile:
    html = _get(f"https://open.spotify.com/user/{urllib.parse.quote(uid)}",
                headers={"User-Agent": _MOBILE_UA}).decode("utf-8", "replace")
    name, playlists, total, thumb, covers = uid, [], 0, None, {}
    m = re.search(r'<script id="initialState"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            raw = m.group(1).strip()
            state = json.loads(raw if raw.startswith("{") else base64.b64decode(raw))
            items = state["entities"]["items"]
        except (KeyError, ValueError, TypeError):
            items = {}
        user = items.get(f"spotify:user:{uid}") or next(
            (v for v in items.values() if isinstance(v, dict) and v.get("__typename") == "User"), None)
        if user:
            name = user.get("name") or uid
            thumb = _best_image((user.get("avatar") or {}).get("sources"))
            if thumb and "scdn.co" not in thumb:
                thumb = None  # fotos de Facebook: enlaces firmados que caducan
            pub = user.get("publicPlaylistsV2") or {}
            for it in pub.get("items") or []:
                data = it.get("data") or {}
                uri = data.get("uri") or it.get("_uri") or ""
                if uri.startswith("spotify:playlist:"):
                    ref = f"playlist:{uri.rsplit(':', 1)[1]}"
                    playlists.append((ref, data.get("name") or "Playlist"))
                    images = (data.get("images") or {}).get("items") or [{}]
                    if cover := _best_image(images[0].get("sources")):
                        covers[ref] = cover
            total = pub.get("totalCount") or len(playlists)
    if not playlists:  # si cambian el formato, al menos los enlaces de la página
        seen = dict.fromkeys(re.findall(r'href="/playlist/([A-Za-z0-9]{22})"', html))
        playlists = [(f"playlist:{pid}", "Playlist") for pid in seen]
        total = max(total, len(playlists))
    if not m and not playlists:
        raise SpotifyError("No se pudo leer ese perfil de Spotify")
    return Profile(id=uid, name=name, playlists=playlists, total=total, thumb=thumb, covers=covers)


def _profile_api(uid: str, client_id: str, secret: str) -> Profile:
    tok = _token(client_id, secret)
    q = urllib.parse.quote(uid)
    user = _api(f"users/{q}", tok)
    page = _api(f"users/{q}/playlists?limit=50", tok)
    playlists, covers = [], {}
    while True:
        for p in page.get("items") or []:
            # La API también devuelve las playlists que sigue: nos quedamos con las suyas.
            if p and p.get("id") and ((p.get("owner") or {}).get("id") or "").lower() == uid.lower():
                playlists.append((f"playlist:{p['id']}", p.get("name") or "Playlist"))
                if cover := _best_image(p.get("images")):
                    covers[f"playlist:{p['id']}"] = cover
        if not page.get("next"):
            break
        page = _api(page["next"], tok)
    imgs = user.get("images") or []
    return Profile(id=uid, name=user.get("display_name") or uid, playlists=playlists,
                   total=len(playlists), thumb=_best_image(imgs), covers=covers)


def user_playlists(uid: str, client_id: str = "", secret: str = "") -> Profile:
    """Playlists públicas de un perfil (todas con credenciales; si no, las 10 primeras)."""
    if client_id and secret:
        try:
            return _profile_api(uid, client_id, secret)
        except SpotifyError:
            pass
    try:
        return _profile_page(uid)
    except NotFound:
        raise SpotifyError(f"No hay ningún usuario «{uid}» en Spotify. Tiene que ser el nombre de usuario "
                           "(en Spotify: Ajustes → Cuenta), no el nombre que se ve en el perfil") from None


def _plain(text: str) -> str:
    """Minúsculas y sin acentos, para comparar nombres."""
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def _likeness(name: str, prof: Profile) -> float:
    """Cuánto se parece el nombre visible de un perfil al buscado (0 = nada que ver, 1 = igual)."""
    from difflib import SequenceMatcher

    want, shown = _plain(name).split(), _plain(prof.name)
    a, b = "".join(want), "".join(shown.split())
    if a == b:
        return 1.0
    if len(want) == 1 and a == _plain(prof.id):
        return 0.9  # ha escrito el usuario tal cual: es ese, se llame como se llame
    if not (a in b or (len(b) > 2 and b in a) or any(len(w) > 2 and w in shown for w in want)):
        return 0.0
    return SequenceMatcher(None, a, b).ratio() * 0.9


def username_guesses(name: str, limit: int = 10) -> list[str]:
    """Nombres de usuario probables para un nombre visible: «Lola Marín» → lolamarin, lola.marin…

    Spotify no deja buscar personas sin cuenta, pero en muchas el usuario sale del nombre. (Las más
    nuevas llevan un código al azar: para esas hace falta el enlace del perfil.)
    """
    raw = " ".join((name or "").strip().lstrip("@").lower().split())
    if not raw or re.search(r"[/?#&:]", raw):
        return []
    out: list[str] = []
    for text in (raw, _plain(raw)):
        words = text.split()
        for sep in ("", ".", "_", "-"):
            out.append(sep.join(words))
        if len(words) > 1:
            out += [words[0] + words[-1], words[-1] + words[0], words[0][0] + words[-1], words[0] + words[-1][0]]
    return [u for u in dict.fromkeys(out) if 2 <= len(u) <= 64][:limit]


def known_matches(name: str, known: dict[str, str]) -> dict[str, float]:
    """De los perfiles ya abiertos ({id: nombre}), los que se parecen al nombre; perdona erratas."""
    from difflib import SequenceMatcher

    want = "".join(_plain(name).split()).lstrip("@")
    out = {}
    for uid, shown in known.items():
        have = "".join(_plain(shown).split())
        ratio = SequenceMatcher(None, want, have).ratio()
        if want and have and (ratio >= 0.7 or (len(want) > 2 and want in have)):
            out[uid] = ratio
    return out


def search_link(name: str, app: bool = False) -> str:
    """Enlace para buscar a una persona en Spotify, con la sesión de quien lo abre."""
    q = urllib.parse.quote(" ".join(name.split()).lstrip("@"), safe="")
    return f"spotify:search:{q}" if app else f"https://open.spotify.com/search/{q}/users"


def find_users(name: str, known: dict[str, str] | None = None, found_ids: Iterable[str] = ()) -> list[Profile]:
    """Perfiles públicos que encajan con un nombre (o usuario), para reconocer el propio por la foto.

    `known` son los que ya se abrieron por su enlace ({id: nombre}): así también salen por su nombre
    las cuentas con un código al azar, que de otra forma solo encuentra Spotify con la sesión iniciada.
    `found_ids` son los que ha dado el buscador de Spotify a quien ha entrado: esos salen siempre.
    Solo los de nombre visible parecido: primero los que tienen playlists, y de ellos los más parecidos."""
    from concurrent.futures import ThreadPoolExecutor

    problems: list[SpotifyError] = []

    def look(uid: str) -> Profile | None:
        try:
            return _profile_page(uid)
        except NotFound:
            return None
        except SpotifyError as exc:
            problems.append(exc)
            return None

    mine = known_matches(name, known or {})
    theirs = list(dict.fromkeys(found_ids))
    guesses = list(dict.fromkeys([*sorted(mine, key=lambda u: -mine[u])[:5], *theirs, *username_guesses(name)]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = [p for p in pool.map(look, guesses) if p is not None]
    if not found and problems:
        raise problems[0]  # sin red o limitando: no es que no exista
    name = name.strip().lstrip("@")
    like = {p.id: max(_likeness(name, p), 1 + mine.get(p.id, -1), 0.01 * (p.id in theirs)) for p in found}
    rank = {uid: i for i, uid in enumerate(guesses)}
    return sorted((p for p in found if like[p.id] > 0),
                  key=lambda p: (not p.playlists, -like[p.id], p.thumb is None, rank[p.id]))


@dataclass
class ImportResult:
    collections: list[Collection]
    profile: Profile | None = None
    failed: list[str] = field(default_factory=list)  # playlists que no se pudieron leer


def import_link(text: str, client_id: str = "", secret: str = "",
                progress: Callable[[int, int, str], None] | None = None) -> ImportResult:
    """Lee lo necesario para importar un enlace de Spotify a la biblioteca.

    Admite playlists, álbumes y perfiles (todas sus playlists públicas). `progress(i, n,
    nombre)` se llama antes de leer cada playlist de un perfil.
    """
    from . import classify

    kind, value = classify(text)
    if kind == "spotify":
        if value.startswith("track:"):
            raise SpotifyError("Ese enlace es de una canción: pega el de una playlist, "
                               "un álbum o un perfil")
        col = fetch(value, client_id, secret)
        if not col.tracks:
            raise SpotifyError("Esa playlist no tiene canciones disponibles")
        fill_covers(col.tracks)
        return ImportResult([col])
    if kind != "spotify_user":
        raise SpotifyError("Pega un enlace de Spotify: de una playlist, un álbum o un perfil")
    prof = user_playlists(value, client_id, secret)
    if not prof.playlists:
        raise SpotifyError(f"«{prof.name}» no tiene playlists públicas")
    out = import_playlists(prof.playlists, client_id, secret, progress)
    out.profile = prof
    if not out.collections:
        raise SpotifyError(f"No se pudo leer ninguna playlist de «{prof.name}»")
    return out


def import_playlists(refs: list[tuple[str, str]], client_id: str = "", secret: str = "",
                     progress: Callable[[int, int, str], None] | None = None) -> ImportResult:
    """Lee unas cuantas playlists, como las de `Profile.playlists`: [('playlist:ID', nombre), …]."""
    out = ImportResult([])
    for i, (ref, name) in enumerate(refs):
        if progress:
            progress(i, len(refs), name)
        try:
            col = fetch(ref, client_id, secret)
        except RateLimited:
            time.sleep(3)  # una pausa y se sigue con la siguiente
            out.failed.append(name)
            continue
        except SpotifyError:
            out.failed.append(name)
            continue
        if col.tracks:
            out.collections.append(col)
        else:
            out.failed.append(name)
    # Las portadas, al final: si Spotify limita las peticiones solo se pierden portadas.
    fill_covers([t for c in out.collections for t in c.tracks])
    return out


def _cover(uri: str, stop: "threading.Event") -> str | None:
    if stop.is_set():
        return None
    q = urllib.parse.quote(uri, safe="")
    try:
        data = json.loads(_get(f"https://open.spotify.com/oembed?url={q}", retries=0))
    except RateLimited:
        stop.set()  # Spotify pide calma: las demás se quedan sin portada propia
        return None
    except (SpotifyError, ValueError):
        return None
    url = data.get("thumbnail_url") or ""
    # Mismo id de imagen en el CDN de siempre y a 640 px.
    m = re.search(r"/image/([0-9a-f]{40})$", url)
    return f"https://i.scdn.co/image/{m.group(1).replace('ab67616d00001e02', 'ab67616d0000b273')}" \
        if m else (url or None)


_COVERS: dict[str, str] | None = None
_COVERS_LOCK = threading.Lock()


def _covers_path():  # noqa: ANN202
    try:
        from ..config import CACHE_DIR

        return CACHE_DIR / "spotify_covers.json"
    except Exception:  # noqa: BLE001 - sin carpeta de caché (p. ej. Android) no se guarda
        return None


def _known_covers() -> dict[str, str]:
    global _COVERS
    with _COVERS_LOCK:
        if _COVERS is None:
            _COVERS = {}
            path = _covers_path()
            try:
                if path is not None and path.exists():
                    _COVERS = json.loads(path.read_text("utf-8"))
            except (OSError, ValueError):
                _COVERS = {}
        return _COVERS


def fill_covers(tracks: list[Track], workers: int = 6) -> None:
    """Pone a cada canción la portada de su álbum, como en Spotify.

    El embed de una playlist no las trae; el oEmbed público de cada canción sí (~0,2 s cada
    una, en paralelo). Se recuerdan en disco para no volver a pedirlas, y si Spotify empieza a
    limitar las peticiones se deja de preguntar: esas canciones se quedan sin portada propia.
    """
    from concurrent.futures import ThreadPoolExecutor

    known = _known_covers()
    todo = []
    for t in tracks:
        if t.thumb or not t.spotify_uri:
            continue
        if t.spotify_uri in known:
            t.thumb = known[t.spotify_uri]
        else:
            todo.append(t)
    if not todo:
        return
    stop = threading.Event()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        found = list(pool.map(lambda t: _cover(t.spotify_uri, stop), todo))
    new = {t.spotify_uri: url for t, url in zip(todo, found) if url}
    for t in todo:
        t.thumb = new.get(t.spotify_uri)
    if new:
        with _COVERS_LOCK:
            known.update(new)
            path = _covers_path()
            try:
                if path is not None:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(known), "utf-8")
                    tmp.replace(path)
            except OSError:
                pass
