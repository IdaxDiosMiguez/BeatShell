"""Lo que el editor de transiciones necesita saber de una canción: su onda, dónde suena y su ritmo.

Todo en el dominio del tiempo, sin FFT ni librerías: en Android está la misma cuenta en Kotlin
(`core/Waveform.kt`).
"""

from __future__ import annotations

import collections
import hashlib
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .config import CACHE_DIR
from .ffmpeg import POPEN_FLAGS, ffmpeg_exe

RATE = 11025             # mono: de sobra para ver la onda y oír los golpes
HOP = 110                # un valor cada ~10 ms
FPS = RATE / HOP
BPM = (70.0, 180.0)
SURE = 0.08              # por debajo de esto no hay un ritmo claro


def _average(x: np.ndarray, n: int) -> np.ndarray:
    """Media móvil centrada de `n` muestras: un filtro de graves barato."""
    c = np.concatenate(([0.0], np.cumsum(x, dtype=np.float64)))
    i = np.arange(len(x))
    lo, hi = np.maximum(0, i - n // 2), np.minimum(len(x), i + n - n // 2)
    return (c[hi] - c[lo]) / (hi - lo)


def _energy(x: np.ndarray) -> np.ndarray:
    n = len(x) // HOP
    return np.mean(np.square(x[: n * HOP]).reshape(n, HOP), axis=1)


@dataclass
class Beat:
    period: float = 0.0   # segundos por golpe (0: no hay un ritmo claro)
    phase: float = 0.0    # un golpe cualquiera, en segundos

    @property
    def bpm(self) -> float:
        return 60 / self.period if self.period else 0.0

    def snap(self, t: float) -> float:
        """El golpe más cercano."""
        if not self.period:
            return t
        return self.phase + round((t - self.phase) / self.period) * self.period


class Waveform:
    def __init__(self, pcm: np.ndarray) -> None:
        """`pcm`: mono float a RATE."""
        pcm = np.asarray(pcm, dtype=np.float64)
        low = _average(_average(pcm, 61), 61)  # por debajo de unos 120 Hz: bombo y bajo
        self._setup(np.stack((_energy(pcm), _energy(low), _energy(pcm - _average(pcm, 5)))), len(pcm) / RATE)

    @classmethod
    def load(cls, path: Path) -> "Waveform":
        w = cls.__new__(cls)
        with np.load(path) as d:
            w._setup(d["energy"].astype(np.float64), float(d["duration"]))
        return w

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(".tmp.npz")
        np.savez(tmp, energy=self._energy.astype(np.float32), duration=self.duration)
        os.replace(tmp, path)

    def _setup(self, energy: np.ndarray, duration: float) -> None:
        self._energy, self.duration = energy, duration
        e_all, e_low, e_high = energy
        top = float(np.sqrt(np.max(e_all))) if len(e_all) else 0.0
        self.level = np.sqrt(e_all) / top if top else np.zeros(len(e_all))      # 0..1, para dibujar
        self.bass = np.sqrt(e_low) / top if top else np.zeros(len(e_all))
        loud = np.nonzero(self.level > 0.02)[0]
        self.first = loud[0] / FPS if len(loud) else 0.0                        # donde empieza y acaba de sonar
        self.last = (loud[-1] + 1) / FPS if len(loud) else self.duration
        self.onset = np.zeros(len(e_all))                                       # golpes: subidas bruscas
        for e in (e_low, e_all, e_high):
            if len(e) > 2 and e.max() > 0:
                db = np.log(e / e.max() + 1e-4)
                self.onset[2:] += np.maximum(0, db[2:] - db[:-2])
        self._beats: dict[int, Beat] = {}
        self.bpm = self._tempo(self.onset)

    # -------------------------------------------------------------- ritmo
    @staticmethod
    def _flat(x: np.ndarray) -> np.ndarray:
        x = x - _average(x, int(FPS * 1.5))
        return np.maximum(0, x)

    def _tempo(self, onset: np.ndarray) -> float:
        """Golpes por minuto de toda la canción (0 si no hay un ritmo claro), por autocorrelación."""
        x = self._flat(onset)
        x = x - x.mean() if len(x) else x
        zero = float(np.dot(x, x))
        if len(x) < FPS * 8 or zero <= 0 or onset.max() < 1:  # sin golpes de verdad
            return 0.0

        def corr(lag: int) -> float:
            return float(np.dot(x[:-lag], x[lag:])) / zero * len(x) / (len(x) - lag) if lag < len(x) // 2 else 0.0

        def at(lag: float) -> float:
            k = int(lag)
            return corr(k) * (k + 1 - lag) + corr(k + 1) * (lag - k)

        best, score = 0.0, 0.0
        for bpm in np.arange(BPM[0], BPM[1], 0.5):
            lag = FPS * 60 / bpm
            # Un golpe de verdad se repite también a los 2 y a los 4; entre el doble y la mitad, el más habitual.
            s = (max(at(lag - 0.5), at(lag), at(lag + 0.5)) + at(2 * lag) + at(4 * lag)) / 3
            s *= float(np.exp(-0.5 * (np.log2(bpm / 120) / 0.7) ** 2))
            if s > score:
                best, score = float(bpm), s
        return best if score > SURE else 0.0

    def beat(self, center: float, span: float = 24.0) -> Beat:
        """La rejilla de golpes alrededor de `center`: el tempo de una canción puede moverse."""
        key = int(center / 4)
        if key not in self._beats:
            self._beats[key] = self._grid((key + 0.5) * 4, span)
        return self._beats[key]

    def _grid(self, center: float, span: float) -> Beat:
        if not self.bpm:
            return Beat()
        lo = int(max(0.0, min(center - span / 2, self.duration - span)) * FPS)
        x = self._flat(self.onset[lo:lo + int(span * FPS)])
        if len(x) < FPS * 4 or x.sum() <= 0:
            return Beat()
        best, score = (0.0, 0.0), 0.0
        base = FPS * 60 / self.bpm
        for step in np.arange(-0.02, 0.0201, 0.001):
            period = base * (1 + step)
            prior = float(np.exp(-0.5 * (step / 0.008) ** 2))  # si ahí no hay batería, el tempo de la canción
            n = int((len(x) - 1) / period)
            marks = np.arange(n) * period
            for ph in np.arange(0, period, 0.5):
                i = ph + marks
                i = i[i < len(x) - 1]
                k = i.astype(int)
                f = i - k
                s = float(np.sum(x[k] * (1 - f) + x[k + 1] * f)) / len(i)
                s *= prior
                if s > score:
                    best, score = (float(period), float(ph)), s
        if score < 2 * x.mean():
            return Beat()
        # Cada valor resume 10 ms y compara con dos antes: el golpe cae, de media, un valor antes.
        return Beat(best[0] / FPS, (lo + best[1] - 0.5) / FPS)


# ------------------------------------------------------------------ leer una canción entera
WAVE_DIR = CACHE_DIR / "waves"
KEEP = 400  # unos 300 KB cada una
_cache: "collections.OrderedDict[str, Waveform]" = collections.OrderedDict()
_lock = threading.Lock()
_reading: dict[str, threading.Lock] = {}


def ready(song: str) -> Waveform | None:
    """La de esa canción (`transitions.song_id`), si ya se leyó hace poco."""
    with _lock:
        w = _cache.get(song)
        if w is not None:
            _cache.move_to_end(song)
        return w


def _remember(song: str, w: Waveform) -> Waveform:
    with _lock:
        _cache[song] = w
        _cache.move_to_end(song)
        while len(_cache) > 12:
            _cache.popitem(last=False)
    return w


def read(song: str, source: Callable[[], "Source"], progress: Callable[[float], None] | None = None) -> Waveform:  # noqa: F821
    """Lee la canción entera lo más deprisa que se pueda (en un hilo). `source` solo se llama si hace falta."""
    with _lock:
        one = _reading.setdefault(song, threading.Lock())
    with one:  # la misma canción no se lee dos veces a la vez
        w = ready(song)
        if w is not None:
            return w
        path = WAVE_DIR / f"{hashlib.sha1(song.encode()).hexdigest()}.npz"
        try:
            w = Waveform.load(path)
            os.utime(path)
            return _remember(song, w)
        except (OSError, ValueError, KeyError):
            pass
        w = Waveform(_decode(source(), progress))
        try:
            WAVE_DIR.mkdir(parents=True, exist_ok=True)
            w.save(path)
            for old in sorted(WAVE_DIR.glob("*.npz"), key=lambda f: f.stat().st_mtime, reverse=True)[KEEP:]:
                old.unlink(missing_ok=True)
        except OSError:
            pass
        return _remember(song, w)


def _decode(src, progress: Callable[[float], None] | None) -> np.ndarray:  # noqa: ANN001
    from .audio import AudioError, input_args

    while time.time() < src.available_at:
        time.sleep(0.1)
    cmd = [ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", *input_args(src), "-vn", "-sn", "-dn",
           "-f", "f32le", "-ac", "1", "-ar", str(RATE), "pipe:1"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **POPEN_FLAGS)
    parts: list[bytes] = []
    size = 0
    try:
        while data := proc.stdout.read(1 << 17):
            parts.append(data)
            size += len(data)
            if progress is not None and src.duration:
                progress(min(1.0, size / 4 / RATE / src.duration))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdout.close()
    data = b"".join(parts)
    if size < RATE * 4:
        raise AudioError("No se pudo leer la canción")
    return np.frombuffer(data[: size // 4 * 4], dtype=np.float32)
