"""Transiciones a medida: lo que se guarda, lo que se comparte y la automatización."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("BEATSHELL_HOME", tempfile.mkdtemp(prefix="beatshell-test-"))

from BeatShell import transitions as T  # noqa: E402
from BeatShell.library import PlaylistStore  # noqa: E402
from BeatShell.models import Track  # noqa: E402

YT = Track("Uno", "Ana", url="https://youtu.be/aaaaaaaaaaa", duration=200)
SP = Track("Dos", "Beto", source="spotify", spotify_uri="spotify:track:dos", duration=180)
LOCAL = Track("Tres", "Caro", source="local", path="/Users/alguien/Music/tres.mp3", duration=150, thumb="/Users/alguien/x.jpg")


def pair(a: Track, b: Track, **kw) -> T.Transition:
    return T.Transition(T.song_id(a), T.song_id(b), **kw)


class Identity(unittest.TestCase):
    def test_same_song_after_downloading_or_matching(self):
        for t in (YT, SP, LOCAL):
            before = T.song_id(t)
            moved = t.copy()
            moved.path = "/otra/ruta.mp3"
            if t is not YT:
                moved.url = "https://youtu.be/bbbbbbbbbbb"  # el vídeo con el que se ha emparejado
            self.assertEqual(T.song_id(moved), before)
        self.assertEqual([T.song_id(t) for t in (YT, SP, LOCAL)], ["y:aaaaaaaaaaa", "s:dos", "t:caro|tres"])


class Window(unittest.TestCase):
    def test_at_the_end_unless_told_otherwise(self):
        self.assertEqual(pair(YT, SP, seconds=8).window(200), (192, 8))
        self.assertEqual(pair(YT, SP, seconds=8, out=100).window(200), (100, 8))
        at, sec = pair(YT, SP, seconds=10, rate=1.05).window(200)
        self.assertAlmostEqual(at + sec * 1.05, 200)

    def test_fits_a_shorter_version_of_the_song(self):
        at, sec = pair(YT, SP, seconds=8, out=196).window(200)
        self.assertEqual((at, sec), (196, 4))
        at, sec = pair(YT, SP, seconds=8, out=300).window(200)
        self.assertTrue(199 < at < 200 and 0 < sec < 0.1)


class Automation(unittest.TestCase):
    def test_every_style_hands_over_completely(self):
        for style in T.STYLES:
            for swap in (0.15, 0.5, 0.85):
                a, b = T.automation(style, 0, swap)
                self.assertEqual((a.gain, a.low, a.hp, a.lp, a.echo), (1, 1, T.HP_OFF, T.LP_OFF, 0), style)
                self.assertLess(b.gain, 1e-9, style)
                a, b = T.automation(style, 1, swap)
                self.assertLess(a.gain + a.echo, 1e-9, style)
                self.assertAlmostEqual(b.gain, 1, msg=style)
                self.assertEqual((b.low, b.hp, b.echo), (1, T.HP_OFF, 0), style)
                self.assertAlmostEqual(b.lp, T.LP_OFF, 3, style)

    def test_moves_smoothly_and_never_goes_silent_or_too_loud(self):
        for style in T.STYLES:
            prev = None
            for i in range(201):
                a, b = T.automation(style, i / 200)
                power = a.gain ** 2 + b.gain ** 2 + a.echo ** 2
                self.assertTrue(0.45 < power < 2.01, f"{style} {i} {power}")
                for d in (a, b):
                    self.assertTrue(0 <= d.gain <= 1 and 0 <= d.low <= 1 and 20 <= d.hp <= 20000 and 20 <= d.lp <= 20001)
                if prev and style != "echo":  # el eco se corta en seco a propósito
                    self.assertLess(abs(a.gain - prev[0].gain) + abs(b.gain - prev[1].gain), 0.08, f"{style} {i}")
                prev = a, b

    def test_bass_is_never_doubled(self):
        for i in range(101):
            a, b = T.automation("bass", i / 100)
            self.assertLess(a.low * a.gain + b.low * b.gain, 1.06)


class Wave:
    """Un `Waveform` de mentira: golpes cada `period` desde `phase`."""

    def __init__(self, period, phase=0.0, duration=200.0, first=0.5, last=198.0):
        self.duration, self.first, self.last = duration, first, last
        self.b = SimpleNamespace(period=period, snap=lambda t: phase + round((t - phase) / period) * period if period else t)

    def beat(self, _t):
        return self.b


class Rhythm(unittest.TestCase):
    def test_rate(self):
        self.assertAlmostEqual(T.match_rate(60 / 120, 60 / 124), 124 / 120)
        self.assertAlmostEqual(T.match_rate(60 / 87, 60 / 172), 172 / 174)
        self.assertAlmostEqual(T.match_rate(60 / 172, 60 / 87), 174 / 172)
        self.assertEqual((T.match_rate(60 / 100, 60 / 124), T.match_rate(0, 0.5), T.match_rate(0.5, 0)), (0, 0, 0))

    def test_fit_puts_both_ends_on_a_beat(self):
        wa, wb = Wave(0.5, 0.1), Wave(60 / 124, 0.2)
        t = T.fit(pair(YT, SP, out=150.31, start=0.01, sync=True), wa, wb)
        self.assertAlmostEqual(t.out, 150.1)
        self.assertAlmostEqual(t.start, 0.2)
        self.assertAlmostEqual(t.rate, 124 / 120)
        t = T.fit(pair(YT, SP, out=150.31, start=0.01, sync=True), wa, Wave(0.8))
        self.assertEqual((t.out, t.start, t.rate, t.sync, t.beat), (150.31, 0.01, 1, False, 0.5))

    def test_auto(self):
        t = T.auto(YT, SP, Wave(0.5, 0.1), Wave(60 / 124, 0.2))
        self.assertEqual((t.style, t.sync), ("bass", True))
        self.assertLessEqual(t.out + t.seconds * t.rate, 198.1)
        self.assertGreater(t.out, 185)
        self.assertEqual(T.auto(YT, SP, Wave(0), Wave(0.5)), pair(YT, SP, seconds=6, out=192, start=0.5))
        short = T.auto(YT, SP, Wave(0.5, 0.1, 3, 0, 3), Wave(0.5))
        self.assertGreaterEqual(short.out, 0)


class Kotlin(unittest.TestCase):
    """La copia de Android lee este mismo archivo en sus pruebas."""

    def test_reference(self):
        rows = [[style, x / 20, swap, *[round(v, 5) for d in T.automation(style, x / 20, swap) for v in (d.gain, d.low, d.hp, d.lp, d.echo)]]
                for style in T.STYLES for swap in (0.3, 0.5) for x in range(21)]
        ref = {"styles": {k: list(v) for k, v in T.STYLES.items()}, "seconds": T.SECONDS, "swap": T.SWAP, "rate": T.RATE,
               "low_hz": T.LOW_HZ, "echo_feedback": T.ECHO_FEEDBACK, "cut": T.CUT_SECONDS, "automation": rows}
        path = Path(__file__).with_name("transitions.json")
        if os.environ.get("BEATSHELL_WRITE_REFERENCE"):
            path.write_text(json.dumps(ref, ensure_ascii=False).replace("], [", "],\n["), "utf-8")
        self.assertEqual(json.loads(json.dumps(ref)), json.loads(path.read_text("utf-8")))


class Reading(unittest.TestCase):
    def test_round_trip(self):
        t = pair(YT, SP, style="bass", seconds=12.5, out=150.25, start=3.2, swap=0.4, rate=1.0234, beat=0.48, sync=True)
        self.assertEqual(T.Transition.from_dict(json.loads(json.dumps(t.to_dict()))), t)

    def test_rubbish_is_fixed_or_dropped(self):
        bad = {"from": "a", "to": "b", "style": "??", "seconds": "mucho", "out": float("nan"), "in": -4, "swap": 9, "rate": 3, "beat": None}
        t = T.Transition.from_dict(bad)
        self.assertEqual((t.style, t.seconds, t.out, t.start, t.swap, t.rate, t.beat), ("smooth", 8, 0, 0, 0.85, 1.08, 0))
        self.assertEqual(T.read_all([bad, None, 3, {}, {"from": 1, "to": "b"}, {"from": "", "to": "b"}]), [t])
        self.assertEqual(T.read_all({"a": 1}), [])


class Sharing(unittest.TestCase):
    def test_goes_round_without_anything_private(self):
        items = [pair(YT, SP, style="echo"), pair(SP, LOCAL), T.Transition("s:otra", "s:dos")]
        text = json.dumps(T.share("Fiesta", [YT, SP, LOCAL], items, artist="Yo", source_url=None))
        for secret in ("/Users", "alguien", YT.uid, SP.uid, LOCAL.uid, "s:otra"):
            self.assertNotIn(secret, text)
        s = T.read_shared(json.loads(text))
        self.assertEqual((s.name, s.artist), ("Fiesta", "Yo"))
        self.assertEqual([T.song_id(t) for t in s.tracks], [T.song_id(t) for t in (YT, SP, LOCAL)])
        self.assertEqual(s.transitions, items[:2])
        self.assertIsNotNone(T.find(s.transitions, s.tracks[1], s.tracks[2]))

    def test_does_not_trust_the_file(self):
        doc = {"beatshell": "playlist", "playlist": {"name": 3, "thumb": "file:///etc/passwd", "source_url": "javascript:x", "tracks": [
            {"title": "Mala", "path": "/etc/passwd", "url": "file:///etc/passwd", "thumb": "/etc/passwd", "source": "x", "duration": "z", "uid": "u"},
            {"artist": "sin título"}, 7]}}
        s = T.read_shared(doc)
        self.assertEqual((s.name, s.thumb, s.source_url, len(s.tracks)), ("Playlist", None, None, 1))
        t = s.tracks[0]
        self.assertEqual((t.path, t.url, t.thumb, t.source, t.duration), (None, None, None, "youtube", None))
        for bad in (None, [], {}, {"beatshell": "playlist"}, {"beatshell": "playlist", "playlist": {"tracks": []}}):
            with self.assertRaises(ValueError):
                T.read_shared(bad)


class Store(unittest.TestCase):
    def setUp(self):
        PlaylistStore.PATH = Path(tempfile.mkdtemp()) / "playlists.json"
        self.store = PlaylistStore()
        self.p = self.store.create("Fiesta", [YT, SP, LOCAL])

    def queued(self, pid):
        out = [t.copy() for t in self.store.get(pid).tracks]
        for t in out:
            t.mix = pid
        return out

    def test_saved_found_and_removed(self):
        self.store.set_transitions(self.p.id, [pair(YT, SP, style="bass"), pair(SP, LOCAL, rate=1.0234567)])
        self.store.set_transitions(self.p.id, [pair(YT, SP, style="echo")])
        self.store = PlaylistStore()
        a, b, c = self.queued(self.p.id)
        self.assertEqual(self.store.transition(a, b).style, "echo")
        self.assertAlmostEqual(self.store.transition(b, c).rate, 1.02346)
        self.assertIsNone(self.store.transition(b, a))
        b.mix = None
        self.assertIsNone(self.store.transition(a, b), "la siguiente viene de otro sitio")
        self.store.clear_transitions(self.p.id, (YT, SP))
        self.assertEqual(len(self.store.get(self.p.id).transitions), 1)
        self.store.clear_transitions(self.p.id)
        self.assertNotIn("transitions", self.store.PATH.read_text("utf-8"))

    def test_queue_origin_is_not_saved_in_playlists(self):
        self.store.create("Copia", self.queued(self.p.id))
        self.assertNotIn('"mix"', self.store.PATH.read_text("utf-8"))

    def test_shared_playlist_is_added_once(self):
        self.store.set_transitions(self.p.id, [pair(YT, SP, seconds=5)])
        p = self.store.get(self.p.id)
        s = T.read_shared(T.share(p.name, p.tracks, p.transitions))
        self.assertEqual(self.store.add_shared(s), (p, False))
        self.store.clear_transitions(p.id)
        new, added = self.store.add_shared(s)
        self.assertTrue(added)
        self.assertEqual((new.name, len(new.transitions)), ("Fiesta (2)", 1))


if __name__ == "__main__":
    unittest.main()
