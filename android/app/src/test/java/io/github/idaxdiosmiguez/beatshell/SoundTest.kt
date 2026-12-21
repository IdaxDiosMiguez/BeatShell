package io.github.idaxdiosmiguez.beatshell

import io.github.idaxdiosmiguez.beatshell.core.Eq
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.playback.Equalizer
import io.github.idaxdiosmiguez.beatshell.playback.Leveler
import io.github.idaxdiosmiguez.beatshell.playback.PlaybackService
import io.github.idaxdiosmiguez.beatshell.playback.softClip
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.sin
import kotlin.math.sqrt

@RunWith(RobolectricTestRunner::class)
class SoundTest {
    private val fs = 44100

    private fun sine(hz: Double, seconds: Double, amp: Float) = FloatArray((fs * seconds).toInt() * 2) { (sin(2 * PI * hz * (it / 2) / fs) * amp).toFloat() }
    private fun db(x: FloatArray, from: Int = x.size / 2) = 10 * log10((from until x.size).sumOf { (x[it] * x[it]).toDouble() } / (x.size - from))

    /** Decibelios que cambia un tono de [hz] con estas ganancias, ya asentado. */
    private fun measured(gains: List<Float>, hz: Double): Double {
        val x = sine(hz, 1.5, 0.1f)
        val before = db(x)
        Equalizer(fs, 2).apply { set(gains) }.process(x, x.size / 2)
        return db(x) - before
    }

    @Test fun `los ajustes son los mismos que en escritorio`() {
        val py = File("../../src/BeatShell/eq.py").readText()
        val table = py.substringAfter("PRESETS").substringBefore("}")
        val found = Regex("\"([^\"]+)\":\\s*\\(([^)]*)\\)").findAll(table).associate { m ->
            m.groupValues[1] to m.groupValues[2].split(",").filter { it.isNotBlank() }.map { it.trim().toFloat() }
        }
        assertEquals(found, Eq.PRESETS.associate { it.name to it.gains })
        assertEquals(Regex("BANDS = \\(([^)]*)\\)").find(py)!!.groupValues[1].split(",").map { it.trim().toInt() }, Eq.BANDS.toList())
        assertTrue(Eq.PRESETS.all { it.hint.isNotBlank() && "\"${it.hint}\"" in py })
    }

    @Test fun `plano no toca el sonido`() {
        val x = sine(440.0, 0.2, 0.5f)
        val y = x.copyOf()
        Equalizer(fs, 2).apply { set(List(10) { 0f }) }.process(y, y.size / 2)
        assertTrue(x.contentEquals(y))
    }

    @Test fun `cada banda realza y recorta lo que dice`() {
        for ((b, hz) in Eq.BANDS.withIndex()) for (g in listOf(6f, -6f)) {
            val gains = List(10) { if (it == b) g else 0f }
            val preamp = -0.6 * maxOf(0f, g)
            assertEquals("$hz Hz a $g dB", g + preamp, measured(gains, hz.toDouble()), 0.3)
            // Lejos de la banda no cambia nada más que la bajada previa.
            val far = if (hz < 800) 12_000.0 else 60.0
            assertEquals("lejos de $hz Hz", preamp, measured(gains, far), 0.5)
        }
    }

    @Test fun `los canales no se mezclan`() {
        val x = sine(100.0, 0.5, 0.2f)
        for (i in x.indices step 2) x[i] = 0f  // solo suena el derecho
        Equalizer(fs, 2).apply { set(Eq.preset("Rock")!!.gains) }.process(x, x.size / 2)
        assertTrue((x.indices step 2).all { x[it] == 0f })
    }

    @Test fun `cambiar de ajuste en marcha no da chasquidos`() {
        val eq = Equalizer(fs, 2)
        val x = sine(200.0, 2.0, 0.3f)
        val chunk = 1024 * 2
        for ((n, from) in (0 until x.size - chunk step chunk).withIndex()) {
            if (n == 20) eq.set(Eq.preset("Graves+")!!.gains)
            if (n == 45) eq.set(List(10) { 12f })
            if (n == 60) eq.set(List(10) { 0f })
            val part = x.copyOfRange(from, from + chunk)
            eq.process(part, chunk / 2)
            part.copyInto(x, from)
        }
        // Un tono de 200 Hz cambia como mucho ~0,03 de una muestra a la siguiente por cada unidad de amplitud.
        val jump = (2 until x.size step 2).maxOf { abs(x[it] - x[it - 2]) }
        assertTrue("salto de $jump", jump < 0.06f)
    }

