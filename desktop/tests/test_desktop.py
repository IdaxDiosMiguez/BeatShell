"""Pruebas de la ventana sin pantalla, sin red y sin sonido.

    PYTHONPATH=src:desktop QT_QPA_PLATFORM=offscreen python -m unittest discover desktop/tests
"""

import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["BEATSHELL_HOME"] = tempfile.mkdtemp(prefix="beatshell-test-")

import numpy as np  # noqa: E402
from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from BeatShell.config import DATA_DIR, Config  # noqa: E402
from BeatShell.library import save_session  # noqa: E402
from BeatShell.models import Track  # noqa: E402
from BeatShell.sources import Collection  # noqa: E402
from BeatShell.sources.spotify import NotFound, Profile  # noqa: E402
from BeatShell.sync import Change, Sync  # noqa: E402
from BeatShell.transitions import Transition, song_id  # noqa: E402
from BeatShell.waveform import RATE, Waveform  # noqa: E402
from beatshell_desktop import app as A  # noqa: E402
from beatshell_desktop import glass, logo, mixes, shortcuts, spotify_web, style, system, workers  # noqa: E402
from beatshell_desktop.settings import PATH, DesktopSettings  # noqa: E402
from beatshell_desktop.shell import App, Shell, set_font  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def wait(sec: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(sec * 1000), loop.quit)
    loop.exec()


def beats(bpm: float, seconds: float) -> np.ndarray:
    """Un bombo en cada golpe."""
    d = (np.arange(int(seconds * RATE)) / RATE) % (60 / bpm)
    return np.sin(2 * np.pi * 55 * d) * np.exp(-d * 18) * 0.5


