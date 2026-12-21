"""Mezcla a medida de dos canciones: lo que suena durante una transición de playlist.

No se hace en directo: el motor de audio prepara el trozo entero unos segundos antes y lo
empalma en la muestra exacta, así que da igual lo ocupado que esté el equipo. Los mandos
(volumen, graves, filtros, eco) salen de `transitions.automation`, los mismos que en Android.
"""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from .transitions import ECHO_FEEDBACK, ECHO_SECONDS, HP_OFF, LOW_HZ, LP_OFF, automation

SIZE = 4096          # ~85 ms: para cortar graves finos
HOP = SIZE // 4
BATCH = 48           # cuadros de una vez: cada paso dura poco y la tarjeta de sonido no espera
EDGE = 0.012         # en las puntas se funde con el original: no se nota dónde empieza el efecto

_WINDOW = np.sqrt(np.hanning(SIZE + 1)[:-1]).astype(np.float32)


def _shape(d: Any, freqs: np.ndarray) -> np.ndarray | None:
    """Cuánto deja pasar un plato en cada frecuencia (None: todo)."""
    g = None
    if d.low < 0.999:
        # Estante: por debajo de LOW_HZ se queda en `low`, con una caída de 4.º orden.
        below = 1 / (1 + (freqs / LOW_HZ) ** 4)
        g = 1 - (1 - d.low) * below
    if d.hp > HP_OFF * 1.01:
        x = (freqs / d.hp) ** 4
        g = (1 if g is None else g) * np.sqrt(x / (1 + x))
    if d.lp < LP_OFF * 0.99:
        g = (1 if g is None else g) / np.sqrt(1 + (freqs / d.lp) ** 4)
    return g


def _filter(x: np.ndarray, decks: list, rate: int) -> np.ndarray:
    """`x` (n, canales) con los filtros de `decks`, uno por cuadro de HOP muestras."""
    n = len(x)
    freqs = np.fft.rfftfreq(SIZE, 1 / rate)
    gains = [_shape(d, freqs) for d in decks]
    if all(g is None for g in gains):
        return x
    pad = np.zeros((n + 2 * SIZE, x.shape[1]), dtype=np.float32)
    pad[SIZE:SIZE + n] = x
    out = np.zeros_like(pad)
    ones = np.ones(len(freqs))
    starts = np.arange(0, n + SIZE, HOP)
    for b in range(0, len(starts), BATCH):
        part = starts[b:b + BATCH]
        frames = pad[part[:, None] + np.arange(SIZE)] * _WINDOW[None, :, None]
        # El centro del cuadro cae en la muestra `s + SIZE/2 - SIZE` de `x`.
        which = np.clip((part - SIZE // 2) // HOP, 0, len(gains) - 1)
        g = np.stack([ones if gains[k] is None else gains[k] for k in which])
        frames = np.fft.irfft(np.fft.rfft(frames, axis=1) * g[:, :, None], SIZE, axis=1) * _WINDOW[None, :, None]
        for s, f in zip(part, frames):
            out[s:s + SIZE] += f
        time.sleep(0)
    return (out[SIZE:SIZE + n] / 2).astype(np.float32)  # con saltos de un cuarto, las ventanas suman 2


def _echo(x: np.ndarray, level: np.ndarray, every: int) -> np.ndarray:
    """Repeticiones de `x` cada `every` muestras, cada vez más flojas."""
    wet = np.zeros_like(x)
    for s in range(every, len(x), every):
        n = min(every, len(x) - s)
        wet[s:s + n] = x[s - every:s - every + n] + ECHO_FEEDBACK * wet[s - every:s - every + n]
    return wet * level[:, None]


def render(a: np.ndarray, b: np.ndarray, rate: int, style: str, swap: float = 0.5, beat: float = 0.0) -> np.ndarray:
    """Funde el final de `a` (ya a su velocidad) con el principio de `b`. Las dos, de la misma duración.

    Empieza siendo `a` tal cual y acaba siendo `b` tal cual: se puede empalmar por los dos lados.
    `beat`: segundos entre golpes, para el eco.
    """
    n = len(b)
    if len(a) < n:  # se acabó la canción antes que la mezcla
        a = np.concatenate((a, np.zeros((n - len(a), b.shape[1]), dtype=np.float32)))
    a = a[:n]
    steps = max(2, n // HOP + 1)
    at = np.arange(steps) * HOP / max(1, n)
    decks = [automation(style, float(x), swap) for x in at]
    fa, fb = _filter(a, [d[0] for d in decks], rate), _filter(b, [d[1] for d in decks], rate)

    # El volumen va muestra a muestra: en un corte, 20 ms ya son demasiado.
    fine = np.linspace(0, 1, max(2, int(n / rate * 500)))
    idx = np.arange(n) / max(1, n - 1)
    curves = [automation(style, float(x), swap) for x in fine]
    ga = np.interp(idx, fine, [c[0].gain for c in curves]).astype(np.float32)
    gb = np.interp(idx, fine, [c[1].gain for c in curves]).astype(np.float32)
    dry = fa * ga[:, None]
    out = dry + fb * gb[:, None]
    if style == "echo":
        level = np.interp(idx, fine, [c[0].echo for c in curves]).astype(np.float32)
        out += _echo(dry, level, max(1, int((beat or ECHO_SECONDS) * rate)))

    edge = min(n // 4, int(EDGE * rate))
    if edge:
        up = np.linspace(0, 1, edge, dtype=np.float32)[:, None]
        out[:edge] = a[:edge] * (1 - up) + out[:edge] * up
        out[-edge:] = out[-edge:] * (1 - up) + b[-edge:] * up
    return out.astype(np.float32)


def stretch(rate: float) -> str:
    """El filtro de ffmpeg que cambia la velocidad sin cambiar el tono."""
    return "" if math.isclose(rate, 1.0, abs_tol=1e-4) else f"atempo={rate:.6f}"
