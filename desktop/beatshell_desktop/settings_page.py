"""Página de Ajustes: color, rendimiento y gaming, reproducción, descargas y Spotify."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from BeatShell import eq
from BeatShell.config import DATA_DIR

from . import __version__, style, workers
from .look import LOOK
from .shortcuts import GROUPS, NAMES, RESERVED, KeyButton, label
from .widgets import Chip, PaletteCard, Switch, Toggle

if TYPE_CHECKING:
    from .shell import Shell


class SettingsPage(QScrollArea):
    def __init__(self, shell: "Shell") -> None:
        super().__init__(objectName="settings")
        self.shell = shell
        self.t = shell.theme
        self.cfg = shell.player.cfg
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(objectName="settingsBody")
        self.setWidget(body)
        self.v = QVBoxLayout(body)
        self.v.setContentsMargins(30, LOOK.top + LOOK.top_h + 22, 34, 132)
        self.v.setSpacing(6)
        title = QLabel("Ajustes", objectName="pageTitle")
        self.v.addWidget(title)

        self._appearance()
        self._performance()
        self._playback()
        self._downloads()
        self._spotify()
        self._keyboard()
        self._about()
        self.v.addStretch(1)

        self._mem_timer = QTimer(self, interval=2500)
        self._mem_timer.timeout.connect(self.refresh_memory)

    # ------------------------------------------------------------ piezas
    def _section(self, name: str, hint: str = "") -> QVBoxLayout:
        self.v.addWidget(QLabel(name, objectName="setSection"))
        card = QFrame(objectName="setCard")
        card.setMaximumWidth(860)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 8, 20, 8)
        lay.setSpacing(0)
        if hint:
            h = QLabel(hint, objectName="setHint")
            h.setWordWrap(True)
            h.setContentsMargins(0, 8, 0, 4)
            lay.addWidget(h)
        self.v.addWidget(card)
        return lay

    def _row(self, lay: QVBoxLayout, label: str, widget: QWidget, hint: str = "") -> None:
        if lay.count():
            sep = QFrame(objectName="setRowSep")
            lay.addWidget(sep)
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 10)
        row.setSpacing(16)
        txt = QVBoxLayout()
        txt.setSpacing(2)
        name = QLabel(label, objectName="setLabel")
        name.setWordWrap(True)
        txt.addWidget(name)
        if hint:
            h = QLabel(hint, objectName="setHint")
            h.setWordWrap(True)
            txt.addWidget(h)
        row.addLayout(txt, 1)
        row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        w = QWidget()
        w.setLayout(row)
        lay.addWidget(w)

    def _switch(self, on: bool, changed: Callable[[bool], None]) -> Switch:
        s = Switch(self.t)
        s.setChecked(on)
        s.toggled.connect(changed)
        return s

    def _combo(self, items: list[tuple[str, str]], current: str,
               changed: Callable[[str], None], width: int = 240) -> QComboBox:
        c = QComboBox()
        c.setFixedWidth(width)
        for key, label in items:
            c.addItem(label, key)
        idx = c.findData(current)
        c.setCurrentIndex(max(0, idx))
        c.currentIndexChanged.connect(lambda _i: changed(c.currentData()))
        return c

    def _save_cfg(self) -> None:
        try:
            self.cfg.save()
        except OSError as exc:
            self.shell.toast(f"No se pudo guardar: {exc}", True)

    # ------------------------------------------------------------ secciones
    def _appearance(self) -> None:
        sh = self.shell
        lay = self._section("Color", "Cambia toda la ventana y también el icono de la app.")
        grid_w = QWidget()
        self.grid = grid = QGridLayout(grid_w)
        grid.setContentsMargins(0, 8, 0, 10)
        grid.setSpacing(4)
        grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.cards: list[PaletteCard] = []
        for key, (name, _d, _l) in style.PALETTES.items():
            card = PaletteCard(key, name, self.t)
            card.clicked.connect(lambda _=False, k=key: sh.set_theme(palette=k))
            grid.addWidget(card, 0, len(self.cards))
            self.cards.append(card)
        lay.addWidget(grid_w)

        modes = QWidget()
        h = QHBoxLayout(modes)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.mode_chips: dict[str, Chip] = {}
        for key, name in style.MODES.items():
            c = Chip(self.t, "", name)
            c.clicked.connect(lambda _=False, k=key: sh.set_theme(mode=k))
            h.addWidget(c)
            self.mode_chips[key] = c
        self._row(lay, "Aspecto", modes, "«Automático» sigue el modo claro u oscuro de tu sistema.")
        self.glass_switch = self._switch(sh.settings.reduce_glass, lambda on: sh.set_effects(reduce_glass=on))
        self._row(lay, "Reducir transparencia", self.glass_switch,
                  "Cambia el cristal por superficies opacas: se lee mejor y gasta algo menos.")
        self.anim_switch = self._switch(sh.settings.animations, lambda on: sh.set_effects(animations=on))
        self._row(lay, "Animaciones", self.anim_switch,
                  "El espectro, los fundidos entre portadas y las barritas de la canción que suena.")
        self.sync()

    def sync(self) -> None:
        """Pone los controles como están los ajustes (los puede haber cambiado un atajo)."""
        sh = self.shell
        for c in self.cards:
            c.setChecked(c.key == sh.palette_key)
        for key, c in self.mode_chips.items():
            c.setChecked(key == sh.mode)
            c.setEnabled(sh.palette_key != "light")  # «Claro» es clara siempre

    def _performance(self) -> None:
        sh = self.shell
        lay = self._section("Rendimiento")
        game = QPushButton("Activar")
        game.setObjectName("primary")
        game.setCursor(Qt.CursorShape.PointingHandCursor)
        game.clicked.connect(sh.go_gaming)
        self._row(lay, "Modo gaming", game,
                  "Para jugar con música: cierra la ventana del todo, cede el procesador a tu juego, despierta el "
                  "equipo lo mínimo y deja las descargas para después. La música y sus ajustes siguen igual. "
                  "Vuelves desde el icono de la " + ("barra de menús." if sys.platform == "darwin" else "bandeja."))
        go = QPushButton("Activar")
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.clicked.connect(sh.go_background)
        self._row(lay, "Segundo plano", go,
                  "También cierra la ventana y gasta muy poco, pero las descargas siguen. Para trabajar con música "
                  "de fondo.")
        self._row(lay, "Bajo consumo con la ventana abierta",
                  self._switch(sh.settings.low_power, lambda on: sh.set_effects(low_power=on)),
                  "Sin cristal ni animaciones y con el motor de audio en modo económico. Va bien con batería o en "
                  "equipos modestos. El ecualizador y la pausa tardan unas décimas más en oírse.")
        self._row(lay, "Al cerrar la ventana con música sonando",
                  self._combo([("background", "Seguir en segundo plano"), ("gaming", "Pasar a modo gaming"),
                               ("quit", "Salir de BeatShell")], sh.settings.close_action, self._set_close, 260))
        self.mem_label = QLabel("…", objectName="setHint")
        self.mem_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.mem_label.setMinimumWidth(260)
        self._row(lay, "Memoria en uso ahora", self.mem_label,
                  "La ventana, el audio y el lector de YouTube (que se apaga solo cuando descansa).")

    def _set_close(self, value: str) -> None:
        self.shell.settings.close_action = value
        self.shell.settings.save()

    def refresh_memory(self) -> None:
        def show(parts: list[tuple[str, float | None]]) -> None:
            total = sum(v for _k, v in parts if v)
            detail = " · ".join(f"{k} {v or 0:.0f}" for k, v in parts)
            self.mem_label.setText(f"{total:.0f} MB   ({detail})")

        workers.run(self.shell.memory_parts, done=show)  # medir lanza `ps`: fuera del hilo de la UI

    def _playback(self) -> None:
        pl = self.shell.player
        lay = self._section("Reproducción")
        self._row(lay, "Ecualizador",
                  self._combo([(n, n) for n in (*eq.PRESETS, eq.CUSTOM)], self.cfg.eq_preset, pl.set_eq, 200),
                  "Para mover las bandas a mano, el botón del ecualizador en el reproductor.")
        self.dj_switch = self._switch(self.cfg.dj_mode, lambda _on: pl.toggle_dj())
        self._row(lay, "Modo DJ", self.dj_switch,
                  "Fundido entre canciones, volumen nivelado y radio infinita al acabar la cola.")
        fade = QSpinBox()
        fade.setRange(1, 20)
        fade.setSuffix(" s")
        fade.setFixedWidth(90)
        fade.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fade.setValue(int(round(self.cfg.dj_crossfade)))
        fade.valueChanged.connect(self._set_fade)
        self._row(lay, "Duración del fundido", fade, "Segundos que se solapan dos canciones en modo DJ.")
        self.fades_switch = self._switch(self.cfg.custom_fades, self._set_custom_fades)
        self._row(lay, "Transiciones personalizadas", self.fades_switch,
                  "Pone el botón «Transiciones» en tus playlists: cómo se mezcla cada canción con la siguiente, como un DJ. "
                  "Se guardan con la playlist, se comparten con ella y suenan aunque el modo DJ esté apagado.")

    def _set_custom_fades(self, on: bool) -> None:
        self.cfg.custom_fades = on
        self._save_cfg()

    def _set_fade(self, v: int) -> None:
        self.cfg.dj_crossfade = float(v)
        self._save_cfg()

    def _downloads(self) -> None:
        lay = self._section("Descargas")
        self.dir_btn = QPushButton()
        self.dir_btn.setMaximumWidth(300)
        self._show_dir()
        self.dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dir_btn.clicked.connect(self._pick_dir)
        self._row(lay, "Carpeta", self.dir_btn, "Cada playlist o álbum va en su propia subcarpeta.")
        self._row(lay, "Calidad del MP3",
                  self._combo([("0", "Variable V0 · ~245 kbps (recomendada)"), ("320", "Constante · 320 kbps")],
                              self.cfg.mp3_quality, self._set_quality, 300))
        conc = QSpinBox()
        conc.setRange(1, 6)
        conc.setFixedWidth(90)
        conc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        conc.setValue(int(self.cfg.concurrent_downloads))
        conc.valueChanged.connect(self._set_conc)
        self._row(lay, "Descargas a la vez", conc, "Se aplica la próxima vez que abras BeatShell.")

    def _show_dir(self) -> None:
        """La ruta, sin el principio si no cabe."""
        p, home = str(Path(self.cfg.download_dir).expanduser()), str(Path.home())
        self.dir_btn.setToolTip(p)
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.DemiBold)
        self.dir_btn.setText(QFontMetrics(font).elidedText("~" + p[len(home):] if p.startswith(home) else p,
                                                           Qt.TextElideMode.ElideLeft, 250))

    def _pick_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Carpeta de descargas",
                                                str(Path(self.cfg.download_dir).expanduser()))
        if not path:
            return
        self.cfg.download_dir = path
        self._save_cfg()
        self._show_dir()
        self.shell.player._ensure_download_folder()
        self.shell.player.library_changed.emit()

    def _set_quality(self, v: str) -> None:
        self.cfg.mp3_quality = v
        self._save_cfg()

    def _set_conc(self, v: int) -> None:
        self.cfg.concurrent_downloads = int(v)
        self._save_cfg()

    def _spotify(self) -> None:
        lay = self._section(
            "Spotify (opcional)",
            "Sin nada aquí ya puedes abrir canciones, álbumes y playlists de Spotify. Solo hace falta "
            "para playlists de más de 100 canciones: crea una app gratis en developer.spotify.com/dashboard.")
        cid = QLineEdit(self.cfg.spotify_client_id, objectName="setField")
        cid.setPlaceholderText("Client ID")
        cid.setFixedWidth(280)
        cid.editingFinished.connect(lambda: self._set_spotify("spotify_client_id", cid.text()))
        sec = QLineEdit(self.cfg.spotify_client_secret, objectName="setField")
        sec.setPlaceholderText("Client Secret")
        sec.setEchoMode(QLineEdit.EchoMode.Password)
        sec.setFixedWidth(280)
        sec.editingFinished.connect(lambda: self._set_spotify("spotify_client_secret", sec.text()))
        self._row(lay, "Client ID", cid)
        self._row(lay, "Client Secret", sec)

    def _set_spotify(self, key: str, value: str) -> None:
        if getattr(self.cfg, key) != value.strip():
            setattr(self.cfg, key, value.strip())
            self._save_cfg()

    # ------------------------------------------------------------ atajos
    def _keyboard(self) -> None:
        lay = self._section("Atajos de teclado", "Pulsa en una tecla y luego la combinación nueva. Esc la deja como estaba y "
                            + ("⌫" if LOOK.key == "mac" else "Retroceso") + " la quita. Las teclas multimedia funcionan siempre.")
        self.key_rows: dict[str, QHBoxLayout] = {}
        for group, items in GROUPS:
            lay.addWidget(QLabel(group, objectName="setGroup"))
            for n, (i, name, _keys) in enumerate(items):
                if n:
                    lay.addWidget(QFrame(objectName="setRowSep"))
                w = QWidget()
                row = QHBoxLayout(w)
                row.setContentsMargins(0, 5, 0, 5)
                row.setSpacing(7)
                row.addWidget(QLabel(name, objectName="setLabel"), 1)
                keys = QHBoxLayout()
                keys.setSpacing(7)
                row.addLayout(keys)
                self.key_rows[i] = keys
                lay.addWidget(w)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 12, 0, 10)
        foot.addStretch(1)
        self.keys_reset = QPushButton("Restablecer todos")
        self.keys_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.keys_reset.clicked.connect(lambda: self._keys_changed(self.shell.keys.reset()))
        foot.addWidget(self.keys_reset)
        lay.addLayout(foot)
        self._show_keys()

    def _show_keys(self) -> None:
        sc = self.shell.keys
        for i, row in self.key_rows.items():
            old = [row.takeAt(0).widget() for _ in range(row.count())]
            undo = Toggle(self.t, "undo", "Volver al de fábrica", 32, 32, 16)
            undo.clicked.connect(lambda _=False, i=i: self._keys_changed(sc.reset(i)))
            policy = undo.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            undo.setSizePolicy(policy)
            row.addWidget(undo)  # antes de enseñarlo: si no, saldría un momento en una ventana suya
            undo.setVisible(not sc.is_default(i))
            for n, seq in enumerate(sc.keys(i) or [""]):
                b = KeyButton(self.t, seq, NAMES[i])
                b.recording.connect(self._recording)
                b.recorded.connect(lambda new, i=i, n=n: self._record(i, n, new))
                row.addWidget(b)
            if any(w.hasFocus() for w in old):  # el teclado sigue donde estaba, en el botón nuevo
                b.show()
                b.setFocus()
            for w in old:
                w.hide()
                w.deleteLater()
        self.keys_reset.setEnabled(bool(sc.changed))

    def _recording(self, on: bool) -> None:
        """Mientras se elige una combinación, las de ahora no hacen nada."""
        if self.shell.win is not None:
            self.shell.win.bind_keys(not on)

    def _record(self, i: str, n: int, seq: str) -> None:
        sc = self.shell.keys
        if seq in RESERVED:
            self.shell.toast(f"{label(seq)} ya tiene otro uso en tu sistema: elige otra", True)
            return
        keys = sc.keys(i) or [""]
        keys[n] = seq
        self._keys_changed(sc.set(i, keys))

    def _keys_changed(self, robbed: list[str]) -> None:
        self.shell.settings.save()
        if self.shell.win is not None:
            self.shell.win.bind_keys()
        if robbed:
            names = " y ".join(f"«{NAMES[o]}»" for o in robbed)
            self.shell.toast(f"{names} se {'queda' if len(robbed) == 1 else 'quedan'} sin ese atajo: ahora hace otra cosa")
        QTimer.singleShot(0, self._show_keys)  # no desde dentro del botón que se va a borrar

    def _about(self) -> None:
        lay = self._section("BeatShell")
        data = QPushButton("Abrir carpeta de datos")
        data.setCursor(Qt.CursorShape.PointingHandCursor)
        data.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR))))
        self._row(lay, f"Versión {__version__}", data,
                  "Biblioteca, playlists, cola y ajustes, compartidos con la versión de terminal.")
        rescan = QPushButton("Volver a leer")
        rescan.setCursor(Qt.CursorShape.PointingHandCursor)
        rescan.clicked.connect(self.shell.player.rescan)
        self._row(lay, "Biblioteca", rescan, "Busca canciones nuevas en tus carpetas de música.")

    # ------------------------------------------------------------ visibilidad
    def resizeEvent(self, e) -> None:  # noqa: ANN001, N802
        """Los colores, en una fila o en las que hagan falta."""
        room = min(860, self.viewport().width() - 64) - 40
        cols = max(1, (room + 4) // (self.cards[0].width() + 4))
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // cols, i % cols)
        super().resizeEvent(e)

    def showEvent(self, e) -> None:  # noqa: ANN001, N802
        super().showEvent(e)
        self.dj_switch.blockSignals(True)
        self.dj_switch.setChecked(self.cfg.dj_mode)
        self.dj_switch.blockSignals(False)
        self.refresh_memory()
        self._mem_timer.start()

    def hideEvent(self, e) -> None:  # noqa: ANN001, N802
        self._mem_timer.stop()
        super().hideEvent(e)
