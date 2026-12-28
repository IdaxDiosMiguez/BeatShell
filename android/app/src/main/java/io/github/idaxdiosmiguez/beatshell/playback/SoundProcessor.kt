package io.github.idaxdiosmiguez.beatshell.playback

import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import io.github.idaxdiosmiguez.beatshell.core.Eq
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import java.nio.ByteBuffer
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.tanh

/**
 * Ecualizador gráfico de 10 bandas: filtros de pico en cascada (RBJ, una octava por banda), como en
 * escritorio. Los cambios se acercan poco a poco al valor nuevo, así no hay chasquidos al arrastrar.
 */
class Equalizer(private val sampleRate: Int, private val channels: Int) {
    private val n = Eq.BANDS.size
    private val now = FloatArray(n)
    @Volatile private var target = FloatArray(n)
    private var preamp = 1.0
    private val coef = Array(n) { DoubleArray(5) }  // b0 b1 b2 a1 a2
    private val active = BooleanArray(n)
    private val z = Array(n) { DoubleArray(channels * 2) }

    fun set(gains: List<Float>) { target = FloatArray(n) { gains.getOrElse(it) { 0f } } }

    /** Filtra [x] (muestras intercaladas) en el sitio. */
    fun process(x: FloatArray, frames: Int) {
        var start = 0
        while (start < frames) {
            val count = min(STEP, frames - start)
            glide()
            val from = start * channels
            val to = (start + count) * channels
            if (preamp != 1.0) for (i in from until to) x[i] = (x[i] * preamp).toFloat()
            for (b in 0 until n) if (active[b]) {
                val c = coef[b]; val s = z[b]
                for (ch in 0 until channels) {
                    var z1 = s[ch * 2]; var z2 = s[ch * 2 + 1]
                    var i = from + ch
                    while (i < to) {
                        val v = x[i].toDouble()
                        val y = c[0] * v + z1
                        z1 = c[1] * v - c[3] * y + z2
                        z2 = c[2] * v - c[4] * y
                        x[i] = y.toFloat()
                        i += channels
                    }
                    // Evita los números denormales (lentísimos) al quedarse en silencio.
                    s[ch * 2] = if (abs(z1) < 1e-15) 0.0 else z1
                    s[ch * 2 + 1] = if (abs(z2) < 1e-15) 0.0 else z2
                }
            }
            start += count
        }
    }

    private fun glide() {
        val t = target
        var changed = false
        for (b in 0 until n) if (now[b] != t[b]) {
            val d = t[b] - now[b]
            now[b] = if (abs(d) <= MAX_DB_PER_STEP) t[b] else now[b] + if (d > 0) MAX_DB_PER_STEP else -MAX_DB_PER_STEP
            design(b)
            changed = true
        }
        // Se baja un poco antes de realzar para no saturar.
        if (changed) preamp = 10.0.pow(-0.6 * max(0f, now.max()) / 20)
    }

    private fun design(b: Int) {
        val f0 = Eq.BANDS[b].toDouble()
        active[b] = now[b] != 0f && f0 < sampleRate * 0.48
        if (!active[b]) { z[b].fill(0.0); return }
        val a = 10.0.pow(now[b] / 40.0)
        val w = 2 * PI * f0 / sampleRate
        val alpha = sin(w) / (2 * Q)
        val a0 = 1 + alpha / a
        coef[b].let {
            it[0] = (1 + alpha * a) / a0; it[1] = -2 * cos(w) / a0; it[2] = (1 - alpha * a) / a0
            it[3] = it[1]; it[4] = (1 - alpha / a) / a0
        }
    }

    private companion object {
        const val Q = 1.41
        const val STEP = 64
        const val MAX_DB_PER_STEP = 0.4f  // 12 dB en unos 40 ms
    }
}

/**
 * Nivelado del modo DJ: mide lo fuerte que suena la canción y acerca todas al mismo nivel, despacio
 * para no aplastar la dinámica. El mismo papel que `dynaudnorm` en escritorio.
 */
class Leveler(private val sampleRate: Int, private val channels: Int) {
    @Volatile var on = false
    private var energy = 0.0
    private var heard = 0.0  // segundos medidos
    private var sum = 0.0
    private var count = 0
    var gainDb = 0.0
        private set

    /** Canción nueva o salto: vuelve a medir deprisa, partiendo del volumen que ya había. */
    fun restart() { heard = 0.0; sum = 0.0; count = 0 }

    fun copyFrom(o: Leveler) { energy = o.energy; heard = o.heard; gainDb = o.gainDb }

