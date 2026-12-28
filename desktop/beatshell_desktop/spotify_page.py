"""Elegir un perfil de Spotify por la foto y, dentro, las playlists que se quieran añadir."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from BeatShell.sync import ASK, AUTO, MODES

from . import icons
from .glass import Sheet
from .look import LOOK
from .spotify_sync import GONE, ago
from .widgets import Segments, _thumb_track, covers, paint_cover, scaled

if TYPE_CHECKING:
    from BeatShell.sources.spotify import Profile

    from .app import MainWindow
    from .style import Theme


def paint_initial(p: QPainter, rect: QRectF, name: str, t: "Theme", font: QFont) -> None:
    """Un perfil sin foto: su inicial en un círculo."""
    fill = QColor(t.accent)
    fill.setAlphaF(0.22)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fill)
    p.drawEllipse(rect)
    f = QFont(font)
    f.setPixelSize(max(1, int(rect.height() * 0.42)))
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    p.setPen(QColor(t.accent))
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, name[:1].upper())


class _Row(QAbstractButton):
    """Fila con portada, dos líneas de texto y, a la derecha, una marca o una flecha."""

    def __init__(self, win: "MainWindow", image: str | None, title: str, sub: str, round_: bool, check: bool,
                 strip: list[str] | None = None) -> None:
        super().__init__()
        self.win, self.t = win, win.t
        self.image, self.sub, self.round_, self.strip = image, sub, round_, strip or []
        self.setText(title)
        self.setCheckable(check)
        self.setFixedHeight(104 if strip is not None else 74)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(f"{title}. {sub}")
        covers().ready.connect(self.update)

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        on = self.isChecked()
        p.setPen(QPen(QColor(t.accent) if self.hasFocus() else t.hairline(), 1))
        p.setBrush(t.frost(1.7 if on or self.underMouse() else 0.9))
        p.drawRoundedRect(r, LOOK.card_r, LOOK.card_r)
        s = r.height() - 22
        pic = QRectF(r.left() + 12, r.top() + 11, s, s)
        if self.image or not self.round_:
            paint_cover(p, pic, [_thumb_track(self.image)] if self.image else [], 14, self.text(), round_=self.round_)
        else:
            paint_initial(p, pic, self.text(), t, self.font())
        x, right = pic.right() + 16, r.right() - 56
        # las primeras playlists, para reconocer el perfil de un vistazo
        for url in self.strip[:4]:
            size = 52.0
            if right - size < x + 220:
                break
            right -= size + 8
            paint_cover(p, QRectF(right, r.center().y() - size / 2, size, size), [_thumb_track(url)], 12, url)
        f = scaled(self.font(), 1.2 if self.strip else 1.12)
        f.setWeight(QFont.Weight.Bold)
        fm, fs = QFontMetrics(f), QFontMetrics(self.font())
        w = int(right - x - 14)
        y = r.center().y() - (fm.height() + (fs.height() + 3 if self.sub else 0)) / 2
        p.setFont(f)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(x, y, w, fm.height()), Qt.AlignmentFlag.AlignLeft,
                   fm.elidedText(self.text(), Qt.TextElideMode.ElideRight, w))
        p.setFont(self.font())
        p.setPen(QColor(t.muted))
        p.drawText(QRectF(x, y + fm.height() + 3, w, fs.height()), Qt.AlignmentFlag.AlignLeft,
                   fs.elidedText(self.sub, Qt.TextElideMode.ElideRight, w))
        c = QPointF(r.right() - 32, r.center().y())
        if not self.isCheckable():
            p.translate(c)
            p.rotate(-90)
            p.drawPixmap(QPointF(-9, -9), icons.pixmap("chevron", t.faint, 18))
            return
        p.setPen(QPen(QColor(t.accent if on else t.faint), 2))
        p.setBrush(QColor(t.accent) if on else Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, 13, 13)
        if on:
            p.drawPixmap(QPointF(c.x() - 9, c.y() - 9), icons.pixmap("check", t.accent_text, 18))


SYNC_HINTS = {
    "": "Se copian como están ahora y ya no cambian.",
    ASK: "Si cambian en Spotify, la playlist te avisa con un botón para ponerla al día.",
    AUTO: "Si cambian en Spotify, aquí se ponen al día solas.",
}


class ProfilePage(QWidget):
    chosen = Signal(object, list, str)  # (perfil, [(ref, nombre)…], modo de sincronización)

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win, self.t = win, win.t
        self.prof: "Profile | None" = None
        self._people: tuple[str, list] | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 0, 4, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.addWidget(self.scroll)
        self.rows: list[_Row] = []
        self.add = QPushButton("", self, objectName="primary")
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.clicked.connect(self._accept)
        self.add.hide()

    def _fresh(self) -> QVBoxLayout:
        self.rows = []
        self.add.hide()
        body = QWidget(objectName="settingsBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(8, LOOK.top + LOOK.top_h + 22, 26, 180)
        lay.setSpacing(4)
        old = self.scroll.takeWidget()
        self.scroll.setWidget(body)
        if old is not None:
            old.deleteLater()
        return lay

    def _titles(self, lay: QVBoxLayout, title: str, sub: str) -> None:
        lay.addWidget(QLabel(title, objectName="pageTitle"))
        s = QLabel(sub, objectName="pageSub")
        s.setWordWrap(True)
        lay.addWidget(s)
        lay.addSpacing(14)

    # ------------------------------------------------------------ personas
    def show_people(self, name: str, people: list) -> None:
        self._people = (name, people)
        lay = self._fresh()
        if people:
            self._titles(lay, "¿Cuál eres?", f"Perfiles que encajan con «{name}». Elige el tuyo por la foto y las playlists.")
        else:
            self._titles(lay, "Búscate en Spotify", f"No encuentro a «{name}» desde aquí: Spotify solo enseña los perfiles "
                         "con la sesión iniciada.")
        for prof in people:
            n = prof.total or len(prof.playlists)
            sub = f"{prof.id} · " + ("sin playlists públicas" if not n else f"{n} playlist{'s' if n != 1 else ''}")
            strip = [prof.covers[ref] for ref, _n in prof.playlists if ref in prof.covers]
            row = _Row(self.win, prof.thumb, prof.name, sub, round_=True, check=False, strip=strip)
            row.clicked.connect(lambda _=False, p=prof: self._pick(p))
            lay.addWidget(row)
            self.rows.append(row)
        if people:
            lay.addSpacing(10)
        lay.addWidget(self._help(name, bool(people)))
        lay.addStretch(1)

    def _pick(self, prof: "Profile") -> None:
        self.win.shell.settings.remember_profile(prof.id, prof.name)
        self.show_profile(prof, back=True)

    def _help(self, name: str, some: bool) -> QWidget:
        """Cómo encontrarse cuando la cuenta lleva un código al azar."""
        from . import system

        app = system.spotify_installed()
        card = QWidget(objectName="setCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        v = QVBoxLayout(card)
        v.setContentsMargins(22, 18, 22, 20)
        v.setSpacing(7)
        if some:
            v.addWidget(QLabel("¿No estás? Búscate en Spotify", objectName="helpTitle"))
        for n, text in enumerate((
                "Abre Spotify con el botón de abajo y entra en tu perfil.",
                "Pulsa ⋯ → Compartir → Copiar enlace del perfil" + ("." if app else ", o copia la dirección de la página."),
                "Vuelve aquí: tus playlists se abren solas. La próxima vez saldrás al escribir tu nombre."), 1):
            line = QHBoxLayout()
            line.setSpacing(12)
            num = QLabel(str(n), objectName="helpStep")
            num.setAlignment(Qt.AlignmentFlag.AlignTop)
            label = QLabel(text, objectName="helpText")
            label.setWordWrap(True)
            line.addWidget(num)
            line.addWidget(label, 1)
            v.addLayout(line)
        h = QHBoxLayout()
        h.setContentsMargins(0, 10, 0, 0)
        h.setSpacing(10)
        self.find = QPushButton("Buscar en Spotify", objectName="" if some else "primary")
        self.find.clicked.connect(lambda: self.win.search_in_spotify(name))
        buttons = [self.find]
        if app:
            web = QPushButton("Usar la web")
            web.clicked.connect(lambda: self.win.search_in_spotify(name, web=True))
            buttons.append(web)
        for b in buttons:
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        return card

    # ------------------------------------------------------------ un perfil
    def show_profile(self, prof: "Profile", back: bool = False) -> None:
        self.prof = prof
        lay = self._fresh()
        if back and self._people is not None:
            b = QPushButton("‹  No soy yo")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda: QTimer.singleShot(0, lambda: self.show_people(*self._people)))
            h = QHBoxLayout()
            h.addWidget(b)
            h.addStretch(1)
            lay.addLayout(h)
            lay.addSpacing(6)
        if not prof.playlists:
            self._titles(lay, prof.name, "No tiene playlists públicas. En Spotify se hacen públicas desde "
                                         "⋯ → Hacer pública.")
            lay.addStretch(1)
            return
        more = ""
        if prof.total > len(prof.playlists):
            more = (f" Tiene {prof.total}, pero Spotify solo enseña las {len(prof.playlists)} primeras: "
                    "para otra, pega su enlace.")
        self._titles(lay, prof.name, "Elige las playlists que quieras añadir." + more)
        self.all = QPushButton("Elegir todas")
        self.all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all.clicked.connect(self._toggle_all)
        h = QHBoxLayout()
        h.addWidget(self.all)
        h.addStretch(1)
        lay.addLayout(h)
        lay.addSpacing(8)
        lay.addWidget(self._sync_card())
        lay.addSpacing(8)
        have = {p.source_url for p in self.win.player.playlists.items if p.source_url}
        for ref, name in prof.playlists:
            url = "https://open.spotify.com/" + ref.replace(":", "/")
            row = _Row(self.win, prof.covers.get(ref), name, "Ya está en tu biblioteca" if url in have else "",
                       round_=False, check=True)
            row.toggled.connect(self._changed)
            lay.addWidget(row)
            self.rows.append(row)
        lay.addStretch(1)

    def _sync_card(self) -> QWidget:
        """¿Se quedan como están o siguen a las de Spotify? Se recuerda para la próxima."""
        cfg = self.win.player.cfg
        self.mode = cfg.sync_mode if cfg.sync_mode in MODES else ""
        card = QWidget(objectName="setCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        h = QHBoxLayout(card)
        h.setContentsMargins(20, 12, 16, 12)
        h.setSpacing(16)
        txt = QVBoxLayout()
        txt.setSpacing(2)
        txt.addWidget(QLabel("Mantener sincronizadas", objectName="setLabel"))
        hint = QLabel(SYNC_HINTS[self.mode], objectName="setHint")
        hint.setWordWrap(True)
        hint.setMinimumHeight(hint.fontMetrics().height() * 2)
        txt.addWidget(hint)
        h.addLayout(txt, 1)
        self.modes = Segments(self.t, list(MODES.items()), self.mode, "Mantener sincronizadas")
        self.modes.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        def choose(mode: str) -> None:
            self.mode = cfg.sync_mode = mode
            hint.setText(SYNC_HINTS[mode])

        self.modes.chosen.connect(choose)
        h.addWidget(self.modes)
        return card

    def _toggle_all(self) -> None:
        on = not all(r.isChecked() for r in self.rows)
        for r in self.rows:
            r.setChecked(on)

    def selected(self) -> list[tuple[str, str]]:
        if self.prof is None:
            return []
        return [pl for pl, r in zip(self.prof.playlists, self.rows) if r.isChecked()]

    def _changed(self, *_a) -> None:  # noqa: ANN002
        n = len(self.selected())
        self.all.setText("Quitar todas" if n == len(self.rows) else "Elegir todas")
        self.add.setText(f"Añadir {n} playlist{'s' if n != 1 else ''}")
        self.add.setVisible(n > 0)
        self._place()

    def _accept(self) -> None:
        refs = self.selected()
        if refs:
            self.chosen.emit(self.prof, refs, self.mode)

    def _place(self) -> None:
        self.add.adjustSize()
        self.add.move((self.width() - self.add.width()) // 2, self.height() - 168)
        self.add.raise_()

    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        super().resizeEvent(e)
        self._place()


# ====================================================================== una playlist sincronizada
class SyncBanner(QFrame):
    """En la cabecera de la playlist: qué ha cambiado en Spotify y el botón para ponerla al día."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(objectName="banner")
        self.win, self.t, self.pid = win, win.t, ""
        self._icon = "sync"
        h = QHBoxLayout(self)
        h.setContentsMargins(52, 9, 10, 9)
        h.setSpacing(12)
        self.text = QLabel("", objectName="bannerText")
        self.text.setWordWrap(True)
        h.addWidget(self.text, 1)
        self.button = QPushButton("Actualizar", objectName="primary")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self._act)
        h.addWidget(self.button)
        self.hide()

    def _act(self) -> None:
        p = self.win.player.playlists.get(self.pid)
        if p is not None and p.sync:
            self.win.player.sync.set_mode(self.pid, "") if p.sync.gone else self.win.player.sync.refresh(self.pid)

    def show_for(self, p) -> bool:  # noqa: ANN001
        """Devuelve si ha cambiado de alto o de visible."""
        was = self.isHidden()
        s = p.sync if p is not None else None
        self.pid = p.id if p is not None else ""
        busy = self.pid in self.win.player.sync.busy
        if s is None or not (s.gone or s.pending):
            self.hide()
            return not was
        self._icon = "warn" if s.gone else "sync"
        self.text.setText(GONE if s.gone else f"Ha cambiado en Spotify: {s.pending.text}")
        self.button.setText("Dejar de sincronizar" if s.gone else "Actualizando…" if busy else "Actualizar")
        self.button.setEnabled(not busy)
        self.show()
        self.update()
        return was

    def paintEvent(self, e) -> None:  # noqa: ANN001, N802
        super().paintEvent(e)
        p = QPainter(self)
        p.drawPixmap(QPointF(19, (self.height() - 20) / 2), icons.pixmap(self._icon, self.t.accent, 20))


