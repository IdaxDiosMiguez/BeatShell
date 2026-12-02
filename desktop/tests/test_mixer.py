"""Transiciones a medida: la mezcla, su empalme en el motor de audio y la onda del editor. Sin tarjeta de sonido."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

os.environ.setdefault("BEATSHELL_HOME", tempfile.mkdtemp())

import numpy as np

from BeatShell import audio, mixer, waveform
from BeatShell.audio import AudioEngine, Source
from BeatShell.transitions import STYLES

RATE = 48000


def beats(bpm: float, seconds: float, start: float = 0.0, rate: int = RATE, level: float = 0.5) -> np.ndarray:
    """Bombo en cada golpe y un chasquido en los pares."""
    t = np.arange(int(seconds * rate)) / rate - start
    k = np.floor(t * bpm / 60)
    d = t - k * 60 / bpm
    noise = np.random.RandomState(3).randn(len(t))
    x = np.sin(2 * np.pi * 55 * d) * np.exp(-d * 18) * level + (k % 2 == 1) * noise * np.exp(-d * 40) * level * 0.25
    return np.where(t < 0, 0, x).astype(np.float32)


def save(name: str, x: np.ndarray) -> str:
    path = Path(tempfile.mkdtemp()) / f"{name}.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.repeat(np.clip(x, -1, 1)[:, None], 2, axis=1) * 32767).astype("<i2").tobytes())
    return str(path)


class RenderTest(unittest.TestCase):
    def setUp(self) -> None:
        rng = np.random.RandomState(1)
        self.a = (rng.randn(RATE * 4, 2) * 0.1).astype(np.float32)
        self.b = (rng.randn(RATE * 4, 2) * 0.1).astype(np.float32)

    def band(self, x: np.ndarray, lo: float, hi: float) -> float:
        s = np.abs(np.fft.rfft(x[:, 0])) ** 2
        f = np.fft.rfftfreq(len(x), 1 / RATE)
        return float(np.sqrt(s[(f >= lo) & (f < hi)].sum()) / len(x))

    def test_every_style_starts_as_the_first_and_ends_as_the_second(self):
        for style in STYLES:
            n = int(0.06 * RATE) if style == "cut" else RATE * 4
            out = mixer.render(self.a[:n], self.b[:n], RATE, style, 0.5, 0.5)
            self.assertEqual(out.shape, (n, 2), style)
            np.testing.assert_allclose(out[:8], self.a[:8], atol=2e-3, err_msg=style)
            np.testing.assert_allclose(out[-8:], self.b[n - 8:n], atol=2e-3, err_msg=style)
            self.assertLess(np.abs(out).max(), 1.2, style)

    def test_bass_belongs_to_one_of_them_at_a_time(self):
        zero = np.zeros_like(self.a)
        only_a = mixer.render(self.a, zero, RATE, "bass", 0.5)
        only_b = mixer.render(zero, self.b, RATE, "bass", 0.5)
        before, after = slice(int(RATE * 1), int(RATE * 1.7)), slice(int(RATE * 2.4), int(RATE * 3))
        self.assertGreater(self.band(only_a[before], 30, 90), 12 * self.band(only_b[before], 30, 90))
        self.assertGreater(self.band(only_b[after], 30, 90), 12 * self.band(only_a[after], 30, 90))
        self.assertGreater(self.band(only_b[before], 2000, 8000), 0.5 * self.band(self.b[before], 2000, 8000))

    def test_echo_repeats_what_was_playing(self):
        a = np.zeros((RATE * 4, 2), np.float32)
        a[int(RATE * 1.9):int(RATE * 1.91)] = 0.5  # un chasquido justo antes del corte
        out = mixer.render(a, np.zeros_like(a), RATE, "echo", 0.5, 0.25)
        for k, level in ((1, 0.5), (2, 0.5 * mixer.ECHO_FEEDBACK)):
            at = int(RATE * (1.9 + 0.25 * k)) + 100
            self.assertAlmostEqual(float(out[at, 0]), level, delta=level * 0.35)

    def test_a_song_that_ends_early_leaves_silence(self):
        out = mixer.render(self.a[:RATE], self.b, RATE, "smooth")
        self.assertEqual(len(out), len(self.b))


class FakeStream:
    active = True

    def __init__(self, **_kw) -> None: ...
    def start(self) -> None: ...
    def stop(self, **_kw) -> None: ...
    def close(self, **_kw) -> None: ...


class EngineTest(unittest.TestCase):
    """El motor de verdad, con ffmpeg de verdad; la tarjeta de sonido somos nosotros."""

    def setUp(self) -> None:
        for p in (mock.patch.object(audio, "sd", mock.Mock(OutputStream=FakeStream)),
                  mock.patch.object(audio, "_output_samplerate", return_value=RATE)):
            p.start()
            self.addCleanup(p.stop)
        self.eng = AudioEngine(volume=100)
        self.addCleanup(self.eng.close)
        self.a = Source(save("a", beats(120, 40)), duration=40.0)
        self.b = Source(save("b", beats(122, 40)), duration=40.0)
        self.switch = None

    def wait(self, cond) -> None:  # noqa: ANN001
        end = time.time() + 15
        while not cond():
            self.assertLess(time.time(), end, "no ha pasado a tiempo")
            time.sleep(0.01)

    def play(self, seconds: float) -> np.ndarray:
        """Lo que se oiría durante `seconds`."""
        out = []
        for k in range(int(seconds * RATE / 512)):
            for v in (self.eng._main, self.eng._out):
                if v is not None:
                    self.wait(lambda v=v: v.buffered > 2048 or v.decoder_done or not v.alive)
            block = np.zeros((512, 2), np.float32)
            self.eng._callback(block, 512, None, mock.Mock(output_underflow=False))
            out.append(block)
            if self.switch is None and self.eng.poll_advanced():
                self.switch = k * 512 / RATE
        return np.concatenate(out)[:, 0]

    def plan(self, **kw) -> dict:
        return {"out": 20.0, "seconds": 8 * 60 / 122, "rate": 122 / 120, "start": 4 * 60 / 122, "style": "bass",
                "swap": 0.5, "beat": 0.5, **kw}

    def start(self, at: float = 17.0, **kw) -> None:
        self.eng.play(self.a, at)
        self.eng.set_mix(self.b, self.plan(**kw))
        self.wait(lambda: self.eng.mix_state == "ready" and self.eng._main.ready)

    def test_the_mix_comes_in_on_time_and_the_beats_line_up(self):
        self.start()
        x = self.play(10)
        self.assertAlmostEqual(self.switch, 3.0, delta=0.02)
        self.assertEqual(self.eng.mix_state, "done")
        p = self.plan()
        # Al acabar, es la segunda canción tal cual, por donde toca.
        self.assertAlmostEqual(self.eng.position, p["start"] + 7.0, delta=0.02)
        b = beats(122, 40)
        mine, lag = x[int(9 * RATE):int(9.8 * RATE)], int(round((9 - 3 + p["start"]) * RATE))
        np.testing.assert_allclose(mine[2000:], b[lag + 2000:lag + len(mine)], atol=0.02)
        # Y durante la mezcla hay un solo golpe cada 60/122 s, no dos.
        env = np.abs(x[int(3 * RATE):int(6.9 * RATE)])
        hits = [k for k in range(1, 7)]
        for k in hits:
            at = int(k * 60 / 122 * RATE)
            quiet, loud = env[at - int(0.06 * RATE):at - int(0.02 * RATE)].max(), env[at:at + int(0.03 * RATE)].max()
            self.assertGreater(loud, 4 * quiet, f"golpe {k}")

    def test_seeking_inside_the_mix_plays_the_song_clean(self):
        self.start()
        self.play(4)
        self.assertIsNotNone(self.switch)
        self.eng.seek(20.0)
        self.wait(lambda: self.eng._main.ready)
        x = self.play(1)
        np.testing.assert_allclose(x[RATE // 2:RATE // 2 + 4096], beats(122, 40)[int(20.5 * RATE):int(20.5 * RATE) + 4096], atol=0.02)

    def test_jumping_past_the_mix_gives_it_up_and_jumping_back_keeps_it(self):
        self.start()
        self.eng.seek(10.0)
        self.wait(lambda: self.eng._main.ready)
        self.play(0.5)
        self.assertEqual(self.eng.mix_state, "ready")
        self.eng.seek(30.0)
        self.wait(lambda: self.eng._main.ready)
        self.play(0.5)
        self.assertEqual(self.eng.mix_state, "failed")
        self.assertAlmostEqual(self.eng.position, 30.5, delta=0.03)

    def test_an_unreadable_song_reports_the_failure(self):
        self.eng.play(self.a, 17.0)
        self.eng.set_mix(Source("/no/existe.wav"), self.plan())
        self.wait(lambda: self.eng.mix_state == "failed")
        self.assertIsNone(self.eng.error)
        self.eng.crossfade_to(self.b, 2.0, start=5.0)
        self.wait(lambda: self.eng._main.ready)
        self.play(1)
        self.assertAlmostEqual(self.eng.position, 6.0, delta=0.05)

    def test_with_levelling_and_economy_it_is_the_same(self):
        self.eng.set_filters("dynaudnorm=f=300:g=15:p=0.9:m=10")
        self.eng.set_economy(True)
        self.start(style="filter")
        self.play(8)
        self.assertAlmostEqual(self.switch, 3.0, delta=0.02)
        self.assertAlmostEqual(self.eng.position, self.plan()["start"] + 5.0, delta=0.03)


class WaveformTest(unittest.TestCase):
    def test_finds_the_tempo_and_the_beats(self):
        w = waveform.Waveform(beats(124, 60, start=1.3, rate=waveform.RATE))
        self.assertAlmostEqual(w.bpm, 124, delta=0.6)
        self.assertAlmostEqual(w.first, 1.3, delta=0.03)
        g = w.beat(40)
        off = (g.snap(30.0) - 1.3) / (60 / 124)
        self.assertAlmostEqual(off, round(off), delta=0.05)

    def test_a_tone_has_no_beat(self):
        t = np.arange(waveform.RATE * 20) / waveform.RATE
        w = waveform.Waveform(np.sin(2 * np.pi * 440 * t) * 0.5)
        self.assertEqual((w.bpm, w.beat(5.0).period), (0.0, 0.0))

    def test_is_read_with_ffmpeg_and_kept_on_disk(self):
        patch = mock.patch.object(waveform, "WAVE_DIR", Path(tempfile.mkdtemp()))
        patch.start()
        self.addCleanup(patch.stop)
        src = Source(save("w", beats(120, 30)), duration=30.0)
        seen: list[float] = []
        w = waveform.read("t:prueba|onda", lambda: src, seen.append)
        self.assertAlmostEqual(w.bpm, 120, delta=0.6)
        self.assertTrue(seen and 0 < seen[-1] <= 1)
        waveform._cache.clear()
        again = waveform.read("t:prueba|onda", mock.Mock(side_effect=AssertionError("ya estaba leída")))
        self.assertEqual(again.bpm, w.bpm)
        np.testing.assert_allclose(again.level, w.level, atol=1e-4)

    def test_what_cannot_be_read_says_so(self):
        with self.assertRaises(audio.AudioError):
            waveform.read("t:prueba|nada", lambda: Source("/no/existe.wav"))


if __name__ == "__main__":
    unittest.main()
