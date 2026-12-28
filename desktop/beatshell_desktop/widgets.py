"""Piezas de la interfaz: listas de canciones, portada, barra de progreso, avisos."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (
    QAbstractListModel,
    QEasingCurve,
    QModelIndex,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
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
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListView,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from BeatShell import art
from BeatShell.models import Track, fmt_time

from . import icons, workers
from .look import LOOK
from .style import Theme

ROW_H = 62


def scaled(font: QFont, factor: float) -> QFont:
    """Copia de la fuente a otro tamaño (vale tanto si va en puntos como en píxeles)."""
    f = QFont(font)
    if f.pixelSize() > 0:
        f.setPixelSize(max(1, round(f.pixelSize() * factor)))
    elif f.pointSizeF() > 0:
        f.setPointSizeF(f.pointSizeF() * factor)
    return f


# ====================================================================== modelo
class TrackModel(QAbstractListModel):
    """Las canciones, con filas vacías antes (`top`: donde va la cabecera de la página) y después
    (`bottom`: para que la última se pueda subir por encima del reproductor flotante).

    Fuera de aquí y de `TrackList`, una «fila» es siempre el número de canción.
    """

    def __init__(self, numbered: bool = True) -> None:
        super().__init__()
        self.top, self.bottom = 0, 2
        self.tracks: list[Track] = []
        self.numbered = numbered
        self.playing_key: str | None = None
        self.playing_uid: str | None = None  # en la cola se marca la entrada exacta
        self.liked: Callable[[Track], bool] | None = None      # ¿lleva el corazón?
        self.only_here: Callable[[Track], bool] | None = None  # en una sincronizada con Spotify, ¿la has añadido tú?

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else self.top + len(self.tracks) + self.bottom

    def number(self, index: QModelIndex) -> int:
        """Número de canción de una fila de la lista, o -1 si es un hueco."""
        n = index.row() - self.top
        return n if index.isValid() and 0 <= n < len(self.tracks) else -1

    def flags(self, index: QModelIndex):  # noqa: ANN201
        if self.number(index) < 0:
            return Qt.ItemFlag.NoItemFlags
        return super().flags(index)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: ANN201
        n = self.number(index)
        if n < 0:
            return None
        t = self.tracks[n]
        if role == Qt.ItemDataRole.DisplayRole:
            return t.title
        if role == Qt.ItemDataRole.UserRole:
            return t
        if role == Qt.ItemDataRole.ToolTipRole:
            return (f"{t.title}\n{t.display_artist}" + (f"\n{t.album}" if t.album else "")
                    + ("\nSolo en BeatShell: en la playlist de Spotify no está" if self.only_here and self.only_here(t) else ""))
        return None

    def set_top(self, rows: int) -> None:
        if rows != self.top:
            self.beginResetModel()
            self.top = rows
            self.endResetModel()

    def set_tracks(self, tracks: list[Track]) -> None:
        self.beginResetModel()
        self.tracks = list(tracks)
        self.endResetModel()

    def set_playing(self, key: str | None, uid: str | None = None) -> None:
        if (key, uid) == (self.playing_key, self.playing_uid):
            return
        self.playing_key, self.playing_uid = key, uid
        if self.tracks:
            self.dataChanged.emit(self.index(self.top), self.index(self.top + len(self.tracks) - 1))

    def is_playing(self, row: int) -> bool:
        t = self.tracks[row]
        if self.playing_uid is not None:
            return t.uid == self.playing_uid
        return self.playing_key is not None and t.key == self.playing_key


# ====================================================================== portadas en listas
class CoverCache(QObject):
    """Portadas recortadas a cuadrado, cargadas en segundo plano, para pintarlas en listas.

    `image()` devuelve None mientras carga; al llegar se emite `ready` y las listas se repintan.
    """

    ready = Signal()
    SMALL, BIG = 112, 480

    def __init__(self) -> None:
        super().__init__()
        self._img: dict[tuple[str, int], QImage | None] = {}
        self._sprites: dict[str, QImage] = {}
        self._pending: set[tuple[str, int]] = set()
        self._emit = QTimer(self)
        self._emit.setSingleShot(True)
        self._emit.setInterval(60)  # muchas portadas a la vez → un único repintado
        self._emit.timeout.connect(self.ready.emit)

    def image(self, track: Track, big: bool = False) -> QImage | None:
        size = self.BIG if big else self.SMALL
        key = (f"{track.key}|{track.thumb}", size)
        if key in self._img:
            return self._img[key]
        if key not in self._pending:
            self._pending.add(key)
            workers.run(art.cover_bytes, track, done=lambda d, k=key: self._got(k, d))
        return None

    def _got(self, key: tuple[str, int], data: bytes | None) -> None:
        self._pending.discard(key)
        img = QImage.fromData(data) if data else QImage()
        if img.isNull():
            self._img[key] = None
        else:
            side = min(img.width(), img.height())
            img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
            self._img[key] = img.scaled(key[1], key[1], Qt.AspectRatioMode.IgnoreAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
        self._emit.start()

    def sprite(self, seed: str) -> QImage:
        if seed not in self._sprites:
            self._sprites[seed] = sprite_image(seed)
        return self._sprites[seed]


_covers: CoverCache | None = None


def covers() -> CoverCache:
    global _covers
    if _covers is None:
        _covers = CoverCache()
    return _covers


def _thumb_track(url: str) -> Track:
    """Una imagen suelta (portada de playlist) como si fuera una canción, para la caché."""
    return Track(title="", url=url, thumb=url)


def mosaic_sources(thumb: str | None, tracks: list[Track]) -> list[Track]:
    """Como en Spotify: la portada propia, o un mosaico con las 4 primeras portadas distintas."""
    if thumb:
        return [_thumb_track(thumb)]
    seen, out = set(), []
    for t in tracks:
        k = t.thumb or (t.album and f"{t.artist}|{t.album}") or None
        if t.thumb or t.path:
            if k in seen:
                continue
            seen.add(k)
            out.append(t)
        if len(out) == 4:
            break
    return out if len(out) >= 4 else out[:1]


def paint_cover(p: QPainter, rect: QRectF, sources: list[Track], radius: float, seed: str,
                big: bool = False, round_: bool = False) -> None:
    """Pinta una portada (o un mosaico 2×2) recortada con esquinas redondeadas."""
    cache = covers()
    path = QPainterPath()
    if round_:
        path.addEllipse(rect)
    else:
        path.addRoundedRect(rect, radius, radius)
    p.save()
    p.setClipPath(path)

    def draw(cell: QRectF, img: QImage | None, sprite_seed: str) -> None:
        # las fotos se suavizan; el pixel-art de reserva, no
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, img is not None)
        p.drawImage(cell, img if img is not None else cache.sprite(sprite_seed))

    if len(sources) >= 4:
        w, h = rect.width() / 2, rect.height() / 2
        cells = [QRectF(rect.left() + (i % 2) * w, rect.top() + (i // 2) * h, w, h) for i in range(4)]
        for cell, t in zip(cells, sources):
            draw(cell, cache.image(t, big), f"{t.artist}|{t.album or t.title}")
    else:
        draw(rect, cache.image(sources[0], big) if sources else None, seed)
    p.restore()


ROLE_SUB = Qt.ItemDataRole.UserRole + 1   # «Playlist · autor»
ROLE_MARK = Qt.ItemDataRole.UserRole + 3  # sincronizada con Spotify: "" no | "sync" | "news" con cambios
ROLE_ART = Qt.ItemDataRole.UserRole + 2   # (fuentes de portada, semilla, icono de mosaico, redonda)


def paint_tile(p: QPainter, rect: QRectF, th: Theme, icon_name: str, radius: float,
               gradient: bool) -> None:
    """Cuadro con icono para lo que no tiene portada («Todas las canciones», carpetas)."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    fill = QColor(th.accent)
    fill.setAlphaF(0.22 if gradient else 0.13)
    p.setBrush(fill)
    p.drawRoundedRect(rect, radius, radius)
    isz = int(rect.width() * 0.42)
    px = icons.pixmap(icon_name, th.accent, isz)
    p.drawPixmap(QRectF(rect.center().x() - isz / 2, rect.center().y() - isz / 2, isz, isz),
                 px, QRectF(px.rect()))
    p.restore()