class _Choice(QAbstractButton):
    """Una opción con su explicación."""

    def __init__(self, t: "Theme", title: str, text: str) -> None:
        super().__init__()
        self.t, self.sub = t, text
        self.setText(title)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFixedHeight(66)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(f"{title}. {text}")

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t, p, on = self.t, QPainter(self), self.isChecked()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tint = QColor(t.accent)
        tint.setAlphaF(0.15)
        p.setPen(QPen(QColor(t.accent) if on or self.hasFocus() else t.hairline(), 1))
        p.setBrush(tint if on else t.frost(1.7 if self.underMouse() else 1.0))
        p.drawRoundedRect(r, LOOK.row_r, LOOK.row_r)
        c = QPointF(r.left() + 25, r.center().y())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(t.accent if on else t.faint), 2))
        p.drawEllipse(c, 8.5, 8.5)
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.accent))
            p.drawEllipse(c, 4.5, 4.5)
        f = QFont(self.font())
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.Bold)
        fm, fs = QFontMetrics(f), QFontMetrics(self.font())
        box = r.adjusted(48, 0, -14, 0)
        y = r.center().y() - (fm.height() + fs.height() + 2) / 2
        p.setFont(f)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(box.left(), y, box.width(), fm.height()), Qt.AlignmentFlag.AlignLeft, self.text())
        p.setFont(self.font())
        p.setPen(QColor(t.muted))
        p.drawText(QRectF(box.left(), y + fm.height() + 2, box.width(), fs.height()), Qt.AlignmentFlag.AlignLeft,
                   fs.elidedText(self.sub, Qt.TextElideMode.ElideRight, int(box.width())))


