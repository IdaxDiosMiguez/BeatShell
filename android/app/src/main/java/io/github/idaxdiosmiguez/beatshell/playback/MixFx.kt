package io.github.idaxdiosmiguez.beatshell.playback

import io.github.idaxdiosmiguez.beatshell.core.Deck
import io.github.idaxdiosmiguez.beatshell.core.Mix
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin

/**
 * Los mandos de un plato durante una transición: graves, filtros y eco. [set] se llama varias veces por
 * segundo desde otro hilo; aquí los valores se acercan poco a poco, así que no hay escalones ni chasquidos.
 */
class MixFx(private val sampleRate: Int, private val channels: Int) {
    private class Target(val deck: Deck, val dry: Double, val beat: Double)

    @Volatile private var target: Target? = null
    private var low = 1.0
    private var hp = Mix.HP_OFF
    private var lp = Mix.LP_OFF
    private var dry = 1.0
    private var echo = 0.0
    private val bass = Array(2) { Biquad(channels).apply { highPass(Mix.LOW_HZ, sampleRate) } }
    private val highPass = Biquad(channels)
    private val lowPass = Biquad(channels)
    private var line = FloatArray(0)
    private var delay = 0
    private var at = 0

    /**
     * [dry]: volumen del sonido directo aquí dentro (el eco sigue sonando aunque baje a cero).
     * [beat]: segundos entre repeticiones; tiene que llegar desde el principio para que el eco tenga qué repetir.
     */
    fun set(deck: Deck, dry: Double = 1.0, beat: Double = 0.0) { target = Target(deck, dry, beat) }

    fun off() { target = null }

    private val neutral get() = low == 1.0 && hp <= Mix.HP_OFF && lp >= Mix.LP_OFF && dry == 1.0 && echo == 0.0
    val active: Boolean get() = target != null || !neutral

    fun process(x: FloatArray, frames: Int) {
        val t = target
        if (t == null && neutral) return
        if (t != null && t.beat > 0) prepareEcho(t.beat)
        val d = t?.deck ?: Deck()
        var start = 0
        while (start < frames) {
            val n = min(STEP, frames - start)
            val k = 1 - exp(-n / (GLIDE * sampleRate))
            low = glide(low, d.low, k)
            dry = glide(dry, t?.dry ?: 1.0, k)
            echo = glide(echo, d.echo, k)
            hp = sweep(hp, d.hp, k)
            lp = sweep(lp, d.lp, k)
            block(x, start * channels, n * channels)
            start += n
        }
        if (t == null && neutral) { bass.forEach { it.clear() }; highPass.clear(); lowPass.clear(); line = FloatArray(0) }
    }

    private fun glide(v: Double, to: Double, k: Double) = if (abs(to - v) < 0.002) to else v + (to - v) * k
    private fun sweep(v: Double, to: Double, k: Double) = if (abs(to / v - 1) < 0.005) to else v * (to / v).pow(k)

    private fun block(x: FloatArray, from: Int, count: Int) {
        val useHp = hp > Mix.HP_OFF
        val useLp = lp < Mix.LP_OFF
        if (useHp) highPass.highPass(hp, sampleRate)
        if (useLp) lowPass.lowPass(lp, sampleRate)
        for (i in from until from + count) {
            val ch = (i - from) % channels
            var v = x[i].toDouble()
            // Los filtros escuchan siempre, para no arrancar de golpe al hacer falta.
            val noBass = bass[1].run(bass[0].run(v, ch), ch)
            v = low * v + (1 - low) * noBass
            if (useHp) v = highPass.run(v, ch)
            if (useLp) v = lowPass.run(v, ch)
            if (line.isNotEmpty()) {
                val wet = line[at].toDouble()
                line[at] = (v * dry + wet * Mix.ECHO_FEEDBACK).toFloat()
                if (++at == line.size) at = 0
                v = v * dry + wet * echo
            } else v *= dry
            x[i] = v.toFloat()
        }
    }

    private fun prepareEcho(beat: Double) {
        if (line.isNotEmpty()) return
        val seconds = if (beat > 0.7) beat / 2 else beat
        delay = max(1, (seconds * sampleRate).toInt())
        line = FloatArray(delay * channels)
        at = 0
    }

    private class Biquad(channels: Int) {
        private var b0 = 1.0; private var b1 = 0.0; private var b2 = 0.0; private var a1 = 0.0; private var a2 = 0.0
        private val z = DoubleArray(channels * 2)

        fun highPass(f: Double, fs: Int) = design(f, fs) { c -> b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2 }
        fun lowPass(f: Double, fs: Int) = design(f, fs) { c -> b0 = (1 - c) / 2; b1 = 1 - c; b2 = (1 - c) / 2 }

        private inline fun design(f: Double, fs: Int, numerator: (Double) -> Unit) {
            val w = 2 * PI * min(f, fs * 0.45) / fs
            val alpha = sin(w) / (2 * 0.7071)
            numerator(cos(w))
            val a0 = 1 + alpha
            b0 /= a0; b1 /= a0; b2 /= a0
            a1 = -2 * cos(w) / a0
            a2 = (1 - alpha) / a0
        }

        fun run(v: Double, ch: Int): Double {
            val y = b0 * v + z[ch * 2]
            z[ch * 2] = b1 * v - a1 * y + z[ch * 2 + 1]
            z[ch * 2 + 1] = b2 * v - a2 * y
            return y
        }

        fun clear() = z.fill(0.0)
    }

    private companion object {
        const val STEP = 64
        const val GLIDE = 0.025  // segundos: más o menos lo que pasa entre una orden y la siguiente
    }
}
