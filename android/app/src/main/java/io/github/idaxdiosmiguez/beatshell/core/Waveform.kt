package io.github.idaxdiosmiguez.beatshell.core

import java.io.DataInputStream
import java.io.DataOutputStream
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** La rejilla de golpes de un trozo de canción. */
data class Beat(
    /** Segundos por golpe (0: no hay un ritmo claro). */
    val period: Double = 0.0,
    /** Un golpe cualquiera, en segundos. */
    val phase: Double = 0.0,
) {
    val bpm: Double get() = if (period > 0) 60 / period else 0.0

    /** El golpe más cercano. */
    fun snap(t: Double): Double = if (period > 0) phase + Math.rint((t - phase) / period) * period else t
}

/** Lo que [Mix] necesita saber del ritmo de una canción. */
interface Rhythm {
    val duration: Double
    /** Dónde empieza y dónde acaba de sonar (sin los silencios de los extremos). */
    val first: Double
    val last: Double
    fun beat(center: Double): Beat
}

/**
 * Onda y ritmo de una canción, para el editor de transiciones. Es la misma cuenta que
 * `src/BeatShell/waveform.py`: todo en el dominio del tiempo, sin FFT ni librerías.
 *
 * Las muestras llegan según se decodifican ([Builder]): no hace falta tener la canción entera en memoria.
 */
