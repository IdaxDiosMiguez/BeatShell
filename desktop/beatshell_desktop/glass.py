"""Cristal para la ventana: fondo ambiental, paneles que desenfocan y refractan, hojas y menús.

El mismo aspecto que la app de Android, pero sin GPU: todo se calcula a baja resolución con numpy y
se amplía suavizando (al estar desenfocado no se nota). Lo que no cambia se calcula una vez:

- El **fondo** (portada desenfocada y luces de la paleta) es una imagen de media resolución que se
  rehace al cambiar de canción, de paleta o de tamaño.
- Un **panel** que flota sobre una lista solo vuelve a mirar lo que tiene detrás cuando esa lista se
  repinta debajo de él. Quieto, no cuesta nada.
- Con «Bajo consumo» o «Reducir transparencia» los paneles son opacos y nada de esto se ejecuta.
"""

from __future__ import annotations

import functools
from typing import Callable

import numpy as np
from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QEventLoop,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget

from .look import LOOK
from .style import Theme


class Effects(QObject):
    """Cuánto se adorna la ventana. Lo cambian los Ajustes y el modo de bajo consumo."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.glass = True        # desenfoque y refracción (si no, superficies opacas)
        self.animations = True   # fundidos, barritas y espectro

    def set(self, glass: bool, animations: bool) -> None:
        if (glass, animations) != (self.glass, self.animations):
            self.glass, self.animations = glass, animations
            self.changed.emit()


# ====================================================================== imágenes ↔ numpy
def to_array(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    raw = np.frombuffer(img.constBits(), dtype=np.uint8, count=img.sizeInBytes())
    return raw.reshape(img.height(), img.bytesPerLine() // 4, 4)[:, : img.width(), :3].astype(np.float32)


def to_image(a: np.ndarray) -> QImage:
    h, w, _ = a.shape
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[..., :3] = np.clip(a, 0, 255)
    out[..., 3] = 255
    return QImage(out.tobytes(), w, h, w * 4, QImage.Format.Format_RGB32).copy()


def box_blur(a: np.ndarray, r: int, passes: int = 3) -> np.ndarray:
    """Desenfoque de caja repetido (≈ gaussiano), con los bordes extendidos."""
    for _ in range(passes):
        for axis in (0, 1):
            n = a.shape[axis]
            k = min(r, max(0, n - 1))
            if not k:
                continue
            pad = [(0, 0)] * 3
            pad[axis] = (k + 1, k)
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float32)
            hi = np.take(c, range(2 * k + 1, n + 2 * k + 1), axis=axis)
            lo = np.take(c, range(0, n), axis=axis)
            a = (hi - lo) / (2 * k + 1)
    return a


def saturate(a: np.ndarray, k: float) -> np.ndarray:
    grey = a @ np.array([0.072, 0.715, 0.213], dtype=np.float32)  # BGR
    return grey[..., None] + (a - grey[..., None]) * k


def soft_cover(img: QImage) -> QImage:
    """La portada muy desenfocada, pequeña: es la que da color al fondo."""
    side = min(img.width(), img.height())
    sq = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side).scaled(
        64, 64, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return to_image(saturate(box_blur(to_array(sq), 8), 1.25))


# ====================================================================== fondo ambiental
class Ambient(QObject):
    """El fondo de toda la ventana: la portada de lo que suena, desenfocada, con las luces de la paleta."""

    changed = Signal()

    def __init__(self, theme: Theme, fx: Effects) -> None:
        super().__init__()
        self.t = theme
        self.fx = fx
        self._soft: QImage | None = None
        self._key: str | None = None
        self._cache: dict[tuple, QPixmap] = {}
        self._old: QPixmap | None = None
        self._mix = 1.0
        self.vivid = False  # en «Sonando ahora» la portada se nota más
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=420,
                                       easingCurve=QEasingCurve.Type.InOutQuad)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self._done)
        self._size = (0, 0)

    def set_cover(self, key: str | None, img: QImage | None) -> None:
        if key == self._key and (img is None) == (self._soft is None):
            return
        self._key = key
        self._soft = soft_cover(img) if img is not None and not img.isNull() else None
        self._fade()

    def set_vivid(self, on: bool) -> None:
        if on != self.vivid:
            self._begin()
            self.vivid = on
            self._start()

    def retheme(self) -> None:
        self._cache.clear()
        self._old = None
        self.changed.emit()

    def _fade(self) -> None:
        self._begin()
        self._cache.clear()
        self._start()

    def _begin(self) -> None:
        self._old = self._cache.get((*self._size, self.vivid)) if self.fx.animations else None

    def _start(self) -> None:
        self._anim.stop()
        if self._old is None:
            self._mix = 1.0
            self.changed.emit()
            return
        self._mix = 0.0
        self._anim.start()

    def _step(self, v) -> None:  # noqa: ANN001
        self._mix = float(v)
        self.changed.emit()

    def _done(self) -> None:
        self._mix, self._old = 1.0, None
        self.changed.emit()

    def pixmap(self, w: int, h: int) -> QPixmap:
        """El fondo completo a media resolución (≈1 MB)."""
        key = (w, h, self.vivid)
        px = self._cache.get(key)
        if px is None:
            if len(self._cache) > 3:
                self._cache.clear()
            px = self._cache[key] = QPixmap.fromImage(self._render(max(2, w // 2), max(2, h // 2)))
        return px

    def _render(self, w: int, h: int) -> QImage:
        t = self.t
        img = QImage(w, h, QImage.Format.Format_RGB32)
        img.fill(QColor(t.bg))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._lights(p, w, h, 0.34 if t.dark else 0.30)
        if self._soft is not None:
            p.setOpacity(0.90 if self.vivid else 0.62)
            side = max(w, h)
            p.drawImage(QRectF((w - side) / 2, (h - side) / 2, side, side), self._soft)
            p.setOpacity(1.0)
            self._lights(p, w, h, 0.14 if self.vivid else 0.20)
        # velo del tema: el texto se lee sobre cualquier portada
        a, b = ((0.26, 0.62) if self.vivid else (0.42, 0.70)) if t.dark else \
            ((0.42, 0.66) if self.vivid else (0.55, 0.74))
        g = QLinearGradient(0, 0, 0, h)
        for pos, alpha in ((0.0, a), (1.0, b)):
            c = QColor(t.bg)
            c.setAlphaF(alpha)
            g.setColorAt(pos, c)
        p.fillRect(0, 0, w, h, g)
        p.end()
        # un poco de grano: sin él, los degradados oscuros hacen escalones
        arr = to_array(img)
        return to_image(arr + _grain(h, w) + 0.5)

    def _lights(self, p: QPainter, w: int, h: int, alpha: float) -> None:
        r = max(w, h) * 0.55
        for color, (x, y) in zip(self.t.lights, ((0.06, 0.02), (0.97, 0.55), (0.22, 1.0))):
            c = QColor(color)
            g = QRadialGradient(w * x, h * y, r)
            c.setAlphaF(alpha)
            g.setColorAt(0, c)
            c.setAlphaF(0)
            g.setColorAt(1, c)
            p.fillRect(0, 0, w, h, g)

    def paint(self, p: QPainter, clip: QRectF, w: int, h: int) -> None:
        """Pinta el trozo `clip` del fondo de una ventana de w×h."""
        self._size = (w, h)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        def draw(px: QPixmap) -> None:
            sx, sy = px.width() / max(1, w), px.height() / max(1, h)
            p.drawPixmap(clip, px, QRectF(clip.x() * sx, clip.y() * sy, clip.width() * sx, clip.height() * sy))

        draw(self.pixmap(w, h))
        if self._old is not None and self._mix < 1.0:
            p.setOpacity(1.0 - self._mix)
            draw(self._old)
            p.setOpacity(1.0)


@functools.lru_cache(maxsize=2)
def _grain(h: int, w: int) -> np.ndarray:
    return np.random.default_rng(7).uniform(-1.1, 1.1, (h, w, 1)).astype(np.float32)


class Backdrop(QWidget):
    """Raíz de la ventana: pinta el fondo y coloca encima las piezas flotantes."""

    resized = Signal()

    def __init__(self, ambient: Ambient) -> None:
        super().__init__()
        self.ambient = ambient
        self.panels: list[GlassPanel] = []
        self.sheet: Sheet | None = None  # la hoja abierta, si la hay
        ambient.changed.connect(self.update)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def paintEvent(self, e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        self.ambient.paint(p, QRectF(e.rect()), self.width(), self.height())
        p.end()

    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        super().resizeEvent(e)
        self.resized.emit()


# ====================================================================== cristal
SCALE = 4          # lo de detrás se mira a 1/4 de resolución
SHADOW = 18        # margen alrededor del panel para su sombra


@functools.lru_cache(maxsize=24)
def _lens(w: int, h: int, radius: float, band: float, strength: float) -> tuple[np.ndarray, np.ndarray]:
    """Para cada píxel del panel, de dónde coger el color: cerca del borde el cristal curva la luz."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    cx, cy = w / 2, h / 2
    qx, qy = np.abs(x - cx) - (cx - radius), np.abs(y - cy) - (cy - radius)
    ox, oy = np.maximum(qx, 0), np.maximum(qy, 0)
    dist = np.hypot(ox, oy) + np.minimum(np.maximum(qx, qy), 0) - radius  # <0 dentro
    k = np.clip(1 + dist / band, 0, 1)
    k = 1 - np.sqrt(np.clip(1 - k * k, 0, 1))  # perfil redondeado, como el canto de una lente
    nx = np.where(qx > 0, ox, np.where(qx > qy, 1.0, 0.0)) * np.sign(x - cx)
    ny = np.where(qy > 0, oy, np.where(qy >= qx, 1.0, 0.0)) * np.sign(y - cy)
    n = np.maximum(np.hypot(nx, ny), 1e-4)
    sx = np.clip(x - nx / n * k * strength, 0, w - 1).astype(np.intp)
    sy = np.clip(y - ny / n * k * strength, 0, h - 1).astype(np.intp)
    return sy, sx