class CollectionDelegate(QStyledItemDelegate):
    """Filas de «Tu biblioteca» como en Spotify: portada, nombre y tipo · autor."""

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = theme

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(180, 62)

    def paint(self, p: QPainter, opt: QStyleOptionViewItem, index: QModelIndex) -> None:
        th = self.t
        r = QRectF(opt.rect).adjusted(0, 1, 0, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        if selected or opt.state & QStyle.StateFlag.State_MouseOver:
            p.setPen(QPen(th.hairline(), 1) if selected else Qt.PenStyle.NoPen)
            p.setBrush(th.frost(1.5 if selected else 0.9))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), LOOK.row_r, LOOK.row_r)
        sources, seed, tile, round_ = index.data(ROLE_ART) or ([], "", "list", False)
        cs = 46.0
        cover = QRectF(r.left() + 7, r.top() + (r.height() - cs) / 2, cs, cs)
        if tile:
            paint_tile(p, cover, th, tile, 12, gradient=tile in ("note", "heart-on"))
        else:
            paint_cover(p, cover, sources, 12, seed, round_=round_)
        x = int(cover.right()) + 11
        mark = index.data(ROLE_MARK)
        w = int(r.right()) - x - (30 if mark else 6)
        base = QFont(opt.font)
        name = QFont(base)
        name.setWeight(QFont.Weight.DemiBold)
        small = scaled(base, 0.88)
        fm_n, fm_s = QFontMetrics(name), QFontMetrics(small)
        mid = int(r.top() + r.height() / 2)
        p.setFont(name)
        p.setPen(QColor(th.text))
        p.drawText(QRect(x, mid - fm_n.height() - 1, w, fm_n.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                   fm_n.elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "",
                                   Qt.TextElideMode.ElideRight, w))
        p.setFont(small)
        p.setPen(QColor(th.muted))
        p.drawText(QRect(x, mid + 2, w, fm_s.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                   fm_s.elidedText(index.data(ROLE_SUB) or "", Qt.TextElideMode.ElideRight, w))
        if mark:
            p.drawPixmap(QPointF(r.right() - 24, r.center().y() - 7.5),
                         icons.pixmap("sync", th.accent if mark == "news" else th.faint, 15))
        p.restore()


class HeroCover(QWidget):
    """Portada grande de la cabecera de una playlist (con mosaico si no tiene propia).

    Si es editable, al pulsarla se emite `clicked` (cambiar la foto) y al pasar por encima se
    insinúa con un velo y un lápiz."""

    clicked = Signal()

    def __init__(self, theme: Theme, size: int = 192) -> None:
        super().__init__()
        self.editable = False
        self._hover = False
        self.setMouseTracking(True)
        self.t = theme
        self.setFixedSize(size, size)
        self._sources: list[Track] = []
        self._seed = ""
        self._tile: str | None = None
        self._round = False
        covers().ready.connect(self.update)

    def set_art(self, sources: list[Track], seed: str, tile: str | None = None,
                round_: bool = False, editable: bool = False) -> None:
        self._sources, self._seed, self._tile, self._round = sources, seed, tile, round_
        self.editable = editable
        self.setCursor(Qt.CursorShape.PointingHandCursor if editable else Qt.CursorShape.ArrowCursor)
        self.setToolTip("Cambiar foto" if editable else "")
        self.update()

    def enterEvent(self, e) -> None:  # noqa: ANN001, N802
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:  # noqa: ANN001, N802
        self._hover = False
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if self.editable and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._tile:
            paint_tile(p, rect, self.t, self._tile, 28, gradient=self._tile in ("note", "heart-on"))
        else:
            paint_cover(p, rect, self._sources, 28, self._seed, big=True, round_=self._round)
        if self.editable and self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(rect, 28, 28)
            px = icons.pixmap("edit", "#ffffff", 36)
            p.drawPixmap(QRectF(rect.center().x() - 18, rect.center().y() - 26, 36, 36), px, QRectF(px.rect()))
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(rect.left(), rect.center().y() + 16, rect.width(), 22),
                       Qt.AlignmentFlag.AlignCenter, "Cambiar foto")
        p.end()


