"""Playlists que siguen a su original de Spotify (la lógica de qué ha cambiado está en `BeatShell.sync`).

Se miran al arrancar, al conectarse a una red, cada media hora y al volver a la app. Las automáticas se
ponen al día solas; las otras se quedan con el aviso y su botón en la playlist.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Callable

from PySide6.QtCore import QObject, QTimer, Signal

from BeatShell.sync import AUTO, playlist_ref

from . import spotify_web, workers

if TYPE_CHECKING:
    from .player import Player

FRESH = 10 * 60.0        # lo mirado hace menos no se vuelve a mirar solo
EVERY = 30 * 60.0
GONE = "Ya no se puede leer en Spotify: puede que sea privada o la hayan borrado"


def ago(when: float) -> str:
    """«hace 5 min»."""
    s = time.time() - when
    if not when:
        return "todavía no se ha comprobado"
    if s < 90:
        return "comprobada ahora mismo"
    for limit, unit, name in ((5400, 60, "min"), (129600, 3600, "h")):
        if s < limit:
            return f"comprobada hace {round(s / unit)} {name}"
    return f"comprobada hace {round(s / 86400)} días"


class SpotifySync(QObject):
    changed = Signal(str)   # a esta playlist le ha pasado algo (comprobada, al día, comprobándose…)

    def __init__(self, player: "Player") -> None:
        super().__init__()
        self.player = player
        self.store = player.playlists
        self.busy: set[str] = set()
        self._todo: list[str] = []
        self._updated: list[str] = []
        self._news: list[str] = []
        self._fails = 0
        self._running = False
        self._seen = 0.0
        self._soon = QTimer(self, singleShot=True, interval=2000)  # recién conectado, la red aún falla a veces
        self._soon.timeout.connect(self.check_all)
        self._timer = QTimer(self, interval=int(EVERY * 1000))
        self._timer.timeout.connect(self.check_all)
        self._net = None

    # ------------------------------------------------------------ cuándo
    def start(self) -> None:
        self._timer.start()
        self._soon.start()
        try:
            from PySide6.QtNetwork import QNetworkInformation as Net

            if Net.loadBackendByFeatures(Net.Feature.Reachability):
                self._net = Net.instance()
                self._net.reachabilityChanged.connect(
                    lambda r: self._soon.start() if r == Net.Reachability.Online else None)
        except (ImportError, AttributeError, RuntimeError):
            pass  # sin aviso del sistema: se mira por tiempo y al volver a la app

    def stop(self) -> None:
        self._timer.stop()
        self._soon.stop()
        self._todo.clear()

    def app_active(self) -> None:
        """Se ha vuelto a la app."""
        if time.monotonic() - self._seen > 15 * 60:
            self.check_all()

    # ------------------------------------------------------------ mirar
    def check_all(self) -> None:
        if self._running:
            return
        self._seen = time.monotonic()
        old = time.time() - FRESH
        self._todo = [p.id for p in self.store.items if p.sync and p.syncable and p.sync.checked < old]
        self._updated, self._news, self._fails = [], [], 0
        self._running = bool(self._todo)
        self._next()

    def _next(self) -> None:
        if not self._todo:
            if len(self._updated) + len(self._news) == 1:
                self._say(f"{self._updated[0]} al día con Spotify" if self._updated
                          else f"{self._news[0]} ha cambiado en Spotify")
            elif self._updated or self._news:
                self._say(" · ".join(f"{len(names)} playlist{'s' * (len(names) > 1)} {text}" for names, text in
                                     ((self._updated, "al día con Spotify"), (self._news, "con cambios en Spotify")) if names))
            self._running = False
            return
        pid = self._todo.pop(0)
        p = self.store.get(pid)
        name = p.name if p else ""
        known = p.sync.pending if p and p.sync else None

        def done(change) -> None:  # noqa: ANN001
            p = self.store.get(pid)
            if change and p is not None and p.sync:
                if not p.sync.pending:
                    self._updated.append(f"«{name}» ({change.text})")
                elif p.sync.pending != known:
                    self._news.append(f"«{name}»")
            QTimer.singleShot(400, self._next)  # sin atosigar a Spotify

        def fail(exc: Exception) -> None:
            from BeatShell.sources.spotify import RateLimited

            self._fails += 1
            if self._fails > 1 or isinstance(exc, RateLimited):
                self._todo.clear()  # sin conexión, o Spotify pide calma: ya se volverá a mirar
            QTimer.singleShot(400, self._next)

        if not self._check(pid, done, fail):
            self._next()

    def _read(self, pid: str, covers: bool, done: Callable, fail: Callable) -> bool:
        """Lee en Spotify cómo está la playlist. `done` recibe la lista, o None si ya no se puede ver."""
        p = self.store.get(pid)
        ref = playlist_ref(p.source_url) if p else None
        if p is None or p.sync is None or ref is None or pid in self.busy:
            return False
        from BeatShell.sources import spotify

        cfg, have = self.player.cfg, len(p.sync.ids)

        def run():  # noqa: ANN202
            try:
                return spotify.current(ref, have, cfg.spotify_client_id, cfg.spotify_client_secret, covers,
                                       allow_cut=True)
            except spotify.NotFound:
                return None

        def end(then: Callable, value) -> None:  # noqa: ANN001
            self.busy.discard(pid)
            then(value)
            self.changed.emit(pid)

        self.busy.add(pid)
        self.changed.emit(pid)
        def whole(col) -> None:  # noqa: ANN001
            # más de 100 canciones: el resto, de la web; nunca se compara una lista cortada
            if spotify_web.is_cut(col) and have > len(col.tracks):
                end(fail, spotify.SpotifyError(col.note or "Spotify solo ha dejado leer parte de la playlist"))
            else:
                end(done, col)

        workers.run(run, done=lambda col: spotify_web.complete(col, whole) if col is not None else end(done, None),
                    fail=lambda exc: end(fail, exc))
        return True

    def _check(self, pid: str, done: Callable, fail: Callable) -> bool:
        """Mira una. Si es automática y ha cambiado, la deja al día. `done` recibe el cambio (o None si ya no está)."""
        def got(col) -> None:  # noqa: ANN001
            if col is None:
                self.store.sync_gone(pid)
                done(None)
                return
            change = self.store.check_sync(pid, col)
            p = self.store.get(pid)
            if not change or p is None or p.sync is None or p.sync.mode != AUTO:
                done(change)
            elif not self._apply(pid, done, fail):
                done(change)

        return self._read(pid, False, got, fail)

    def _apply(self, pid: str, done: Callable, fail: Callable) -> bool:
        def got(col) -> None:  # noqa: ANN001
            if col is None:
                self.store.sync_gone(pid)
                done(None)
            else:
                change = self.store.apply_sync(pid, col)
                self.player.library_changed.emit()
                done(change)

        return self._read(pid, True, got, fail)

    # ------------------------------------------------------------ a mano
    def _say(self, text: str, error: bool = False) -> None:
        self.player.toast.emit(text, error)

    def _failed(self, exc: Exception) -> None:
        self._say(f"No se pudo leer Spotify: {exc}", True)

    def check_now(self, pid: str) -> None:
        def done(change) -> None:  # noqa: ANN001
            p = self.store.get(pid)
            if p is None or p.sync is None:
                return
            if change is None:
                self._say(GONE, True)
            elif not change:
                self._say(f"«{p.name}» está igual que en Spotify")
            elif not p.sync.pending:  # si no, ya sale el aviso con su botón
                self._say(f"«{p.name}» al día: {change.text}")

        self._check(pid, done, self._failed)

    def refresh(self, pid: str) -> None:
        """El botón «Actualizar»: la deja como está en Spotify."""
        def done(change) -> None:  # noqa: ANN001
            p = self.store.get(pid)
            if change is None:
                self._say(GONE, True)
            elif p is not None:
                self._say(f"«{p.name}» al día: {change.text}" if change else f"«{p.name}» está igual que en Spotify")

        self._apply(pid, done, self._failed)

    def set_mode(self, pid: str, mode: str) -> None:
        """'' deja de sincronizarla. Al activarlo, se mira ya."""
        self.store.set_sync(pid, mode)
        self.changed.emit(pid)
        if mode:
            self.check_now(pid)