    fun process(x: FloatArray, frames: Int) {
        if (!on && gainDb == 0.0) return
        val block = sampleRate / 10
        var gain = 10.0.pow(gainDb / 20)
        for (f in 0 until frames) {
            for (ch in 0 until channels) {
                val i = f * channels + ch
                sum += x[i].toDouble() * x[i]
                x[i] = (x[i] * gain).toFloat()
            }
            if (++count == block) {
                measure(sum / (count * channels))
                sum = 0.0; count = 0
                gain = 10.0.pow(gainDb / 20)
            }
        }
    }

    private fun measure(power: Double) {
        if (power > GATE) {  // los silencios no cuentan
            heard += 0.1
            val tau = min(3.0, heard)
            energy += (power - energy) * if (heard <= 0.1) 1.0 else 1 - exp(-0.1 / tau)
        }
        val want = if (on && energy > 0) (TARGET_DB - 10 * log10(energy)).coerceIn(-9.0, 8.0) else 0.0
        gainDb += (want - gainDb) * (1 - exp(-0.1 / if (heard < 2) 0.5 else 1.5))
        if (!on && abs(gainDb) < 0.02) gainDb = 0.0
    }

    private companion object {
        const val TARGET_DB = -15.0
        const val GATE = 1e-5  // −50 dB
    }
}

/** Limitador suave: deja pasar todo hasta 0,9 y redondea lo que se pase. */
internal fun softClip(v: Float): Float {
    val a = abs(v)
    if (a <= 0.9f) return v
    val y = 0.9f + 0.1f * tanh((a - 0.9f) / 0.1f)
    return if (v < 0) -y else y
}

/** Ecualizador y nivelado dentro de ExoPlayer, justo antes de la salida de audio. */
@UnstableApi
class SoundProcessor : BaseAudioProcessor() {
    @Volatile private var settings = SoundSettings()
    private var eq: Equalizer? = null
    var leveler: Leveler? = null
        private set
    private var work = FloatArray(0)

    /** Los mandos de la transición en marcha (graves, filtros, eco). */
    var fx: MixFx? = null
        private set
    @Volatile private var startUs = 0L
    @Volatile private var frames = 0L

    /** Hasta qué punto de la canción se ha procesado ya: va por delante de lo que se oye. */
    val processedMs: Long get() = inputAudioFormat.sampleRate.let { if (it > 0) startUs / 1000 + frames * 1000 / it else 0 }

    fun apply(s: SoundSettings) {
        settings = s
        eq?.set(s.gains)
        leveler?.on = s.dj
    }

    override fun onConfigure(inputAudioFormat: AudioProcessor.AudioFormat): AudioProcessor.AudioFormat {
        if (inputAudioFormat.encoding != C.ENCODING_PCM_16BIT) throw AudioProcessor.UnhandledAudioFormatException(inputAudioFormat)
        return inputAudioFormat  // siempre activo: encenderlo en marcha no corta el sonido
    }

    override fun onFlush(streamMetadata: AudioProcessor.StreamMetadata) {
        val f = inputAudioFormat
        if (f == AudioProcessor.AudioFormat.NOT_SET) return
        startUs = streamMetadata.positionOffsetUs
        frames = 0
        fx = MixFx(f.sampleRate, f.channelCount)
        eq = Equalizer(f.sampleRate, f.channelCount).also { it.set(settings.gains) }
        leveler = Leveler(f.sampleRate, f.channelCount).also { new ->
            leveler?.let(new::copyFrom)
            new.restart()
            new.on = settings.dj
        }
    }

    override fun queueInput(inputBuffer: ByteBuffer) {
        val samples = inputBuffer.remaining() / 2
        if (samples == 0) return
        val out = replaceOutputBuffer(samples * 2)
        val s = settings
        val lev = leveler
        val mix = fx
        val count = samples / inputAudioFormat.channelCount
        frames += count
        if (mix?.active != true && !s.eqOn && !s.dj && (lev == null || lev.gainDb == 0.0) && idle) {
            out.put(inputBuffer)  // sin nada puesto, el audio pasa intacto
            out.flip()
            return
        }
        if (work.size < samples) work = FloatArray(samples)
        for (i in 0 until samples) work[i] = inputBuffer.getShort() / 32768f
        eq?.process(work, count)
        lev?.process(work, count)
        mix?.process(work, count)
        for (i in 0 until samples) out.putShort((softClip(work[i]) * 32767f).toInt().coerceIn(-32768, 32767).toShort())
        out.flip()
        // Al apagar el ecualizador se filtra un poco más, hasta que las bandas llegan a 0.
        tail = if (s.eqOn || s.dj) inputAudioFormat.sampleRate / 4 else max(0, tail - count)
    }

    private var tail = 0
    private val idle get() = tail == 0
}