class TrackDelegate(QStyledItemDelegate):
    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = theme
        self.anim_phase = 0

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(200, ROW_H)

    def paint(self, p: QPainter, opt: QStyleOptionViewItem, index: QModelIndex) -> None:
        model: TrackModel = index.model()  # type: ignore[assignment]
        t: Track = index.data(Qt.ItemDataRole.UserRole)
        if t is None:
            return
        th = self.t
        r = opt.rect.adjusted(0, 1, -10, -1)
        n = model.number(index)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        playing = model.is_playing(n)
        if selected or hover or playing:
            p.setPen(QPen(th.hairline(), 1) if selected or playing else Qt.PenStyle.NoPen)
            p.setBrush(th.frost(1.7 if selected else 1.0))
            p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), LOOK.row_r + 2, LOOK.row_r + 2)

        base = QFont(opt.font)
        small = scaled(base, 0.92)
        lead = r.left() + 10
        if model.numbered:
            p.setFont(small)
            p.setPen(QColor(th.faint))
            p.drawText(QRect(r.left() + 6, r.top(), 34, r.height()), Qt.AlignmentFlag.AlignCenter, str(n + 1))
            lead = r.left() + 44

        right = r.right() - 16
        dur_w = 52
        p.setFont(small)
        p.setPen(QColor(th.faint))
        if t.duration:
            p.drawText(QRect(right - dur_w, r.top(), dur_w, r.height()),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, fmt_time(t.duration))
        right -= dur_w + 16
        if model.liked:
            if model.liked(t):
                p.drawPixmap(QPointF(right - 8, r.top() + (r.height() - 15) / 2), icons.pixmap("heart-on", th.accent, 15))
            right -= 22  # siempre, para que los álbumes queden alineados

        # la portada; la que suena lleva encima las barritas, como en el móvil
        cs = 46
        cover = QRectF(lead, r.top() + (r.height() - cs) / 2, cs, cs)
        paint_cover(p, cover, [t], 12, f"{t.artist}|{t.album or t.title}")
        if playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(cover, 12, 12)
            self._draw_bars(p, cover.toRect(), QColor(th.on_cover))
        x = int(cover.right()) + 14
        avail = right - x
        album_w = int(avail * 0.34) if avail > 520 and t.album else 0
        text_w = avail - album_w - (16 if album_w else 0)

        bold = QFont(base)
        bold.setWeight(QFont.Weight.DemiBold)
        fm_b, fm_s = QFontMetrics(bold), QFontMetrics(small)
        mid = r.top() + r.height() // 2
        p.setFont(bold)
        p.setPen(QColor(th.accent if playing else th.text))
        p.drawText(QRect(x, mid - fm_b.height() - 1, text_w, fm_b.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                   fm_b.elidedText(t.title, Qt.TextElideMode.ElideRight, text_w))
        p.setFont(small)
        p.setPen(QColor(th.muted))
        sub, gap = t.display_artist, 0
        if model.only_here and model.only_here(t):
            p.drawPixmap(QPointF(x, mid + 2 + (fm_s.height() - 15) / 2), icons.pixmap("cloud-off", th.accent, 15))
            gap = 21
        p.drawText(QRect(x + gap, mid + 2, text_w - gap, fm_s.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                   fm_s.elidedText(sub, Qt.TextElideMode.ElideRight, text_w - gap))
        if album_w:
            p.drawText(QRect(right - album_w, r.top(), album_w, r.height()),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm_s.elidedText(t.album, Qt.TextElideMode.ElideRight, album_w))
        p.restore()

    def _draw_bars(self, p: QPainter, rect: QRect, color: QColor) -> None:
        heights = ((0.45, 0.9, 0.6), (0.8, 0.5, 0.95), (0.6, 0.75, 0.4), (0.9, 0.55, 0.7))
        h = heights[self.anim_phase % len(heights)]
        w, gap, maxh = 3, 2, 14
        x0 = rect.center().x() - (3 * w + 2 * gap) // 2
        bottom = rect.center().y() + maxh // 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        for i, frac in enumerate(h):
            bh = max(3, int(maxh * frac))
            p.drawRoundedRect(QRectF(x0 + i * (w + gap), bottom - bh, w, bh), 1.2, 1.2)


class TrackList(QListView):
    play_row = Signal(int)
    menu = Signal(list, QPoint)  # filas seleccionadas, posición global
    delete_rows = Signal(list)

    def __init__(self, theme: Theme, numbered: bool = True, empty: str = "") -> None:
        super().__init__()
        self.model_ = TrackModel(numbered)
        self.setModel(self.model_)
        self.delegate = TrackDelegate(theme, self)
        self.setItemDelegate(self.delegate)
        self.t = theme
        self.empty_text = empty
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context)
        self.doubleClicked.connect(lambda idx: self.model_.number(idx) >= 0 and self.play_row.emit(self.model_.number(idx)))
        self._anim = QTimer(self)
        self._anim.setInterval(260)
        self._anim.timeout.connect(self._animate)
        self.animate_playing = False
        self.header: QWidget | None = None  # cabecera de la página: se desplaza con las canciones
        self.verticalScrollBar().valueChanged.connect(self._place_header)
        self.setFrameShape(QListView.Shape.NoFrame)
        covers().ready.connect(self.viewport().update)

    # ---------------------------------------------------------------- cabecera
    def set_header(self, w: QWidget) -> None:
        self.header = w
        w.setParent(self.viewport())
        w.show()
        self.fit_header()

    def fit_header(self) -> None:
        """Reserva filas vacías para la cabecera (cada vez que cambia de alto)."""
        w = self.header
        if w is None:
            return
        if w.layout() is not None:
            w.layout().activate()  # con la página oculta, Qt no cuenta los botones que se acaban de mostrar
        width = self.viewport().width()
        h = w.heightForWidth(width) if w.hasHeightForWidth() else w.sizeHint().height()
        rows = max(1, -(-max(h, w.minimumSizeHint().height()) // ROW_H))
        if rows != self.model_.top:
            at = self.verticalScrollBar().value()
            self.model_.set_top(rows)
            self.verticalScrollBar().setValue(at)
        w.resize(width, rows * ROW_H)
        self._place_header()

    def _place_header(self, *_a) -> None:  # noqa: ANN002
        if self.header is not None:
            self.header.move(0, -self.verticalScrollBar().value())

    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        super().resizeEvent(e)
        self.fit_header()

    def select_first(self) -> None:
        if self.tracks:
            self.setCurrentIndex(self.model_.index(self.model_.top, 0))

    # ---------------------------------------------------------------- datos
    @property
    def tracks(self) -> list[Track]:
        return self.model_.tracks

    def set_tracks(self, tracks: list[Track], keep_scroll: bool = False) -> None:
        bar = self.verticalScrollBar().value()
        self.model_.set_tracks(tracks)
        if keep_scroll:
            self.verticalScrollBar().setValue(bar)
        else:
            self.scrollToTop()
        self._place_header()

    def set_playing(self, key: str | None, uid: str | None = None, animate: bool = False) -> None:
        self.model_.set_playing(key, uid)
        self.animate_playing = animate
        if animate and key and not self._anim.isActive():
            self._anim.start()
        elif not animate:
            self._anim.stop()
            self.viewport().update()

    def _animate(self) -> None:
        self.delegate.anim_phase += 1
        # Solo la fila que suena, y solo si se ve.
        m = self.model_
        for n in range(len(m.tracks)):
            if m.is_playing(n):
                rect = self.visualRect(m.index(m.top + n, 0))
                if rect.intersects(self.viewport().rect()):
                    self.viewport().update(rect)

    def selected_rows(self) -> list[int]:
        return sorted(n for i in self.selectionModel().selectedRows() if (n := self.model_.number(i)) >= 0)

    def selected_tracks(self) -> list[Track]:
        return [self.tracks[r] for r in self.selected_rows() if r < len(self.tracks)]

    # ---------------------------------------------------------------- eventos
    def _context(self, pos: QPoint) -> None:
        idx = self.indexAt(pos)
        if self.model_.number(idx) < 0:
            return
        if not self.selectionModel().isSelected(idx):
            self.setCurrentIndex(idx)
        self.menu.emit(self.selected_rows(), self.viewport().mapToGlobal(pos))

    def keyPressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.model_.number(self.currentIndex()) >= 0:
            self.play_row.emit(self.model_.number(self.currentIndex()))
            return
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selected_rows():
            self.delete_rows.emit(self.selected_rows())
            return
        super().keyPressEvent(e)

    def paintEvent(self, e) -> None:  # noqa: ANN001, N802
        super().paintEvent(e)
        if not self.tracks and self.empty_text:
            p = QPainter(self.viewport())
            p.setPen(QColor(self.t.muted))
            p.setFont(scaled(p.font(), 1.15))
            top = (self.header.height() if self.header else 0) - self.verticalScrollBar().value()
            p.drawText(self.viewport().rect().adjusted(40, top, -40, -110),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.empty_text)


# ====================================================================== portada
def _rounded(src: QPixmap | QImage, size: int, radius: float, ratio: float) -> QPixmap:
    px = QPixmap(int(size * ratio), int(size * ratio))
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, px.width(), px.height()), radius * ratio, radius * ratio)
    p.setClipPath(path)
    img = src if isinstance(src, QImage) else src.toImage()
    w, h = img.width(), img.height()
    side = min(w, h)
    crop = img.copy((w - side) // 2, (h - side) // 2, side, side)
    smooth = side > 64
    mode = Qt.TransformationMode.SmoothTransformation if smooth else Qt.TransformationMode.FastTransformation
    p.drawImage(QRect(0, 0, px.width(), px.height()),
                crop.scaled(px.width(), px.height(), Qt.AspectRatioMode.IgnoreAspectRatio, mode))
    p.end()
    px.setDevicePixelRatio(ratio)
    return px


def sprite_image(seed: str) -> QImage:
    """La portada pixel-art de BeatShell para canciones sin imagen."""
    px = art.sprite_cover(seed, 16)
    h, w = len(px), len(px[0]) if px else 0
    img = QImage(w, h, QImage.Format.Format_RGB32)
    for y, row in enumerate(px):
        for x, c in enumerate(row):
            r, g, b = c or (0, 0, 0)
            img.setPixel(x, y, (0xFF << 24) | (r << 16) | (g << 8) | b)
    return img


class Cover(QLabel):
    def __init__(self, size: int = 56, radius: float = 8) -> None:
        super().__init__()
        self._size, self._radius = size, radius
        self.setFixedSize(size, size)
        self._key: str | None = None

    def _ratio(self) -> float:
        return max(1.0, self.devicePixelRatioF())

    def set_track(self, track: Track | None) -> None:
        if track is None:
            self._key = None
            self.clear()
            return
        key = f"{track.key}|{track.thumb}"
        if key == self._key:
            return
        self._key = key
        seed = f"{track.artist}|{track.album or track.title}"
        self.setPixmap(_rounded(sprite_image(seed), self._size, self._radius, self._ratio()))

        def loaded(data: bytes | None) -> None:
            if self._key != key or not data:
                return
            img = QImage.fromData(data)
            if not img.isNull():
                self.setPixmap(_rounded(img, self._size, self._radius, self._ratio()))

        workers.run(art.cover_bytes, track, done=loaded)


# ====================================================================== progreso
class Bar(QWidget):
    """Barra de progreso o de volumen dibujada a mano.

    Fina y tranquila en reposo; al pasar el ratón engorda, aparece el tirador y el
    relleno se ilumina. Salta adonde haces clic, se arrastra sin pelear con el
    reproductor y, mientras carga, una luz recorre la pista.
    """

    seek = Signal(float)              # fracción elegida (al soltar; o en vivo si live=True)
    hover_changed = Signal(object)    # fracción bajo el ratón, o None al salir

    def __init__(self, theme: Theme, live: bool = False, gradient: bool = True,
                 wheel_step: float = 0.0) -> None:
        super().__init__()
        self.t = theme
        self.live = live
        self.gradient = gradient
        self.wheel_step = wheel_step
        self.setFixedHeight(20)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._frac = 0.0
        self._drag = False
        self._hover: float | None = None
        self._grow = 0.0  # 0 = reposo, 1 = ratón encima
        self._anim = QVariantAnimation(self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_grow)
        self._loading = False
        self._phase = 0.0
        self._shimmer = QTimer(self, interval=16)
        self._shimmer.timeout.connect(self._tick_shimmer)

    # ------------------------------------------------------------ API
    @property
    def dragging(self) -> bool:
        return self._drag

    @property
    def fraction(self) -> float:
        return self._frac

    def set_fraction(self, frac: float) -> None:
        frac = max(0.0, min(1.0, frac))
        if self._drag:
            return
        # Llega veinte veces por segundo: solo se repinta cuando avanza medio píxel.
        half = 2 * max(1, self.width())
        moved = round(frac * half) != round(self._frac * half)
        if moved or frac in (0.0, 1.0) and frac != self._frac:
            self._frac = frac
            self.update()

    def set_loading(self, on: bool) -> None:
        if on == self._loading:
            return
        self._loading = on
        if on:
            self._phase = 0.0
            self._shimmer.start()
        else:
            self._shimmer.stop()
        self.update()

    # ------------------------------------------------------------ animación
    def _set_grow(self, v) -> None:  # noqa: ANN001
        self._grow = float(v)
        self.update()

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._grow)
        self._anim.setEndValue(target)
        self._anim.start()

    def _tick_shimmer(self) -> None:
        self._phase = (self._phase + 0.012) % 1.4
        self.update()

    # ------------------------------------------------------------ geometría
    def _track(self) -> QRectF:
        pad = 7.0
        h = 5.0 + 3.0 * self._grow
        return QRectF(pad, (self.height() - h) / 2, max(1.0, self.width() - 2 * pad), h)

    def _frac_at(self, x: float) -> float:
        tr = self._track()
        return max(0.0, min(1.0, (x - tr.left()) / tr.width()))

    # ------------------------------------------------------------ ratón
    def enterEvent(self, e) -> None:  # noqa: ANN001, N802
        self._animate_to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: ANN001, N802
        self._hover = None
        self.hover_changed.emit(None)
        if not self._drag:
            self._animate_to(0.0)
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self._drag = True
        self._frac = self._frac_at(e.position().x())
        if self.live:
            self.seek.emit(self._frac)
        self.update()

    def mouseMoveEvent(self, e) -> None:  # noqa: ANN001, N802
        f = self._frac_at(e.position().x())
        self._hover = f
        self.hover_changed.emit(f)
        if self._drag:
            self._frac = f
            if self.live:
                self.seek.emit(f)
        self.update()

    def mouseReleaseEvent(self, e) -> None:  # noqa: ANN001, N802
        if not self._drag:
            return
        self._drag = False
        self.seek.emit(self._frac)
        if not self.underMouse():
            self._animate_to(0.0)
        self.update()

    def wheelEvent(self, e) -> None:  # noqa: ANN001, N802
        if not self.wheel_step:
            return super().wheelEvent(e)
        steps = e.angleDelta().y() / 120 or e.angleDelta().x() / 120
        if steps:
            self._frac = max(0.0, min(1.0, self._frac + steps * self.wheel_step))
            self.seek.emit(self._frac)
            self.update()
        e.accept()

    # ------------------------------------------------------------ dibujo
    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tr = self._track()
        r = tr.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        rail = QColor(t.text)
        rail.setAlphaF(0.17)
        p.setBrush(rail)
        p.drawRoundedRect(tr, r, r)

        if self._loading:
            # luz que recorre la pista
            w = tr.width() * 0.28
            x = tr.left() + (self._phase - 0.2) * tr.width()
            g = QLinearGradient(x, 0, x + w, 0)
            c = QColor(t.accent)
            c0 = QColor(c)
            c0.setAlpha(0)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.5, c)
            g.setColorAt(1.0, c0)
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(tr, r, r)
            p.setClipPath(clip)
            p.setBrush(g)
            p.drawRect(QRectF(x, tr.top(), w, tr.height()))
            p.restore()
            return

        fill_w = tr.width() * self._frac
        if fill_w > 0.5:
            fill = QRectF(tr.left(), tr.top(), max(fill_w, tr.height()), tr.height())
            # del color del texto en reposo y del acento al tocarla, como en el móvil
            c, a, k = QColor(t.text), QColor(t.accent), 1.0 if self._drag else self._grow
            brush = QColor(int(c.red() + (a.red() - c.red()) * k),
                           int(c.green() + (a.green() - c.green()) * k),
                           int(c.blue() + (a.blue() - c.blue()) * k))
            p.setBrush(brush)
            p.drawRoundedRect(fill, r, r)

        # marca fantasma bajo el ratón (dónde saltarías)
        if self._hover is not None and not self._drag and self.gradient:
            hx = tr.left() + tr.width() * self._hover
            ghost = QColor(t.text)
            ghost.setAlpha(60)
            p.setBrush(ghost)
            p.drawRoundedRect(QRectF(hx - 1, tr.top() - 2, 2, tr.height() + 4), 1, 1)

        # tirador
        k = 1.0 if self._drag else self._grow
        if k > 0.01:
            kx = tr.left() + fill_w
            cy = tr.center().y()
            rad = 4.0 + 2.5 * k
            shadow = QColor(0, 0, 0, int(70 * k))
            p.setBrush(shadow)
            p.drawEllipse(QPointF(kx, cy + 1), rad + 1.5, rad + 1.5)
            knob = QColor("#ffffff")
            knob.setAlphaF(k)
            p.setBrush(knob)
            p.drawEllipse(QPointF(kx, cy), rad, rad)