def luminance(c: str) -> float:
    q = QColor(c)
    r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (q.redF(), q.greenF(), q.blueF()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class LongPlaylist(unittest.TestCase):
    def test_first_gap(self):
        """A qué altura vuelve el lector de la web a por las filas que se saltó."""
        rows = dict.fromkeys(range(2, 502))  # 500 filas; la primera es la 2
        self.assertIsNone(spotify_web.first_gap(rows, 500))
        self.assertIsNone(spotify_web.first_gap({}, 500))
        for i in (460, 461, 470):
            del rows[i]
        self.assertAlmostEqual(spotify_web.first_gap(rows, 500), 458 / 500)
        self.assertAlmostEqual(spotify_web.first_gap(dict.fromkeys(range(2, 100)), 500), 98 / 500)


class Look(unittest.TestCase):
    def test_every_palette_is_readable(self):
        for key, (_name, dark, light) in style.PALETTES.items():
            for t in (dark, light):
                for surface in (t.bg, t.solid):
                    for role in ("text", "muted", "faint", "accent", "error"):
                        self.assertGreaterEqual(contrast(getattr(t, role), surface), 4.5, f"{key} {t.dark} {role} {surface}")
                self.assertGreaterEqual(contrast(t.accent_text, t.accent), 4.5, key)
                self.assertEqual(len(t.lights), 3)
            self.assertIn(key, logo.COLORS)

    def test_same_colors_and_drawing_as_android(self):
        src = ROOT / "android/app/src/main/java/io/github/idaxdiosmiguez/beatshell/ui"
        if not src.exists():
            self.skipTest("sin la versión de Android")
        palette = (src / "AppPalette.kt").read_text("utf-8")
        self.assertEqual(palette.split('ART = """')[1].split('"""')[0].split(), logo.ART)
        for key, colors in logo.COLORS.items():
            if key == "beatshell":  # la violeta solo existe en terminal y escritorio
                continue
            line = next(x for x in palette.splitlines() if f'("{key}"' in x)
            self.assertEqual([f"#{c}" for c in re.findall(r"0xFF([0-9A-F]{6})", line)], list(colors), key)

    def test_old_settings_become_a_palette(self):
        cases = {"auto": ("gameboy", "auto"), "dark": ("neon", "dark"), "ice": ("ice", "dark"), "light": ("neon", "light")}
        for old, want in cases.items():
            PATH.write_text(json.dumps({"theme": old, "animations": False, "geometry": "x"}))
            s = DesktopSettings.load()
            self.assertEqual((s.palette, s.mode, s.animations, s.geometry), (*want, False, "x"), old)
        for bad in ('{"palette": "rara", "mode": 3, "close_action": "?"}', "[]", "{", ""):
            PATH.write_text(bad)
            s = DesktopSettings.load()
            self.assertEqual((s.palette, s.mode, s.close_action), ("gameboy", "auto", "background"), bad)
        PATH.unlink()


class Optics(unittest.TestCase):
    def test_blur_keeps_flat_color_and_spreads_a_dot(self):
        flat = np.full((20, 30, 3), 90.0, dtype=np.float32)
        np.testing.assert_allclose(glass.box_blur(flat, 4), 90, atol=0.05)
        dot = np.zeros((31, 31, 3), dtype=np.float32)
        dot[15, 15] = 255
        out = glass.box_blur(dot, 3)
        self.assertLess(out[15, 15, 0], 30)
        np.testing.assert_allclose(out[:, :, 0], out[::-1, ::-1, 0], atol=0.02)
        self.assertEqual(glass.box_blur(np.ones((1, 5, 3), dtype=np.float32), 9).shape, (1, 5, 3))

    def test_lens_bends_only_near_the_edge(self):
        sy, sx = glass._lens(120, 24, 12, 5, 7)
        self.assertEqual((sy[12, 60], sx[12, 60]), (12, 60))
        self.assertNotEqual((sy[0, 60], sx[0, 60]), (0, 60))
        self.assertTrue(((sy >= 0) & (sy < 24) & (sx >= 0) & (sx < 120)).all())

    def test_image_round_trip(self):
        img = QImage(7, 5, QImage.Format.Format_RGB32)
        img.fill(QColor("#123456"))
        self.assertEqual(glass.to_image(glass.to_array(img)).pixelColor(6, 4).name(), "#123456")


class FakeMove:
    """Un arrastre del ratón (QTest no lo hace bien sin pantalla)."""

    def __init__(self, pos): self.pos = pos  # noqa: E704
    def position(self): return self.pos.toPointF()  # noqa: E704


class FakeEngine:
    """El motor de audio, de mentira: apunta lo que le piden."""

    samplerate, underruns, upgrade_state, error, is_fast, crossfading, buffering, ready = 48000, 0, None, None, False, False, False, True
    duration, waiting = 200.0, 0.0
    mix_state = None

    def __init__(self, volume=70):
        self.volume, self.economy, self.active, self.paused, self.position, self.calls = volume, None, False, False, 0.0, []

    def set_economy(self, on): self.economy = on  # noqa: E704
    def play(self, src, start=0.0): self.active, self.paused, self.position = True, False, 1.0  # noqa: E704
    def set_paused(self, p): self.paused = p  # noqa: E704
    def toggle_pause(self): self.paused = not self.paused; return self.paused  # noqa: E702, E704
    def stop(self): self.active = False  # noqa: E704
    def viz_samples(self): return np.sin(np.arange(2048) / 9).astype(np.float32)  # noqa: E704
    def poll_finished(self): return False  # noqa: E704
    poll_advanced = poll_finished
    def __getattr__(self, name): return lambda *a, **k: self.calls.append((name, a))  # noqa: E704


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = Config.load()
        cfg.volume, cfg.download_dir = 0, str(DATA_DIR / "descargas")
        cfg.save()
        for i in range(30):
            (DATA_DIR / f"{i}.mp3").write_bytes(b"")
        save_session([Track(title=f"Canción {i}", artist="Prueba", duration=200, path=str(DATA_DIR / f"{i}.mp3"))
                      for i in range(30)], 0)
        cls.app = App(["test"])
        cls.app.setStyle("Fusion")
        set_font(cls.app)
        workers.init()
        patches = [mock.patch("BeatShell.audio_process.AudioEngine", FakeEngine),
                   mock.patch("BeatShell.art.cover_bytes", return_value=None),
                   mock.patch("beatshell_desktop.extractor.Extractor.start"),
                   mock.patch("beatshell_desktop.shell.QSystemTrayIcon.isSystemTrayAvailable", return_value=True),
                   mock.patch("beatshell_desktop.system.yield_to_games")]
        for p in patches:
            p.start()
            cls.addClassCleanup(p.stop)
        cls.shell = Shell(cls.app, None)
        cls.shell.start()
        for _ in range(100):
            wait(0.05)
            if cls.shell.player.booted:
                break
        cls.player = cls.shell.player

    @classmethod
    def tearDownClass(cls):
        cls.shell._cleanup()

    def setUp(self):
        if self.shell.win is None:
            self.shell.show_window()
        self.shell.set_effects(low_power=False, reduce_glass=False, animations=True)
        self.win = self.shell.win
        self.win.resize(1180, 780)
        self.win.show_page(A.QUEUE)
        wait(0.1)

    # ------------------------------------------------------------ listas con la cabecera dentro
    def test_rows_are_songs_despite_the_header(self):
        lst = self.win.q_list
        m = lst.model_
        self.assertGreater(m.top, 1)
        self.assertEqual(m.rowCount(), m.top + 30 + m.bottom)
        self.assertEqual(m.number(m.index(m.top, 0)), 0)
        for hole in (0, m.top - 1, m.top + 30):
            self.assertEqual(m.number(m.index(hole, 0)), -1)
            self.assertEqual(m.flags(m.index(hole, 0)), Qt.ItemFlag.NoItemFlags)
        got = []
        lst.play_row.connect(got.append)
        lst.select_first()
        self.assertEqual(lst.selected_rows(), [0])
        QTest.keyClick(lst, Qt.Key.Key_Return)
        self.assertEqual(got, [0])
        lst.play_row.disconnect(got.append)

    def test_header_scrolls_with_the_songs_and_last_one_clears_the_player(self):
        lst = self.win.q_list
        bar = lst.verticalScrollBar()
        bar.setValue(150)
        self.assertEqual(lst.header.y(), -150)
        bar.setValue(bar.maximum())
        wait(0.05)
        last = lst.visualRect(lst.model_.index(lst.model_.top + 29, 0))
        bottom = lst.viewport().mapTo(self.win.root, last.bottomLeft()).y()
        self.assertLess(bottom, self.win.bar.y() + glass.SHADOW)
        bar.setValue(0)

    def test_downloads_header_leaves_the_room_to_the_list(self):
        win = self.shell.win
        win.show_page(A.DOWNLOADS)
        wait(0.1)
        self.assertEqual(win.p_dl.head.height(), win.p_dl.head.sizeHint().height())

    def test_nothing_overflows_at_the_minimum_size(self):
        self.win.resize(self.win.minimumSize())
        for page in (A.QUEUE, A.SEARCH, A.DOWNLOADS, A.SETTINGS, A.HOME):
            self.win.show_page(page)
            wait(0.05)
            for panel in (self.win.side, self.win.header, self.win.bar):
                self.assertTrue(self.win.root.rect().contains(panel.panel_rect().toRect().translated(panel.pos())))
        self.win._select_collection(("all", None))
        wait(0.05)
        head = self.win.p_coll.head
        self.assertLessEqual(self.win.c_filter.geometry().right(), head.width())
        self.player.cfg.custom_fades = True
        p = self.playlist("Una playlist con un nombre larguísimo", spotify="larga")
        p.sync = Sync("ask", ["x"], p.name, time.time(), Change(3, 1))
        self.win._select_collection(("pl", p.id))
        wait(0.1)
        self.assertTrue(self.win.c_mix.isVisible() and self.win.c_sync.isVisible() and self.win.banner.isVisible())
        self.assertLessEqual(self.win.c_filter.geometry().right(), head.width())
        self.assertLessEqual(self.win.banner.geometry().bottom(), head.height())
        self.win.resize(1700, 780)  # de sobra también con la letra ancha que usa Qt si no encuentra otra
        wait(0.1)
        self.assertGreater(self.win.c_mix.width(), 100)  # si hay sitio, con su nombre
        page = self.win.settings_page
        self.win.resize(self.win.minimumSize())
        self.win.show_page(A.SETTINGS)
        wait(0.1)
        self.assertLessEqual(page.widget().width(), page.viewport().width())

    # ------------------------------------------------------------ transiciones a medida
    def playlist(self, name, n=4, spotify=None):
        store = self.player.playlists
        for old in [p for p in store.items if p.name == name]:
            store.delete(old.id)
        tracks = [Track(title=f"{name} {i}", artist="X", duration=200, path=str(DATA_DIR / f"{i}.mp3"),
                        spotify_uri=f"spotify:track:{spotify}{i}" if spotify else None) for i in range(n)]
        return store.create(name, tracks, source_url=f"https://open.spotify.com/playlist/{spotify}" if spotify else None)

    def until(self, what, seconds=4.0):
        for _ in range(int(seconds / 0.02)):
            if what():
                return
            wait(0.02)
        self.fail("no llega")

    def play(self, p, **kw):
        pl, eng = self.player, self.player.engine
        was = list(pl.queue.tracks), pl.queue.index
        self.addCleanup(lambda: (pl.queue.replace(was[0], was[1]), setattr(eng, "mix_state", None), wait(0.1)))
        pl.play_list(p.tracks, 0, mix=p.id, **kw)
        self.until(lambda: pl.loading is None)
        pl._timer.stop()  # a partir de aquí, el reloj lo lleva la prueba
        self.addCleanup(pl._timer.start)
        self.addCleanup(eng.stop)
        eng.calls.clear()
        return pl, eng

    def mix(self, p, i=0, **kw):
        kw = {"out": 150.0, "seconds": 8.0, "start": 3.0, "style": "bass", **kw}
        t = Transition(song_id(p.tracks[i]), song_id(p.tracks[i + 1]), **kw)
        self.player.playlists.set_transitions(p.id, [t])
        return t

    def named(self, eng, name):
        return [a for n, a in eng.calls if n == name]

    def test_a_saved_transition_replaces_the_end_of_the_song(self):
        self.player.cfg.custom_fades = True
        p = self.playlist("Mezclada")
        self.mix(p)
        pl, eng = self.play(p)
        eng.position = 100
        pl._tick()
        self.assertEqual(self.named(eng, "set_mix"), [])  # todavía falta
        eng.position = 120
        pl._tick()
        self.until(lambda: self.named(eng, "set_mix"))
        src, plan = self.named(eng, "set_mix")[0]
        self.assertEqual(src.input, p.tracks[1].path)
        self.assertEqual((plan["out"], plan["seconds"], plan["start"], plan["style"]), (150, 8, 3, "bass"))
        eng.mix_state, eng.position = "ready", 149
        pl._tick()
        self.assertEqual(self.named(eng, "set_next") + self.named(eng, "crossfade_to"), [])
        eng.mix_state, eng.position, eng.poll_advanced = "done", 3.1, lambda: True
        pl._tick()
        eng.poll_advanced, eng.mix_state = (lambda: False), None
        self.assertEqual(pl.queue.current.title, "Mezclada 1")
        # la siguiente no tiene: acaba como siempre, empalmando sin hueco
        eng.position = 195
        pl._tick()
        self.until(lambda: self.named(eng, "set_next"))
        self.assertEqual(len(self.named(eng, "set_mix")), 1)

    def test_transitions_follow_what_changes_meanwhile(self):
        self.player.cfg.custom_fades = True
        p = self.playlist("Cambiante")
        self.mix(p)
        pl, eng = self.play(p)
        eng.position = 130
        pl._tick()
        self.until(lambda: self.named(eng, "set_mix"))
        eng.mix_state = "ready"
        self.mix(p, style="echo")                     # se edita mientras suena: se prepara otra vez
        pl._tick()
        self.until(lambda: len(self.named(eng, "set_mix")) == 2)
        self.assertEqual(self.named(eng, "set_mix")[1][1]["style"], "echo")
        eng.mix_state = "failed"                      # el motor la ha tirado (saltar, nivelar el volumen)
        pl._tick()
        self.assertEqual(len(self.named(eng, "set_mix")), 3)
        eng.mix_state = "ready"
        pl.enqueue([Track(title="Colada", path=p.tracks[3].path, duration=100)], next_=True)
        pl._tick()                                    # ya no va detrás la que era
        self.assertTrue(self.named(eng, "clear_mix"))
        eng.mix_state, eng.position = None, 150
        pl._tick()
        self.assertEqual(self.named(eng, "crossfade_to"), [])
        pl.queue.remove(1)
        pl._mix_tries = 9
        with mock.patch.object(pl.resolver, "best_source", side_effect=OSError("sin red")):
            pl._tick()                                # no ha dado tiempo: un fundido corto por el mismo sitio
        self.until(lambda: self.named(eng, "crossfade_to"))
        self.assertEqual(self.named(eng, "crossfade_to")[0][1:], (2.0, 3.0))
        self.assertEqual(pl.queue.current.title, "Cambiante 1")

    def test_transitions_can_be_turned_off_and_only_belong_to_their_playlist(self):
        p = self.playlist("Apagada")
        self.mix(p)
        self.player.cfg.custom_fades = False
        pl, eng = self.play(p)
        eng.position = 149
        self.assertFalse(pl._mix_tick(eng))
        pl.cfg.custom_fades = True
        self.assertTrue(pl._mix_tick(eng))
        for t in pl.queue.tracks:
            t.mix = None
        self.assertFalse(pl._mix_tick(eng))

    def test_listening_to_a_transition_keeps_the_pair_together_when_shuffled(self):
        self.player.cfg.custom_fades = True
        p = self.playlist("Barajada", n=12)
        self.player.queue.shuffle = True
        try:
            pl, _eng = self.play(p, at=145.0, then=p.tracks[1])
            self.assertEqual([t.title for t in pl.queue.tracks[:2]], ["Barajada 0", "Barajada 1"])
            self.assertEqual(len(pl.queue), 12)
        finally:
            self.player.queue.shuffle = False

    def test_transition_editor(self):
        pl, win = self.player, self.win
        pl.cfg.custom_fades = True
        p = self.playlist("Editada", n=5)
        songs = {song_id(t): Waveform(beats(bpm, 60)) for t, bpm in zip(p.tracks, (120, 124, 90, 124, 122))}
        with mock.patch.object(mixes.waveform, "read", lambda sid, _src, _p=None: songs[sid]):
            ed = mixes.TransitionsSheet(win, p.id, 0)
            ed.open()
            self.until(lambda: ed.wave.ready)
            self.assertTrue(ed.empty.isVisible())
            self.assertFalse(ed.controls.isVisible())
            QTest.mouseClick(ed.b_add, Qt.MouseButton.LeftButton)
            t = p.transitions[0]
            self.assertEqual((t.a, t.b, t.style, t.sync), (song_id(p.tracks[0]), song_id(p.tracks[1]), "bass", True))
            self.assertTrue(ed.controls.isVisible())
            ed.styles._choose(5)
            self.assertEqual(p.transitions[0].style, "echo")
            # arrastrar la onda de arriba a la izquierda: la primera sale más tarde, y en un golpe
            w, before = ed.wave, p.transitions[0]
            QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=QPoint(200, 10))
            w.mouseMoveEvent(FakeMove(QPoint(240, 10)))
            self.assertEqual(p.transitions[0], before)  # hasta que se suelta no se guarda
            QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=QPoint(240, 10))
            after = p.transitions[0]
            self.assertLess(after.out, before.out)
            self.assertAlmostEqual((after.out / 0.5) % 1, (before.out / 0.5) % 1, delta=0.1)
            ed._same()
            self.assertEqual({t.style for t in p.transitions}, {"echo"})
            self.assertEqual(len(p.transitions), 4)
            ed._remove()
            self.assertEqual(len(p.transitions), 3)
            # «Mezclar todas» solo hace la que falta
            QTest.mouseClick(ed.b_all, Qt.MouseButton.LeftButton)
            self.until(lambda: not pl.mixing.running, 15)
            self.assertEqual(sorted(t.style for t in p.transitions), ["bass", "echo", "echo", "echo"])
            self.assertFalse(ed.b_all.isVisible())
            pl.playlists.delete(p.id)                   # desaparece por debajo: se cierra sola
            pl.library_changed.emit()
            self.until(lambda: win.root.sheet is None)

    def test_editor_says_when_a_song_cannot_be_read(self):
        p = self.playlist("Rota", n=2)
        with mock.patch.object(mixes.waveform, "read", side_effect=OSError("no está")):
            ed = mixes.TransitionsSheet(self.win, p.id, 0)
            ed.open()
            self.until(lambda: ed.wave.error)
            self.assertFalse(ed.b_add.isEnabled())
            ed.finish()
            said = []
            self.player.toast.connect(lambda m, bad: said.append((m, bad)))
            self.player.mixing.start(p.id)
            self.until(lambda: said)
            self.assertEqual(said[-1], ("No se pudo mezclar: no está", True))

    def test_button_only_with_the_setting_on(self):
        p = self.playlist("Botón")
        win, page = self.win, self.win.settings_page
        for on in (False, True):
            page.fades_switch.setChecked(on)
            self.assertEqual((self.player.cfg.custom_fades, Config.load().custom_fades), (on, on))
            win._select_collection(("pl", p.id))
            self.assertEqual(win.c_mix.isVisible(), on)
        win._select_collection(("all", None))
        self.assertFalse(win.c_mix.isVisible() or win.c_sync.isVisible() or win.banner.isVisible())

    def test_short_spotify_links_open_what_they_point_to(self):
        with mock.patch("BeatShell.sources.spotify.full_link", return_value="https://open.spotify.com/user/pepe"), \
                mock.patch.object(self.win, "_open_profile") as opened:
            self.assertTrue(self.win.submit("Mira https://spotify.link/aBc1"))
            self.until(lambda: opened.called)
            opened.assert_called_once_with("pepe")

    def test_share_and_open_a_playlist_with_its_transitions(self):
        p = self.playlist("Para ti", spotify="dada")
        t = self.mix(p)
        QTimer.singleShot(50, lambda: self.win.root.sheet.findChildren(A.QPushButton)[1].click())
        self.win.share_playlist(p.id)
        path = Path(A.QApplication.clipboard().mimeData().urls()[0].toLocalFile())
        self.assertEqual(path.name, "Para ti.beatshell.json")
        self.assertNotIn(str(DATA_DIR), path.read_text("utf-8"))  # nada de tu equipo
        self.assertTrue(self.win._open_path(path))
        self.assertEqual(len([x for x in self.player.playlists.items if x.name == "Para ti"]), 1)  # ya la tenía
        self.player.playlists.delete(p.id)
        self.win._open_path(path)
        new = next(x for x in self.player.playlists.items if x.name == "Para ti")
        self.assertEqual(self.win._coll_sel, ("pl", new.id))
        self.assertEqual(new.transitions, [t])
        n = len(self.player.playlists.items)
        for bad in ("{", "[]", '{"beatshell": "playlist", "playlist": {"tracks": []}}'):
            path.write_text(bad)
            self.win._open_path(path)
        self.assertEqual(len(self.player.playlists.items), n)

    # ------------------------------------------------------------ sincronizar con Spotify
    def test_spotify_changes_show_a_button_or_update_themselves(self):
        pl, win = self.player, self.win
        p = self.playlist("De Spotify", spotify="sync")
        songs = [t.copy() for t in p.tracks]
        for s in songs:
            s.path = None
        url, remote = p.source_url, {"tracks": songs}
        new = Track(title="Nueva", artist="Z", spotify_uri="spotify:track:nueva")

        def read(ref, have, _cid, _sec, covers, allow_cut=False):
            self.assertEqual((ref, have), ("playlist:sync", len(pl.playlists.get(p.id).sync.ids)))
            if remote["tracks"] is None:
                raise NotFound("no está")
            return Collection("De Spotify", list(remote["tracks"]), "playlist", url)

        with mock.patch("BeatShell.sources.spotify.current", side_effect=read):
            win._select_collection(("pl", p.id))
            self.assertEqual(win.c_sync.text(), "Sincronizar")
            pl.sync.set_mode(p.id, "ask")
            self.until(lambda: p.sync.checked and not pl.sync.busy)
            self.assertEqual(win.c_sync.text(), "Sincronizada")
            self.assertFalse(win.banner.isVisible())
            remote["tracks"] = [new, *songs[1:]]
            p.sync.checked = 0
            pl.sync.check_all()
            self.until(lambda: win.banner.isVisible() and not pl.sync.busy)
            self.assertEqual(win.banner.text.text(), "Ha cambiado en Spotify: 1 nueva y 1 menos")
            self.assertEqual(p.tracks[0].title, "De Spotify 0")  # sin tocarla hasta que se pida
            win.banner.button.click()
            self.until(lambda: not win.banner.isVisible() and not pl.sync.busy)
            self.assertEqual([t.title for t in p.tracks], ["Nueva", "De Spotify 1", "De Spotify 2", "De Spotify 3"])
            self.assertTrue(p.tracks[1].path)  # las descargas se quedan
            self.until(lambda: not pl.sync._running)
            pl.sync.check_all()  # recién mirada: ni se pregunta
            self.assertFalse(pl.sync.busy)
            pl.sync.set_mode(p.id, "auto")
            self.until(lambda: not pl.sync.busy)
            remote["tracks"] = songs
            p.sync.checked = 0
            pl.sync.check_all()
            self.until(lambda: p.tracks[0].title == "De Spotify 0" and not pl.sync.busy)
            self.assertFalse(win.banner.isVisible())
            remote["tracks"] = None
            pl.sync.check_now(p.id)
            self.until(lambda: win.banner.isVisible() and not pl.sync.busy)
            win.banner.button.click()  # «Dejar de sincronizar»
            self.assertIsNone(p.sync)
            self.assertEqual(len(p.tracks), 4)

    # ------------------------------------------------------------ atajos
    def test_shortcuts_can_be_changed(self):
        win, sc, page, pl = self.win, self.shell.keys, self.win.settings_page, self.player
        self.addCleanup(lambda: page._keys_changed(sc.reset()))
        win.show_page(A.SETTINGS)
        win.activateWindow()
        wait(0.1)

        def button(i, n=0):
            return page.key_rows[i].itemAt(1 + n).widget()

        def record(i, *press):
            button(i).click()
            QTest.keyClick(button(i), *press)
            wait(0.05)

        ctrl = Qt.KeyboardModifier.ControlModifier
        record("dj", Qt.Key.Key_J, ctrl)
        self.assertEqual(sc.keys("dj"), ["Ctrl+J"])
        self.assertEqual(DesktopSettings.load().shortcuts, {"dj": ["Ctrl+J"]})
        self.assertIn(sc.text("dj"), win.b_dj.toolTip())
        was = pl.cfg.dj_mode
        QTest.keyClick(win, Qt.Key.Key_J, ctrl)
        self.assertNotEqual(pl.cfg.dj_mode, was)
        QTest.keyClick(win, Qt.Key.Key_D, ctrl)  # el de antes ya no hace nada
        self.assertNotEqual(pl.cfg.dj_mode, was)
        pl.toggle_dj()
        record("dj", Qt.Key.Key_S, ctrl)  # era de «Aleatorio»: solo puede hacer una cosa
        self.assertEqual((sc.keys("dj"), sc.keys("shuffle")), (["Ctrl+S"], []))
        self.assertEqual(win.b_shuffle.toolTip(), "Aleatorio")
        record("dj", Qt.Key.Key_C, ctrl)  # copiar no se toca
        self.assertEqual(sc.keys("dj"), ["Ctrl+S"])
        record("dj", Qt.Key.Key_Escape)
        self.assertEqual(sc.keys("dj"), ["Ctrl+S"])
        record("mute", Qt.Key.Key_Backspace)
        self.assertEqual((sc.keys("mute"), button("mute")._text()), ([], "Sin atajo"))
        page.key_rows["shuffle"].itemAt(0).widget().click()  # volver al de fábrica se lo quita al otro
        wait(0.05)
        self.assertEqual((sc.keys("dj"), sc.keys("shuffle")), ([], ["Ctrl+S"]))
        page.keys_reset.click()
        wait(0.05)
        self.assertEqual((sc.changed, sc.keys("dj"), sc.keys("mute")), ({}, ["Ctrl+D"], ["M"]))
        self.assertFalse(page.keys_reset.isEnabled())

    # ------------------------------------------------------------ no gastar por gastar
    def test_glass_does_not_repaint_itself_forever(self):
        self.win.show_page(A.QUEUE)
        self.player.engine.active = False
        wait(0.6)
        with mock.patch("beatshell_desktop.glass.look_behind", wraps=glass.look_behind) as look:
            wait(0.5)
            self.assertEqual(look.call_count, 0, "el cristal se mira a sí mismo en bucle")
            self.win.q_list.verticalScrollBar().setValue(200)
            wait(0.2)
            self.assertGreaterEqual(look.call_count, 1)
            self.assertLessEqual(look.call_count, 6)
        self.win.q_list.verticalScrollBar().setValue(0)

    def test_volume_in_now_playing(self):
        home, pl = self.win.home, self.player
        self.addCleanup(pl.set_volume, pl.volume)
        self.win.show_page(A.HOME)
        wait(0.05)
        y = home.vol.height() // 2
        QTest.mouseClick(home.vol, Qt.MouseButton.LeftButton, pos=QPoint(home.vol.width() // 2, y))
        self.assertAlmostEqual(pl.volume, 50, delta=1)
        self.assertEqual(home.l_vol.text(), f"{pl.volume} %")
        self.assertAlmostEqual(self.win.vol.fraction, 0.5, delta=0.02)  # y la del reproductor, igual
        home.b_vol.click()
        self.assertTrue(pl.muted)
        self.assertEqual((home.l_vol.text(), home.b_vol._icon), ("0 %", "mute"))
        home.b_vol.click()
        self.assertEqual(home.l_vol.text(), f"{pl.volume} %")
        self.win.resize(self.win.minimumSize())
        wait(0.05)
        self.assertLess(home.b_play.geometry().bottom(), home.vol.y())
        self.assertLess(home.b_vol.geometry().bottom(), home.capsule.y())
        self.assertLessEqual(home.capsule.geometry().bottom(), home.height())

    def test_spectrum_stops_when_nobody_looks(self):
        self.win.show_page(A.HOME)
        self.player.engine.active, self.player.engine.paused = True, False
        self.win.home._on_state()
        self.assertTrue(self.win.home.timer.isActive())
        self.win.show_page(A.QUEUE)
        self.assertFalse(self.win.home.timer.isActive())
        self.win.show_page(A.HOME)
        self.shell.set_effects(animations=False)
        self.assertFalse(self.win.home.timer.isActive())

    def test_low_power_window(self):
        self.shell.set_effects(low_power=True)
        self.assertEqual((self.shell.fx.glass, self.shell.fx.animations), (False, False))
        self.assertTrue(self.player.engine.economy)
        self.assertEqual(self.player._timer.interval(), 250)
        with mock.patch("beatshell_desktop.glass.look_behind") as look:
            self.win.q_list.verticalScrollBar().setValue(120)
            wait(0.1)
            look.assert_not_called()
        self.shell.set_effects(low_power=False)
        self.assertFalse(self.player.engine.economy)
        self.assertEqual(self.player._timer.interval(), 50)

    def test_background_and_gaming(self):
        d = self.player.downloader
        self.shell.go_background()
        self.assertIsNone(self.shell.win)
        self.assertTrue(self.player.engine.economy)
        self.assertFalse(d.held)  # en segundo plano las descargas siguen
        self.assertEqual(self.player._timer.interval(), 250)
        self.shell.go_gaming()
        self.assertTrue(self.shell.gaming and d.held)
        self.assertEqual(self.player._timer.interval(), 500)
        system.yield_to_games.assert_called_with(True)
        self.shell._tray_gaming()  # también se quita desde la bandeja
        self.assertFalse(self.shell.gaming or d.held)
        self.shell.go_gaming()
        self.shell.show_window()
        self.assertIsNotNone(self.shell.win)
        self.assertFalse(self.shell.gaming or d.held or self.player.engine.economy)
        system.yield_to_games.assert_called_with(False)

    def test_closing_while_playing_follows_the_setting(self):
        with mock.patch.object(type(self.player), "playing", new=True), mock.patch.object(self.shell, "quit") as quit_, \
             mock.patch.object(self.shell, "go_gaming") as game, mock.patch.object(self.shell, "go_background") as bg:
            for action, called in (("gaming", game), ("background", bg), ("quit", quit_)):
                self.shell.settings.close_action = action
                self.assertFalse(self.shell.close_requested())
                wait(0.02)
                called.assert_called_once()
        self.shell.settings.close_action = "background"

    # ------------------------------------------------------------ colores
    def test_changing_palette_repaints_everything_and_is_remembered(self):
        for key in style.PALETTES:
            self.shell.set_theme(palette=key, mode="dark")
            self.assertEqual(self.win.t.accent, style.current(key, "dark").accent)
            self.assertEqual([c.key for c in self.win.settings_page.cards if c.isChecked()], [key])
        self.assertFalse(style.current("light", "dark").dark)  # «Claro» es clara siempre
        self.shell.set_theme(palette="ice", mode="light")
        s = DesktopSettings.load()
        self.assertEqual((s.palette, s.mode), ("ice", "light"))
        self.shell.set_theme(palette="gameboy", mode="dark")

    def test_background_takes_the_cover_colors(self):
        red = QImage(80, 80, QImage.Format.Format_RGB32)
        red.fill(QColor("#e01010"))
        amb = self.win.ambient
        before = amb._render(120, 80).pixelColor(60, 40)
        amb.set_cover("roja", red)
        after = amb._render(120, 80).pixelColor(60, 40)
        self.assertGreater(after.red(), before.red() + 25)
        amb.set_cover(None, None)

    # ------------------------------------------------------------ hojas
    def _sheet(self):
        return self.win.root.sheet

    def test_ask_text(self):
        def type_and_accept():
            s = self._sheet()
            field = s.findChild(glass.QLineEdit)
            field.setText("   ")
            QTest.keyClick(field, Qt.Key.Key_Return)  # vacío: no vale
            self.assertTrue(s.isVisible())
            field.setText("  Verano ")
            QTest.keyClick(field, Qt.Key.Key_Return)
        QTimer.singleShot(60, type_and_accept)
        self.assertEqual(glass.ask_text(self.win, "Nueva playlist"), "Verano")
        QTimer.singleShot(60, lambda: QTest.keyClick(self._sheet(), Qt.Key.Key_Escape))
        self.assertIsNone(glass.ask_text(self.win, "Nueva playlist"))

    def test_confirm(self):
        QTimer.singleShot(60, lambda: next(b for b in self._sheet().findChildren(glass.QPushButton) if b.text() == "Eliminar").click())
        self.assertTrue(glass.confirm(self.win, "¿Eliminar?", "De verdad", "Eliminar"))
        QTimer.singleShot(60, lambda: QTest.mouseClick(self._sheet(), Qt.MouseButton.LeftButton, pos=QPoint(5, 5)))
        self.assertFalse(glass.confirm(self.win, "¿Eliminar?", "De verdad", "Eliminar"))

    def test_create_rename_and_delete_playlist(self):
        store = self.player.playlists
        with mock.patch.object(A, "ask_text", return_value="Fiesta"):
            self.win._new_playlist()
        p = store.find("playlist", "Fiesta")
        self.assertEqual(self.win._coll_sel, ("pl", p.id))
        with mock.patch.object(A, "ask_text", return_value="Verano"):
            self.win._rename_playlist(p.id)
        self.assertEqual(self.win.p_coll.title.text(), "Verano")
        with mock.patch.object(A, "confirm", return_value=False):
            self.win._delete_playlist(p.id)
        self.assertIsNotNone(store.get(p.id))
        with mock.patch.object(A, "confirm", return_value=True):
            self.win._delete_playlist(p.id)
        self.assertIsNone(store.get(p.id))

    # ------------------------------------------------------------ me gusta
    def test_hearts(self):
        store = self.player.playlists
        cur = self.player.queue.current
        self.assertFalse(self.win.b_like.isHidden())
        self.win.commands["like"]()
        self.addCleanup(lambda: store.likes and store.delete(store.likes.id))
        self.assertTrue(store.is_liked(cur))
        self.assertEqual(self.win.b_like._icon, "heart-on")
        ids = [self.win.collections.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.win.collections.count())]
        first = next(i for i in ids if i[0] == "pl")
        self.assertEqual(first, ("pl", store.likes.id))  # la primera de las playlists
        self.assertNotIn("Renombrar…", self.menu_of(store.likes))
        self.win.show_page(A.HOME)
        self.win.home.b_like.click()
        self.assertFalse(store.is_liked(cur))
        self.assertEqual((self.win.b_like._icon, self.win.home.b_like._icon), ("heart", "heart"))

    def menu_of(self, p):
        shown = []
        lst = self.win.collections
        item = next(lst.item(i) for i in range(lst.count()) if lst.item(i).data(Qt.ItemDataRole.UserRole) == ("pl", p.id))
        with mock.patch.object(A.GlassMenu, "exec", lambda m, *_: shown.extend(x.text() for x in m.actions())):
            lst.scrollToItem(item)
            self.win._collection_menu(lst.visualItemRect(item).center())
        self.assertIn("Cambiar foto…", shown)
        return shown

    def test_only_here_mark(self):
        p = self.playlist("Copiada", spotify="copia")
        self.player.playlists.set_sync(p.id, "ask")
        self.player.playlists.add(p.id, [Track(title="Maqueta", artist="Nadie", url="https://www.youtube.com/watch?v=abcdefghijk")])
        self.win._select_collection(("pl", p.id))
        m = self.win.c_list.model_
        self.assertEqual([m.only_here(t) for t in m.tracks], [False] * 4 + [True])
        self.assertIn("Solo en BeatShell", m.data(m.index(m.top + 4, 0), Qt.ItemDataRole.ToolTipRole))
        self.player.playlists.delete(p.id)

    def test_equalizer_panel(self):
        self.win.toggle_eq()
        self.assertTrue(self.win.eq_panel.isVisible())
        self.win.eq._choose("Rock")
        self.assertEqual(self.player.cfg.eq_preset, "Rock")
        self.win._escape()
        self.assertFalse(self.win.eq_panel.isVisible())
        self.win.eq._choose("Plano")

    # ------------------------------------------------------------ personas de Spotify
    def test_find_yourself_by_name_and_choose_playlists(self):
        ana = Profile(id="ana.r", name="Ana R", total=30, thumb="https://i/ana", covers={"playlist:a": "https://i/a"},
                      playlists=[("playlist:a", "Fiesta"), ("playlist:b", "Correr")])
        otra = Profile(id="anar", name="Otra", playlists=[])
        win = self.win
        win.show_page(A.SEARCH)
        win._set_mode(True)
        win.search.setText("Ana R")
        with mock.patch("BeatShell.sources.spotify.find_users", return_value=[ana, otra]):
            win._submit_search()
            for _ in range(40):
                wait(0.03)
                if win.stack.currentIndex() == A.PROFILE:
                    break
        self.assertEqual([r.text() for r in win.profile.rows], ["Ana R", "Otra"])
        self.assertIn("30 playlists", win.profile.rows[0].sub)
        win.profile.rows[0].click()
        self.assertEqual([r.text() for r in win.profile.rows], ["Fiesta", "Correr"])
        self.assertTrue(win.profile.add.isHidden())
        win.profile.rows[1].click()
        self.assertEqual(win.profile.add.text(), "Añadir 1 playlist")
        got = []
        win.profile.chosen.disconnect()
        win.profile.chosen.connect(lambda prof, refs, mode: got.append((prof.id, refs, mode)))
        win.profile.add.click()
        win.profile.modes._choose(2)
        win.profile.add.click()
        self.assertEqual(got, [("ana.r", [("playlist:b", "Correr")], ""), ("ana.r", [("playlist:b", "Correr")], "auto")])
        self.assertEqual(self.player.cfg.sync_mode, "auto")  # para la próxima
        self.player.cfg.sync_mode = ""
        win._set_mode(False)

    def test_nobody_with_that_name(self):
        win = self.win
        win._set_mode(True)
        with mock.patch("BeatShell.sources.spotify.find_users", return_value=[]):
            win._find_users("Nadie Así")
            wait(0.3)
        self.assertEqual(win.stack.currentIndex(), A.PROFILE)
        self.assertEqual(win.profile.rows, [])
        self.assertTrue(win.profile.find.isVisible())
        win._set_mode(False)

    def test_coming_back_from_spotify_opens_the_copied_profile(self):
        win, clip = self.win, A.QApplication.clipboard()
        settings = win.shell.settings
        me = Profile(id="x7k2p9q4", name="lolamar_", playlists=[("playlist:a", "Fiesta")])
        link = "https://open.spotify.com/user/x7k2p9q4?si=1"
        with mock.patch("BeatShell.sources.spotify.user_playlists", return_value=me) as read, \
                mock.patch.object(A.QDesktopServices, "openUrl") as opened, \
                mock.patch.object(A.system, "spotify_installed", return_value=True):
            clip.setText(link)  # copiado sin haberlo pedido: no se toca
            wait(0.1)
            self.assertFalse(read.called)
            win.search_in_spotify("lolamar_")
            win.search_in_spotify("Lola Marín", web=True)
            self.assertEqual([c.args[0].toString(A.QUrl.ComponentFormattingOption.FullyEncoded) for c in opened.call_args_list],
                             ["spotify:search:lolamar_", "https://open.spotify.com/search/Lola%20Mar%C3%ADn/users"])
            win._take_copied_profile()  # se vuelve sin copiar nada
            self.assertFalse(read.called)
            clip.setText("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
            self.assertFalse(read.called)
            clip.setText(link)
            wait(0.3)
            self.assertEqual(read.call_args.args[0], "x7k2p9q4")
            self.assertEqual([r.text() for r in win.profile.rows], ["Fiesta"])
            clip.setText("otra cosa")
            clip.setText(link)  # ya no se espera nada
            wait(0.1)
            self.assertEqual(read.call_count, 1)
        self.assertEqual(settings.spotify_profiles, {"x7k2p9q4": "lolamar_"})
        self.assertEqual(type(settings).load().spotify_profiles, {"x7k2p9q4": "lolamar_"})
        with mock.patch("BeatShell.sources.spotify.find_users", return_value=[me]) as find:
            win._find_users("lolamar_")
            wait(0.3)
        self.assertEqual(find.call_args.args, ("lolamar_", {"x7k2p9q4": "lolamar_"}))


class Keys(unittest.TestCase):
    def test_defaults_do_not_clash(self):
        keys = [k for ks in shortcuts.DEFAULTS.values() for k in ks]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual([shortcuts.normal(k) for k in keys], keys)
        self.assertFalse(set(keys) & shortcuts.RESERVED)

    def test_what_is_saved_is_not_trusted(self):
        saved = {"dj": ["ctrl+j", 3, "?+?", "Ctrl+C"], "nada": ["X"], "mute": "M", "next": [], "prev": ["Ctrl+C"]}
        sc = shortcuts.Shortcuts(saved)
        self.assertEqual(sc.changed, {"dj": ["Ctrl+J"], "next": []})
        self.assertEqual((sc.keys("prev"), sc.keys("next")), (["Ctrl+Left"], []))

    def test_only_safe_ones_go_in_the_mac_menu(self):
        self.assertEqual([shortcuts.for_menu(k) for k in ("Ctrl+S", "Ctrl+Right", "M", "Space", "Shift+A", "Ctrl+,", "Ctrl++")],
                         [True, False, False, False, False, True, True])


class Looks(unittest.TestCase):
    """La forma de cada sistema (en las pruebas se ve la del sistema en que corren)."""

    def test_every_system_has_its_own(self):
        from beatshell_desktop import look

        self.assertTrue(look.LOOKS["mac"].full_side)  # los botones de la ventana, en la barra lateral
        self.assertEqual([k for k, v in look.LOOKS.items() if v.ok_first], ["win"])
        for system, key in (("darwin", "mac"), ("win32", "win"), ("linux", "linux")):
            with mock.patch.object(look.sys, "platform", system), mock.patch.dict(os.environ, {"BEATSHELL_LOOK": ""}):
                self.assertEqual(look.detect().key, key)
        with mock.patch.dict(os.environ, {"BEATSHELL_LOOK": "win"}):
            self.assertEqual(look.detect().key, "win")

    def test_shortcuts_are_written_like_the_system_does(self):
        from beatshell_desktop import look, shortcuts

        for key, want in (("mac", ["⇧⌘S", "⌘ Espacio", "⌘→", "M"]), ("win", ["Ctrl+Mayús+S", "Ctrl+Espacio", "Ctrl+→", "M"])):
            with mock.patch.object(shortcuts, "LOOK", look.LOOKS[key]):
                self.assertEqual([shortcuts.label(k) for k in ("Ctrl+Shift+S", "Ctrl+Space", "Ctrl+Right", "M")], want)

    def test_mac_window_buttons_line_up_with_the_search_box(self):
        from beatshell_desktop import look

        mac = look.LOOKS["mac"]
        self.assertEqual(mac.top + mac.top_h / 2, 26)  # el centro de los botones con la barra unificada


class Downloads(unittest.TestCase):
    def test_hold_keeps_the_queue_waiting(self):
        from BeatShell.services import DONE, Downloader

        d = Downloader(Config.load(), mock.Mock(), mock.Mock(), lambda job: None)
        f = Path(os.environ["BEATSHELL_HOME"]) / "ya.mp3"
        f.write_bytes(b"x")
        d.hold(True)
        job = d.enqueue([Track(title="A", path=str(f))])[0]
        time.sleep(0.15)
        self.assertFalse(job.finished)
        d.hold(False)
        for _ in range(50):
            time.sleep(0.02)
            if job.finished:
                break
        self.assertTrue(job.finished and job.status != DONE)
        d.hold(True)
        d.enqueue([Track(title="B", url="https://youtu.be/x")])
        d.shutdown()  # cerrar con descargas en pausa no deja nada colgado


if __name__ == "__main__":
    unittest.main()