class Waveform internal constructor(
    private val all: DoubleArray, private val low: DoubleArray, private val high: DoubleArray, override val duration: Double,
) : Rhythm {
    /** Nivel (0..1) cada 10 ms, entero y solo los graves, para dibujar. */
    val level: FloatArray
    val bass: FloatArray
    override val first: Double
    override val last: Double
    private val onset = DoubleArray(all.size)  // golpes: subidas bruscas
    val bpm: Double
    private val beats = HashMap<Int, Beat>()

    init {
        val top = sqrt(all.maxOrNull() ?: 0.0)
        fun scaled(e: DoubleArray) = FloatArray(e.size) { if (top > 0) (sqrt(e[it]) / top).toFloat() else 0f }
        level = scaled(all)
        bass = scaled(low)
        val from = level.indexOfFirst { it > 0.02f }
        first = if (from >= 0) from / FPS else 0.0
        last = if (from >= 0) (level.indexOfLast { it > 0.02f } + 1) / FPS else duration
        for (e in listOf(low, all, high)) {
            val m = e.maxOrNull() ?: 0.0
            if (e.size <= 2 || m <= 0) continue
            val db = DoubleArray(e.size) { ln(e[it] / m + 1e-4) }
            for (i in 2 until e.size) onset[i] += max(0.0, db[i] - db[i - 2])
        }
        bpm = tempo()
    }

    private fun flat(x: DoubleArray): DoubleArray {
        val avg = average(x, (FPS * 1.5).toInt())
        return DoubleArray(x.size) { max(0.0, x[it] - avg[it]) }
    }

    /** Golpes por minuto de toda la canción (0 si no hay un ritmo claro), por autocorrelación. */
    private fun tempo(): Double {
        val x = flat(onset)
        val mean = if (x.isEmpty()) 0.0 else x.average()
        for (i in x.indices) x[i] -= mean
        val zero = x.sumOf { it * it }
        if (x.size < FPS * 8 || zero <= 0 || onset.max() < 1) return 0.0  // sin golpes de verdad
        val cache = HashMap<Int, Double>()
        fun corr(lag: Int) = cache.getOrPut(lag) {
            if (lag >= x.size / 2) return@getOrPut 0.0
            var s = 0.0
            for (i in 0 until x.size - lag) s += x[i] * x[i + lag]
            s / zero * x.size / (x.size - lag)
        }
        fun at(lag: Double): Double { val k = lag.toInt(); return corr(k) * (k + 1 - lag) + corr(k + 1) * (lag - k) }
        var best = 0.0
        var score = 0.0
        var b = 70.0
        while (b < 180) {
            val lag = FPS * 60 / b
            // Un golpe de verdad se repite también a los 2 y a los 4; entre el doble y la mitad, el más habitual.
            val octaves = ln(b / 120) / ln(2.0) / 0.7
            val s = (maxOf(at(lag - 0.5), at(lag), at(lag + 0.5)) + at(2 * lag) + at(4 * lag)) / 3 * exp(-0.5 * octaves * octaves)
            if (s > score) { best = b; score = s }
            b += 0.5
        }
        return if (score > SURE) best else 0.0
    }

    /** La rejilla de golpes alrededor de [center]: el tempo de una canción puede moverse. */
    @Synchronized override fun beat(center: Double): Beat {
        val key = Math.floor(center / 4).toInt()
        return beats.getOrPut(key) { grid((key + 0.5) * 4) }
    }

    private fun grid(center: Double): Beat {
        if (bpm == 0.0) return Beat()
        val lo = (max(0.0, min(center - SPAN / 2, duration - SPAN)) * FPS).toInt()
        val x = flat(onset.copyOfRange(min(lo, onset.size), min(onset.size, lo + (SPAN * FPS).toInt())))
        if (x.size < FPS * 4 || x.sum() <= 0) return Beat()
        val base = FPS * 60 / bpm
        var period = 0.0
        var phase = 0.0
        var score = 0.0
        for (step in -20..20) {
            val p = base * (1 + step / 1000.0)
            val prior = exp(-0.5 * (step / 8.0) * (step / 8.0))  // si ahí no hay batería, el tempo de la canción
            val n = ((x.size - 1) / p).toInt()
            var ph = 0.0
            while (ph < p) {
                var s = 0.0
                var count = 0
                for (m in 0 until n) {
                    val i = ph + m * p
                    if (i >= x.size - 1) break
                    val k = i.toInt()
                    s += x[k] * (1 - (i - k)) + x[k + 1] * (i - k)
                    count++
                }
                if (count > 0 && s / count * prior > score) { score = s / count * prior; period = p; phase = ph }
                ph += 0.5
            }
        }
        if (score < 2 * x.average()) return Beat()
        // Cada valor resume 10 ms y compara con dos antes: el golpe cae, de media, un valor antes.
        return Beat(period / FPS, (lo + phase - 0.5) / FPS)
    }

    /** Para no volver a leer la canción la próxima vez. */
    fun write(out: DataOutputStream) {
        out.writeInt(VERSION)
        out.writeDouble(duration)
        out.writeInt(all.size)
        for (e in listOf(all, low, high)) for (v in e) out.writeFloat(v.toFloat())
    }

    /** Junta las muestras según llegan, a la frecuencia que sean, y las resume cada 10 ms. */
    class Builder(private val sampleRate: Int) {
        private val step = max(1, (sampleRate / RATE.toDouble()).roundToInt())
        private val rate = sampleRate.toDouble() / step
        private var sum = 0.0
        private var count = 0
        private var pcm = FloatArray(RATE * 240)
        private var size = 0

        /** Una muestra mono (-1..1). Se baja de frecuencia promediando, que hace también de filtro. */
        fun add(v: Float) {
            sum += v
            if (++count < step) return
            if (size == pcm.size) pcm = pcm.copyOf(size * 3 / 2)
            pcm[size++] = (sum / count).toFloat()
            sum = 0.0
            count = 0
        }

        fun build(): Waveform {
            val hop = rate / FPS
            val n = (size / hop).toInt()
            val low = average(average(pcm, size, 61), size, 61)  // por debajo de unos 120 Hz: bombo y bajo
            val mid = average(pcm, size, 5)
            val all = DoubleArray(n)
            val lows = DoubleArray(n)
            val highs = DoubleArray(n)
            for (f in 0 until n) {
                val from = (f * hop).toInt()
                val to = min(size, ((f + 1) * hop).toInt())
                for (i in from until to) {
                    val v = pcm[i].toDouble()
                    all[f] += v * v
                    lows[f] += low[i].toDouble() * low[i]
                    highs[f] += (v - mid[i]) * (v - mid[i])
                }
                val c = (to - from).coerceAtLeast(1)
                all[f] /= c.toDouble(); lows[f] /= c.toDouble(); highs[f] /= c.toDouble()
            }
            return Waveform(all, lows, highs, size / rate)
        }
    }

    companion object {
        private const val VERSION = 1
        private const val RATE = 11_025

        /** Lo guardado con [write], o null si no vale. */
        fun read(from: DataInputStream): Waveform? {
            if (from.readInt() != VERSION) return null
            val duration = from.readDouble()
            val n = from.readInt()
            if (n !in 1..2_000_000) return null
            val e = List(3) { DoubleArray(n) { from.readFloat().toDouble() } }
            return Waveform(e[0], e[1], e[2], duration)
        }
        /** Valores por segundo de [level] y de la rejilla. */
        const val FPS = 11_025 / 110.0
        private const val SPAN = 24.0
        private const val SURE = 0.08

        /** Media móvil centrada de [n] valores: un filtro de graves barato. */
        private fun average(x: DoubleArray, n: Int): DoubleArray {
            val c = DoubleArray(x.size + 1)
            for (i in x.indices) c[i + 1] = c[i] + x[i]
            return DoubleArray(x.size) { i ->
                val lo = max(0, i - n / 2)
                val hi = min(x.size, i + n - n / 2)
                (c[hi] - c[lo]) / (hi - lo)
            }
        }

        private fun average(x: FloatArray, size: Int, n: Int): FloatArray {
            val out = FloatArray(size)
            var s = 0.0
            var lo = 0
            var hi = 0
            for (i in 0 until size) {
                while (hi < min(size, i + n - n / 2)) s += x[hi++]
                while (lo < i - n / 2) s -= x[lo++]
                out[i] = (s / (hi - lo)).toFloat()
            }
            return out
        }
    }
}
