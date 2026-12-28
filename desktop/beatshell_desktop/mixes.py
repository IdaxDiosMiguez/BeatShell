"""Transiciones a medida de una playlist: el editor (dos ondas enfrentadas) y «Mezclar todas»."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from BeatShell import waveform
from BeatShell.models import Track, fmt_time
from BeatShell.transitions import (
    SECONDS,
    STYLES,
    SWAP,
    Transition,
    auto,
    automation,
    find,
    fit,
    match_rate,
    song_id,
)

from . import icons, workers
from .glass import GlassMenu, Sheet, confirm
from .look import LOOK
from .style import Theme
from .widgets import Bar, Elided, Pill, Segments, Switch, Toggle, covers, paint_cover

if TYPE_CHECKING:
    from .app import MainWindow
    from .player import Player

LEAD = 5.0  # segundos que suenan antes de la mezcla al probarla


def dec(v: float) -> str:
    """«8» o «7,5»."""
    return f"{v:.1f}".removesuffix(".0").replace(".", ",")


def stamp(seconds: float) -> str:
    """«3:12,4»."""
    tenths = round(max(0.0, seconds) * 10)
    return f"{fmt_time(tenths // 10)},{tenths % 10}"


def describe(t: Transition) -> str:
    """«Graves · 8 s»."""
    name = STYLES[t.style][0]
    return name if t.style == "cut" else f"{name} · {dec(t.seconds)} s"


def pairs(tracks: list[Track]) -> list[tuple[Track, Track]]:
    return list(zip(tracks, tracks[1:]))


def same_for_all(tracks: list[Track], items: list[Transition], t: Transition) -> list[Transition]:
    """El estilo, la duración y el punto de cambio de una en todas; cada cual conserva su sitio."""
    out = []
    for a, b in pairs(tracks):
        old = find(items, a, b) or Transition(song_id(a), song_id(b))
        seconds = t.seconds
        if t.sync and t.beat and old.sync and old.beat:  # los mismos golpes, al ritmo de cada una
            seconds = round(t.seconds * t.rate / t.beat) * old.beat / old.rate
        out.append(replace(old, style=t.style, seconds=seconds, swap=t.swap))
    return out


# ====================================================================== mezclar una playlist entera
class MixAll(QObject):
    """Crea las transiciones que falten escuchando cada canción. Sigue aunque se cierre el editor."""

    changed = Signal()

    def __init__(self, player: "Player") -> None:
        super().__init__()
        self.player = player
        self.pid: str | None = None
        self.done = self.total = 0
        self._stop = False

    @property
    def running(self) -> bool:
        return self.pid is not None

    def start(self, pid: str) -> None:
        pl = self.player
        p = pl.playlists.get(pid)
        if p is None or pl.resolver is None:
            return
        if self.running:
            pl.toast.emit("Ya se está mezclando una playlist", False)
            return
        todo = [(a.copy(), b.copy()) for a, b in pairs(p.tracks) if find(p.transitions, a, b) is None]
        if not todo:
            pl.toast.emit("Ya tiene todas las transiciones", False)
            return
        self.pid, self.done, self.total, self._stop = pid, 0, len(todo), False
        self.changed.emit()
        workers.run(self._work, pid, todo, done=self._end, fail=lambda e: self._end((0, str(e))))

    def stop(self) -> None:
        self._stop = True

    def _read(self, t: Track) -> waveform.Waveform:
        if self._stop:
            raise InterruptedError
        return waveform.read(song_id(t), lambda: self.player.resolver.best_source(t))

    def _work(self, pid: str, todo: list[tuple[Track, Track]]) -> tuple[int, str]:
        made, failed, problem = 0, 0, ""
        pool = ThreadPoolExecutor(2, thread_name_prefix="waves")  # mientras se mezcla una, se lee la siguiente
        waves: dict[str, Future] = {}
        try:
            for i, (a, b) in enumerate(todo):
                ahead = [t for pair in todo[i:i + 2] for t in pair]
                for t in ahead:
                    if song_id(t) not in waves:
                        waves[song_id(t)] = pool.submit(self._read, t)
                for old in set(waves) - {song_id(t) for t in ahead}:
                    del waves[old]
                try:
                    t = auto(a, b, waves[song_id(a)].result(), waves[song_id(b)].result())
                    made, failed = made + 1, 0
                    workers.on_main(lambda t=t: self.player.playlists.set_transitions(pid, [t]))
                except InterruptedError:
                    break
                except Exception as exc:  # noqa: BLE001 - una canción que no se puede leer: las demás siguen
                    failed, problem = failed + 1, str(exc)
                    if failed >= 4:
                        break  # no es cosa de una canción
                if self._stop:
                    break
                workers.on_main(lambda n=i + 1: self._progress(n))
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return made, problem

    def _progress(self, n: int) -> None:
        self.done = n
        self.changed.emit()

    def _end(self, result: tuple[int, str]) -> None:
        made, problem = result
        total, stopped = self.total, self._stop
        self.pid = None
        self.changed.emit()
        news = f"{made} transici{'ón nueva' if made == 1 else 'ones nuevas'}"
        if made == total:
            self.player.toast.emit(f"Playlist mezclada: {news}", False)
        elif stopped:
            self.player.toast.emit(f"Parado: {news}", False)
        elif made:
            self.player.toast.emit(f"{news}; {total - made} no se pudieron hacer", True)
        else:
            self.player.toast.emit(f"No se pudo mezclar: {problem[:140]}", True)


# ====================================================================== las ondas
class WaveView(QWidget):
    """La que sale arriba y la que entra abajo, en el mismo reloj: lo que se ve enfrentado suena a la vez."""

    dragged = Signal(object)  # Transition, mientras se arrastra
    dropped = Signal()

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.t = theme
        self.mix: Transition | None = None
        self.real = False              # ¿está puesta, o es solo cómo quedaría?
        self.wa: waveform.Waveform | None = None
        self.wb: waveform.Waveform | None = None
        self.progress = 0.0
        self.error = ""
        self.cursor: float | None = None  # segundos desde que empieza la mezcla
        self._grab: tuple | None = None
        self.setMinimumHeight(92)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName("Ondas de las dos canciones. Arrastra la de arriba o la de abajo para moverla")
        self._spin = QTimer(self, interval=40)
        self._spin.timeout.connect(self._turn)
        self._angle = 0

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(480, 150)

    def show_mix(self, mix: Transition, real: bool) -> None:
        self.mix, self.real = mix, real
        self.setCursor(Qt.CursorShape.OpenHandCursor if real and self.ready else Qt.CursorShape.ArrowCursor)
        self.update()

    @property
    def ready(self) -> bool:
        return self.wa is not None and self.wb is not None

    def set_loading(self, on: bool) -> None:
        self._spin.start() if on else self._spin.stop()
        self.update()

    def _turn(self) -> None:
        self._angle = (self._angle + 9) % 360
        self.update()

    def set_cursor(self, at: float | None) -> None:
        if at != self.cursor:
            self.cursor = at
            self.update()

    # ------------------------------------------------------------ geometría: segundos ↔ píxeles
    def _frame(self) -> tuple[float, float, float]:
        """(segundo de la que sale en que empieza, lo que dura, segundos que se ven)."""
        out, length = self.mix.window(self.wa.duration) if self.wa else (self.mix.out or 0.0, self.mix.length)
        return out, length, length + 2 * max(4.0, length * 0.55)

    # ------------------------------------------------------------ arrastrar
    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.button() == Qt.MouseButton.LeftButton and self.real and self.ready:
            out, _l, view = self._frame()
            self._grab = (e.position().x(), e.position().y() < self.height() / 2, replace(self.mix, out=out), view)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e) -> None:  # noqa: ANN001, N802
        if self._grab is None:
            return
        x0, top, start, view = self._grab
        s = -(e.position().x() - x0) / self.width() * view
        self.dragged.emit(replace(start, out=max(0.0, start.out + s)) if top else replace(start, start=max(0.0, start.start + s)))

    def mouseReleaseEvent(self, _e) -> None:  # noqa: ANN001, N802
        if self._grab is not None:
            self._grab = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.dropped.emit()

    # ------------------------------------------------------------ dibujo
    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        th, p = self.t, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), min(LOOK.card_r, h / 2), min(LOOK.card_r, h / 2))
        p.setClipPath(clip)
        back = QColor(th.text)
        back.setAlphaF(0.06)
        p.fillRect(self.rect(), back)
        if self.mix is not None:
            self._paint_waves(p, w, h)
        if self.error:
            p.setPen(QColor(th.muted))
            p.drawText(QRectF(30, 0, w - 60, h), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.error)
        elif not self.ready:
            self._paint_loading(p, w, h)

    def _paint_loading(self, p: QPainter, w: float, h: float) -> None:
        ring = QRectF(w / 2 - 17, h / 2 - 25, 34, 34)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self.t.hairline(), 3))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor(self.t.accent), 3, c=Qt.PenCapStyle.RoundCap))
        if self.progress > 0.01:
            p.drawArc(ring, 90 * 16, -int(360 * 16 * self.progress))
        else:
            p.drawArc(ring, -self._angle * 16, 80 * 16)
        p.setPen(QColor(self.t.muted))
        p.drawText(QRectF(0, h / 2 + 18, w, 22), Qt.AlignmentFlag.AlignCenter, "Escuchando las dos canciones…")

    def _paint_waves(self, p: QPainter, w: float, h: float) -> None:
        th, t = self.t, self.mix
        out, length, view = self._frame()
        lead = (view - length) / 2
        mid = h / 2

        def x(rel: float) -> float:
            return (rel + lead) / view * w

        if self.real:
            zone = QColor(th.accent)
            zone.setAlphaF(0.12)
            p.fillRect(QRectF(x(0), 0, max(2.0, x(length) - x(0)), h), zone)
        pitch, bar = 4.0, 2.5
        full = mid - 12
        quiet, loud, beat = QColor(th.text), QColor(th.text), QColor(th.accent)
        quiet.setAlphaF(0.16)
        loud.setAlphaF(0.62)
        p.setPen(Qt.PenStyle.NoPen)

        def draw(wave, at: float, to: float, gain: float, low: float, i: int, up: bool) -> None:  # noqa: ANN001
            i0 = int(at * waveform.FPS)
            if to <= 0 or i0 >= len(wave.level):
                return
            i0 = max(0, i0)
            i1 = min(len(wave.level), max(i0, int(to * waveform.FPS)) + 1)
            level, bass = float(wave.level[i0:i1].max()), float(wave.bass[i0:i1].max())

            def one(v: float, c: QColor) -> None:
                size = max(bar, v * full)
                p.setBrush(c)
                p.drawRoundedRect(QRectF(i * pitch, mid - 1 - size if up else mid + 1, bar, size), bar / 2, bar / 2)

            one(level, quiet)
            if self.real and gain > 0.02:
                one(level * gain, loud)
                if low > 0.02:
                    one(bass * gain * low, beat)

        for i in range(int(w / pitch) + 1):
            r0 = i * pitch / w * view - lead
            r1 = r0 + pitch / w * view
            da, db = automation(t.style, (r0 + r1) / 2 / length, t.swap)
            if self.wa is not None:
                def at(r: float) -> float:
                    return out + (r * t.rate if r > 0 else r)
                gain = 0.0 if r0 >= length else 1.0 if r1 <= 0 else da.gain
                draw(self.wa, at(r0), at(r1), gain, 1.0 if r1 <= 0 else da.low, i, True)
            if self.wb is not None:
                gain = 0.0 if r1 <= 0 else 1.0 if r0 >= length else db.gain
                draw(self.wb, t.start + r0, t.start + r1, gain, 1.0 if r0 >= length else db.low, i, False)

        def ticks(wave, origin: float, speed: float, y: float) -> None:  # noqa: ANN001
            """Los golpes de cada una: cuando coinciden, va cuadrada."""
            g = wave.beat(origin + length / 2)
            if not g.period or g.period / speed / view * w < 5:
                return
            c = QColor(th.text)
            c.setAlphaF(0.45)
            p.setBrush(c)
            b = g.snap(origin - lead * speed)
            while b < origin + (view - lead) * speed:
                if b >= 0:
                    p.drawEllipse(QPointF(x((b - origin) / speed), y), 1.5, 1.5)
                b += g.period

        if self.wa is not None:
            ticks(self.wa, out, t.rate, 6)
        if self.wb is not None:
            ticks(self.wb, t.start, 1.0, h - 6)
        if self.cursor is not None and -lead < self.cursor < view - lead:
            p.setBrush(QColor(th.text))
            p.drawRoundedRect(QRectF(x(self.cursor) - 1, 0, 2, h), 1, 1)


# ====================================================================== piezas del editor
class SongLine(QWidget):
    """Una de las dos canciones y por dónde sale o entra, con pasos finos."""

    nudged = Signal(int)

    def __init__(self, theme: Theme, what: str) -> None:
        super().__init__()
        self.t, self.track = theme, None
        self.setFixedHeight(42)
        h = QHBoxLayout(self)
        h.setContentsMargins(50, 0, 0, 0)
        h.setSpacing(2)
        txt = QVBoxLayout()
        txt.setSpacing(0)
        self.title, self.artist = Elided("", objectName="nowTitle"), Elided("", objectName="nowArtist")
        txt.addStretch(1)
        for lab in (self.title, self.artist):
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            txt.addWidget(lab)
        txt.addStretch(1)
        h.addLayout(txt, 1)
        self.controls = QWidget()
        c = QHBoxLayout(self.controls)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(2)
        self.before = Toggle(theme, "left", f"{what} un poco antes", 34, 34, 17)
        self.at = QLabel("", objectName="mixAt")
        self.at.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.at.setMinimumWidth(96)
        self.after = Toggle(theme, "right", f"{what} un poco después", 34, 34, 17)
        self.what = what
        for b, d in ((self.before, -1), (self.after, 1)):
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _=False, d=d: self.nudged.emit(d))
        for w in (self.before, self.at, self.after):
            c.addWidget(w)
        h.addWidget(self.controls)
        covers().ready.connect(self.update)

    def set_track(self, track: Track) -> None:
        self.track = track
        self.title.setText(track.title)
        self.artist.setText(track.display_artist)
        self.update()

    def set_at(self, seconds: float | None) -> None:
        self.controls.setVisible(seconds is not None)
        if seconds is not None:
            self.at.setText(f"<span style='color:{self.t.muted}'>{self.what}</span> {stamp(seconds)}")

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        if self.track is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_cover(p, QRectF(0, 2, 38, 38), [self.track], 10, self.track.key)


class Knob(QWidget):
    """Nombre, valor y barra."""

    moved = Signal(float, bool)  # (0 a 1, ¿se ha soltado?)

    def __init__(self, theme: Theme, name: str) -> None:
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        h.addWidget(QLabel(name, objectName="setLabel"))
        h.addStretch(1)
        self.value = QLabel("", objectName="setHint")
        h.addWidget(self.value)
        v.addLayout(h)
        self.bar = Bar(theme, live=True, gradient=False)
        self.bar.setAccessibleName(name)
        self.bar.seek.connect(lambda f: self.moved.emit(f, not self.bar.dragging))
        v.addWidget(self.bar)

    def set(self, frac: float, text: str) -> None:
        self.bar.set_fraction(frac)
        self.value.setText(text)


class PairDelegate(QStyledItemDelegate):
    """Dos canciones seguidas y lo que hay entre ellas."""

    H = 62

    def __init__(self, theme: Theme, parent: QWidget) -> None:
        super().__init__(parent)
        self.t = theme

    def sizeHint(self, _o, _i) -> QSize:  # noqa: ANN001, N802
        return QSize(120, self.H)

    def paint(self, p: QPainter, opt, index) -> None:  # noqa: ANN001
        th = self.t
        a, b, t = index.data(Qt.ItemDataRole.UserRole)
        r = QRectF(opt.rect).adjusted(0, 1, -2, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = bool(opt.state & QStyle.StateFlag.State_Selected)
        if on or opt.state & QStyle.StateFlag.State_MouseOver:
            p.setPen(QPen(th.hairline(), 1) if on else Qt.PenStyle.NoPen)
            p.setBrush(th.frost(1.6 if on else 0.9))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), LOOK.row_r, LOOK.row_r)
        # una línea que las une, con el color de la paleta si ya hay transición
        x = r.left() + 17
        c = QColor(th.accent) if t else QColor(th.text)
        if not t:
            c.setAlphaF(0.22)
        p.setPen(QPen(c, 2))
        p.drawLine(QPointF(x, r.top() + 15), QPointF(x, r.bottom() - 15))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for y in (r.top() + 14, r.bottom() - 14):
            p.drawEllipse(QPointF(x, y), 3.5, 3.5)
        f = QFont(opt.font)
        f.setWeight(QFont.Weight.DemiBold if on else QFont.Weight.Medium)
        small = QFont(opt.font)
        small.setPixelSize(11)
        fm, fs = QFontMetrics(f), QFontMetrics(small)
        left, w = r.left() + 32, int(r.width() - 42)
        for y, song in ((r.top() + 5, a), (r.bottom() - 5 - fm.height(), b)):
            p.setFont(f)
            p.setPen(QColor(th.text if on else th.muted))
            p.drawText(QRectF(left, y, w, fm.height()), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(song.title, Qt.TextElideMode.ElideRight, w))
        p.setFont(small)
        p.setPen(QColor(th.accent if t else th.faint))
        p.drawText(QRectF(left, r.center().y() - fs.height() / 2, w, fs.height()), Qt.AlignmentFlag.AlignVCenter,
                   describe(t) if t else "Sin transición")
        p.restore()


# ====================================================================== el editor
class TransitionsSheet(Sheet):
    """Se guarda solo, al soltar cada cosa."""

    def __init__(self, win: "MainWindow", pid: str, index: int = 0) -> None:
        super().__init__(win, 980)
        self.pl, self.pid = win.player, pid
        self.mixing = win.player.mixing
        self.index = self._heard = -1  # la elegida y la que se está escuchando
        self.draft: Transition | None = None
        self._seq = 0
        self._tracks: list[Track] = []
        self._last: tuple = ()
        self.v.setContentsMargins(22, 18, 22, 20)
        self._build()
        self._conns = [(self.pl.state_changed, self._sounding), (self.pl.now_changed, self._sounding),
                       (self.pl.position, self._moved), (self.pl.library_changed, self._reload),
                       (self.mixing.changed, self._reload)]
        for sig, slot in self._conns:
            sig.connect(slot)
        self._reload()
        self.list.setCurrentRow(max(0, min(index, self.list.count() - 1)))
        self._select(self.list.currentRow())
        QTimer.singleShot(0, self.list.setFocus)

    def _fit(self) -> None:
        super()._fit()
        self.panel.setFixedHeight(min(self.height() - 44, 640))
        self._place()

    # ------------------------------------------------------------ construcción
    def _build(self) -> None:
        t = self.t
        top = QHBoxLayout()
        top.setSpacing(8)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(QLabel("Transiciones", objectName="sheetTitle"))
        self.sub = Elided("", objectName="setHint")
        self.sub.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        names.addWidget(self.sub)
        top.addLayout(names, 1)
        self.b_all = Pill(t, "wand", "Mezclar todas", "Escucha las canciones y crea las transiciones que falten")
        self.b_all.clicked.connect(lambda: self.mixing.stop() if self.mixing.running else self.mixing.start(self.pid))
        top.addWidget(self.b_all)
        self.b_more = Toggle(t, "more", "Más opciones", 40, 40, 20)
        self.b_more.clicked.connect(self._menu)
        top.addWidget(self.b_more)
        close = Toggle(t, "close", "Cerrar (Esc)", 40, 40, 18)
        close.clicked.connect(lambda: self.finish(None))
        top.addWidget(close)
        self.v.addLayout(top)

        body = QHBoxLayout()
        body.setContentsMargins(0, 8, 0, 0)
        body.setSpacing(20)
        self.list = QListWidget(objectName="collections")
        self.list.setFixedWidth(236)
        self.list.setItemDelegate(PairDelegate(t, self.list))
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setAccessibleName("Canciones seguidas de la playlist")
        self.list.currentRowChanged.connect(self._select)
        body.addWidget(self.list)

        ed = QVBoxLayout()
        ed.setSpacing(7)
        self.line_a, self.line_b = SongLine(t, "Sale"), SongLine(t, "Entra")
        self.wave = WaveView(t)
        self.wave.dragged.connect(self._drag)
        self.wave.dropped.connect(self._drop)
        self.line_a.nudged.connect(lambda d: self._nudge(d, True))
        self.line_b.nudged.connect(lambda d: self._nudge(d, False))
        ed.addWidget(self.line_a)
        ed.addWidget(self.wave, 1)
        ed.addWidget(self.line_b)

        self.controls = QWidget()
        c = QVBoxLayout(self.controls)
        c.setContentsMargins(0, 3, 0, 0)
        c.setSpacing(7)
        self.styles = Segments(t, [(k, v[0]) for k, v in STYLES.items()], "smooth", "Estilo")
        self.styles.chosen.connect(lambda s: self._edit(style=s))
        c.addWidget(self.styles)
        self.hint = QLabel("", objectName="setHint")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.addWidget(self.hint)
        self.knobs = QWidget()
        g = QGridLayout(self.knobs)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(16)
        self.k_len, self.k_swap = Knob(t, "Duración"), Knob(t, "Momento del cambio")
        self.k_len.moved.connect(self._length)
        self.k_swap.moved.connect(lambda f, end: self._live(end, swap=SWAP[0] + f * (SWAP[1] - SWAP[0])))
        g.addWidget(self.k_len, 0, 0)
        g.addWidget(self.k_swap, 0, 1)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        c.addWidget(self.knobs)
        sync = QHBoxLayout()
        sync.setContentsMargins(6, 0, 4, 0)
        sync.setSpacing(12)
        txt = QVBoxLayout()
        txt.setSpacing(1)
        txt.addWidget(QLabel("Igualar el ritmo", objectName="setLabel"))
        self.sync_hint = Elided("", objectName="setHint")
        self.sync_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        txt.addWidget(self.sync_hint)
        sync.addLayout(txt, 1)
        self.sync = Switch(t)
        self.sync.setAccessibleName("Igualar el ritmo")
        self.sync.clicked.connect(lambda on: self._edit(sync=bool(on)))
        sync.addWidget(self.sync)
        self.sync_row = QWidget()
        self.sync_row.setLayout(sync)
        c.addWidget(self.sync_row)
        ed.addWidget(self.controls)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 4, 0, 0)
        foot.setSpacing(8)
        self.b_play = QPushButton("Escuchar", objectName="primary")
        self.b_auto = QPushButton("Automática")
        self.b_auto.setToolTip("La vuelve a calcular escuchando las dos canciones")
        self.b_same = QPushButton("Usar en todas")
        self.b_same.setToolTip("Este estilo, duración y momento del cambio en toda la playlist")
        self.b_del = Pill(t, "trash", "Quitar", "Quitar esta transición")
        self.b_del.set_compact(True)
        self.b_play.clicked.connect(self._listen)
        self.b_auto.clicked.connect(self._create)
        self.b_same.clicked.connect(self._same)
        self.b_del.clicked.connect(self._remove)
        for b in (self.b_play, self.b_auto, self.b_same):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        foot.addWidget(self.b_play, 2)
        foot.addWidget(self.b_auto, 1)
        foot.addWidget(self.b_same, 1)
        foot.addWidget(self.b_del)
        self.foot = QWidget()
        self.foot.setLayout(foot)
        ed.addWidget(self.foot)

        self.b_add = QPushButton("Añadir transición", objectName="primary")
        self.b_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_add.clicked.connect(self._create)
        self.empty = QWidget()
        e = QVBoxLayout(self.empty)
        e.setContentsMargins(0, 8, 0, 8)
        e.setSpacing(12)
        info = QLabel("Ahora una acaba y empieza la otra. Al añadirla se calcula sola escuchando las dos "
                      "canciones, y luego la cambias a tu gusto.", objectName="sheetText")
        info.setWordWrap(True)
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        e.addWidget(info)
        e.addWidget(self.b_add, 0, Qt.AlignmentFlag.AlignHCenter)
        ed.addWidget(self.empty)
        body.addLayout(ed, 1)
        self.v.addLayout(body, 1)

    # ------------------------------------------------------------ datos
    @property
    def _pair(self) -> tuple[Track, Track]:
        return self._tracks[self.index], self._tracks[self.index + 1]

    @property
    def saved(self) -> Transition | None:
        p = self.pl.playlists.get(self.pid)
        return find(p.transitions, *self._pair) if p else None

    @property
    def mix(self) -> Transition | None:
        return self.draft or self.saved

    def _duration(self, t: Track, wave) -> float:  # noqa: ANN001
        return wave.duration if wave else t.duration or 0.0

    def _reload(self, *_a) -> None:  # noqa: ANN002
        """La lista de pares y lo que lleva cada uno (la playlist puede cambiar por debajo al sincronizarse)."""
        p = self.pl.playlists.get(self.pid)
        if p is None or len(p.tracks) < 2:
            QTimer.singleShot(0, lambda: self.finish(None))
            return
        ids = [song_id(t) for t in p.tracks]
        moved = ids != [song_id(t) for t in self._tracks]
        self._tracks = list(p.tracks)
        todo = pairs(self._tracks)
        have = {(t.a, t.b): t for t in p.transitions}
        rows = [(a, b, have.get((song_id(a), song_id(b)))) for a, b in todo]
        self.list.blockSignals(True)
        if moved or self.list.count() != len(rows):
            row = max(0, self.list.currentRow())
            self.list.clear()
            for a, b, t in rows:
                it = QListWidgetItem()
                it.setData(Qt.ItemDataRole.UserRole, (a, b, t))
                self.list.addItem(it)
            self.list.setCurrentRow(min(row, len(rows) - 1))
        for i, (a, b, t) in enumerate(rows):
            it = self.list.item(i)
            it.setData(Qt.ItemDataRole.UserRole, (a, b, t))
            it.setData(Qt.ItemDataRole.AccessibleTextRole,
                       f"{a.title}, {b.title}: {describe(t) if t else 'sin transición'}")
        self.list.blockSignals(False)
        n = sum(1 for *_x, t in rows if t)
        mine = self.mixing.pid == self.pid
        self.sub.setText(f"Mezclando «{p.name}»: {self.mixing.done} de {self.mixing.total}" if mine
                         else f"{p.name} · {n} de {len(rows)}")
        self.b_all.set_state(mine, "Parar" if mine else "Mezclar todas")
        self.b_all.setVisible(mine or n < len(rows))
        self.b_more.setEnabled(n > 0)
        if moved and self.index >= 0:
            self.index = -1
            self._select(self.list.currentRow())
        elif self.index >= 0:
            self._sync()

    # ------------------------------------------------------------ elegir
    def _select(self, row: int) -> None:
        if row < 0 or row == self.index:
            return
        self.index, self.draft = row, None
        self._seq += 1
        seq, (a, b) = self._seq, self._pair
        self.line_a.set_track(a)
        self.line_b.set_track(b)
        w = self.wave
        w.wa, w.wb, w.error, w.progress = waveform.ready(song_id(a)), waveform.ready(song_id(b)), "", 0.0
        self._sync()
        self._sounding()
        if self.pl.resolver is not None and w.ready:  # para que «Escuchar» suene al momento
            for t in (a, b):
                self.pl.resolver.prefetch(t)
        if w.ready:
            w.set_loading(False)
            return
        if self.pl.resolver is None:
            w.error = "BeatShell todavía está arrancando: prueba en un momento"
            return
        w.set_loading(True)
        read = [0.0, 0.0]

        def progress(i: int, f: float) -> None:
            read[i] = f
            if seq == self._seq:
                w.progress = sum(read) / 2

        def got(i: int, wave) -> None:  # noqa: ANN001
            progress(i, 1.0)
            if seq != self._seq:
                return
            if i == 0:
                w.wa = wave
            else:
                w.wb = wave
            if w.ready:
                w.set_loading(False)
                for t in (a, b):
                    self.pl.resolver.prefetch(t)
            self._sync()

        def fail(exc: Exception) -> None:
            if seq == self._seq:
                w.error = f"No se ha podido leer: {str(exc)[:160]}"
                w.set_loading(False)
                self._sync()

        for i, (t, have) in enumerate(((a, w.wa), (b, w.wb))):
            if have is not None:
                read[i] = 1.0
                continue
            t = t.copy()
            workers.run(lambda t=t, i=i: waveform.read(song_id(t), lambda: self.pl.resolver.best_source(t),
                                                       lambda f: progress(i, f)),
                        done=lambda wave, i=i: got(i, wave), fail=fail)

    def _sync(self) -> None:
        """Pone los mandos como está la transición."""
        t, w = self.mix, self.wave
        a, b = self._pair
        w.show_mix(t or Transition(song_id(a), song_id(b), seconds=6.0), t is not None)
        for part in (self.controls, self.foot):
            part.setVisible(t is not None)
        self.empty.setVisible(t is None)
        ready = w.ready
        self.b_add.setEnabled(ready)
        self.b_auto.setEnabled(ready)
        self.line_a.set_at(t.window(self._duration(a, w.wa))[0] if t else None)
        self.line_b.set_at(t.start if t else None)
        if t is None:
            return
        self.styles.set_current(t.style)
        self.hint.setText(STYLES[t.style][1])
        cut = t.style == "cut"
        self.knobs.setEnabled(not cut)
        self.knobs.setVisible(not cut)
        self.sync_row.setVisible(not cut)
        beats = self._beats(t)
        self.k_len.set((t.seconds - SECONDS[0]) / (SECONDS[1] - SECONDS[0]),
                       f"{beats} golpes · {dec(t.seconds)} s" if beats else f"{dec(t.seconds)} s")
        self.k_swap.set((t.swap - SWAP[0]) / (SWAP[1] - SWAP[0]), f"{round(t.swap * 100)} %")
        can, text = self._rhythm(t)
        self.sync_hint.setText(text)
        self.sync_hint.setToolTip(text)
        self.sync.setEnabled(can or t.sync)
        if self.sync.isChecked() != t.sync:
            self.sync.setChecked(t.sync)
        self.sync.setCursor(Qt.CursorShape.PointingHandCursor if can or t.sync else Qt.CursorShape.ArrowCursor)

    @staticmethod
    def _beats(t: Transition) -> int:
        return round(t.seconds * t.rate / t.beat) if t.sync and t.beat else 0

    def _rhythm(self, t: Transition) -> tuple[bool, str]:
        w = self.wave
        if not w.ready:
            return False, "Hace falta haber leído las dos canciones"
        a, b = w.wa.beat(t.window(w.wa.duration)[0]), w.wb.beat(t.start)
        if not a.period or not b.period:
            return False, "Aquí no hay un ritmo claro al que ajustarse"
        if not match_rate(a.period, b.period):
            return False, f"Van a ritmos muy distintos: {a.bpm:.0f} y {b.bpm:.0f} BPM"
        return True, f"{a.bpm:.0f} → {b.bpm:.0f} BPM: los golpes de las dos caen a la vez"

    # ------------------------------------------------------------ cambiar
    def _fitted(self, t: Transition) -> Transition:
        w = self.wave
        return fit(t, w.wa, w.wb) if w.ready else t

    def _save(self, t: Transition) -> None:
        self.draft = None
        self.pl.playlists.set_transitions(self.pid, [t])
        self._reload()

    def _edit(self, **changes) -> None:  # noqa: ANN003
        if (t := self.mix) is not None:
            self._save(self._fitted(replace(t, **changes)))

    def _live(self, end: bool, **changes) -> None:  # noqa: ANN003
        """Mientras se arrastra manda el borrador; al soltar se guarda."""
        if end:
            self._edit(**changes)
        elif (t := self.mix) is not None:
            self.draft = replace(t, **changes)
            self._sync()

    def _length(self, f: float, end: bool) -> None:
        t = self.mix
        if t is None:
            return
        s = SECONDS[0] + f * (SECONDS[1] - SECONDS[0])
        if self._beats(t):  # cuadrada, la duración va por golpes enteros
            beat = t.beat / t.rate
            s = min(int(SECONDS[1] / beat), max(1, round(s / beat))) * beat
        else:
            s = round(s * 2) / 2
        self._live(end, seconds=max(SECONDS[0], s))

    def _drag(self, t: Transition) -> None:
        self.draft = t
        self._sync()

    def _drop(self) -> None:
        if self.draft is not None:
            self._save(self._fitted(self.draft))

    def _nudge(self, d: int, out: bool) -> None:
        t = self.mix
        if t is None:
            return
        step = d * (t.beat if t.sync and t.beat else 0.2)
        if out:
            self._edit(out=max(0.0, t.window(self._duration(self._pair[0], self.wave.wa))[0] + step))
        else:
            self._edit(start=max(0.0, t.start + step))

    def _create(self) -> None:
        a, b = self._pair
        if self.wave.ready:
            self._save(auto(a, b, self.wave.wa, self.wave.wb))

    def _remove(self) -> None:
        self.draft = None
        self.pl.playlists.clear_transitions(self.pid, self._pair)
        self._reload()

    def _same(self) -> None:
        t, p = self.mix, self.pl.playlists.get(self.pid)
        if t is None or p is None:
            return
        new = same_for_all(p.tracks, p.transitions, t)
        self.pl.playlists.set_transitions(self.pid, new)
        self._reload()
        self.win.toast.show_message(f"«{STYLES[t.style][0]}» en las {len(new)} transiciones")

    def _menu(self) -> None:
        m = GlassMenu(self)
        m.addAction("Compartir la playlist…", lambda: self._then(lambda: self.win.share_playlist(self.pid)))
        m.addSeparator()
        m.addAction("Quitar todas las transiciones…", lambda: self._then(self._clear))
        m.exec(self.b_more.mapToGlobal(self.b_more.rect().bottomLeft()))

    def _then(self, what) -> None:  # noqa: ANN001
        """Otra hoja en el sitio de esta."""
        self.finish(None)
        QTimer.singleShot(0, what)

    def _clear(self) -> None:
        clear_all(self.win, self.pid)

    # ------------------------------------------------------------ escuchar
    @property
    def _is_mine(self) -> bool:
        cur = self.pl.queue.current
        return (self._heard == self.index and cur is not None and cur.mix == self.pid and self.pl.playing
                and song_id(cur) in [song_id(t) for t in self._pair])

    def _listen(self) -> None:
        if self._is_mine:
            self.pl.toggle_pause()
            return
        t, p = self.mix, self.pl.playlists.get(self.pid)
        if t is None or p is None:
            return
        a, b = self._pair
        self._heard = self.index
        at = t.window(self._duration(a, self.wave.wa))[0]
        self.pl.play_list(p.tracks, self.index, context=self.win._coll_context(), mix=self.pid, at=max(0.0, at - LEAD), then=b)

    def _sounding(self, *_a) -> None:  # noqa: ANN002
        if self.index < 0 or self.index + 1 >= len(self._tracks):
            return
        self.b_play.setText("Parar" if self._is_mine else "Escuchar")
        cur = self.pl.queue.current
        if cur is None or cur.mix != self.pid or self.pl.idle() or song_id(cur) not in [song_id(t) for t in self._pair]:
            self.wave.set_cursor(None)

    def _moved(self, pos: float, _dur) -> None:  # noqa: ANN001
        cur, t = self.pl.queue.current, self.mix if self.index >= 0 else None
        if t is None or cur is None or cur.mix != self.pid or self.pl.loading is not None or self.pl.idle():
            return
        sid = song_id(cur)
        if sid == t.b and sid != t.a:
            self.wave.set_cursor(pos - t.start)
        elif sid == t.a:
            self.wave.set_cursor(pos - t.window(self._duration(self._pair[0], self.wave.wa))[0])

    def finish(self, result=None) -> None:  # noqa: ANN001
        for sig, slot in self._conns:
            sig.disconnect(slot)
        self._conns = []
        self.wave.set_loading(False)
        self._seq += 1
        if self.draft is not None and self.index >= 0:
            self._save_quiet(self._fitted(self.draft))
        super().finish(result)

    def _save_quiet(self, t: Transition) -> None:
        self.draft = None
        self.pl.playlists.set_transitions(self.pid, [t])


def clear_all(win: "MainWindow", pid: str) -> None:
    p = win.player.playlists.get(pid)
    if p and confirm(win, "¿Quitar todas las transiciones?",
                     f"«{p.name}» volverá a pasar de una canción a otra como siempre.", "Quitar"):
        win.player.playlists.clear_transitions(pid)
        win.player.library_changed.emit()
