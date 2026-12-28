"""Pantalla «Sonando» y ecualizador en directo.

Como el reproductor a pantalla completa del móvil: la portada grande, el nombre, de dónde viene y los
controles, sobre el fondo ambiental de la ventana (que aquí deja ver más la portada). Abajo, el espectro.

Pensado para no gastar: lo único que se mueve en cada fotograma es la línea del espectro, y solo se
repinta esa franja; va a 30 fps y solo mientras la pantalla se ve y hay música sonando. En pausa, en
otra pantalla o con las animaciones quitadas, el temporizador está parado (0 % de CPU).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QLabel, QWidget

from BeatShell import eq
from BeatShell.live_eq import response_db
from BeatShell.models import Track, fmt_time

from . import logo
from .glass import _shadow_pixmap
from .widgets import Bar, Capsule, GlassButton, PlayButton, Toggle, covers, mosaic_sources, paint_cover, scaled

if TYPE_CHECKING:
    from .player import Player
    from .style import Theme

FPS = 30
BARS = 32  # bandas del espectro (en espejo: 64 puntos de la línea)
EQ_H = 322  # alto del panel del ecualizador


# ====================================================================== espectro
_WINDOW = np.hanning(2048).astype(np.float32)
_EDGES: dict[int, np.ndarray] = {}


def spectrum(samples: np.ndarray, samplerate: int, bands: int = BARS) -> np.ndarray:
    """Niveles 0..1 por bandas logarítmicas (sin importar el motor de audio en esta ventana)."""
    if samples is None or len(samples) != len(_WINDOW):
        return np.zeros(bands, dtype=np.float32)
    spec = np.abs(np.fft.rfft(samples * _WINDOW))
    edges = _EDGES.get(samplerate)
    if edges is None:
        f = np.geomspace(35.0, min(16000.0, samplerate / 2 - 1), bands + 1)
        edges = np.clip((f / samplerate * len(_WINDOW)).astype(int), 1, len(spec) - 1)
        edges = np.maximum(edges, np.arange(len(edges)) + 1)
        _EDGES[samplerate] = edges
    out = np.add.reduceat(spec, edges[:-1])[:bands] / np.maximum(np.diff(edges), 1)
    db = 20 * np.log10(np.maximum(out, 1e-6)) + 18
    return np.clip((db + 40) / 52, 0, 1).astype(np.float32)


def cover_colors(img: QImage) -> tuple[QColor, QColor]:
    """Los dos colores principales de la portada (no la media, que suele salir marrón).

    Se reduce a 24×24, se agrupan los píxeles por tono (12 grupos) pesando lo vivos que son, y
    se toman el grupo más fuerte y el siguiente con un tono claramente distinto. Si la portada
    es casi gris, el segundo color es el primero girado 40°.
    """
    small = img.scaled(24, 24, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGB32)
    raw = np.frombuffer(small.constBits(), dtype=np.uint8, count=small.sizeInBytes())
    px = raw.reshape(small.height(), small.bytesPerLine() // 4, 4)[:, : small.width(), 2::-1]
    rgb = px.reshape(-1, 3).astype(np.float32) / 255.0  # BGRA → RGB
    mx, mn = rgb.max(1), rgb.min(1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    weight = sat * mx + 1e-4
    r, g, b = rgb.T
    hue = (np.degrees(np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)) + 360) % 360
    bins = (hue // 30).astype(int)
    score = np.bincount(bins, weights=weight, minlength=12)

    def mean(k: int) -> QColor:
        m = bins == k
        c = (rgb[m] * weight[m, None]).sum(0) / weight[m].sum()
        return QColor.fromRgbF(*np.clip(c, 0, 1))

    order = np.argsort(score)[::-1]
    first = int(order[0])
    primary = mean(first)
    second = next((int(k) for k in order[1:] if score[k] > score[first] * 0.15
                   and min(abs(k - first), 12 - abs(k - first)) >= 2), None)
    if second is None:
        h, s, v, _ = primary.getHsvF()
        secondary = QColor.fromHsvF((max(h, 0) + 40 / 360) % 1.0, s, v)
    else:
        secondary = mean(second)
    return primary, secondary


# ====================================================================== ecualizador
class EqPanel(QWidget):
    """10 bandas que se arrastran mientras suena: el cambio se oye al momento.

    Encima, la curva real del ecualizador. Debajo, los presets. Doble clic en una banda la
    deja a 0 dB; la rueda la mueve de medio en medio dB.
    """

    closed = Signal()

    def __init__(self, theme: "Theme", player: "Player") -> None:
        super().__init__()
        self.t = theme
        self.player = player
        self.setMouseTracking(True)
        self.setMinimumHeight(EQ_H)
        self._gains = list(eq.gains(player.cfg.eq_preset, player.cfg.eq_custom))
        self._drag: int | None = None
        self._hover: int | None = None
        self._chips: list[tuple[QRectF, str]] = []
        self._curve: QPainterPath | None = None
        # Se manda como mucho un cambio cada 15 ms (los ratones dan 120+ eventos/s).
        self._send = QTimer(self, singleShot=True, interval=15)
        self._send.timeout.connect(lambda: self.player.set_custom_eq(self._gains))

    # ------------------------------------------------------------ datos
    def sync(self) -> None:
        """Vuelve a leer el preset actual (lo pudo cambiar el menú del EQ)."""
        if self._drag is None:
            self._gains = list(eq.gains(self.player.cfg.eq_preset, self.player.cfg.eq_custom))
            self._curve = None
            self.update()

    def _set_band(self, i: int, db: float) -> None:
        db = round(max(-eq.RANGE_DB, min(eq.RANGE_DB, db)) * 2) / 2  # pasos de 0,5 dB
        if self._gains[i] == db and self.player.cfg.eq_preset == eq.CUSTOM:
            return
        self._gains[i] = db
        self._curve = None
        if not self._send.isActive():
            self._send.start()
        self.update()

    # ------------------------------------------------------------ geometría
    def _area(self) -> QRectF:
        return QRectF(self.rect()).adjusted(28, 58, -28, -100)

    def _col(self, i: int) -> QRectF:
        a = self._area()
        w = a.width() / len(eq.BANDS)
        return QRectF(a.left() + i * w, a.top(), w, a.height())

    def _y(self, db: float) -> float:
        a = self._area().adjusted(0, 14, 0, -22)
        return a.center().y() - db / eq.RANGE_DB * a.height() / 2

    def _db_at(self, y: float) -> float:
        a = self._area().adjusted(0, 14, 0, -22)
        return (a.center().y() - y) / (a.height() / 2) * eq.RANGE_DB

    def _band_at(self, x: float) -> int | None:
        a = self._area()
        if not a.left() <= x <= a.right():
            return None
        return min(len(eq.BANDS) - 1, int((x - a.left()) / (a.width() / len(eq.BANDS))))

    # ------------------------------------------------------------ ratón
    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        p = e.position()
        for rect, name in self._chips:
            if rect.contains(p):
                self._choose(name)
                return
        i = self._band_at(p.x())
        if i is not None and self._area().contains(p):
            self._drag = i
            self._set_band(i, self._db_at(p.y()))

    def mouseMoveEvent(self, e) -> None:  # noqa: ANN001, N802
        p = e.position()
        if self._drag is not None:
            self._set_band(self._drag, self._db_at(p.y()))
            return
        hover = self._band_at(p.x()) if self._area().contains(p) else None
        chip = any(r.contains(p) for r, _ in self._chips)
        self.setCursor(Qt.CursorShape.PointingHandCursor if hover is not None or chip
                       else Qt.CursorShape.ArrowCursor)
        if hover != self._hover:
            self._hover = hover
            self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: ANN001, N802
        if self._drag is not None:
            self._drag = None
            self._send.stop()
            self.player.set_custom_eq(self._gains, save=True)  # al soltar: se guarda
            self.update()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: ANN001, N802
        i = self._band_at(e.position().x())
        if i is not None and self._area().contains(e.position()):
            self._set_band(i, 0.0)
            self.player.set_custom_eq(self._gains, save=True)

    def wheelEvent(self, e) -> None:  # noqa: ANN001, N802
        i = self._band_at(e.position().x())
        if i is None:
            return
        step = 0.5 if e.angleDelta().y() > 0 else -0.5
        self._set_band(i, self._gains[i] + step)
        self.player.set_custom_eq(self._gains, save=True)

    def leaveEvent(self, e) -> None:  # noqa: ANN001, N802
        self._hover = None
        self.update()

    def _choose(self, name: str) -> None:
        if name == "Restablecer":
            self._gains = [0.0] * len(eq.BANDS)
            self.player.set_custom_eq(self._gains, save=True)
        elif name == eq.CUSTOM:
            self.player.set_custom_eq(self.player.cfg.eq_custom, save=True)
        else:
            self.player.set_eq(name)
        self.sync()

    # ------------------------------------------------------------ dibujo
    def _curve_path(self) -> QPainterPath:
        if self._curve is None:
            a = self._area()
            fs = 48000.0
            freqs = np.geomspace(20.0, 20000.0, 180)
            db = response_db(self._gains, freqs, fs)
            path = QPainterPath()
            for k, (f, d) in enumerate(zip(freqs, db)):
                x = a.left() + (np.log(f / 20.0) / np.log(1000.0)) * a.width()
                y = self._y(float(np.clip(d, -eq.RANGE_DB * 1.4, eq.RANGE_DB * 1.4)))
                (path.lineTo if k else path.moveTo)(QPointF(x, y))
            self._curve = path
        return self._curve

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())

        base = QFont(self.font())
        small = scaled(base, 0.82)
        bold = QFont(base)
        bold.setWeight(QFont.Weight.DemiBold)
        p.setFont(bold)
        p.setPen(QColor(t.text))
        preset = self.player.cfg.eq_preset
        p.drawText(QRectF(r.left() + 24, r.top() + 10, 400, 22),
                   Qt.AlignmentFlag.AlignVCenter, "Ecualizador")
        p.setFont(small)
        p.setPen(QColor(t.muted))
        p.drawText(QRectF(r.right() - 424, r.top() + 10, 400, 22),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   eq.PRESET_HINT.get(preset, "Tu propio ajuste: arrastra las barras · doble clic, 0 dB"))

        a = self._area()
        # línea de 0 dB y guías de ±6
        for db, alpha in ((0, 60), (6, 22), (-6, 22)):
            pen = QPen(QColor(t.muted), 1, Qt.PenStyle.DashLine if db else Qt.PenStyle.SolidLine)
            c = pen.color()
            c.setAlpha(alpha)
            pen.setColor(c)
            p.setPen(pen)
            y = self._y(db)
            p.drawLine(QPointF(a.left(), y), QPointF(a.right(), y))

        # curva real con relleno degradado
        path = self._curve_path()
        fill = QPainterPath(path)
        fill.lineTo(QPointF(a.right(), self._y(0)))
        fill.lineTo(QPointF(a.left(), self._y(0)))
        fill.closeSubpath()
        g = QLinearGradient(a.topLeft(), a.topRight())
        c1, c2 = QColor(t.accent), QColor(t.accent2)
        c1.setAlpha(46)
        c2.setAlpha(46)
        g.setColorAt(0, c1)
        g.setColorAt(1, c2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawPath(fill)
        g2 = QLinearGradient(a.topLeft(), a.topRight())
        g2.setColorAt(0, QColor(t.accent))
        g2.setColorAt(1, QColor(t.accent2))
        p.setPen(QPen(g2, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        # bandas: carril, valor y tirador
        for i, (label, db) in enumerate(zip(eq.BAND_LABELS, self._gains)):
            col = self._col(i)
            x = col.center().x()
            top, bot = self._y(eq.RANGE_DB), self._y(-eq.RANGE_DB)
            active = i in (self._drag, self._hover)
            rail = QColor(t.text)
            rail.setAlphaF(0.20 if active else 0.13)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rail)
            p.drawRoundedRect(QRectF(x - 4, top, 8, bot - top), 4, 4)
            y, mid = self._y(db), self._y(0)
            if db:
                p.setBrush(QColor(t.accent))
                p.drawRoundedRect(QRectF(x - 4, min(y, mid), 8, abs(y - mid)), 4, 4)
            p.setBrush(QColor(t.accent if active else t.text))
            p.drawRoundedRect(QRectF(x - 11, y - 6, 22, 12), 6, 6)
            p.setFont(small)
            p.setPen(QColor(t.text if active else t.muted))
            p.drawText(QRectF(col.left(), bot + 6, col.width(), 16), Qt.AlignmentFlag.AlignCenter, label)
            p.setPen(QColor(t.accent if db else t.faint))
            p.drawText(QRectF(col.left(), top - 24, col.width(), 16), Qt.AlignmentFlag.AlignCenter,
                       f"{db:+.1f}".replace(".0", "").replace(".", ",") if db else "0")

        # presets en «píldoras»
        self._chips = []
        fm = QFontMetrics(small)
        names = [eq.CUSTOM, *eq.PRESETS, "Restablecer"]
        x, y = r.left() + 24, r.bottom() - 74
        for name in names:
            w = fm.horizontalAdvance(name) + 22
            if x + w > r.right() - 20:  # segunda fila
                x, y = r.left() + 24, y + 32
                if y > r.bottom() - 30:
                    break
            rect = QRectF(x, y, w, 26)
            on = name == preset
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.accent) if on else t.frost(1.2))
            p.drawRoundedRect(rect, 13, 13)
            p.setPen(QColor(t.accent_text if on else t.text))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, name)
            self._chips.append((rect, name))
            x += w + 6
        p.end()


# ====================================================================== sonando
class HomePage(QWidget):
    """Lo que suena, en grande."""

    open_context = Signal(tuple)   # ir a la playlist/álbum desde el que suena
    tint_changed = Signal(object)  # (color1, color2) para teñir la app, o None para quitarlo

    def __init__(self, win, theme: "Theme", player: "Player", settings=None) -> None:  # noqa: ANN001
        super().__init__()
        self.win, self.t, self.player, self.settings = win, theme, player, settings
        self._colors: tuple[QColor, QColor] | None = None  # de la portada: espectro y tinte
        self._tinted = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._track: Track | None = None
        self._img: QImage | None = None          # portada grande (de la caché compartida)
        self._cover_px: QPixmap | None = None
        self._levels = np.zeros(BARS, dtype=np.float32)
        self._chip: QRectF | None = None
        self._size = 1.0                          # la portada encoge un poco en pausa
        self._size_anim = QVariantAnimation(self, duration=320, easingCurve=QEasingCurve.Type.OutBack)
        self._size_anim.valueChanged.connect(self._resize_cover)

        self.timer = QTimer(self, interval=1000 // FPS)
        self.timer.timeout.connect(self._tick)

        self.seek = Bar(theme)
        self.seek.seek.connect(win._seek_fraction)
        self.l_pos, self.l_dur = QLabel("0:00", objectName="time"), QLabel("", objectName="time")
        self.l_dur.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.b_prev = GlassButton(theme, "prev", "Anterior")
        self.b_next = GlassButton(theme, "next", "Siguiente")
        self.b_play = PlayButton(theme, 72)
        self.b_like = Toggle(theme, "heart", "Me gusta")
        self.b_shuffle = Toggle(theme, "shuffle", "Aleatorio")
        self.b_repeat = Toggle(theme, "repeat", "Repetir")
        self.b_eq = Toggle(theme, "eq", "Ecualizador")
        self.b_dj = Toggle(theme, "dj", "Modo DJ")
        self.b_queue = Toggle(theme, "queue", "Ver la cola")
        self.b_tint = Toggle(theme, "drop", "Toda la app con los colores de la portada")
        self.capsule = Capsule(theme, self.b_like, self.b_shuffle, self.b_repeat, self.b_eq, self.b_dj, self.b_tint, self.b_queue)
        self.b_vol = Toggle(theme, "volume", "Silenciar", 34, 34, 19)
        self.vol = Bar(theme, live=True, gradient=False, wheel_step=0.05)
        self.l_vol = QLabel("", objectName="time")
        self.l_vol.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for w in (self.seek, self.l_pos, self.l_dur, self.b_prev, self.b_next, self.b_play,
                  self.b_vol, self.vol, self.l_vol, self.capsule):
            w.setParent(self)
        self.b_prev.clicked.connect(player.prev)
        self.b_next.clicked.connect(player.next)
        self.b_play.clicked.connect(player.toggle_pause)
        self.b_vol.clicked.connect(player.toggle_mute)
        self.vol.seek.connect(lambda f: player.set_volume(int(round(f * 100))))
        self.b_shuffle.clicked.connect(player.toggle_shuffle)
        self.b_repeat.clicked.connect(player.cycle_repeat)
        self.b_dj.clicked.connect(player.toggle_dj)
        self.b_like.clicked.connect(win.like_current)
        self.b_eq.clicked.connect(win.toggle_eq)
        self.b_tint.clicked.connect(self._toggle_tint)
        covers().ready.connect(self._cover_ready)
        self._conns = [(player.now_changed, self._on_now), (player.state_changed, self._on_state),
                       (player.position, self._on_position), (player.likes_changed, self._on_like),
                       (player.library_changed, self._on_like)]
        for sig, slot in self._conns:
            sig.connect(slot)

    # ------------------------------------------------------------ estado
    def retheme(self) -> None:
        self._cover_px = None
        self.update()

    def _playing(self) -> bool:
        eng = self.player.engine
        return eng is not None and eng.active and not eng.paused

    def _on_state(self) -> None:
        if not self.isVisible():
            return
        pl = self.player
        on = self._playing() or pl.loading is not None
        self.b_play.set_icon_name("pause" if on else "play")
        self.b_play.set_loading(pl.loading is not None)
        self.seek.set_loading(pl.loading is not None)
        self.l_vol.setText(f"{self.win.show_volume(self.vol, self.b_vol)} %")
        self.b_shuffle.set_state(pl.queue.shuffle)
        self._on_like()
        rep = pl.queue.repeat
        self.b_repeat.set_state(rep != "off", "repeat-one" if rep == "one" else "repeat",
                                {"off": "Repetir: no", "all": "Repetir: toda la cola", "one": "Repetir: esta canción"}[rep])
        self.b_eq.set_state(pl.cfg.eq_preset != eq.DEFAULT, tip=f"Ecualizador: {pl.cfg.eq_preset}")
        self.b_dj.set_state(pl.cfg.dj_mode, tip="Modo DJ: activado" if pl.cfg.dj_mode else "Modo DJ")
        self.b_tint.set_state(bool(self.settings and self.settings.home_tint))
        target = 1.0 if on or self._track is None else 0.88
        if target != self._size_anim.endValue():
            self._size_anim.stop()
            self._size_anim.setStartValue(self._size)
            self._size_anim.setEndValue(target)
            if self.win.fx.animations:
                self._size_anim.start()
            else:
                self._resize_cover(target)
        self._kick()

    def _on_like(self) -> None:
        cur = self.player.queue.current
        on = self.player.playlists.is_liked(cur)
        self.b_like.set_state(on, "heart-on" if on else "heart", self.win.shell.keys.tip("Ya no me gusta" if on else "Me gusta", "like"))
        self.b_like.setEnabled(cur is not None)

    def _resize_cover(self, v) -> None:  # noqa: ANN001
        self._size = float(v)
        self.update(self._cover_rect().adjusted(-40, -40, 40, 60).toAlignedRect())

    def _on_position(self, pos: float, dur) -> None:  # noqa: ANN001
        if not self.isVisible():
            return
        frac = self.seek.fraction if self.seek.dragging else (pos / dur if dur else 0)
        if not self.seek.dragging:
            self.seek.set_fraction(frac)
        for lab, text in ((self.l_pos, fmt_time((dur or 0) * frac if self.seek.dragging else pos)),
                          (self.l_dur, fmt_time(dur) if dur else "--:--")):
            if lab.text() != text:
                lab.setText(text)

    def _on_now(self, track: Track | None) -> None:
        if not self.isVisible():
            return
        if track is not None and self._track is not None and track.key == self._track.key:
            return
        self._track = track
        self._img = None
        self._cover_px = None
        self._load_cover()
        self._kick()
        self.update()

    def _load_cover(self) -> None:
        t = self._track
        if t is not None and self.isVisible() and (img := covers().image(t, big=True)) is not None:
            self._set_image(img)

    def _cover_ready(self) -> None:
        if self._img is None and self._track is not None and self.isVisible():
            self._load_cover()

    # ------------------------------------------------------------ colores de la portada
    def _toggle_tint(self) -> None:
        if self.settings is not None:
            self.settings.home_tint = not self.settings.home_tint
            self.settings.save()
        self._apply_tint()
        self._on_state()

    def _apply_tint(self) -> None:
        """Tiñe la app si el botón está activo y la pantalla se ve; si no, la deja como estaba."""
        want = bool(self.settings and self.settings.home_tint) and self.isVisible() and self._colors is not None
        if want:
            self._tinted = True
            self.tint_changed.emit(self._colors)
        elif self._tinted:
            self._tinted = False
            self.tint_changed.emit(None)

    def _set_image(self, img: QImage) -> None:
        self._img = img
        self._colors = cover_colors(img)
        self._apply_tint()
        self._cover_px = None
        self.update()

    # ------------------------------------------------------------ espectro
    def _kick(self) -> None:
        """Arranca el temporizador solo si hay algo que animar y la pantalla se ve."""
        if not self.isVisible() or not self.win.fx.animations:
            self.timer.stop()
            if self._levels.any():
                self._levels[:] = 0
                self.update()
            return
        if (self._playing() or self._levels.any()) and not self.timer.isActive():
            self.timer.start()

    def _tick(self) -> None:
        playing = self._playing()
        eng = self.player.engine
        if not self.win.is_exposed():
            self.timer.setInterval(1000)  # tapada o minimizada: no se dibuja para nadie
            return
        self.timer.setInterval(1000 // FPS)
        if playing and eng is not None:
            target = spectrum(eng.viz_samples(), int(getattr(eng, "samplerate", 48000) or 48000))
        else:
            target = np.zeros(BARS, dtype=np.float32)
        # subida rápida, caída suave
        self._levels = np.where(target > self._levels, self._levels + (target - self._levels) * 0.6,
                                self._levels * 0.82).astype(np.float32)
        if not playing and float(self._levels.max()) < 0.01:
            self._levels[:] = 0  # sin esto la caída nunca llega a 0 y el temporizador no para
            self.timer.stop()
        self.update(self._bars_rect().adjusted(0, -4, 0, 2).toAlignedRect())

    # ------------------------------------------------------------ geometría
    _BELOW = 100 + 58 + 84 + 38 + 62  # textos, progreso, controles, volumen y cápsula

    def _cover_size(self) -> float:
        return max(120.0, min(430.0, self.height() - self._BELOW - 92, self.width() - 120))

    def _cover_rect(self) -> QRectF:
        s = self._cover_size()
        top = max(34.0, (self.height() - s - self._BELOW - 34) / 2)
        return QRectF((self.width() - s) / 2, top, s, s)

    def _column(self) -> tuple[float, float]:
        w = min(max(self._cover_size(), 400.0), self.width() - 60.0)
        return (self.width() - w) / 2, w

    def _text_rect(self) -> QRectF:
        x, w = self._column()
        return QRectF(x, self._cover_rect().bottom() + 22, w, 78)

    def _bars_rect(self) -> QRectF:
        w = min(560.0, self.width() - 120.0)
        bottom = self.height() - 12.0
        h = min(34.0, bottom - (self.capsule.y() + self.capsule.height() + 10))
        return QRectF((self.width() - w) / 2, bottom - h, w, h) if h >= 12 else QRectF()

    def _layout(self) -> None:
        x, w = self._column()
        y = int(self._text_rect().bottom() + 8)
        self.seek.setGeometry(int(x) - 7, y, int(w) + 14, 26)
        self.l_pos.setGeometry(int(x), y + 25, 80, 16)
        self.l_dur.setGeometry(int(x + w) - 80, y + 25, 80, 16)
        cx, cy = self.width() // 2, y + 50 + 42
        self.b_play.move(cx - self.b_play.width() // 2, cy - self.b_play.height() // 2)
        for b, dx in ((self.b_prev, -96), (self.b_next, 96)):
            b.move(cx + dx - b.width() // 2, cy - b.height() // 2)
        vy = cy + 42 + 8
        self.b_vol.move(int(x) - 8, vy)  # el dibujo del altavoz, a ras de la columna
        self.l_vol.setGeometry(int(x + w) - 44, vy, 44, 34)
        self.vol.setGeometry(int(x) + 26, vy + 7, int(w) - 26 - 44, 20)
        self.capsule.adjustSize()
        self.capsule.move(cx - self.capsule.width() // 2, vy + 34 + 12)

    # ------------------------------------------------------------ Qt
    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        self._cover_px = None
        self._layout()
        super().resizeEvent(e)

    def showEvent(self, e) -> None:  # noqa: ANN001, N802
        super().showEvent(e)
        self._on_now(self.player.queue.current)
        self._load_cover()
        self._on_state()
        self._layout()
        eng = self.player.engine
        if eng is not None and eng.active:
            self._on_position(eng.position, eng.duration)

    def hideEvent(self, e) -> None:  # noqa: ANN001, N802
        # Fuera de la pantalla no se gasta nada: ni temporizador ni imágenes en memoria.
        # Y la app recupera sus colores: el tinte es solo para aquí.
        self.timer.stop()
        if self._tinted:
            self._tinted = False
            self.tint_changed.emit(None)
        self._cover_px = self._img = self._track = None
        super().hideEvent(e)

    def teardown(self) -> None:
        self.timer.stop()
        for sig, slot in self._conns:
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        try:
            covers().ready.disconnect(self._cover_ready)
        except (RuntimeError, TypeError):
            pass

    def mouseMoveEvent(self, e) -> None:  # noqa: ANN001, N802
        on = self._chip is not None and self._chip.contains(e.position()) \
            and self.player.context_for(self._track) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        ctx = self.player.context_for(self._track)
        if ctx is not None and ctx.sel and self._chip is not None and self._chip.contains(e.position()):
            self.open_context.emit(ctx.sel)

    # ------------------------------------------------------------ dibujo
    def _cover_pixmap(self, size: int) -> QPixmap:
        ratio = max(1.0, self.devicePixelRatioF())
        if self._cover_px is None or self._cover_px.width() != int(size * ratio):
            px = QPixmap(int(size * ratio), int(size * ratio))
            px.setDevicePixelRatio(ratio)
            px.fill(Qt.GlobalColor.transparent)
            p = QPainter(px)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(0, 0, size, size)
            t = self._track
            if self._img is not None:
                path = QPainterPath()
                path.addRoundedRect(rect, 32, 32)
                p.setClipPath(path)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(rect, self._img)
            elif t is None:
                logo.paint(p, rect, self.win.shell.palette_key, 32)
            else:
                ctx = self.player.context_for(t)
                sources = mosaic_sources(ctx.thumb, ctx.tracks) if ctx else [t]
                paint_cover(p, rect, sources, 32, f"{t.artist}|{t.album or t.title}", big=True)
            p.end()
            self._cover_px = px
        return self._cover_px

    def paintEvent(self, e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QRectF(e.rect())
        c = self._cover_rect()
        if clip.intersects(c.adjusted(-40, -40, 40, 60)):
            self._paint_cover(p, c)
        if clip.intersects(self._text_rect()):
            self._paint_texts(p, self._track)
        if clip.intersects(self._bars_rect()):
            self._paint_bars(p)
        p.end()

    def _paint_cover(self, p: QPainter, c: QRectF) -> None:
        p.save()
        p.translate(c.center())
        p.scale(self._size, self._size)
        p.translate(-c.center())
        sh = _shadow_pixmap(int(c.width()), int(c.height()), 32, 110 if self.t.dark else 60)
        p.drawPixmap(c.adjusted(-30, -18, 30, 44), sh, QRectF(sh.rect()))
        p.drawPixmap(c, self._cover_pixmap(int(c.width())), QRectF(self._cover_pixmap(int(c.width())).rect()))
        p.restore()

    def _paint_texts(self, p: QPainter, track: Track | None) -> None:
        t = self.t
        tr = self._text_rect()
        title_font = scaled(self.font(), 1.85)
        title_font.setWeight(QFont.Weight.ExtraBold)
        sub_font = scaled(self.font(), 1.2)
        small = scaled(self.font(), 0.9)
        fm_t, fm_s, fm_c = QFontMetrics(title_font), QFontMetrics(sub_font), QFontMetrics(small)
        title = track.title if track else "Nada sonando"
        artist = track.display_artist if track else "Busca algo para empezar"

        # de dónde suena, a la derecha (playlist, álbum…): se puede pulsar
        self._chip = None
        ctx = self.player.context_for(track)
        label = None
        if ctx is not None:
            label = ctx.name
        elif track is not None and track.album:
            label = track.album
        y = tr.top() + fm_t.height() + 6
        chip_w = 0.0
        if label:
            text = fm_c.elidedText(label, Qt.TextElideMode.ElideRight, int(tr.width() * 0.42))
            chip_w = fm_c.horizontalAdvance(text) + 44
            chip = QRectF(tr.right() - chip_w, y - 2, chip_w, 28)
            p.setBrush(t.frost(1.2))
            p.setPen(QPen(t.hairline(), 1))
            p.drawRoundedRect(chip, 14, 14)
            mini = QRectF(chip.left() + 5, chip.top() + 4, 20, 20)
            paint_cover(p, mini, mosaic_sources(ctx.thumb, ctx.tracks) if ctx is not None else [track], 7, label)
            p.setFont(small)
            p.setPen(QColor(t.text))
            p.drawText(chip.adjusted(31, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter, text)
            self._chip = chip
        p.setFont(title_font)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(tr.left(), tr.top(), tr.width(), fm_t.height()), Qt.AlignmentFlag.AlignLeft,
                   fm_t.elidedText(title, Qt.TextElideMode.ElideRight, int(tr.width())))
        p.setFont(sub_font)
        p.setPen(QColor(t.muted))
        aw = int(tr.width() - chip_w - 12)
        p.drawText(QRectF(tr.left(), y, aw, fm_s.height()), Qt.AlignmentFlag.AlignLeft,
                   fm_s.elidedText(artist, Qt.TextElideMode.ElideRight, aw))

    def _paint_bars(self, p: QPainter) -> None:
        """Una sola línea fina en espejo (graves en el centro), con los colores de la portada."""
        levels = self._levels
        br = self._bars_rect()
        if br.isEmpty() or not levels.any():
            return
        c1, c2 = self._colors or (QColor(self.t.accent), QColor(self.t.accent2))
        vals = np.concatenate((levels[::-1], levels))
        vals = np.convolve(vals, (0.25, 0.5, 0.25), mode="same")
        xs = np.linspace(br.left(), br.right(), len(vals))
        ys = br.bottom() - vals * br.height()
        line = QPainterPath(QPointF(xs[0], ys[0]))
        for x, y in zip(xs[1:], ys[1:]):
            line.lineTo(QPointF(x, y))
        g = QLinearGradient(br.left(), 0, br.right(), 0)
        for pos, col, a in ((0.0, c2, 0), (0.22, c2, 190), (0.5, c1, 235), (0.78, c2, 190), (1.0, c2, 0)):
            h, s, v, _ = QColor(col).getHsvF()
            c = QColor.fromHsvF(max(h, 0), s, max(v, 0.78) if self.t.dark else min(v, 0.6))
            c.setAlpha(a)
            g.setColorAt(pos, c)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(g, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(line)