class PlayButton(QAbstractButton):
    """Botón redondo de reproducir/pausa con un leve crecimiento al pasar el ratón y un
    anillo que gira mientras carga."""

    def __init__(self, theme: Theme, size: int = 40) -> None:
        super().__init__()
        self.t = theme
        self.setFixedSize(size + 8, size + 8)
        self._d = size
        self._icon = "play"
        self._scale = 1.0
        self._loading = False
        self._angle = 0
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # solo con el teclado: al pulsar no roba el foco
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim = QVariantAnimation(self, duration=120, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_scale)
        self._spin = QTimer(self, interval=16)
        self._spin.timeout.connect(self._tick)
        self.pressed.connect(lambda: self._scale_to(0.92))
        self.released.connect(lambda: self._scale_to(1.06 if self.underMouse() else 1.0))

    def set_icon_name(self, name: str) -> None:
        if name != self._icon:
            self._icon = name
            self.update()

    def set_loading(self, on: bool) -> None:
        if on == self._loading:
            return
        self._loading = on
        self._spin.start() if on else self._spin.stop()
        self.update()

    def _tick(self) -> None:
        self._angle = (self._angle + 7) % 360
        self.update()

    def _set_scale(self, v) -> None:  # noqa: ANN001
        self._scale = float(v)
        self.update()

    def _scale_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._scale)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, e) -> None:  # noqa: ANN001, N802
        self._scale_to(1.06)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: ANN001, N802
        self._scale_to(1.0)
        super().leaveEvent(e)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._d + 8, self._d + 8)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        rad = self._d / 2 * self._scale
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.accent))
        p.drawEllipse(c, rad, rad)
        # brillo del canto
        g = QLinearGradient(c.x() - rad, c.y() - rad, c.x() + rad, c.y() + rad)
        g.setColorAt(0.0, QColor(255, 255, 255, 120))
        g.setColorAt(0.5, QColor(255, 255, 255, 10))
        g.setColorAt(1.0, QColor(255, 255, 255, 70))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(g, 1))
        p.drawEllipse(c, rad - 0.5, rad - 0.5)
        isz = int(self._d * 0.5)
        px = icons.pixmap(self._icon, t.accent_text, isz)
        p.drawPixmap(QPointF(c.x() - isz / 2, c.y() - isz / 2), px)
        if self._loading:
            pen = QPen(QColor(t.accent_text), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            ring = rad - 5
            p.drawArc(QRectF(c.x() - ring, c.y() - ring, 2 * ring, 2 * ring), -self._angle * 16, 100 * 16)


class NavButton(QAbstractButton):
    """Entrada del menú lateral. La elegida va sobre una gota de cristal, en el color de la paleta."""

    def __init__(self, theme: Theme, icon_name: str, text: str) -> None:
        super().__init__()
        self.t, self._icon = theme, icon_name
        self.setText(text)
        self.setCheckable(True)
        self.setFixedHeight(LOOK.nav_h)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # solo con el teclado: al pulsar no roba el foco
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(160, LOOK.nav_h)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, on = self.t, self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if on or self.underMouse() or self.hasFocus():
            p.setPen(QPen(t.hairline(), 1) if on else Qt.PenStyle.NoPen)
            p.setBrush(t.frost(1.8 if on else 0.9))
            p.drawRoundedRect(r, LOOK.nav_r, LOOK.nav_r)
        color = t.accent if on else t.text
        if on and LOOK.nav_mark:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.accent))
            p.drawRoundedRect(QRectF(1, self.height() / 2 - 9, 3, 18), 1.5, 1.5)
        p.drawPixmap(QPointF(15, (self.height() - 20) / 2), icons.pixmap(self._icon, color, 20))
        f = scaled(self.font(), 1.06)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(r.adjusted(46, 0, -12, 0), Qt.AlignmentFlag.AlignVCenter, self.text())