def sync_sheet(win: "MainWindow", pid: str) -> None:
    """Cómo sigue esta playlist a la de Spotify."""
    p, sync = win.player.playlists.get(pid), win.player.sync
    if p is None or not p.syncable:
        return
    s = Sheet(win, 500)
    s.heading("Sincronizar con Spotify", "Se mira al abrir BeatShell, al conectarte a una red y cada media hora. "
                                         "Las canciones que añadas tú no se tocan.")
    s.v.addSpacing(8)
    now = p.sync.mode if p.sync else ""
    for mode, title, text in (("", "No sincronizar", "Se queda como está"),
                              (ASK, "Avisarme", "Si cambia en Spotify, sale un botón para ponerla al día"),
                              (AUTO, "Automática", "Se pone al día sola")):
        c = _Choice(win.t, title, text)
        c.setChecked(mode == now)
        c.clicked.connect(lambda _=False, m=mode: (sync.set_mode(pid, m) if m != now else None, s.finish(None)))
        s.v.addWidget(c)
    row = QHBoxLayout()
    row.setContentsMargins(0, 12, 0, 0)
    row.setSpacing(12)
    when = QLabel("", objectName="setHint")
    if p.sync:
        text = ago(p.sync.checked)
        when.setText(text[0].upper() + text[1:])
    row.addWidget(when, 1)
    if p.sync:
        check = QPushButton("Comprobar ahora")
        check.clicked.connect(lambda: (sync.check_now(pid), s.finish(None)))
        check.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(check)
    ok = QPushButton("Listo", objectName="primary")
    ok.clicked.connect(lambda: s.finish(None))
    ok.setCursor(Qt.CursorShape.PointingHandCursor)
    row.addWidget(ok)
    s.v.addLayout(row)
    s.run()