@functools.lru_cache(maxsize=24)
def _shadow_pixmap(w: int, h: int, radius: int, alpha: int) -> QPixmap:
    """Sombra del panel, sin relleno debajo (el cristal es translúcido)."""
    s = 3
    img = QImage((w + 2 * SHADOW) // s + 1, (h + 2 * SHADOW) // s + 1, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(1 / s, 1 / s)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(6):  # anillos que se difuminan hacia fuera
        grow = 2 + i * 2.6
        p.setBrush(QColor(0, 0, 0, max(1, int(alpha * (1 - i / 6) / 4))))
        p.drawRoundedRect(QRectF(SHADOW - grow, SHADOW - grow + 4, w + 2 * grow, h + 2 * grow), radius + grow, radius + grow)
    p.end()
    return QPixmap.fromImage(img)


def paint_surface(p: QPainter, rect: QRectF, radius: float, t: Theme, fx: Effects, behind: QImage | None = None,
                  strong: bool = False, tint: QColor | None = None, shadow: bool = True) -> None:
    """Un panel de cristal: sombra, lo de detrás, tinte y el brillo del borde."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    if shadow:
        p.save()
        outside = QPainterPath()
        outside.addRect(rect.adjusted(-SHADOW, -SHADOW, SHADOW, SHADOW))
        p.setClipPath(outside.subtracted(path))
        px = _shadow_pixmap(int(rect.width()), int(rect.height()), int(radius), 74 if t.dark else 34)
        p.drawPixmap(rect.adjusted(-SHADOW, -SHADOW, SHADOW, SHADOW), px, QRectF(px.rect()))
        p.restore()
    p.setPen(Qt.PenStyle.NoPen)
    if not fx.glass:
        p.setBrush(QColor(tint if tint is not None else t.solid))
        p.drawPath(path)
        p.setPen(QPen(t.hairline(), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius - 0.5, radius - 0.5)
        return
    if behind is not None:
        p.save()
        p.setClipPath(path)
        p.drawImage(rect, behind)
        p.restore()
    if tint is not None:
        c = QColor(tint)
        c.setAlphaF(0.86)
        p.setBrush(c)
    else:
        p.setBrush(t.glass(strong))
    p.drawPath(path)
    _rim(p, rect, radius, t)


def _rim(p: QPainter, rect: QRectF, radius: float, t: Theme) -> None:
    """El canto: la luz entra por arriba a la izquierda y sale por abajo a la derecha."""
    inner = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if not t.dark:
        p.setPen(QPen(QColor(0, 0, 0, 16), 1))
        p.drawRoundedRect(inner, radius, radius)
    d = min(rect.width(), rect.height())
    g = QLinearGradient(rect.topLeft(), rect.topLeft() + QPointF(max(d * 1.6, rect.width() * 0.5), d * 1.6))
    hi, lo = (96, 22) if t.dark else (235, 120)
    g.setColorAt(0.0, QColor(255, 255, 255, hi))
    g.setColorAt(0.45, QColor(255, 255, 255, lo))
    g.setColorAt(1.0, QColor(255, 255, 255, int(hi * 0.6)))
    p.setPen(QPen(g, 1))
    p.drawRoundedRect(inner.adjusted(0.5, 0.5, -0.5, -0.5), radius - 1, radius - 1)


_sampling = False  # mientras se mira detrás de un panel, los repintados son nuestros


def look_behind(root: "Backdrop", content: QWidget | None, rect: QRect, radius: float, blur: int = 3) -> QImage:
    """Lo que hay detrás de `rect` (en coordenadas de la raíz), desenfocado, saturado y curvado en el canto."""
    global _sampling
    w, h = max(4, rect.width() // SCALE), max(4, rect.height() // SCALE)
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.scale(w / rect.width(), h / rect.height())
    p.translate(-rect.x(), -rect.y())
    root.ambient.paint(p, QRectF(rect), root.width(), root.height())
    if content is not None and content.isVisible():
        area = rect.intersected(QRect(content.pos(), content.size()))
        if not area.isEmpty():
            local = area.translated(-content.pos())
            _sampling = True
            try:
                content.render(p, area.topLeft(), QRegion(local), QWidget.RenderFlag.DrawChildren)
            finally:
                _sampling = False
    p.end()
    a = saturate(box_blur(to_array(img), blur, 2), 1.4)
    sy, sx = _lens(w, h, min(radius / SCALE, h / 2, w / 2), min(5.0, h / 2), 7.0)
    return to_image(a[sy, sx])


class GlassPanel(QWidget):
    """Panel flotante. Deja `SHADOW` píxeles alrededor para su sombra: el cristal es `panel_rect()`."""

    def __init__(self, root: Backdrop, theme: Theme, fx: Effects, radius: float = 28, strong: bool = False) -> None:
        super().__init__(root)
        self.root, self.t, self.fx = root, theme, fx
        self.radius, self.strong = radius, strong
        self.edge = False  # pegado al borde izquierdo de la ventana, de arriba abajo
        self.content: QWidget | None = None  # lo que se desliza por debajo
        self._behind: QImage | None = None
        self._refresh = QTimer(self, singleShot=True, interval=0)
        self._refresh.timeout.connect(self.refresh)
        self._watched: list[QWidget] = []
        root.panels.append(self)
        root.ambient.changed.connect(self._maybe)
        fx.changed.connect(self._maybe)
        self.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)

    def panel_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)

    def place(self, r: QRect) -> None:
        """Coloca el cristal (sin contar la sombra) en `r`."""
        self.setGeometry(r.adjusted(-SHADOW, -SHADOW, SHADOW, SHADOW))

    def watch(self, content: QWidget, *painters: QWidget) -> None:
        """Vuelve a mirar detrás cada vez que alguno de `painters` se repinta debajo del panel."""
        self.content = content
        for w in painters:
            w.installEventFilter(self)
            self._watched.append(w)

    def eventFilter(self, obj, e) -> bool:  # noqa: ANN001, N802
        if e.type() == QEvent.Type.Paint and not _sampling and self.fx.glass and not self._refresh.isActive():
            # Al repintarse un panel translúcido, Qt repinta también lo que tiene debajo. Esos repintados
            # caen enteros dentro de los paneles: si se les hiciera caso, sería un bucle sin fin.
            changed = e.region().translated(obj.mapTo(self.root, QPoint(0, 0)))
            for other in self.root.panels:
                if other.isVisible():
                    changed -= QRegion(other.geometry())
            # Lo que ha cambiado de verdad, ampliado un poco: ¿sigue por debajo de este panel?
            if any(QRect(r).adjusted(-2, -2, 2, 2).intersects(self.geometry()) for r in changed):
                self._refresh.start()
        return False

    def _maybe(self) -> None:
        if self.isVisible() and not self._refresh.isActive():
            self._refresh.start()

    def refresh(self) -> None:
        if self.content is None or not self.fx.glass:
            self._behind = None
        elif self.isVisible():
            r = self.panel_rect().toRect().translated(self.pos())
            self._behind = look_behind(self.root, self.content, r, self.radius)
        self.update()

    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        super().resizeEvent(e)
        self._maybe()

    def moveEvent(self, e) -> None:  # noqa: ANN001, N802
        super().moveEvent(e)
        self._maybe()

    def showEvent(self, e) -> None:  # noqa: ANN001, N802
        super().showEvent(e)
        self._maybe()

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        r = self.panel_rect()
        if self.edge:  # pegado a la ventana: sin sombra ni esquinas, solo el canto que da al contenido
            p.fillRect(r, self.t.glass(self.strong) if self.fx.glass else QColor(self.t.solid))
            p.fillRect(QRectF(r.right() - 1, r.top(), 1, r.height()), self.t.hairline())
            return
        paint_surface(p, r, min(self.radius, r.height() / 2), self.t, self.fx, self._behind, self.strong)
        p.end()


# ====================================================================== menús
class GlassMenu(QMenu):
    """Menú con esquinas redondeadas que desenfoca lo que tapa de la ventana."""

    def __init__(self, parent: QWidget, title: str = "") -> None:
        super().__init__(title, parent)
        win = parent.window()
        self.root: Backdrop | None = win.centralWidget() if hasattr(win, "centralWidget") else None
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._behind: QImage | None = None

    def addMenu(self, title: str) -> "GlassMenu":  # noqa: N802
        sub = GlassMenu(self.parentWidget(), title)
        super().addMenu(sub)
        return sub

    def showEvent(self, e) -> None:  # noqa: ANN001, N802
        self._behind = None
        root = self.root
        if root is not None and root.window().fx.glass:
            self._behind = snapshot(root, QRect(root.mapFromGlobal(self.pos()), self.size()))
        super().showEvent(e)

    def paintEvent(self, e) -> None:  # noqa: ANN001, N802
        root = self.root
        if root is not None:
            win = root.window()
            p = QPainter(self)
            r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            paint_surface(p, r, LOOK.menu_r, win.t, win.fx, self._behind, strong=True, shadow=False)
            p.end()
        super().paintEvent(e)


def snapshot(root: "Backdrop", rect: QRect, blur: int = 5) -> QImage:
    """La ventana bajo `rect`, muy desenfocada (para menús y hojas: no cambia mientras están abiertos)."""
    w, h = max(4, rect.width() // SCALE), max(4, rect.height() // SCALE)
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(root.ambient.t.bg))
    area = rect.intersected(root.rect())
    if not area.isEmpty():
        global _sampling
        p = QPainter(img)
        p.scale(w / rect.width(), h / rect.height())
        _sampling = True
        try:
            root.render(p, area.topLeft() - rect.topLeft(), QRegion(area))
        finally:
            _sampling = False
        p.end()
    return to_image(saturate(box_blur(to_array(img), blur, 3), 1.4))


# ====================================================================== hojas
class Sheet(QWidget):
    """Diálogo dentro de la ventana: la oscurece y pone encima una hoja de cristal.

    `run()` espera a que se cierre y devuelve lo que se pasó a `finish()` (None si se canceló).
    """

    def __init__(self, win: QWidget, width: int = 460, bottom: bool = False) -> None:
        root: Backdrop = win.centralWidget()
        super().__init__(root)
        self.win, self.root, self.t, self.fx = win, root, win.t, win.fx
        self.bottom = bottom
        self._width = width
        self._k = 0.0
        self._loop: QEventLoop | None = None
        self._result = None
        self._behind: QImage | None = None
        self.panel = QFrame(self, objectName="sheet")
        self.v = QVBoxLayout(self.panel)
        self.v.setContentsMargins(24, 22, 24, 20)
        self.v.setSpacing(8)
        self._anim = QVariantAnimation(self, duration=190, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._step)
        root.resized.connect(self._fit)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ------------------------------------------------------------ piezas
    def heading(self, title: str, text: str = "") -> None:
        t = QLabel(title, objectName="sheetTitle")
        t.setWordWrap(True)
        self.v.addWidget(t)
        if text:
            s = QLabel(text, objectName="sheetText")
            s.setWordWrap(True)
            self.v.addWidget(s)

    def buttons(self, ok: str, on_ok: Callable[[], None], danger: bool = False) -> QPushButton:
        row = QHBoxLayout()
        row.setContentsMargins(0, 12, 0, 0)
        row.setSpacing(10)
        no, yes = QPushButton("Cancelar"), QPushButton(ok, objectName="danger" if danger else "primary")
        no.clicked.connect(lambda: self.finish(None))
        yes.clicked.connect(on_ok)
        for b in ((yes, no) if LOOK.ok_first else (no, yes)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b, 1)
        self.v.addLayout(row)
        return yes

    # ------------------------------------------------------------ vida
    def run(self):  # noqa: ANN201
        self.open()
        self._loop = QEventLoop()
        self._loop.exec()
        return self._result

    def open(self) -> None:
        self.root.sheet = self
        self._fit()
        self._behind = snapshot(self.root, self.panel.geometry()) if self.fx.glass else None
        self.show()
        self.raise_()
        self.setFocus()
        if self.fx.animations:
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._step(1.0)

    def finish(self, result=None) -> None:  # noqa: ANN001
        self._result = result
        if self.root.sheet is self:
            self.root.sheet = None
        self.hide()
        if self._loop is not None:
            self._loop.quit()
        self.deleteLater()

    def _step(self, v) -> None:  # noqa: ANN001
        self._k = float(v)
        self._place()
        self.update()

    def _fit(self) -> None:
        self.setGeometry(self.root.rect())
        w = min(self._width, self.width() - 32)
        self.panel.setFixedWidth(w)
        self.panel.setMaximumHeight(self.height() - 60)
        self.panel.adjustSize()
        self._place()

    def _place(self) -> None:
        x = (self.width() - self.panel.width()) // 2
        y = self.height() - self.panel.height() - 118 if self.bottom else (self.height() - self.panel.height()) // 2
        self.panel.move(x, max(16, y) + int((1 - self._k) * 26))

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, int((110 if self.t.dark else 70) * self._k)))
        p.setOpacity(self._k)
        paint_surface(p, QRectF(self.panel.geometry()), LOOK.panel_r, self.t, self.fx, self._behind, strong=True)
        p.end()

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if not self.panel.geometry().contains(e.position().toPoint()):
            self.finish(None)

    def keyPressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.key() == Qt.Key.Key_Escape:
            self.finish(None)
        else:
            super().keyPressEvent(e)


def ask_text(win: QWidget, title: str, hint: str = "", value: str = "", placeholder: str = "",
             ok: str = "Aceptar") -> str | None:
    """Pide un texto. None si se cancela; nunca devuelve uno vacío."""
    s = Sheet(win)
    s.heading(title, hint)
    field = QLineEdit(value, objectName="sheetField")
    field.setPlaceholderText(placeholder)
    s.v.addSpacing(6)
    s.v.addWidget(field)

    def accept() -> None:
        if field.text().strip():
            s.finish(field.text().strip())

    yes = s.buttons(ok, accept)
    field.returnPressed.connect(accept)
    field.textChanged.connect(lambda t: yes.setEnabled(bool(t.strip())))
    yes.setEnabled(bool(value.strip()))
    field.selectAll()
    QTimer.singleShot(0, field.setFocus)
    return s.run()


def confirm(win: QWidget, title: str, text: str, ok: str, danger: bool = True) -> bool:
    s = Sheet(win, 420)
    s.heading(title, text)
    yes = s.buttons(ok, lambda: s.finish(True), danger)
    QTimer.singleShot(0, yes.setFocus)
    return bool(s.run())