class Chip(QAbstractButton):
    """Píldora que se enciende (modos del buscador, filtros)."""

    def __init__(self, theme: Theme, icon_name: str, text: str) -> None:
        super().__init__()
        self.t, self._icon = theme, icon_name
        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # solo con el teclado: al pulsar no roba el foco
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(QFontMetrics(self._font()).horizontalAdvance(self.text()) + (58 if self._icon else 32), 34)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, on = self.t, self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(t.accent) if on or self.hasFocus() else t.hairline(), 1))
        p.setBrush(QColor(t.accent) if on else t.frost(1.8 if self.underMouse() else 1.0))
        p.drawRoundedRect(r, LOOK.control(r.height()), LOOK.control(r.height()))
        color = t.accent_text if on else t.text
        x = 15.0
        if self._icon:
            p.drawPixmap(QPointF(x, (self.height() - 16) / 2), icons.pixmap(self._icon, color, 16))
            x += 24
        p.setFont(self._font())
        p.setPen(QColor(color))
        p.drawText(r.adjusted(x, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, self.text())


class Pill(QAbstractButton):
    """Botón con icono, del alto de los demás. `on` lo tiñe con el acento; `compact` lo deja en el icono."""

    def __init__(self, theme: Theme, icon_name: str, text: str, tip: str = "") -> None:
        super().__init__()
        self.t, self._icon, self._on, self._compact, self._tip = theme, icon_name, False, False, tip
        self.setFixedHeight(42)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.set_state(False, text)

    def set_state(self, on: bool, text: str | None = None) -> None:
        self._on = on
        if text is not None:
            self.setText(text)
            self.setAccessibleName(text)
        self._fit()

    def set_compact(self, on: bool) -> None:
        if on != self._compact:
            self._compact = on
            self._fit()

    def full_width(self) -> int:
        return QFontMetrics(self._font()).horizontalAdvance(self.text()) + 60

    def _fit(self) -> None:
        self.setToolTip(self._tip or (self.text() if self._compact else ""))
        self.setFixedWidth(44 if self._compact else self.full_width())
        self.update()

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, p = self.t, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tint = QColor(t.accent)
        tint.setAlphaF(0.26 if self.underMouse() else 0.18)
        p.setPen(QPen(QColor(t.accent) if self.hasFocus() else t.hairline(), 1))
        p.setBrush(tint if self._on else t.frost(1.9 if self.underMouse() else 1.0))
        p.drawRoundedRect(r, LOOK.control(r.height()), LOOK.control(r.height()))
        color = t.accent if self._on else t.text
        x = (self.width() - 18) / 2 if self._compact else 17.0
        p.drawPixmap(QPointF(x, (self.height() - 18) / 2), icons.pixmap(self._icon, color, 18))
        if not self._compact:
            p.setFont(self._font())
            p.setPen(QColor(color))
            p.drawText(r.adjusted(x + 25, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text())


class Segments(QWidget):
    """Varias opciones en una misma cápsula, con una elegida. La marca se desliza de una a otra."""

    chosen = Signal(str)

    def __init__(self, theme: Theme, items: list[tuple[str, str]], current: str, name: str = "", height: int = 36) -> None:
        super().__init__()
        self.t, self.items, self.current = theme, items, current
        self._hover = -1
        self._pos = float(max(0, self._index()))
        self.setFixedHeight(height)
        self.setMinimumWidth(self._natural() if len(items) < 5 else 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(name)
        self._anim = QVariantAnimation(self, duration=160, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._moved)

    def _index(self) -> int:
        return next((i for i, (k, _l) in enumerate(self.items) if k == self.current), -1)

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def _natural(self) -> int:
        fm = QFontMetrics(self._font())
        return len(self.items) * (max(fm.horizontalAdvance(x) for _k, x in self.items) + 30) + 6

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._natural(), self.height())

    def _moved(self, v) -> None:  # noqa: ANN001
        self._pos = float(v)
        self.update()

    def set_current(self, key: str) -> None:
        if key == self.current:
            return
        self.current = key
        i = max(0, self._index())
        self._anim.stop()
        if self.isVisible():
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(float(i))
            self._anim.start()
        else:
            self._pos = float(i)
        self.update()

    def _choose(self, i: int) -> None:
        if 0 <= i < len(self.items) and self.items[i][0] != self.current:
            self.set_current(self.items[i][0])
            self.chosen.emit(self.current)

    def _cell(self) -> float:
        return (self.width() - 6) / len(self.items)

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._choose(min(len(self.items) - 1, max(0, int((e.position().x() - 3) // self._cell()))))

    def mouseMoveEvent(self, e) -> None:  # noqa: ANN001, N802
        i = int((e.position().x() - 3) // self._cell())
        if i != self._hover:
            self._hover = i
            self.update()

    def leaveEvent(self, e) -> None:  # noqa: ANN001, N802
        self._hover = -1
        self.update()
        super().leaveEvent(e)

    def keyPressEvent(self, e) -> None:  # noqa: ANN001, N802
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        if step and not e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            self._choose(self._index() + step)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, p = self.t, QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(t.accent) if self.hasFocus() else t.hairline(), 1))
        p.setBrush(t.frost())
        p.drawRoundedRect(r, LOOK.control(r.height()), LOOK.control(r.height()))
        w, inner = self._cell(), QRectF(3, 3, self.width() - 6, self.height() - 6)
        if self._index() >= 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.accent))
            rad = max(3.0, LOOK.control(r.height()) - 3)
            p.drawRoundedRect(QRectF(3 + self._pos * w, 3, w, inner.height()), rad, rad)
        p.setFont(self._font())
        for i, (_k, text) in enumerate(self.items):
            near = abs(i - self._pos) < 0.5 and self._index() >= 0
            p.setPen(QColor(t.accent_text if near else t.text if i == self._hover else t.muted))
            p.drawText(QRectF(3 + i * w, 3, w, inner.height()), Qt.AlignmentFlag.AlignCenter, text)


# ====================================================================== aviso
class Toast(QLabel):
    """Aviso en una píldora de cristal, encima del reproductor."""

    def __init__(self, parent: QWidget, theme: Theme, fx) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.t, self.fx = theme, fx
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setContentsMargins(22, 13, 22, 13)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._k, self._error, self._behind = 0.0, False, None
        self._anim = QVariantAnimation(self, duration=180, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._step)
        self._hide = QTimer(self, singleShot=True)
        self._hide.timeout.connect(lambda: self._to(0.0))
        self.bottom_margin = 122
        self.center_x: int | None = None
        self.hide()

    def show_message(self, text: str, error: bool = False) -> None:
        from .glass import snapshot

        self.setText(text)
        self._error = error
        fm = QFontMetrics(self._font())
        w = min(520, fm.horizontalAdvance(text) + 52)
        self.setFixedWidth(max(160, w))
        self.setFixedHeight(fm.boundingRect(QRect(0, 0, w - 44, 400), int(Qt.TextFlag.TextWordWrap), text).height() + 26)
        self.hide()
        self._place()
        self._behind = snapshot(self.parentWidget(), self.geometry()) if self.fx.glass else None
        self.show()
        self.raise_()
        self._to(1.0)
        self._hide.start(5200 if error or len(text) > 70 else 2800)

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def _place(self) -> None:
        par = self.parentWidget()
        if par is None:
            return
        cx = par.width() // 2 if self.center_x is None else self.center_x
        self.move(cx - self.width() // 2, par.height() - self.height() - self.bottom_margin + int((1 - self._k) * 12))

    def _to(self, k: float) -> None:
        self._anim.stop()
        if not self.fx.animations:
            self._step(k)
            return
        self._anim.setStartValue(self._k)
        self._anim.setEndValue(k)
        self._anim.start()

    def _step(self, v) -> None:  # noqa: ANN001
        self._k = float(v)
        self._place()
        self.update()
        if self._k <= 0.0:
            self.hide()

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        from .glass import paint_surface

        p = QPainter(self)
        p.setOpacity(self._k)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        paint_surface(p, r, min(LOOK.control(48), r.height() / 2), self.t, self.fx, self._behind, strong=True,
                      tint=QColor(self.t.error) if self._error else None, shadow=False)
        p.setFont(self._font())
        p.setPen(QColor(self.t.text if not self._error else ("#2a0610" if self.t.dark else "#ffffff")))
        p.drawText(self.rect().adjusted(22, 0, -22, 0),
                   int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap), self.text())


# ====================================================================== descargas
class DownloadModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.jobs: list = []
        self._rows: dict[str, int] = {}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else len(self.jobs)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: ANN201
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.UserRole:
            return self.jobs[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return self.jobs[index.row()].track.title
        return None

    def upsert(self, job) -> None:  # noqa: ANN001
        row = self._rows.get(job.id)
        if row is None:
            self.beginInsertRows(QModelIndex(), 0, 0)
            self.jobs.insert(0, job)
            self._rows = {j.id: i for i, j in enumerate(self.jobs)}
            self.endInsertRows()
        else:
            self.dataChanged.emit(self.index(row), self.index(row))

    def reset(self, jobs: list) -> None:
        self.beginResetModel()
        self.jobs = list(reversed(jobs))
        self._rows = {j.id: i for i, j in enumerate(self.jobs)}
        self.endResetModel()


class DownloadDelegate(QStyledItemDelegate):
    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.t = theme

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(200, 80)

    def paint(self, p: QPainter, opt: QStyleOptionViewItem, index: QModelIndex) -> None:
        job = index.data(Qt.ItemDataRole.UserRole)
        if job is None:
            return
        th = self.t
        r = opt.rect.adjusted(0, 3, -10, -3)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(th.hairline(), 1))
        p.setBrush(th.frost(1.5 if opt.state & QStyle.StateFlag.State_MouseOver else 1.0))
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), LOOK.card_r, LOOK.card_r)
        t = job.track
        paint_cover(p, QRectF(r.left() + 10, r.top() + (r.height() - 48) / 2, 48, 48), [t], 12, f"{t.artist}|{t.title}")
        failed = job.status == "error"
        done = job.finished and not failed
        base = QFont(opt.font)
        bold = QFont(base)
        bold.setWeight(QFont.Weight.DemiBold)
        small = scaled(base, 0.92)
        x, w = r.left() + 72, r.width() - 92
        state_w = min(220, w // 3)
        name = f"{t.artist} - {t.title}" if t.artist else t.title
        fm = QFontMetrics(bold)
        p.setFont(bold)
        p.setPen(QColor(th.text))
        p.drawText(QRect(x, r.top() + 12, w - state_w, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   fm.elidedText(name, Qt.TextElideMode.ElideRight, w - state_w))
        p.setFont(small)
        p.setPen(QColor(th.error if failed else th.muted))
        state = job.error if failed else job.stage
        fs = QFontMetrics(small)
        p.drawText(QRect(x + w - state_w, r.top() + 12, state_w, fs.height()),
                   Qt.AlignmentFlag.AlignRight, fs.elidedText(state, Qt.TextElideMode.ElideRight, state_w))
        p.setPen(QColor(th.faint))
        p.drawText(QRect(x, r.top() + 14 + fm.height(), w, fs.height()), Qt.AlignmentFlag.AlignLeft,
                   job.group)
        # barra
        bar = QRectF(x, r.bottom() - 13, w, 4)
        p.setPen(Qt.PenStyle.NoPen)
        rail = QColor(th.text)
        rail.setAlphaF(0.14)
        p.setBrush(rail)
        p.drawRoundedRect(bar, 2, 2)
        frac = 1.0 if job.finished else max(0.0, min(1.0, job.progress))
        p.setBrush(QColor(th.error if failed else (th.muted if done else th.accent)))
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * frac, bar.height()), 2, 2)
        p.restore()


# ====================================================================== ajustes
class Switch(QAbstractButton):
    """Interruptor sí/no con la bolita deslizándose."""

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.t = theme
        self.setCheckable(True)
        self.setFixedSize(40, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 0.0
        self._anim = QVariantAnimation(self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._moved)
        self.toggled.connect(self._animate)

    def _moved(self, v) -> None:  # noqa: ANN001
        self._pos = float(v)
        self.update()

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool) -> None:  # noqa: N802
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, 24)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(1, 2, self.width() - 2, self.height() - 4)
        off, on = QColor(_blend(t.bg, t.text, 0.26)), QColor(t.accent)
        k = self._pos
        col = QColor(int(off.red() + (on.red() - off.red()) * k),
                     int(off.green() + (on.green() - off.green()) * k),
                     int(off.blue() + (on.blue() - off.blue()) * k))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        r = track.height() / 2 - 3
        x = track.left() + 3 + r + (track.width() - 6 - 2 * r) * k
        p.setBrush(QColor(_blend("#ffffff", t.accent_text, k)))
        p.drawEllipse(QPointF(x, track.center().y()), r, r)


