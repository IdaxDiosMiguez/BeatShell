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
from BeatShell.sources.spotify import Profile  # noqa: E402
from beatshell_desktop import app as A  # noqa: E402
from beatshell_desktop import glass, logo, style, system, workers  # noqa: E402
from beatshell_desktop.settings import PATH, DesktopSettings  # noqa: E402
from beatshell_desktop.shell import App, Shell  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def wait(sec: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(sec * 1000), loop.quit)
    loop.exec()


def luminance(c: str) -> float:
    q = QColor(c)
    r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in (q.redF(), q.greenF(), q.blueF()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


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


class FakeEngine:
    """El motor de audio, de mentira: apunta lo que le piden."""

    samplerate, underruns, upgrade_state, error, is_fast, crossfading, buffering, ready = 48000, 0, None, None, False, False, False, True
    duration, waiting = 200.0, 0.0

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
        win.profile.chosen.connect(lambda prof, refs: got.append((prof.id, refs)))
        win.profile.add.click()
        self.assertEqual(got, [("ana.r", [("playlist:b", "Correr")])])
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
        from beatshell_desktop import look

        with mock.patch.object(look, "LOOK", look.LOOKS["mac"]):
            self.assertEqual(look.keys("Aleatorio (Ctrl+S)"), "Aleatorio (⌘S)")
        with mock.patch.object(look, "LOOK", look.LOOKS["win"]):
            self.assertEqual(look.keys("Aleatorio (Ctrl+S)"), "Aleatorio (Ctrl+S)")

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
