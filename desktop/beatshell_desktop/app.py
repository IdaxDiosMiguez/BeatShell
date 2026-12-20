"""Ventana principal de BeatShell Desktop."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from BeatShell import eq
from BeatShell.library import (
    ALBUM,
    ARTIST,
    AUDIO_EXTS,
    FOLDER,
    PLAYLIST,
    export_m3u,
    import_m3u,
    track_from_file,
)
from BeatShell.models import Track, fmt_time
from BeatShell.sources import Collection, classify
from BeatShell.transitions import SHARE_EXT, is_shared, read_shared, share

from . import logo, mixes, spotify_web, style, system, workers
from .glass import SHADOW, Ambient, Backdrop, GlassMenu, GlassPanel, Sheet, ask_text, confirm
from .home import EQ_H, EqPanel, HomePage
from .player import PlayContext
from .settings_page import SettingsPage
from .widgets import (
    ROLE_ART,
    ROLE_MARK,
    ROLE_SUB,
    Bar,
    Chip,
    CollectionDelegate,
    Cover,
    DownloadDelegate,
    DownloadModel,
    Elided,
    HeroCover,
    NavButton,
    Pill,
    PlayButton,
    Toast,
    Toggle,
    TrackList,
    covers,
    mosaic_sources,
)
from .look import LOOK
from .shortcuts import for_menu
from .spotify_page import ProfilePage, SyncBanner, sync_sheet

if TYPE_CHECKING:
    from .shell import Shell

SEARCH, QUEUE, COLLECTION, DOWNLOADS, SETTINGS, HOME, PROFILE = range(7)
GAP, SIDE_W = LOOK.gap, LOOK.side_w
TOP, TOP_H = LOOK.top, LOOK.top_h  # buscador
BUTTONS_H = 50    # macOS: franja de la barra lateral con los botones de la ventana
PLAYER_H = 86
KIND_NAME = {PLAYLIST: "Playlist", ALBUM: "Álbum", ARTIST: "Artista"}


def _human_duration(seconds: float) -> str:
    m = int(seconds // 60)
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h {m % 60} min"


def _html(text: str) -> str:
    from html import escape

    return escape(text or "")


def _summary(tracks: list[Track]) -> str:
    n = len(tracks)
    total = sum(t.duration or 0 for t in tracks)
    s = f"{n} canci{'ón' if n == 1 else 'ones'}"
    return s + (f" · {_human_duration(total)}" if total > 60 else "")


# ====================================================================== página
class Page(QWidget):
    """Una página con lista. La cabecera (título, subtítulo, botones) va dentro de la lista y se
    desplaza con ella: todo pasa por debajo del buscador y del reproductor, que son de cristal."""

    def __init__(self, title: str, lst: QListView, hero: HeroCover | None = None) -> None:
        super().__init__()
        self.list = lst
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 0, 4, 0)
        outer.addWidget(lst, 1)  # sin esto, la cabecera fija de Descargas se queda con media ventana
        self.head = QWidget()
        lay = QVBoxLayout(self.head)
        lay.setContentsMargins(8, TOP + TOP_H + 22, 18, 4)
        lay.setSpacing(3)
        self.title = QLabel(title, objectName="heroTitle" if hero else "pageTitle")
        self.sub = QLabel("", objectName="pageSub")
        if hero is None:
            lay.addWidget(self.title)
            lay.addWidget(self.sub)
        else:
            row = QHBoxLayout()
            row.setContentsMargins(0, 4, 0, 6)
            row.setSpacing(24)
            row.addWidget(hero, 0, Qt.AlignmentFlag.AlignBottom)
            col = QVBoxLayout()
            col.setSpacing(5)
            col.addStretch(1)
            self.kind = QLabel("", objectName="heroKind")
            self.title.setWordWrap(True)
            self.sub.setTextFormat(Qt.TextFormat.RichText)
            col.addWidget(self.kind)
            col.addWidget(self.title)
            col.addWidget(self.sub)
            row.addLayout(col, 1)
            lay.addLayout(row)
        self.actions = QHBoxLayout()
        self.actions.setContentsMargins(0, 12, 0, 8)
        self.actions.setSpacing(9)
        self.actions.addStretch(1)
        lay.addLayout(self.actions)
        lay.addStretch(1)
        if isinstance(lst, TrackList):
            lst.set_header(self.head)
        else:
            outer.insertWidget(0, self.head)

    def fit(self) -> None:
        if isinstance(self.list, TrackList):
            self.list.fit_header()

    def button(self, text: str, primary: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            b.setObjectName("primary")
        self.actions.insertWidget(self.actions.count() - 1, b)
        return b


class DragStrip(QWidget):
    """Franja invisible de arriba: sin barra de título (macOS), la ventana se coge de aquí."""

    def mousePressEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, _e) -> None:  # noqa: ANN001, N802
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()


class Brand(QAbstractButton):
    """Logo y nombre, arriba a la izquierda. Lleva a «Sonando»."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Lo que está sonando")
        self.setAccessibleName("Sonando")

    def paintEvent(self, _e) -> None:  # noqa: ANN001, N802
        t = self.win.t
        p = QPainter(self)
        logo.paint(p, QRectF(4, 4, 36, 36), self.win.shell.palette_key, 10)
        f = QFont(self.font())
        f.setPixelSize(18)
        f.setWeight(QFont.Weight.ExtraBold)
        p.setFont(f)
        p.setPen(QColor(t.accent if self.hasFocus() else t.text))
        p.drawText(self.rect().adjusted(52, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "BeatShell")


# ====================================================================== ventana
class MainWindow(QMainWindow):
    def __init__(self, shell: "Shell") -> None:
        super().__init__()
        self.shell = shell
        self.t = shell.theme
        self.player = shell.player
        self._results: Collection | None = None
        self.fx = shell.fx
        self._conns: list = []         # conexiones al reproductor (se sueltan al cerrar)
        self._search_seq = 0
        self._coll_sel: tuple[str, str | None] = ("all", None)
        self._coll_tracks: list[Track] = []
        self._unified = system.unify_titlebar(self)
        self.setWindowTitle("BeatShell")
        self.setWindowIcon(shell.icon())
        self.resize(1180, 780)
        self.setMinimumSize(860, 600)
        self.setAcceptDrops(True)

        self.ambient = Ambient(self.t, self.fx)
        self.root = Backdrop(self.ambient)
        self.setCentralWidget(self.root)
        self.stack = QStackedWidget(self.root)
        for page in (self._build_search_page(), self._build_queue_page(), self._build_collection_page(),
                     self._build_downloads_page()):
            self.stack.addWidget(page)
        self.settings_page = SettingsPage(shell)
        self.stack.addWidget(self.settings_page)
        self.home = HomePage(self, self.t, self.player, shell.settings)
        self.home.open_context.connect(self._open_context)
        self.home.tint_changed.connect(self._home_tint)
        self.stack.addWidget(self.home)
        self.profile = ProfilePage(self)
        self.profile.chosen.connect(self._import_profile)
        self.stack.addWidget(self.profile)

        self.drag = [DragStrip(self.root) for _ in range(3)] if self._unified else []
        self.side = self._build_sidebar()
        self.header = self._build_header()
        self.bar = self._build_player_bar()
        self.eq_panel = self._build_eq()
        lists = [lst.viewport() for lst in (self.s_list, self.q_list, self.c_list, self.d_list)]
        lists += [self.settings_page.viewport(), self.profile.scroll.viewport(), self.settings_page.widget()]
        for panel in (self.header, self.bar, self.eq_panel):
            panel.watch(self.stack, *lists)
        self.toast = Toast(self.root, self.t, self.fx)
        self.root.resized.connect(self._arrange)
        self.fx.changed.connect(self._effects_changed)

        self._waiting_profile, self._clip_before = False, ""  # enlace que se está copiando en Spotify
        QApplication.clipboard().dataChanged.connect(self._clipboard_changed)
        QApplication.instance().applicationStateChanged.connect(self._take_copied_profile)
        covers().ready.connect(self._ambient_cover)
        self._wire()
        self._shortcuts()
        for lst in (self.s_list, self.q_list):
            lst.model_.liked = self.player.playlists.is_liked
        self._refresh_collections()
        self._refresh_queue()
        self._on_now(self.player.queue.current)
        self._on_state()
        if self.player.downloader is not None:
            self.d_model.reset(self.player.downloader.jobs)
        self._update_downloads_label()
        if shell.results is not None:
            self._show_results(shell.results, False, self._search_seq)
            self.show_page(QUEUE)
        else:
            self.show_page(QUEUE if self.player.queue.tracks else SEARCH)

    # ------------------------------------------------------------ colocación
    def _arrange(self) -> None:
        """Las piezas flotan: la barra lateral a un lado y, sobre el contenido, buscador y reproductor."""
        w, h = self.root.width(), self.root.height()
        full = LOOK.full_side
        self.side.place(QRect(0, 0, SIDE_W, h) if full else QRect(GAP, GAP, SIDE_W, h - 2 * GAP))
        x = SIDE_W if full else GAP + SIDE_W
        self.stack.setGeometry(x, 0, w - x, h)
        cw = w - x
        sw = min(cw - 2 * 30, 640)
        self.header.place(QRect(x + 30, TOP, sw, TOP_H))
        if self.drag:  # encima de la barra lateral, por encima del buscador y a su derecha
            home = self.stack.currentIndex() == HOME
            self.drag[0].setGeometry(0, 0, x, BUTTONS_H)
            self.drag[1].setGeometry(x, 0, cw, 40 if home else TOP)
            self.drag[2].setGeometry(x + 30 + sw + SHADOW, 0, max(0, cw - sw - 30 - SHADOW), TOP + TOP_H)
            self.drag[0].raise_()
        self._fit_actions()
        self.modes.adjustSize()
        self.modes.move(x + 30, TOP + TOP_H + 14)
        pw = min(cw - 2 * GAP - 4, 1060)
        self.bar.place(QRect(x + (cw - pw) // 2, h - GAP - PLAYER_H, pw, PLAYER_H))
        self.vol.setVisible(pw > 760)
        self.b_bg.setVisible(pw > 640)
        ew = min(cw - 2 * GAP - 4, 860)
        bottom = h - GAP - (0 if self.stack.currentIndex() == HOME else PLAYER_H + GAP)
        self.eq_panel.place(QRect(x + (cw - ew) // 2, bottom - EQ_H, ew, EQ_H))
        self.toast.center_x = x + cw // 2
        if self.toast.isVisible():
            self.toast._place()

    def _effects_changed(self) -> None:
        for lst in (self.s_list, self.q_list, self.c_list):
            lst.viewport().update()
        self._mark_playing()
        self.home._kick()
        self.root.update()

    def is_exposed(self) -> bool:
        """¿Se ve la ventana? (ni minimizada ni tapada del todo)"""
        wh = self.windowHandle()
        return bool(self.isVisible() and not self.isMinimized() and (wh is None or wh.isExposed()))

    # ------------------------------------------------------------ construcción
    def _build_sidebar(self) -> GlassPanel:
        side = GlassPanel(self.root, self.t, self.fx, radius=LOOK.panel_r)
        side.edge = LOOK.full_side
        v = QVBoxLayout(side)
        self._side_layout = v
        self._side_margins()
        v.setSpacing(3)
        self.brand = Brand(self)
        self.brand.clicked.connect(lambda: self.show_page(HOME))
        v.addWidget(self.brand)
        v.addSpacing(8)
        self.nav: dict[int, NavButton] = {}

        def nav(page: int, label: str, ic: str) -> NavButton:
            b = NavButton(self.t, ic, label)
            b.clicked.connect(lambda: self.show_page(page))
            self.nav[page] = b
            return b

        for page, label, ic in ((HOME, "Sonando", "note"), (SEARCH, "Buscar", "search"), (QUEUE, "Cola", "queue"),
                                (DOWNLOADS, "Descargas", "download")):
            v.addWidget(nav(page, label, ic))

        head = QHBoxLayout()
        head.setContentsMargins(6, 16, 2, 4)
        head.addWidget(QLabel("Tu biblioteca", objectName="sectionTitle"))
        head.addStretch(1)
        self.b_add = Toggle(self.t, "plus", "Nueva playlist, añadir carpeta o importar", 36, 36, 18)
        self.b_add.clicked.connect(self._add_menu)
        head.addWidget(self.b_add)
        v.addLayout(head)

        self.collections = QListWidget(objectName="collections")
        self.collections.setItemDelegate(CollectionDelegate(self.t, self.collections))
        self.collections.setMouseTracking(True)
        self.collections.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        covers().ready.connect(self.collections.viewport().update)
        self.collections.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.collections.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.collections.customContextMenuRequested.connect(self._collection_menu)
        self.collections.itemClicked.connect(self._collection_clicked)
        self.collections.itemDoubleClicked.connect(lambda _i: self._play_collection())
        v.addWidget(self.collections, 1)
        v.addSpacing(4)
        v.addWidget(nav(SETTINGS, "Ajustes", "settings"))
        return side

    def _side_margins(self) -> None:
        """En macOS, la franja de arriba es para los botones de la ventana (a pantalla completa no están)."""
        strip = self._unified and not self.isFullScreen()
        self._side_layout.setContentsMargins(12, BUTTONS_H if strip else 14 if LOOK.full_side else 12, 8, 12)

    def _add_menu(self) -> None:
        m = GlassMenu(self)
        m.addAction("Nueva playlist", self._new_playlist)
        m.addAction("Añadir carpeta de música…", self._pick_folder)
        m.addAction("Importar de Spotify…", self._import_spotify_dialog)
        m.addAction("Importar archivo de playlist…", self._import_playlist)
        m.addSeparator()
        m.addAction("Volver a leer la biblioteca", self.player.rescan)
        m.exec(self.b_add.mapToGlobal(QPoint(0, self.b_add.height() + 4)))

    def _build_header(self) -> GlassPanel:
        panel = GlassPanel(self.root, self.t, self.fx, radius=LOOK.control(TOP_H))
        h = QHBoxLayout(panel)
        h.setContentsMargins(16, 0, 6, 0)
        h.setSpacing(10)
        self.s_icon = QLabel()
        h.addWidget(self.s_icon)
        self.search = QLineEdit(objectName="search")
        self.search.setMinimumHeight(TOP_H - 8)
        self.search.returnPressed.connect(self._submit_search)
        self.search.textEdited.connect(lambda _t: self.player.warm_youtube())
        h.addWidget(self.search, 1)
        self.s_clear = Toggle(self.t, "close", "Borrar", 30, 30, 14)
        self.s_clear.clicked.connect(lambda: (self.search.clear(), self.search.setFocus()))
        self.s_clear.hide()
        self.search.textChanged.connect(lambda t: self.s_clear.setVisible(bool(t)))
        h.addWidget(self.s_clear)

        # canciones o personas, como en el móvil
        self.modes = QWidget(self.root)
        m = QHBoxLayout(self.modes)
        m.setContentsMargins(0, 0, 0, 0)
        m.setSpacing(8)
        self.m_songs = Chip(self.t, "note", "Canciones")
        self.m_user = Chip(self.t, "user", "Perfil de Spotify")
        for chip, user in ((self.m_songs, False), (self.m_user, True)):
            chip.clicked.connect(lambda _=False, u=user: self._set_mode(u))
            m.addWidget(chip)
        self.user_mode = False
        self._set_mode(False)
        return panel

    def _set_mode(self, user: bool) -> None:
        self.user_mode = user
        self.m_songs.setChecked(not user)
        self.m_user.setChecked(user)
        self.search.setPlaceholderText("Tu nombre en Spotify" if user else
                                       "Busca en YouTube o pega un enlace de YouTube o Spotify")
        self.search.setAccessibleName("Nombre en Spotify" if user else "Buscar")
        self._search_icon()
        if self.isVisible():
            self.search.setFocus()
            if not self.s_list.tracks:
                self._welcome()

    def _search_icon(self) -> None:
        from . import icons

        self.s_icon.setPixmap(icons.pixmap("user" if self.user_mode else "search", self.t.muted, 20))

    def _welcome(self) -> None:
        """Lo que se ve al empezar a buscar."""
        if self.user_mode:
            self.p_search.title.setText("Tus playlists de Spotify")
            self.p_search.sub.setText("Escribe tu nombre y elige tu perfil por la foto")
            self.s_list.empty_text = "Escribe tu nombre arriba, tal y como sale en Spotify"
        else:
            self.p_search.title.setText("Buscar")
            self.p_search.sub.setText("Canciones, o enlaces de YouTube y Spotify")
            self.s_list.empty_text = "Tus resultados aparecerán aquí"
        self.p_search.fit()
        self.s_list.viewport().update()

    def _build_search_page(self) -> QWidget:
        self.s_list = TrackList(self.t)
        self.s_list.model_.numbered = False
        p = Page("Buscar", self.s_list)
        p.head.layout().setContentsMargins(8, TOP + TOP_H + 66, 18, 4)  # deja sitio a los modos
        self.s_play = p.button("Reproducir todo", primary=True)
        self.s_queue = p.button("Añadir a la cola")
        self.s_save = p.button("Guardar")
        self.s_dl = p.button("Descargar MP3")
        for b in (self.s_play, self.s_queue, self.s_save, self.s_dl):
            b.hide()
        self.p_search = p
        return p

    def _build_queue_page(self) -> QWidget:
        self.q_list = TrackList(self.t, empty="La cola está vacía.\nBusca algo o abre tu biblioteca.")
        p = Page("Cola", self.q_list)
        self.q_save = p.button("Guardar como playlist")
        self.q_clear = p.button("Vaciar")
        self.p_queue = p
        return p

    def _build_collection_page(self) -> QWidget:
        self.c_hero = HeroCover(self.t, 200)
        self.c_hero.clicked.connect(lambda: self._coll_sel[0] == "pl" and self._change_photo(self._coll_sel[1]))
        self.c_list = TrackList(self.t)
        p = Page("Biblioteca", self.c_list, hero=self.c_hero)
        self.c_play = p.button("Reproducir", primary=True)
        self.c_shuffle = p.button("Aleatorio")
        self.c_dl = Pill(self.t, "download", "Descargar", "Descargar todas en MP3")
        self.c_mix = Pill(self.t, "mix", "Transiciones", "Cómo se pasa de una canción a otra en esta playlist")
        self.c_sync = Pill(self.t, "sync", "Sincronizar", "Mantenerla igual que en Spotify")
        for b in (self.c_dl, self.c_mix, self.c_sync):
            p.actions.insertWidget(p.actions.count() - 1, b)
        self.c_filter = QLineEdit(objectName="filter")
        self.c_filter.setPlaceholderText("Filtrar")
        self.c_filter.setMinimumWidth(96)
        self.c_filter.setMaximumWidth(190)
        self.c_filter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        p.actions.addWidget(self.c_filter, 2)
        self.banner = SyncBanner(self)
        p.head.layout().insertWidget(p.head.layout().count() - 1, self.banner)
        self.p_coll = p
        return p

    def _fit_actions(self) -> None:
        """Si no caben todos los botones de la playlist, los secundarios se quedan en su icono."""
        pills = [b for b in (self.c_dl, self.c_mix, self.c_sync) if not b.isHidden()]
        room = self.stack.width() - 76 - self.c_filter.minimumWidth() - 9 * (len(pills) + 3)
        wide = self.c_play.sizeHint().width() + self.c_shuffle.sizeHint().width() + sum(b.full_width() for b in pills)
        for b in pills:
            b.set_compact(wide > room)

    def _build_downloads_page(self) -> QWidget:
        self.d_model = DownloadModel()
        self.d_list = QListView()
        self.d_list.setFrameShape(QListView.Shape.NoFrame)
        self.d_list.setModel(self.d_model)
        self.d_list.setItemDelegate(DownloadDelegate(self.t, self.d_list))
        self.d_list.setUniformItemSizes(True)
        self.d_list.setMouseTracking(True)
        self.d_list.setSelectionMode(QListView.SelectionMode.NoSelection)
        self.d_list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.d_list.setViewportMargins(0, 0, 0, PLAYER_H + 2 * GAP)
        covers().ready.connect(self.d_list.viewport().update)
        p = Page("Descargas", self.d_list)
        self.d_retry = p.button("Reintentar fallidas")
        self.d_clear = p.button("Limpiar terminadas")
        self.d_open = p.button("Abrir carpeta")
        self.p_dl = p
        return p

    def _build_player_bar(self) -> GlassPanel:
        bar = GlassPanel(self.root, self.t, self.fx, radius=min(LOOK.bar_r, PLAYER_H / 2))
        h = QHBoxLayout(bar)
        h.setContentsMargins(15, 8, 20, 8)
        h.setSpacing(14)

        # izquierda: portada + título
        left = QWidget()
        l = QHBoxLayout(left)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(12)
        self.cover = Cover(56, min(28, int(LOOK.bar_r) - 6))
        left.setCursor(Qt.CursorShape.PointingHandCursor)
        left.setToolTip("Lo que está sonando")
        left.mousePressEvent = lambda _e: self.show_page(HOME)
        l.addWidget(self.cover)
        txt = QVBoxLayout()
        txt.setSpacing(1)
        txt.addStretch(1)
        self.now_title = Elided("", objectName="nowTitle")
        self.now_artist = Elided("", objectName="nowArtist")
        for lab in (self.now_title, self.now_artist):
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            txt.addWidget(lab)
        txt.addStretch(1)
        l.addLayout(txt, 1)
        self.b_like = Toggle(self.t, "heart", "Me gusta", 36, 36, 19)
        l.addWidget(self.b_like)
        left.setMinimumWidth(176)
        h.addWidget(left, 3)

        # centro: controles + progreso
        center = QWidget()
        c = QVBoxLayout(center)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        t = self.t
        self.b_shuffle = Toggle(t, "shuffle", "Aleatorio", 40, 36, 18)
        self.b_prev = Toggle(t, "prev", "Anterior", 44, 36, 22)
        self.b_play = PlayButton(t, 40)
        self.b_next = Toggle(t, "next", "Siguiente", 44, 36, 22)
        self.b_repeat = Toggle(t, "repeat", "Repetir", 40, 36, 18)
        for b in (self.b_shuffle, self.b_prev, self.b_play, self.b_next, self.b_repeat):
            row.addWidget(b)
        row.addStretch(1)
        c.addLayout(row)
        prog = QHBoxLayout()
        prog.setSpacing(6)
        self.t_pos = QLabel("0:00", objectName="time")
        self.t_pos.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.t_dur = QLabel("0:00", objectName="time")
        for lab in (self.t_pos, self.t_dur):
            lab.setFixedWidth(40)
            f = lab.font()
            try:  # cifras del mismo ancho: el tiempo no baila mientras avanza
                f.setFeature(QFont.Tag("tnum"), 1)
            except (AttributeError, TypeError):
                pass
            lab.setFont(f)
        self.seek = Bar(t)
        self.seek.hover_changed.connect(self._seek_hover)
        self._seek_hover_frac: float | None = None
        prog.addWidget(self.t_pos)
        prog.addWidget(self.seek, 1)
        prog.addWidget(self.t_dur)
        c.addLayout(prog)
        h.addWidget(center, 5)

        # derecha: ecualizador, modo DJ, gaming y volumen
        right = QWidget()
        rr = QHBoxLayout(right)
        rr.setContentsMargins(0, 0, 0, 0)
        rr.setSpacing(1)
        rr.addStretch(1)
        self.b_eq = Toggle(t, "eq", "Ecualizador", 38, 36, 18)
        self.b_dj = Toggle(t, "dj", "Modo DJ", 38, 36, 18)
        self.b_game = Toggle(t, "gamepad", "Modo gaming", 38, 36, 19)
        self.b_bg = Toggle(t, "moon", "Segundo plano", 38, 36, 18)
        self.b_vol = Toggle(t, "volume", "Silenciar", 38, 36, 18)
        self.b_game.clicked.connect(self.shell.go_gaming)
        self.b_bg.clicked.connect(self.shell.go_background)
        self.vol = Bar(t, live=True, gradient=False, wheel_step=0.05)
        self.vol.setFixedWidth(92)
        for b in (self.b_eq, self.b_dj, self.b_game, self.b_bg, self.b_vol, self.vol):
            rr.addWidget(b)
        h.addWidget(right, 3)
        return bar

    def _build_eq(self) -> GlassPanel:
        panel = GlassPanel(self.root, self.t, self.fx, radius=LOOK.panel_r, strong=True)
        v = QVBoxLayout(panel)
        v.setContentsMargins(0, 0, 0, 0)
        self.eq = EqPanel(self.t, self.player)
        v.addWidget(self.eq)
        panel.hide()
        return panel

    def toggle_eq(self) -> None:
        on = not self.eq_panel.isVisible()
        if on:
            self.eq.sync()
            self._arrange()
            self.eq_panel.raise_()
        self.eq_panel.setVisible(on)

    # ------------------------------------------------------------ conexiones
    def _wire(self) -> None:
        pl = self.player
        for sig, slot in ((pl.now_changed, self._on_now), (pl.state_changed, self._on_state),
                          (pl.queue_changed, self._refresh_queue), (pl.position, self._on_position),
                          (pl.toast, self.toast.show_message), (pl.job_changed, self._on_job),
                          (pl.library_changed, self._on_library_changed), (pl.scanning, self._on_scanning),
                          (pl.sync.changed, self._on_sync), (pl.mixing.changed, self._on_mixing),
                          (pl.likes_changed, self._on_likes)):
            sig.connect(slot)
            self._conns.append((sig, slot))

        self.b_play.clicked.connect(pl.toggle_pause)
        self.b_next.clicked.connect(pl.next)
        self.b_prev.clicked.connect(pl.prev)
        self.b_shuffle.clicked.connect(pl.toggle_shuffle)
        self.b_repeat.clicked.connect(pl.cycle_repeat)
        self.b_vol.clicked.connect(pl.toggle_mute)
        self.vol.seek.connect(lambda f: pl.set_volume(int(round(f * 100))))
        self.seek.seek.connect(self._seek_fraction)
        self.b_dj.clicked.connect(pl.toggle_dj)
        self.b_like.clicked.connect(self.like_current)
        self.b_eq.clicked.connect(self.toggle_eq)
        self.q_save.clicked.connect(lambda: pl.queue.tracks and self._new_playlist(list(pl.queue.tracks)))

        # buscar
        self.s_list.play_row.connect(self._play_search_row)
        self.s_list.menu.connect(lambda rows, pos: self._track_menu(self.s_list, rows, pos))
        self.s_play.clicked.connect(lambda: self._results and pl.play_list(
            self._results.tracks, 0, context=self._results_context(self._results)))
        self.s_queue.clicked.connect(lambda: self._results and pl.enqueue(self._results.tracks))
        self.s_save.clicked.connect(self._save_results)
        self.s_dl.clicked.connect(lambda: self._results and pl.download(
            self._results.tracks, None if self._results.kind == "search" else self._results.name))
        # cola
        self.q_list.play_row.connect(pl.jump)
        self.q_list.delete_rows.connect(pl.remove_from_queue)
        self.q_list.menu.connect(lambda rows, pos: self._track_menu(self.q_list, rows, pos))
        self.q_clear.clicked.connect(pl.clear_queue)
        # biblioteca
        self.c_list.play_row.connect(lambda r: pl.play_list(self.c_list.tracks, r, context=self._coll_context(),
                                                            mix=self._coll_mix()))
        self.c_list.menu.connect(lambda rows, pos: self._track_menu(self.c_list, rows, pos))
        self.c_list.delete_rows.connect(self._remove_from_playlist)
        self.c_play.clicked.connect(self._play_collection)
        self.c_shuffle.clicked.connect(self._shuffle_collection)
        self.c_dl.clicked.connect(self._download_collection)
        self.c_mix.clicked.connect(lambda: self.edit_transitions(self._coll_sel[1]))
        self.c_sync.clicked.connect(lambda: sync_sheet(self, self._coll_sel[1]))
        self._filter_timer = QTimer(self, singleShot=True, interval=120)
        self._filter_timer.timeout.connect(self._apply_filter)
        self.c_filter.textChanged.connect(lambda _t: self._filter_timer.start())
        # descargas
        self.d_retry.clicked.connect(lambda: pl.downloader and pl.downloader.retry_failed())
        self.d_clear.clicked.connect(self._clear_downloads)
        self.d_open.clicked.connect(self._open_downloads)

    def _shortcuts(self) -> None:
        pl = self.player
        self.commands = {
            "play": pl.toggle_pause, "next": pl.next, "prev": pl.prev,
            "forward": lambda: pl.seek_relative(10), "rewind": lambda: pl.seek_relative(-10),
            "louder": lambda: pl.set_volume(pl.volume + 5), "quieter": lambda: pl.set_volume(pl.volume - 5),
            "mute": pl.toggle_mute, "shuffle": pl.toggle_shuffle, "repeat": pl.cycle_repeat, "dj": pl.toggle_dj,
            "eq": self.toggle_eq, "like": self.like_current, "find": self.focus_search,
            "home": lambda: self.show_page(HOME), "search": lambda: self.show_page(SEARCH),
            "queue": lambda: self.show_page(QUEUE), "songs": lambda: self._select_collection(("all", None)),
            "downloads": lambda: self.show_page(DOWNLOADS), "settings": lambda: self.show_page(SETTINGS),
            "new": self._new_playlist, "folder": self._pick_folder, "gaming": self.shell.go_gaming,
            "background": self.shell.go_background, "quit": self.shell.quit,
        }
        self._menu_actions = system.menu_bar(self, self.commands)  # macOS: la barra de menús de arriba
        self._bound: list[QShortcut] = []
        self.bind_keys()
        for key, fn in ((Qt.Key.Key_MediaPlay, pl.toggle_pause),
                        (Qt.Key.Key_MediaTogglePlayPause, pl.toggle_pause),
                        (Qt.Key.Key_MediaPause, pl.toggle_pause),
                        (Qt.Key.Key_MediaNext, pl.next),
                        (Qt.Key.Key_MediaPrevious, pl.prev)):
            QShortcut(QKeySequence(key), self, activated=fn)
        QShortcut(QKeySequence("Escape"), self.root, activated=self._escape)

    def bind_keys(self, on: bool = True) -> None:
        """Pone los atajos como están en los ajustes. Con `on=False`, los suelta (se está grabando uno nuevo)."""
        for old in self._bound:
            old.setEnabled(False)
            old.deleteLater()
        self._bound = []
        for i, fn in self.commands.items():
            keys = self.shell.keys.keys(i) if on else []
            action = self._menu_actions.get(i)
            if action is not None:
                mine = next((k for k in keys if for_menu(k)), None)
                action.setShortcut(QKeySequence(mine or ""))
                keys = [k for k in keys if k != mine]
            self._bound += [QShortcut(QKeySequence(k), self, activated=fn) for k in keys]
        tip = self.shell.keys.tip
        self.b_prev.set_state(False, tip=tip("Anterior", "prev"))
        self.b_next.set_state(False, tip=tip("Siguiente", "next"))
        self.b_shuffle.setToolTip(tip("Aleatorio", "shuffle"))
        self.b_game.set_state(False, tip=tip("Modo gaming: cierra la ventana y la música casi no gasta", "gaming"))
        self.b_bg.set_state(False, tip=tip("Segundo plano: cierra la ventana y sigue sonando", "background"))
        self._on_state()
        self._show_heart()

    # ------------------------------------------------------------ navegación
    def show_page(self, page: int) -> None:
        home = page == HOME
        self.stack.setCurrentIndex(page)
        # «Sonando» va limpio: ni buscador ni reproductor, que ahí están en grande
        self.header.setVisible(not home)
        self.bar.setVisible(not home)
        self._show_modes()
        self.ambient.set_vivid(home)
        self.eq_panel.hide()
        self.search.deselect()
        self.toast.bottom_margin = 28 if home else PLAYER_H + 2 * GAP + 8
        self._arrange()
        for p, b in self.nav.items():
            b.setChecked(p == page or (p == SEARCH and page == PROFILE))
        if page != COLLECTION:
            self.collections.clearSelection()
        if page == SEARCH and not self.s_list.tracks:
            self._welcome()
            self.focus_search()
        elif home:
            self.home.setFocus()

    def _show_modes(self) -> None:
        """Canciones / Usuario: al empezar y mientras se escribe; con resultados a la vista, fuera."""
        self.modes.setVisible(self.stack.currentIndex() == SEARCH)

    def _escape(self) -> None:
        if self.root.sheet is not None:
            self.root.sheet.finish(None)
        elif self.eq_panel.isVisible():
            self.eq_panel.hide()
        elif self.search.hasFocus():
            self._leave_search()

    def focus_search(self) -> None:
        if self.stack.currentIndex() in (HOME, SETTINGS):
            self.show_page(SEARCH)
            return
        self.search.setFocus()
        self.search.selectAll()

    def _leave_search(self) -> None:
        self.search.clear()
        page = self.stack.currentWidget()
        lst = {self.p_search: self.s_list, self.p_queue: self.q_list, self.p_coll: self.c_list}.get(page)
        if lst is not None:
            lst.setFocus()

    # ------------------------------------------------------------ reproductor
    def _on_now(self, track: Track | None) -> None:
        self.cover.set_track(track)
        self._ambient_cover()
        if track is None:
            self.now_title.setText("Nada sonando")
            self.now_artist.setText("Busca algo para empezar")
            self.setWindowTitle("BeatShell")
        else:
            self.now_title.setText(track.title)
            self.now_title.setToolTip(track.title)
            self.now_artist.setText(track.display_artist)
            self.setWindowTitle(f"{track.title} · {track.display_artist}")
        self._mark_playing()
        self._show_heart()

    def like_current(self) -> None:
        if (cur := self.player.queue.current) is not None:
            self.player.like([cur])

    def _show_heart(self) -> None:
        cur = self.player.queue.current
        on = self.player.playlists.is_liked(cur)
        self.b_like.setVisible(cur is not None)
        self.b_like.set_state(on, "heart-on" if on else "heart", self.shell.keys.tip("Ya no me gusta" if on else "Me gusta", "like"))

    def _on_likes(self) -> None:
        """Se ha dado o quitado un me gusta."""
        self._show_heart()
        self._refresh_collections()
        pl = self.player.playlists.get(self._coll_mix())
        if pl is not None and pl.liked and self.stack.currentIndex() == COLLECTION:
            self._load_collection()
        for lst in (self.s_list, self.q_list, self.c_list):
            lst.viewport().update()

    def _ambient_cover(self) -> None:
        """La portada de lo que suena da color al fondo de toda la ventana."""
        track = self.player.queue.current
        if track is None:
            self.ambient.set_cover(None, None)
            return
        img = covers().image(track)
        if img is not None:
            self.ambient.set_cover(f"{track.key}|{track.thumb}", img)

    def _mark_playing(self) -> None:
        cur = self.player.queue.current
        anim = self.player.playing and self.fx.animations
        key = cur.key if cur else None
        self.s_list.set_playing(key, animate=anim)
        self.c_list.set_playing(key, animate=anim)
        self.q_list.set_playing(key, cur.uid if cur else None, animate=anim)

    def _on_state(self) -> None:
        pl = self.player
        playing = pl.engine is not None and pl.engine.active and not pl.engine.paused
        loading = pl.loading is not None or (pl.engine is not None and pl.engine.active and pl.engine.buffering)
        self.b_play.set_icon_name("pause" if playing or pl.loading else "play")
        self.b_play.set_loading(loading)
        self.seek.set_loading(loading)
        tip = self.shell.keys.tip
        self.b_play.setToolTip("Cargando…" if loading else tip("Reproducir o pausar", "play"))
        self.b_shuffle.set_state(pl.queue.shuffle)
        rep = pl.queue.repeat
        self.b_repeat.set_state(rep != "off", "repeat-one" if rep == "one" else "repeat",
                                tip({"off": "Repetir: no", "all": "Repetir: toda la cola",
                                     "one": "Repetir: esta canción"}[rep], "repeat"))
        self.show_volume(self.vol, self.b_vol)
        self.b_eq.set_state(pl.cfg.eq_preset != eq.DEFAULT, tip=tip(f"Ecualizador: {pl.cfg.eq_preset}", "eq"))
        self.b_dj.set_state(pl.cfg.dj_mode, tip=tip("Modo DJ: fundidos, volumen igualado y radio infinita", "dj"))
        if self.eq_panel.isVisible():
            self.eq.sync()
        self._mark_playing()

    def show_volume(self, bar: Bar, button: Toggle) -> int:
        """Pone al día una barra de volumen y su altavoz (el reproductor y «Sonando» tienen cada uno los suyos)."""
        vol, keys = 0 if self.player.muted else self.player.volume, self.shell.keys
        bar.set_fraction(vol / 100)
        arrows = " ".join(k for k in (keys.text("louder"), keys.text("quieter")) if k)
        bar.setToolTip(f"Volumen {vol} %  ·  rueda del ratón" + (f" o {arrows}" if arrows else ""))
        button.set_state(False, "mute" if vol == 0 else "volume-low" if vol < 45 else "volume",
                         keys.tip("Silenciar", "mute"))
        return vol

    def _on_position(self, pos: float, dur) -> None:  # noqa: ANN001
        if not self.bar.isVisible():
            return
        if self.player.loading is not None:
            self._clock("…")
            self.seek.set_fraction(0)
        elif self.seek.dragging:
            self._time_preview(dur, self.seek.fraction)
        else:
            self.seek.set_fraction(pos / dur if dur else 0)
            if self._seek_hover_frac is not None and dur:
                self._time_preview(dur, self._seek_hover_frac)
            else:
                self._clock(fmt_time(pos))
        total = fmt_time(dur) if dur else "--:--"
        if self.t_dur.text() != total:
            self.t_dur.setText(total)

    def _clock(self, text: str, accent: bool = False) -> None:
        """Solo toca el reloj si cambia: llega veinte veces por segundo."""
        want = f"color: {self.t.accent};" if accent else ""
        if self.t_pos.styleSheet() != want:
            self.t_pos.setStyleSheet(want)
        if self.t_pos.text() != text:
            self.t_pos.setText(text)

    def _time_preview(self, dur, frac: float) -> None:  # noqa: ANN001
        """Mientras apuntas o arrastras, el reloj enseña adónde saltarías (en el acento)."""
        self._clock(fmt_time((dur or 0) * frac), accent=True)

    def _seek_hover(self, frac) -> None:  # noqa: ANN001
        self._seek_hover_frac = frac

    def _seek_fraction(self, frac: float) -> None:
        eng = self.player.engine
        if eng is not None and eng.active and eng.duration:
            self.player.seek(frac * eng.duration)

    def _refresh_queue(self) -> None:
        q = self.player.queue
        self.q_list.set_tracks(q.tracks, keep_scroll=True)
        self.p_queue.sub.setText(_summary(q.tracks) if q.tracks else "")
        self.q_save.setVisible(bool(q.tracks))
        self.q_clear.setVisible(bool(q.tracks))
        self.p_queue.fit()
        self._mark_playing()

    # ------------------------------------------------------------ búsqueda
    def _submit_search(self) -> None:
        text = self.search.text().strip()
        if self.user_mode and text and classify(text)[0] == "search":
            self._find_users(text)
        elif self.submit(text):
            self.search.clear()

    def _expand(self, text: str, then) -> bool:  # noqa: ANN001
        """Un enlace corto de Spotify (spotify.link/…) no dice qué es: se abre y se sigue con el de verdad."""
        from BeatShell.sources import spotify

        if not spotify.is_short(text):
            return False
        self._search_seq += 1
        seq = self._search_seq
        self._loading_results("Abriendo el enlace…")
        workers.run(spotify.full_link, text, done=lambda full: then(full) if seq == self._search_seq else None,
                    fail=lambda e: self._search_failed(str(e), seq))
        return True

    def submit(self, text: str) -> bool:
        """Procesa la barra de arriba. Devuelve True si hay que vaciarla."""
        if not text:
            return False
        candidate = text.strip("'\"")
        if candidate.startswith("~") or os.path.isabs(candidate) or os.path.exists(candidate):
            if self._open_path(Path(candidate).expanduser()):
                return True
        quick = text.startswith("+")
        if quick:
            text = text[1:].strip()
        if self._expand(text, self.submit):
            return True
        kind, value = classify(text)
        self._search_seq += 1
        seq = self._search_seq
        if kind == "search":
            self._loading_results(f"Buscando «{value}»…")

            def run() -> Collection:
                from BeatShell.sources import youtube

                return Collection(name=value, tracks=youtube.search(value, 25), kind="search")

            workers.run(run, done=lambda col: self._show_results(col, quick, seq),
                        fail=lambda e: self._search_failed(str(e), seq))
            return False
        if kind == "spotify_user":  # un perfil no se reproduce: se eligen sus playlists
            self._open_profile(value)
            return True
        if kind in ("youtube_playlist", "spotify"):
            single = kind == "spotify" and value.startswith("track:")
            if not single:
                self._loading_results("Leyendo la playlist…" if kind == "youtube_playlist" else "Leyendo Spotify…")
            cfg = self.player.cfg

            def run_col() -> Collection:
                if kind == "spotify":
                    from BeatShell.sources import spotify

                    col = spotify.fetch(value, cfg.spotify_client_id, cfg.spotify_client_secret)
                else:
                    from BeatShell.sources import youtube

                    col = youtube.playlist(value)
                if not col.tracks:
                    raise RuntimeError("No tiene canciones disponibles")
                return col

            def got(col: Collection) -> None:
                if single:
                    self.player.enqueue([col.tracks[0]])
                    return
                if spotify_web.is_cut(col) and spotify_web.available():
                    # más de 100 canciones: el resto se lee de la web de Spotify
                    self._loading_results(f"Leyendo las {col.total} canciones…")
                    spotify_web.complete(col, show, lambda n: self._loading_results(
                        f"Leyendo canciones… {n}/{col.total}"))
                    return
                show(col)

            def show(col: Collection) -> None:
                self._show_results(col, False, seq)
                if col.note:
                    self.toast.show_message(col.note, True)
                if kind == "spotify" and col.kind == "playlist":
                    from BeatShell.sources import spotify

                    # portadas de cada canción (el embed no las trae); se pintan al llegar
                    workers.run(spotify.fill_covers, col.tracks,
                                done=lambda _r: self.s_list.viewport().update())

            workers.run(run_col, done=got, fail=lambda e: self._search_failed(str(e), seq))
            return True
        self.toast.show_message("Abriendo enlace…")

        def run_video() -> Track:
            from BeatShell.sources import youtube

            return youtube.video_track(value)

        workers.run(run_video, done=lambda t: self.player.enqueue([t]),
                    fail=lambda e: self.toast.show_message(f"No se pudo abrir: {e}", True))
        return True

    def _loading_results(self, message: str) -> None:
        self.show_page(SEARCH)
        self.p_search.title.setText(message)
        self.p_search.sub.setText("")
        self.s_list.empty_text = ""
        self.s_list.set_tracks([])
        for b in (self.s_play, self.s_queue, self.s_save, self.s_dl):
            b.hide()
        self.p_search.fit()

    def _search_failed(self, error: str, seq: int) -> None:
        if seq != self._search_seq:
            return
        self.p_search.title.setText("No se pudo abrir")
        self.p_search.sub.setText(error[:200])
        self.s_list.empty_text = "Revisa la conexión o prueba otra búsqueda"
        self.s_list.viewport().update()

    def _show_results(self, col: Collection, quick: bool, seq: int) -> None:
        if seq != self._search_seq:
            return
        self._results = col
        self.shell.results = col
        self.p_search.title.setText(col.name if col.kind != "search" else f"«{col.name}»")
        label = {"album": "Álbum", "playlist": "Playlist"}.get(col.kind, "Resultados de YouTube")
        owner = f" · {col.owner}" if col.owner else ""
        n = len(col.tracks)
        count = _summary(col.tracks) if col.kind != "search" else f"{n} resultado{'s' if n != 1 else ''}"
        self.p_search.sub.setText(f"{label}{owner} · {count}")
        self.s_list.empty_text = "Sin resultados"
        self.s_list.set_tracks(col.tracks)
        is_col = col.kind != "search"
        self.s_play.setVisible(is_col)
        self.s_queue.setVisible(is_col)
        self.s_save.setVisible(is_col)
        self.s_dl.setVisible(is_col)
        self.p_search.fit()
        self._mark_playing()
        if quick and col.tracks:
            self.player.enqueue([col.tracks[0]])
        elif col.tracks and self.search.hasFocus():
            self.s_list.setFocus()
            self.s_list.select_first()

    def _play_search_row(self, row: int) -> None:
        col = self._results
        if col is None or row >= len(col.tracks):
            return
        if col.kind == "search":
            self.player.play_now(col.tracks[row], context=self._results_context(col))
        else:
            self.player.play_list(col.tracks, row, context=self._results_context(col))

    def _save_results(self) -> None:
        col = self._results
        if col is None:
            return
        kind = ALBUM if col.kind == "album" else PLAYLIST
        if self.player.playlists.find(kind, col.name, col.owner if kind == ALBUM else ""):
            self.toast.show_message("Ya está en tu biblioteca")
            return
        p = self.player.playlists.create(col.name, col.tracks, source_url=col.url, kind=kind,
                                         artist=col.owner if kind == ALBUM else "", thumb=col.thumb)
        self._refresh_collections()
        self.toast.show_message(f"«{p.name}» guardada en tu biblioteca")

    # ------------------------------------------------------------ rutas y arrastrar
    def _open_path(self, path: Path) -> bool:
        if path.is_dir():
            self.player.add_folder(str(path))
            return True
        if path.is_file() and path.suffix.lower() in (".m3u", ".m3u8", ".json"):
            self._import_playlist(str(path))
            return True
        if path.is_file() and path.suffix.lower() in AUDIO_EXTS:
            self.player.enqueue([track_from_file(path)])
            return True
        return False

    def dragEnterEvent(self, e) -> None:  # noqa: ANN001, N802
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: ANN001, N802
        md = e.mimeData()
        files = [Path(u.toLocalFile()) for u in md.urls() if u.isLocalFile()]
        if files:
            audio = [f for f in files if f.is_file() and f.suffix.lower() in AUDIO_EXTS]
            if audio:
                self.player.enqueue([track_from_file(f) for f in sorted(audio)])
            for f in files:
                if f not in audio:
                    self._open_path(f)
            return
        text = md.text() or (md.urls()[0].toString() if md.urls() else "")
        if text:
            self.submit(text.strip())

    # ------------------------------------------------------------ biblioteca
    def _refresh_collections(self) -> None:
        lib, store = self.player.library, self.player.playlists
        sel = self._coll_sel if self.stack.currentIndex() == COLLECTION else None
        self.collections.blockSignals(True)
        self.collections.clear()

        def add(text: str, sub: str, art: tuple, data: tuple, tip: str = "", mark: str = "") -> None:
            it = QListWidgetItem(text)
            it.setData(ROLE_MARK, mark)
            it.setData(Qt.ItemDataRole.UserRole, data)
            it.setData(ROLE_SUB, sub)
            it.setData(ROLE_ART, art)
            it.setToolTip(tip or text)
            self.collections.addItem(it)
            if data == sel:
                it.setSelected(True)

        n = lib.count()
        add("Todas las canciones", f"{n} canciones en tu equipo", ([], "", "note", False),
            ("all", None))
        for f in lib.folders:
            add(f.name, "Carpeta", ([], "", "folder", False), ("dir", f.id), f.path)
        order = {PLAYLIST: 0, ALBUM: 1, ARTIST: 2}
        items = sorted((p for p in store.items if p.kind != FOLDER),
                       key=lambda p: (not p.liked, order.get(p.kind, 9), p.name.lower()))
        for p in items:
            add(p.name, self._kind_line(p), self._art(p), ("pl", p.id),
                f"{self._kind_line(p)} · {len(p.tracks)} canciones"
                + ("" if not p.sync else " · Ha cambiado en Spotify" if p.sync.pending else " · Sincronizada con Spotify"),
                "" if not p.sync else "news" if p.sync.pending or p.sync.gone else "sync")
        self.collections.blockSignals(False)

    @staticmethod
    def _kind_line(p) -> str:  # noqa: ANN001
        """«Playlist · autor», como en Spotify."""
        kind = KIND_NAME.get(p.kind, "Playlist")
        if p.kind == ARTIST:
            return kind
        if p.artist:
            return f"{kind} · {p.artist}"
        return f"{kind} · {len(p.tracks)} canciones"

    @staticmethod
    def _art(p) -> tuple:  # noqa: ANN001
        if p.liked and not p.custom_thumb:
            return [], "", "heart-on", False
        sources = mosaic_sources(p.image, p.tracks)
        return sources, f"{p.artist}|{p.name}", None, p.kind == ARTIST

    # ------------------------------------------------------------ inicio
    def _coll_context(self) -> PlayContext:
        """De dónde suena lo que se pone desde la página de colección."""
        kind, ident = self._coll_sel
        if kind == "pl" and (p := self.player.playlists.get(ident)):
            return PlayContext(KIND_NAME.get(p.kind, "Playlist"), p.name,
                               p.artist if p.kind != ARTIST else "", p.image, p.tracks[:24], ("pl", ident))
        if kind == "dir" and (f := self.player.library.folder(ident)):
            return PlayContext("Carpeta", f.name, sel=("dir", ident))
        return PlayContext("Tu música", "Todas las canciones", sel=("all", None))

    @staticmethod
    def _results_context(col: Collection) -> PlayContext:
        if col.kind == "search":
            return PlayContext("Búsqueda", f"«{col.name}»", sel=("search",))
        return PlayContext("Álbum" if col.kind == "album" else "Playlist", col.name, col.owner,
                           col.thumb, col.tracks[:24], ("search",))

    def _coll_mix(self) -> str | None:
        """La playlist que se está viendo, si lo es: de ella salen las transiciones."""
        kind, ident = self._coll_sel
        return ident if kind == "pl" else None

    def _open_context(self, sel: tuple) -> None:
        if sel and sel[0] == "search":
            self.show_page(SEARCH)
        elif sel:
            self._select_collection(sel)

    def _home_tint(self, colors) -> None:  # noqa: ANN001
        """La pantalla de inicio pide teñir la app con su portada (o volver al tema elegido)."""
        if colors:
            self.shell.tint(style.cover_theme(self.shell.base_theme(), *colors))
        else:
            self.shell.tint(None)

    def _collection_clicked(self, item: QListWidgetItem) -> None:
        self._select_collection(item.data(Qt.ItemDataRole.UserRole))

    def _select_collection(self, sel: tuple) -> None:
        if sel != self._coll_sel:
            self.c_filter.blockSignals(True)
            self.c_filter.clear()
            self.c_filter.blockSignals(False)
        self._coll_sel = tuple(sel)
        self.show_page(COLLECTION)
        for i in range(self.collections.count()):
            it = self.collections.item(i)
            it.setSelected(tuple(it.data(Qt.ItemDataRole.UserRole)) == self._coll_sel)
        self._load_collection(keep_scroll=False)

    def _load_collection(self, keep_scroll: bool = True) -> None:
        kind, ident = self._coll_sel
        lib, store = self.player.library, self.player.playlists
        p = self.p_coll
        is_pl = kind == "pl"
        if kind == "all":
            tracks, title = lib.tracks(), "Todas las canciones"
            empty = ("Aún no hay música en tu equipo.\nArrastra aquí una carpeta o pulsa + en "
                     "«Tu biblioteca».")
        elif kind == "dir":
            f = lib.folder(ident)
            if f is None:
                return self._select_collection(("all", None))
            tracks, title, empty = lib.tracks(ident), f.name, "Esta carpeta no tiene canciones"
        else:
            pl = store.get(ident)
            if pl is None:
                return self._select_collection(("all", None))
            tracks, title = list(pl.tracks), pl.name
            empty = "Playlist vacía.\nAñade canciones con clic derecho → Añadir a playlist."
        self._coll_tracks = tracks
        p.title.setText(title)
        summary = _summary(tracks) if tracks else ""
        if is_pl:
            p.kind.setText("Playlist pública" if pl.source_url and "spotify" in pl.source_url
                           and pl.kind == PLAYLIST else KIND_NAME.get(pl.kind, "Playlist"))
            owner = f"<b style='color:{self.t.text}'>{_html(pl.artist)}</b> · " if pl.artist else ""
            p.sub.setText(owner + _html(summary))
            sources, seed, tile, round_ = self._art(pl)
            self.c_hero.set_art(sources, seed, tile, round_=round_, editable=True)
        else:
            p.kind.setText("Carpeta" if kind == "dir" else "Tu música")
            p.sub.setText(_html(summary))
            self.c_hero.set_art([], "", "folder" if kind == "dir" else "note")
        self.c_dl.setVisible(is_pl)
        self._sync_buttons(pl if is_pl else None)
        self.c_list.model_.numbered = is_pl
        self.c_list.model_.only_here = pl.only_here if is_pl and pl.sync else None
        self.c_list.model_.liked = None if is_pl and pl.liked else store.is_liked
        self.c_list.empty_text = empty
        self.p_coll.fit()
        self._apply_filter(keep_scroll)

    def _sync_buttons(self, p) -> None:  # noqa: ANN001
        """Los botones que dependen de la playlist (o de los ajustes): transiciones y Spotify."""
        mix = self.player.mixing
        self.c_mix.setVisible(p is not None and self.player.cfg.custom_fades and len(p.tracks) > 1)
        if p is not None:
            mine = mix.pid == p.id
            self.c_mix.set_state(bool(p.transitions) or mine, f"Mezclando {mix.done}/{mix.total}" if mine else "Transiciones")
            busy = p.id in self.player.sync.busy
            self.c_sync.set_state(p.sync is not None, "Comprobando…" if busy and p.sync and not p.sync.pending
                                  else "Sincronizada" if p.sync else "Sincronizar")
        self.c_sync.setVisible(p is not None and p.syncable)
        self._fit_actions()
        if self.banner.show_for(p):
            self.p_coll.head.layout().activate()
            self.p_coll.fit()

    def _on_sync(self, pid: str) -> None:
        self._refresh_collections()
        self._on_mixing(pid)

    def _on_mixing(self, pid: str | None = None) -> None:
        sel = self._coll_sel
        if sel[0] == "pl" and self.stack.currentIndex() == COLLECTION and pid in (None, sel[1]):
            if (p := self.player.playlists.get(sel[1])) is not None:
                self._sync_buttons(p)

    def edit_transitions(self, pid: str | None, index: int = 0) -> None:
        p = self.player.playlists.get(pid)
        if p is None or len(p.tracks) < 2 or self.root.sheet is not None:
            return
        cur = self.player.queue.current
        if not index and cur is not None and cur.mix == pid:  # lo que está sonando
            from BeatShell.transitions import song_id

            index = next((i for i, t in enumerate(p.tracks[:-1]) if song_id(t) == song_id(cur)), 0)
        mixes.TransitionsSheet(self, pid, index).run()
        self._load_collection()

    def _apply_filter(self, keep_scroll: bool = False) -> None:
        q = self.c_filter.text().strip().lower()
        tracks = self._coll_tracks
        if q:
            words = q.split()
            tracks = [t for t in tracks
                      if all(w in f"{t.title} {t.artist} {t.album}".lower() for w in words)]
        self.c_list.set_tracks(tracks, keep_scroll=keep_scroll)
        self._mark_playing()

    def _on_library_changed(self) -> None:
        self._show_heart()
        self._refresh_collections()
        if self.stack.currentIndex() == COLLECTION:
            self._load_collection()

    def _on_scanning(self, on: bool) -> None:
        if on and self.stack.currentIndex() == COLLECTION and self._coll_sel[0] != "pl":
            self.p_coll.sub.setText("Leyendo tu música…")

    def _play_collection(self) -> None:
        if self.c_list.tracks:
            self.player.play_list(self.c_list.tracks, 0, context=self._coll_context(), mix=self._coll_mix())

    def _shuffle_collection(self) -> None:
        if not self.c_list.tracks:
            return
        import random

        if not self.player.queue.shuffle:
            self.player.toggle_shuffle()
        self.player.play_list(self.c_list.tracks, random.randrange(len(self.c_list.tracks)),
                              context=self._coll_context(), mix=self._coll_mix())

    def _download_collection(self) -> None:
        if self._coll_sel[0] == "pl" and (pl := self.player.playlists.get(self._coll_sel[1])):
            self.player.download(pl.tracks, pl.name)

    def _remove_from_playlist(self, rows: list[int]) -> None:
        if self._coll_sel[0] != "pl":
            return
        pid = self._coll_sel[1]
        for t in [self.c_list.tracks[r] for r in rows]:
            self.player.playlists.remove(pid, t.uid)
        self._load_collection()
        self.player.likes_changed.emit()  # puede ser la de los me gusta

    def _collection_menu(self, pos) -> None:  # noqa: ANN001
        item = self.collections.itemAt(pos)
        if item is None:
            return
        kind, ident = item.data(Qt.ItemDataRole.UserRole)
        m = GlassMenu(self)
        m.addAction("Reproducir", lambda: (self._select_collection((kind, ident)), self._play_collection()))
        if kind == "dir":
            f = self.player.library.folder(ident)
            m.addAction("Mostrar en el explorador",
                        lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(f.path)) if f else None)
            m.addAction("Volver a leer", self.player.rescan)
            m.addSeparator()
            m.addAction("Quitar de la biblioteca", lambda: self._remove_folder(ident))
        elif kind == "pl":
            pl = self.player.playlists.get(ident)
            if pl is not None and not pl.liked:
                m.addAction("Renombrar…", lambda: self._rename_playlist(ident))
            m.addAction("Cambiar foto…", lambda: self._change_photo(ident))
            if pl is not None and pl.custom_thumb:
                m.addAction("Quitar foto", lambda: self._remove_photo(ident))
            if pl is not None:
                if self.player.cfg.custom_fades and len(pl.tracks) > 1:
                    m.addAction("Transiciones…", lambda: (self._select_collection((kind, ident)), self.edit_transitions(ident)))
                if pl.syncable:
                    m.addAction("Sincronizar con Spotify…", lambda: sync_sheet(self, ident))
                m.addSeparator()
                if pl.tracks:
                    m.addAction("Compartir…", lambda: self.share_playlist(ident))
            m.addAction("Exportar .m3u8…", lambda: self._export_playlist(ident))
            m.addSeparator()
            m.addAction("Eliminar", lambda: self._delete_playlist(ident))
        else:
            m.addAction("Volver a leer la biblioteca", self.player.rescan)
        m.exec(self.collections.viewport().mapToGlobal(pos))

    def _pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Añadir carpeta de música", str(Path.home()))
        if path:
            self.player.add_folder(path)

    def _remove_folder(self, ident: str) -> None:
        f = self.player.library.folder(ident)
        if f and confirm(self, f"¿Quitar «{f.name}» de la biblioteca?",
                         "Los archivos no se borran de tu equipo.", "Quitar"):
            self.player.library.remove_folder(ident)
            if self._coll_sel == ("dir", ident):
                self._coll_sel = ("all", None)
            self._on_library_changed()

    def _new_playlist(self, tracks: list[Track] | None = None) -> None:
        name = ask_text(self, "Nueva playlist", placeholder="Nombre", ok="Crear")
        if name is None:
            return
        p = self.player.playlists.create(name, tracks or [])
        self._refresh_collections()
        if tracks:
            self.toast.show_message(f"{len(tracks)} añadida(s) a «{p.name}»")
        else:
            self._select_collection(("pl", p.id))

    def _change_photo(self, pid: str) -> None:
        """Foto propia para una playlist/álbum: se recorta en cuadrado y se guarda a 640 px."""
        p = self.player.playlists.get(pid)
        if p is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, f"Foto para «{p.name}»", str(Path.home() / "Pictures"),
                                              "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.heic)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            self.toast.show_message("No se pudo abrir esa imagen", True)
            return
        side = min(img.width(), img.height())
        img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        if side > 640:
            img = img.scaled(640, 640, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        store = self.player.playlists
        store.COVERS_DIR.mkdir(parents=True, exist_ok=True)
        out = store.COVERS_DIR / f"{pid}-{time.time_ns()}.jpg"  # nombre nuevo: sin caché vieja
        if not img.convertToFormat(QImage.Format.Format_RGB32).save(str(out), "JPG", 90):
            self.toast.show_message("No se pudo guardar la foto", True)
            return
        store.set_custom_thumb(pid, str(out))
        self._after_photo(pid)
        self.toast.show_message(f"Foto de «{p.name}» cambiada")

    def _remove_photo(self, pid: str) -> None:
        self.player.playlists.set_custom_thumb(pid, None)
        self._after_photo(pid)

    def _after_photo(self, pid: str) -> None:
        self._refresh_collections()
        if self.stack.currentIndex() == COLLECTION and self._coll_sel == ("pl", pid):
            self._load_collection()

    def _rename_playlist(self, pid: str) -> None:
        p = self.player.playlists.get(pid)
        if p is None:
            return
        name = ask_text(self, "Renombrar", value=p.name, ok="Guardar")
        if name:
            self.player.playlists.rename(pid, name)
            self._refresh_collections()
            if self._coll_sel == ("pl", pid):
                self.p_coll.title.setText(name.strip())
                self.p_coll.fit()

    def _delete_playlist(self, pid: str) -> None:
        p = self.player.playlists.get(pid)
        if p and confirm(self, f"¿Eliminar «{p.name}»?", "Las canciones descargadas no se borran.", "Eliminar"):
            self.player.playlists.delete(pid)
            if self._coll_sel == ("pl", pid):
                self._select_collection(("all", None))
            self.player.likes_changed.emit()

    def _export_playlist(self, pid: str) -> None:
        p = self.player.playlists.get(pid)
        if p is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exportar playlist",
                                              str(Path.home() / f"{p.name}.m3u8"), "Playlist (*.m3u8)")
        if path:
            try:
                out = export_m3u(p, path)
                self.toast.show_message(f"Exportada a {out.name}")
            except OSError as exc:
                self.toast.show_message(f"No se pudo exportar: {exc}", True)

    def share_playlist(self, pid: str) -> None:
        """La playlist con sus transiciones, en un archivo que abre cualquier BeatShell."""
        p = self.player.playlists.get(pid)
        if p is None or not p.tracks:
            return
        import json

        from BeatShell.config import CACHE_DIR
        from BeatShell.services import safe_name

        doc = share(p.name, p.tracks, p.transitions, source_url=None if p.liked else p.source_url, artist=p.artist,
                    kind=p.kind if p.kind == ALBUM else None,
                    thumb=p.thumb if str(p.thumb or "").startswith("http") else None)
        n, m = len(p.tracks), len(doc["playlist"]["transitions"])
        what = f"{n} canci{'ón' if n == 1 else 'ones'}" + (f" y {m} transici{'ón' if m == 1 else 'ones'}" if m else "")
        name = safe_name(p.name, 60) + SHARE_EXT

        def write(path: Path) -> bool:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
                return True
            except OSError as exc:
                self.toast.show_message(f"No se pudo guardar: {exc}", True)
                return False

        def save() -> None:
            s.finish(None)
            path, _ = QFileDialog.getSaveFileName(self, "Compartir playlist", str(Path.home() / name),
                                                  f"Playlist de BeatShell (*{SHARE_EXT})")
            if path and write(Path(path)):
                self.toast.show_message(f"Guardada en {Path(path).name}")

        def copy() -> None:
            s.finish(None)
            path = CACHE_DIR / "shared" / name
            if write(path):
                system.copy_file(path)
                self.toast.show_message("Archivo copiado: pégalo en un chat o en un correo")

        s = Sheet(self, 460)
        s.heading(f"Compartir «{p.name}»", f"{what} en un archivo. Quien lo reciba lo abre con BeatShell, en el ordenador "
                                           "o en el móvil, y le queda igual. No lleva el audio: cada canción se busca allí.")
        row = QHBoxLayout()
        row.setContentsMargins(0, 14, 0, 0)
        row.setSpacing(10)
        for text, fn, main in (("Guardar…", save, False), ("Copiar archivo", copy, True)):
            b = QPushButton(text, objectName="primary" if main else "")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            row.addWidget(b, 1)
        s.v.addLayout(row)
        s.run()

    def _import_shared(self, path: str) -> None:
        import json

        try:
            if Path(path).stat().st_size > 20_000_000:
                raise ValueError("es demasiado grande")
            doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if not is_shared(doc):
                raise ValueError("no es una playlist compartida de BeatShell")
            p, new = self.player.playlists.add_shared(read_shared(doc))
        except (OSError, ValueError) as exc:
            msg = "ese archivo no se entiende" if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)) else str(exc)
            self.toast.show_message(f"No se pudo importar: {msg}", True)
            return
        self._refresh_collections()
        self._select_collection(("pl", p.id))
        n = len(p.transitions)
        if not new:
            self.toast.show_message(f"«{p.name}» ya estaba en tu biblioteca")
        elif n and not self.player.cfg.custom_fades:
            self.toast.show_message(f"«{p.name}» importada. Trae {n} transiciones: para oírlas, activa «Transiciones "
                                    "personalizadas» en Ajustes")
        else:
            self.toast.show_message(f"«{p.name}» importada: {len(p.tracks)} canciones" + (f" y {n} transiciones" if n else ""))

    def _import_playlist(self, path: str | None = None) -> None:
        if path and classify(path)[0] in ("spotify", "spotify_user"):
            self.submit(path) if classify(path)[0] == "spotify_user" else self._import_spotify(path)
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Importar playlist", str(Path.home()),
                                                  f"Playlists (*{SHARE_EXT} *.json *.m3u *.m3u8)")
        if not path:
            return
        if path.lower().endswith(".json"):
            self._import_shared(path)
            return
        try:
            name, tracks, missing = import_m3u(path)
        except (OSError, ValueError) as exc:
            self.toast.show_message(f"No se pudo importar: {exc}", True)
            return
        p = self.player.playlists.create(name, tracks)
        self._refresh_collections()
        self._select_collection(("pl", p.id))
        extra = f" ({missing} no encontradas)" if missing else ""
        self.toast.show_message(f"«{p.name}» importada: {len(tracks)} canciones{extra}", bool(missing))

    def _import_spotify_dialog(self) -> None:
        text = ask_text(self, "Importar de Spotify",
                        "Tu nombre en Spotify, o el enlace de tu perfil, de una playlist o de un álbum.",
                        placeholder="Nombre o enlace", ok="Buscar")
        if text:
            self._import_spotify_text(text)

    def _import_spotify_text(self, text: str) -> None:
        if self._expand(text, self._import_spotify_text):
            return
        kind, value = classify(text)
        if kind == "spotify_user":
            self._open_profile(value)
        elif kind == "spotify":
            self._import_spotify(text)
        elif kind == "search":
            self._set_mode(True)
            self.search.setText(text)
            self._find_users(text)
        else:
            self.toast.show_message("Eso no es un enlace de Spotify", True)

    # ------------------------------------------------------------ perfiles de Spotify
    def _find_users(self, name: str) -> None:
        """Perfiles que encajan con un nombre, para reconocer el propio por la foto y las playlists."""
        from BeatShell.sources import spotify

        if not spotify.username_guesses(name):
            self.toast.show_message("Escribe tu nombre o pega el enlace de tu perfil", True)
            return
        self._search_seq += 1
        seq = self._search_seq
        self._loading_results(f"Buscando a «{name}»…")

        def done(people: list) -> None:
            if seq != self._search_seq:
                return
            self.profile.show_people(name, people)
            self.show_page(PROFILE)

        workers.run(spotify.find_users, name, dict(self.shell.settings.spotify_profiles), done=done, fail=lambda e: self._search_failed(str(e), seq))

    def search_in_spotify(self, name: str, web: bool = False) -> None:
        """Busca a esa persona en Spotify, que solo encuentra perfiles con la sesión iniciada.

        Mientras tanto se espera a que se copie el enlace del perfil, para abrirlo aquí."""
        from BeatShell.sources import spotify

        self._waiting_profile = True
        self._clip_before = QApplication.clipboard().text()
        QDesktopServices.openUrl(QUrl(spotify.search_link(name, app=not web and system.spotify_installed()),
                                      QUrl.ParsingMode.StrictMode))

    def _clipboard_changed(self) -> None:
        self._clip_before = ""  # copiado después de salir, aunque sea lo mismo que ya había
        self._take_copied_profile()

    def _take_copied_profile(self, *_a) -> None:  # noqa: ANN002
        """Se ha copiado algo, o se ha vuelto a la app: ¿es el enlace de un perfil?"""
        if not self._waiting_profile:
            return
        text = QApplication.clipboard().text()
        if text and text != self._clip_before and self._expand(text, self.submit):
            self._waiting_profile = False
            return
        kind, uid = classify(text) if text and text != self._clip_before else ("", "")
        if kind == "spotify_user":
            self._waiting_profile = False
            self.raise_()
            self.activateWindow()
            self._open_profile(uid)

    def _open_profile(self, uid: str) -> None:
        from BeatShell.sources import spotify

        self._search_seq += 1
        seq, cfg = self._search_seq, self.player.cfg
        self._loading_results("Leyendo el perfil de Spotify…")

        def done(prof) -> None:  # noqa: ANN001
            self.shell.settings.remember_profile(prof.id, prof.name)
            if seq == self._search_seq:
                self.profile.show_profile(prof)
                self.show_page(PROFILE)

        workers.run(spotify.user_playlists, uid, cfg.spotify_client_id, cfg.spotify_client_secret,
                    done=done, fail=lambda e: self._search_failed(str(e), seq))

    def _import_profile(self, prof, refs: list, mode: str = "") -> None:  # noqa: ANN001
        """Añade a la biblioteca las playlists marcadas de un perfil."""
        from BeatShell.sources import spotify

        cfg = self.player.cfg
        cfg.save()  # el modo de sincronización elegido, para la próxima
        self.toast.show_message("Leyendo las playlists…")

        def progress(i: int, n: int, name: str) -> None:
            workers.on_main(lambda: self.toast.show_message(f"Añadiendo {i + 1}/{n} · {name}"))

        def read(res) -> None:  # noqa: ANN001
            # las de más de 100 canciones, enteras desde la web de Spotify
            spotify_web.complete_all(res.collections, lambda: done(res), lambda c, n: self.toast.show_message(
                f"Leyendo «{c.name}»: {n}/{c.total}"))

        def done(res) -> None:  # noqa: ANN001
            if not res.collections:
                self.toast.show_message("Spotify no ha dejado leerlas: están vacías o hay que esperar un minuto", True)
                return
            store = self.player.playlists
            store.import_collections(res.collections, folder=prof.name, folder_url=prof.url, folder_thumb=prof.thumb, sync=mode)
            self._refresh_collections()
            first = store.by_url(res.collections[0].url)
            if first is not None:
                self._select_collection(("pl", first.id))
            n = len(res.collections)
            msg = f"«{res.collections[0].name}» añadida" if n == 1 else f"{n} playlists de {prof.name} añadidas"
            if res.failed:
                msg += f" · no se pudieron leer: {', '.join(res.failed)}"
            self.toast.show_message(msg, bool(res.failed))

        workers.run(spotify.import_playlists, refs, cfg.spotify_client_id, cfg.spotify_client_secret, progress,
                    done=read, fail=lambda e: self.toast.show_message(f"No se pudo importar: {e}", True))

    def _import_spotify(self, link: str) -> None:
        from BeatShell.sources import spotify

        self.toast.show_message("Leyendo Spotify…")
        cfg = self.player.cfg

        def done(res) -> None:  # noqa: ANN001
            store = self.player.playlists
            _item, _created, updated = store.import_collections(res.collections)
            self._refresh_collections()
            col = res.collections[0]
            first = store.by_url(col.url)
            if first is not None:
                self._select_collection(("pl", first.id))
            msg = f"«{col.name}» {'actualizada' if updated else 'importada'}: {len(col.tracks)} canciones"
            self.toast.show_message(f"{msg}. {col.note}" if col.note else msg, bool(col.note))

        def read(res) -> None:  # noqa: ANN001
            spotify_web.complete_all(res.collections, lambda: done(res), lambda c, n: self.toast.show_message(
                f"Leyendo «{c.name}»: {n}/{c.total}"))

        workers.run(spotify.import_link, link, cfg.spotify_client_id, cfg.spotify_client_secret, done=read,
                    fail=lambda e: self.toast.show_message(f"No se pudo importar: {e}", True))

    # ------------------------------------------------------------ menú de canciones
    def _track_menu(self, lst: TrackList, rows: list[int], pos) -> None:  # noqa: ANN001
        tracks = [lst.tracks[r] for r in rows if r < len(lst.tracks)]
        if not tracks:
            return
        pl = self.player
        mix = self._coll_mix() if lst is self.c_list else None
        m = GlassMenu(self)
        if lst is self.q_list:
            m.addAction("Reproducir", lambda: pl.jump(rows[0]))
        else:
            m.addAction("Reproducir", lambda: pl.play_list(tracks, 0, mix=mix) if len(tracks) > 1
                        else (self._play_search_row(rows[0]) if lst is self.s_list
                              else pl.play_list(lst.tracks, rows[0], context=self._coll_context(), mix=mix)))
        m.addAction("Reproducir a continuación", lambda: pl.enqueue(tracks, next_=True, mix=mix))
        if lst is not self.q_list:
            m.addAction("Añadir a la cola", lambda: pl.enqueue(tracks, mix=mix))
        m.addSeparator()
        m.addAction("Ya no me gusta" if all(pl.playlists.is_liked(t) for t in tracks) else "Me gusta", lambda: pl.like(tracks))
        sub = m.addMenu("Añadir a playlist")
        sub.addAction("Nueva playlist…", lambda: self._new_playlist(tracks))
        lists = sorted((p for p in pl.playlists.playlists if not p.liked), key=lambda p: p.name.lower())
        if lists:
            sub.addSeparator()
        for p in lists:
            sub.addAction(p.name, lambda pid=p.id, name=p.name: (
                pl.playlists.add(pid, tracks), self._refresh_collections(),
                self.toast.show_message(f"Añadida(s) a «{name}»")))
        remote = [t for t in tracks if not (t.path and os.path.exists(t.path))]
        if remote:
            m.addAction("Descargar MP3", lambda: pl.download(remote))
        local = next((t for t in tracks if t.path and os.path.exists(t.path)), None)
        if local is not None:
            m.addAction("Mostrar en el explorador", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(Path(local.path).parent))))
        if lst is self.q_list:
            m.addSeparator()
            m.addAction("Quitar de la cola", lambda: pl.remove_from_queue(rows))
        elif lst is self.c_list and self._coll_sel[0] == "pl":
            m.addSeparator()
            row = next((i for i, t in enumerate(self._coll_tracks[:-1]) if t is tracks[0]), None)
            if pl.cfg.custom_fades and len(tracks) == 1 and row is not None:
                m.addAction("Transición a la siguiente…", lambda: self.edit_transitions(mix, row))
            p = pl.playlists.get(mix)
            at = next((i for i, t in enumerate(self._coll_tracks) if t is tracks[0]), None)
            if p is not None and not p.liked:
                if len(tracks) == 1 and at is not None and not self.c_filter.text().strip():
                    if at > 0:
                        m.addAction("Subir", lambda: self._move_track(p.id, at, -1))
                    if at < len(p.tracks) - 1:
                        m.addAction("Bajar", lambda: self._move_track(p.id, at, 1))
                m.addAction("Quitar de la playlist", lambda: self._remove_from_playlist(rows))
        m.exec(pos)

    def _move_track(self, pid: str, at: int, delta: int) -> None:
        self.player.playlists.move(pid, at, delta)
        self._load_collection()

    # ------------------------------------------------------------ descargas
    def _on_job(self, job) -> None:  # noqa: ANN001
        self.d_model.upsert(job)
        self._update_downloads_label()

    def _update_downloads_label(self) -> None:
        jobs = self.player.downloader.jobs if self.player.downloader else []
        active = sum(1 for j in jobs if not j.finished)
        self.nav[DOWNLOADS].setText(f"Descargas · {active}" if active else "Descargas")
        self.nav[DOWNLOADS].update()
        finished = sum(1 for j in jobs if j.finished)
        self.d_clear.setVisible(bool(finished))
        failed = sum(1 for j in jobs if j.status == "error")
        self.d_retry.setVisible(bool(failed))
        parts = []
        if active:
            parts.append(f"{active} en curso")
        if failed:
            parts.append(f"{failed} con error")
        self.p_dl.sub.setText(" · ".join(parts) if parts else
                              f"Tus MP3 se guardan en {self.player.cfg.download_dir}")

    def _clear_downloads(self) -> None:
        if self.player.downloader:
            self.player.downloader.clear_finished()
            self.d_model.reset(self.player.downloader.jobs)
            self._update_downloads_label()

    def _open_downloads(self) -> None:
        path = Path(self.player.cfg.download_dir).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    # ------------------------------------------------------------ ventana
    def showEvent(self, e) -> None:  # noqa: ANN001, N802
        super().showEvent(e)
        self._arrange()
        if self._unified:
            system.inset_window_buttons(self)
        system.paint_titlebar(self, self.t.dark, self.t.bg, self.t.text)

    def changeEvent(self, e) -> None:  # noqa: ANN001, N802
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            self.shell.window_hidden(self.isMinimized())
            if self._unified:
                system.inset_window_buttons(self)
            self._side_margins()
            self._arrange()

    def closeEvent(self, e) -> None:  # noqa: ANN001, N802
        if self.shell.close_requested():
            e.accept()
        else:
            e.ignore()

    def teardown(self) -> None:
        """Suelta las conexiones con el reproductor antes de destruir la ventana."""
        if self.root.sheet is not None:
            self.root.sheet.finish(None)  # si se cierra con una pregunta abierta, es que no
        for sig, slot in self._conns:
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._conns.clear()
        for lst in (self.s_list, self.q_list, self.c_list):
            lst.set_playing(None)
        self.home.teardown()
        for sig, slot in ((covers().ready, self._ambient_cover), (self.fx.changed, self._effects_changed),
                          (QApplication.clipboard().dataChanged, self._clipboard_changed),
                          (QApplication.instance().applicationStateChanged, self._take_copied_profile)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def retheme(self) -> None:
        """El tema ya cambió (en el sitio): se rehace el fondo y se repinta todo."""
        self.ambient.retheme()
        self._search_icon()
        self._refresh_collections()
        self.home.retheme()
        if self.stack.currentIndex() == COLLECTION:
            self._load_collection()  # el autor de la cabecera lleva el color del tema
        self._on_state()
        self.settings_page.sync()
        system.paint_titlebar(self, self.t.dark, self.t.bg, self.t.text)
        for w in self.findChildren(QWidget):
            w.update()