def _blend(a: str, b: str, k: float) -> str:
    from .style import _mix

    return _mix(a, b, k)


class PaletteCard(QAbstractButton):
    """Una paleta: el icono de la app en sus colores y su nombre."""

    def __init__(self, key: str, name: str, theme: Theme) -> None:
        super().__init__()
        self.key, self.name, self.t = key, name, theme
        self.setCheckable(True)
        self.setFixedSize(104, 112)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(f"Color {name}")

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        from . import logo

        t, on = self.t, self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        if on:
            c = QColor(t.accent)
            c.setAlphaF(0.17)
            p.setBrush(c)
            p.drawRoundedRect(r, LOOK.card_r, LOOK.card_r)
        elif self.underMouse() or self.hasFocus():
            p.setBrush(t.frost())
            p.drawRoundedRect(r, LOOK.card_r, LOOK.card_r)
        tile = QRectF((self.width() - 62) / 2, 10, 62, 62)
        logo.paint(p, tile, self.key, 17)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(t.accent) if on else t.hairline(), 2 if on else 1))
        p.drawRoundedRect(tile, 17, 17)
        f = scaled(self.font(), 1.0)
        f.setWeight(QFont.Weight.Bold if on else QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(t.accent if on else t.text))
        p.drawText(QRectF(0, tile.bottom() + 6, self.width(), 24), Qt.AlignmentFlag.AlignCenter, self.name)