    @Test fun `aguanta frecuencias de muestreo bajas y mono`() {
        val x = FloatArray(8000) { (sin(2 * PI * 500 * it / 8000) * 0.2).toFloat() }
        Equalizer(8000, 1).apply { set(List(10) { 12f }) }.process(x, x.size)
        assertTrue(x.all { it.isFinite() && abs(it) < 3f })
    }

    @Test fun `el limitador no deja saturar ni toca lo normal`() {
        assertEquals(0.5f, softClip(0.5f))
        assertEquals(-0.9f, softClip(-0.9f))
        for (v in listOf(1f, 2f, 50f)) { assertTrue(softClip(v) in 0.9f..1f); assertEquals(-softClip(v), softClip(-v)) }
        assertTrue(softClip(1.1f) > softClip(1f))
    }

    @Test fun `el nivelado iguala una cancion floja y una fuerte`() {
        fun level(amp: Float, on: Boolean = true): Double {
            val x = sine(440.0, 12.0, amp)
            Leveler(fs, 2).also { it.on = on }.process(x, x.size / 2)
            return db(x, x.size * 3 / 4)
        }
        val quiet = level(0.15f); val loud = level(0.6f)
        assertEquals(12.0, level(0.6f, false) - level(0.15f, false), 0.1)
        assertEquals(quiet, loud, 0.6)
        // Lo casi inaudible no se sube a lo loco, y el silencio sigue siendo silencio.
        val hiss = sine(440.0, 5.0, 0.0005f)
        Leveler(fs, 2).also { it.on = true }.let { it.process(hiss, hiss.size / 2); assertEquals(0.0, it.gainDb, 0.01) }
    }

    @Test fun `al apagar el nivelado vuelve al volumen original`() {
        val lev = Leveler(fs, 2).also { it.on = true }
        sine(440.0, 8.0, 0.1f).let { lev.process(it, it.size / 2) }
        assertTrue(lev.gainDb > 4)
        lev.on = false
        sine(440.0, 12.0, 0.1f).let { lev.process(it, it.size / 2) }
        assertEquals(0.0, lev.gainDb, 0.0)
    }

    @Test fun `los ajustes de sonido se guardan y se sanean`() {
        val s = SoundSettings("Rock", dj = true, crossfade = 5).withBand(0, 9.5f)
        assertEquals(Eq.CUSTOM, s.preset)
        assertEquals(listOf(9.5f) + Eq.preset("Rock")!!.gains.drop(1), s.gains)
        assertEquals(s, SoundSettings.fromJson(s.toJson()))
        assertEquals(12f, s.withBand(3, 99f).gains[3])
        for (bad in listOf(null, "", "{", "[]")) assertEquals(SoundSettings(), SoundSettings.fromJson(bad))
        val odd = SoundSettings.fromJson("""{"preset":"Inventado","custom":[99,"x"],"crossfade":500}""")
        assertEquals(listOf(Eq.FLAT, 12f, 0f, 12), listOf(odd.preset, odd.custom[0], odd.custom[1], odd.crossfade))
        assertEquals(10, odd.custom.size)
        assertFalse(odd.eqOn)
    }

    @Test fun `la radio no repite lo que ya esta en la cola`() {
        fun yt(title: String, id: String, s: Double? = 200.0) = Track(title, "A", duration = s, url = "https://www.youtube.com/watch?v=$id")
        val sp = Track("Vino Tinto - Remastered", "Estopa", spotifyUri = "spotify:track:1")
        val queue = listOf(sp, yt("Uno", "aaaaaaaaaaa"))
        val found = listOf(yt("Otra subida", "mmmmmmmmmmm"), yt("Uno (Audio)", "bbbbbbbbbbb"), yt("Vino Tinto", "ccccccccccc"),
            yt("Mezcla de 2 horas", "ddddddddddd", 7200.0), yt("Sin duración", "eeeeeeeeeee", null), yt("Nueva", "fffffffffff"), yt("Nueva", "fffffffffff"), yt("Más", "ggggggggggg"))
        val got = PlaybackService.pickRadio(found, queue, { if (it == sp.key) yt("x", "mmmmmmmmmmm") else null })
        assertEquals(listOf("Nueva", "Más"), got.map { it.title })
        assertEquals(1, PlaybackService.pickRadio(found, queue, { null }, max = 1).size)
    }
}
