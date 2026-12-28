"""Playlists de Spotify de más de 100 canciones, enteras y sin credenciales.

Sin credenciales de API Spotify solo da las 100 primeras canciones de una playlist; su web, en
cambio, las enseña todas aunque no haya sesión. Para esas (el núcleo sabe cuántas tiene de verdad:
`Collection.total`) se abre la página con el visor web del sistema, sin enseñarla, y se baja por la
lista leyendo las filas que pinta. El visor es el de cada sistema (WebKit en macOS, WebView2 en
Windows): no hace falta meter un navegador entero en la app. En Linux no hay y se quedan en 100.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from typing import Any, Callable

from PySide6.QtCore import QObject, QTimer, QUrl

from BeatShell.sources import Collection
from BeatShell.sources.spotify import PAGE_GOTO_JS, PAGE_STEP_JS, page_rows

log = logging.getLogger(__name__)

_READY = False
_LIVE: set["_Reader"] = set()  # lecturas en marcha (si no, Python las recoge a medias)
TRACE: dict[str, Any] = {}  # cómo fue la última lectura (para la prueba de CI y el registro)
_SAFARI = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
           "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")


def prepare() -> None:
    """Deja listo el visor web. Tiene que llamarse antes de crear la QApplication."""
    global _READY
    if sys.platform not in ("darwin", "win32"):
        return
    # El del sistema («native»: WebKit o WebView2), no el de WebEngine, que no se empaqueta.
    os.environ.setdefault("QT_WEBVIEW_PLUGIN", "native")
    if sys.platform == "win32":
        # WebView2 frena (o congela) las páginas que no se ven, y la lista deja de cargar filas.
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", " ".join((
            "--disable-features=CalculateNativeWinOcclusion",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding")))
    try:
        from PySide6.QtWebView import QtWebView

        QtWebView.initialize()
        _READY = True
    except Exception as exc:  # noqa: BLE001 - sin visor, las playlists largas se quedan en 100
        log.warning("Sin visor web: %s", exc)


def available() -> bool:
    return _READY


def is_cut(col: Collection | None) -> bool:
    """¿Es una playlist de Spotify que se quedó en las 100 primeras?"""
    return (col is not None and col.source == "spotify" and col.kind == "playlist"
            and col.total > len(col.tracks) and bool(col.url))


def first_gap(seen: dict[int, Any], total: int) -> float | None:
    """Dónde está, de 0 a 1, la primera fila que falta; None si no falta ninguna.

    Las filas van numeradas seguidas (la primera no siempre es la 1): se cuenta desde la más baja."""
    if not seen or len(seen) >= total:
        return None
    base = min(seen)
    gap = next((i for i in range(base, base + total) if i not in seen), None)
    return None if gap is None else (gap - base) / total


class _Reader(QObject):
    def __init__(self, url: str, total: int, done: Callable[[list], None],
                 progress: Callable[[int], None] | None) -> None:
        super().__init__()
        from PySide6.QtWebView import QWebView

        self.done, self.progress, self.total = done, progress, total
        self.seen: dict[int, Any] = {}
        self.still = 0
        self.jumps = 0  # veces que ha vuelto a por filas que se saltó
        self.back: tuple[float, int] | None = None  # a qué hueco volvió, y con cuántas filas
        self.deadline = time.monotonic() + 20 + total * 0.3  # unos 30 s por cada 100, como mucho
        TRACE.clear()
        self.view = QWebView()
        self.view.resize(1400, 2400)  # con tamaño aunque no se vea: la lista pinta lo que cabe
        if sys.platform == "darwin":
            self.view.setHttpUserAgentString(_SAFARI)
        if sys.platform == "win32":
            # WebView2 no pinta en una ventana que no está abierta: se abre, pero sin que se vea
            # (transparente, fuera de la pantalla, sin botón en la barra de tareas ni foco).
            from PySide6.QtCore import Qt

            self.view.setFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                               | Qt.WindowType.WindowDoesNotAcceptFocus
                               | Qt.WindowType.WindowTransparentForInput)
            self.view.setOpacity(0.0)
            self.view.setPosition(-30000, -30000)
            self.view.show()
        self.view.setUrl(QUrl(url))
        QTimer.singleShot(1000, self._tick)

    def _tick(self) -> None:
        self.view.runJavaScript(PAGE_STEP_JS, self._got)

    def _got(self, raw: Any) -> None:
        before = len(self.seen)
        rows = page_rows(raw)
        self.seen.update(rows)
        TRACE["ticks"] = TRACE.get("ticks", 0) + 1
        if raw and not rows:  # devuelve algo, pero no filas: se apunta qué para verlo
            TRACE.setdefault("odd", f"{type(raw).__name__}: {str(raw)[:160]}")
        meta = re.search(r'_scroll\W+([\d/]+)\W+_loading\W+(\d+)', str(raw))
        if meta:
            TRACE["scroll"], TRACE["loading"] = meta.group(1), int(meta.group(2))
        at_end = bool(re.search(r'_end\W+1', str(raw)))
        if len(self.seen) != before and self.progress:
            self.progress(len(self.seen))
        # Sin filas nuevas un rato: ha llegado al final (o la web no carga).
        self.still = self.still + 1 if self.seen and len(self.seen) == before else 0
        stuck = self.still >= 20 or (at_end and self.still >= 6)
        gap = first_gap(self.seen, self.total) if stuck else None
        if len(self.seen) >= self.total or time.monotonic() > self.deadline:
            self._finish()
        elif gap is not None and self.jumps < 8 and self.back != (gap, len(self.seen)):
            # Se ha saltado alguna (en un equipo lento la lista baja antes de que se pinten
            # todas): vuelve justo a la primera que falta, en vez de empezar desde arriba.
            # Si al volver no ha salido nada nuevo, esa fila no se puede leer: no se insiste.
            self.jumps, self.still, self.back = self.jumps + 1, 0, (gap, len(self.seen))
            TRACE["jumps"] = self.jumps
            self.view.runJavaScript(PAGE_GOTO_JS % gap, lambda _r: QTimer.singleShot(700, self._tick))
        elif stuck:
            self._finish()
        else:
            QTimer.singleShot(350, self._tick)

    def _finish(self) -> None:
        tracks = [self.seen[k] for k in sorted(self.seen)]
        TRACE.update(read=len(tracks), total=self.total)
        if self.seen and len(self.seen) < self.total:
            base = min(self.seen)
            TRACE["missing"] = [i for i in range(base, base + self.total) if i not in self.seen][:12]
        log.info("Lectura web: %s", TRACE)
        self.view.close()
        self.view.deleteLater()
        _LIVE.discard(self)
        self.done(tracks)


def complete(col: Collection, done: Callable[[Collection], None],
             progress: Callable[[int], None] | None = None) -> None:
    """Pone en `col` todas sus canciones si se quedó corta, y luego llama a `done(col)`.

    Si la web no deja leerlas, `col` se queda como estaba y `note` dice cuántas faltan."""
    if not is_cut(col) or not _READY:
        done(col)
        return

    def got(tracks: list) -> None:
        if len(tracks) > len(col.tracks):
            log.info("«%s»: %d de %d canciones desde la web", col.name, len(tracks), col.total)
            col.tracks = tracks
        if len(col.tracks) >= col.total:
            col.total, col.note = 0, ""
        else:
            col.note = f"Solo se han podido leer {len(col.tracks)} de {col.total} canciones"
        done(col)

    _LIVE.add(_Reader(col.url or "", col.total, got, progress))


def complete_all(cols: list[Collection], done: Callable[[], None],
                 progress: Callable[[Collection, int], None] | None = None) -> None:
    """Como `complete`, de una en una, para varias playlists."""
    todo = [c for c in cols if is_cut(c)]

    def step(_col: Collection | None = None) -> None:
        if not todo:
            done()
            return
        col = todo.pop(0)
        complete(col, step, (lambda n, c=col: progress(c, n)) if progress else None)

    step()