class Elided(QLabel):
    """Texto de una línea que acaba en «…» si no cabe."""

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        r = self.contentsRect()
        p.drawText(r, int(self.alignment()), QFontMetrics(self.font()).elidedText(
            self.text(), Qt.TextElideMode.ElideRight, r.width()))


# ====================================================================== botones de cristal
class GlassButton(QAbstractButton):
    """Botón redondo de cristal que se hunde un poco al pulsarlo."""

    def __init__(self, theme: Theme, icon_name: str, tip: str, size: int = 56, icon_size: int = 26) -> None:
        super().__init__()
        self.t, self._icon, self._isz = theme, icon_name, icon_size
        self.setFixedSize(size + 6, size + 6)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # solo con el teclado: al pulsar no roba el foco
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._scale = 1.0
        self._anim = QVariantAnimation(self, duration=110, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_scale)
        self.pressed.connect(lambda: self._to(0.92))
        self.released.connect(lambda: self._to(1.0))

    def _set_scale(self, v) -> None:  # noqa: ANN001
        self._scale = float(v)
        self.update()

    def _to(self, k: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._scale)
        self._anim.setEndValue(k)
        self._anim.start()

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        from .glass import _rim

        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self._scale, self._scale)
        d = self.width() - 6
        r = QRectF(-d / 2, -d / 2, d, d)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.frost(2.0 if self.underMouse() else 1.15))
        p.drawEllipse(r)
        _rim(p, r, d / 2, t)
        if self.hasFocus():
            p.setPen(QPen(QColor(t.accent), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(r.adjusted(1, 1, -1, -1))
        p.drawPixmap(QPointF(-self._isz / 2, -self._isz / 2), icons.pixmap(self._icon, t.text, self._isz))


class Toggle(QAbstractButton):
    """Icono que se enciende con el acento (aleatorio, repetir, ecualizador, modo DJ…)."""

    def __init__(self, theme: Theme, icon_name: str, tip: str, w: int = 46, h: int = 38, icon_size: int = 20) -> None:
        super().__init__()
        self.t, self._icon, self._isz, self._on = theme, icon_name, icon_size, False
        self.setFixedSize(w, h)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # solo con el teclado: al pulsar no roba el foco
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_state(self, on: bool, icon_name: str | None = None, tip: str | None = None) -> None:
        if (on, icon_name or self._icon) != (self._on, self._icon):
            self._on, self._icon = on, icon_name or self._icon
            self.update()
        if tip is not None:
            self.setToolTip(tip)
            self.setAccessibleName(tip)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(t.accent), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        c = QColor(t.accent)
        c.setAlphaF(0.24)
        if self._on:
            p.setBrush(c)
        elif self.underMouse():
            p.setBrush(t.frost(1.7))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, LOOK.control(r.height()), LOOK.control(r.height()))
        color = t.accent if self._on else t.text
        p.setOpacity(1.0 if self._on or self.underMouse() else 0.82)
        p.drawPixmap(QPointF((self.width() - self._isz) / 2, (self.height() - self._isz) / 2),
                     icons.pixmap(self._icon, color, self._isz))


class Capsule(QWidget):
    """Varios botones dentro de una misma cápsula de cristal."""

    def __init__(self, theme: Theme, *buttons: QWidget) -> None:
        super().__init__()
        self.t = theme
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 5, 8, 5)
        h.setSpacing(4)
        for b in buttons:
            h.addWidget(b)
        self.adjustSize()

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        from .glass import _rim

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.t.frost(1.1))
        p.drawRoundedRect(r, LOOK.control(r.height()), LOOK.control(r.height()))
        _rim(p, r, LOOK.control(r.height()), self.t)
