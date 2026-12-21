package io.github.idaxdiosmiguez.beatshell

import io.github.idaxdiosmiguez.beatshell.core.*
import io.github.idaxdiosmiguez.beatshell.playback.MixFx
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.log10
import kotlin.math.sin

/** Las mismas cuentas que la versión de escritorio: `tests/transitions.json` y `tests/sync.json`. */
@RunWith(RobolectricTestRunner::class)
class MixTest {
    private fun reference(name: String) = generateSequence(File("").absoluteFile) { it.parentFile }
        .map { File(it, "tests/$name") }.first { it.exists() }.readText()

    @Test fun `la mezcla es la misma que en escritorio`() {
        val ref = JSONObject(reference("transitions.json"))
        val styles = ref.getJSONObject("styles")
        assertEquals(MixStyle.entries.map { it.id }, styles.keys().asSequence().toList())
        MixStyle.entries.forEach { assertEquals(listOf(it.label, it.hint), styles.getJSONArray(it.id).let { a -> listOf(a.getString(0), a.getString(1)) }) }
        val rows = ref.getJSONArray("automation")
        for (i in 0 until rows.length()) {
            val r = rows.getJSONArray(i)
            val (a, b) = Mix.automation(MixStyle.of(r.getString(0)), r.getDouble(1), r.getDouble(2))
            fun all(d: Deck) = listOf(d.gain, d.low, d.hp, d.lp, d.echo)
            (all(a) + all(b)).forEachIndexed { k, got -> assertEquals("$r [$k]", r.getDouble(3 + k), got, abs(got) * 1e-6 + 1e-4) }
        }
        for (k in listOf("low_hz" to Mix.LOW_HZ, "echo_feedback" to Mix.ECHO_FEEDBACK, "cut" to Mix.CUT_SECONDS)) assertEquals(k.second, ref.getDouble(k.first), 1e-9)
    }

    private fun song(id: String) = Track("Canción $id", "Grupo", source = SPOTIFY, spotifyUri = "spotify:track:$id")
    private fun JSONObject.ids(k: String) = getJSONArray(k).let { a -> (0 until a.length()).map(a::getString) }

    @Test fun `sincronizar hace lo mismo que en escritorio`() {
        val cases = JSONArray(reference("sync.json"))
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val title = c.getString("title")
            val base = c.ids("base").map { "s:$it" }
            val change = Syncing.compare(base, c.ids("spotify").map { "s:$it" })
            assertEquals(title, c.getJSONArray("change").toString(), JSONArray().put(change.added).put(change.removed).put(change.moved).toString())
            assertEquals(title, c.getString("text"), change.text)
            val got = Syncing.merge(c.ids("mine").map(::song), base, c.ids("spotify").map(::song))
            assertEquals(title, c.getString("result"), got.joinToString("") { it.spotifyUri!!.takeLast(1) })
            assertEquals(title, got.size, got.map { it.uid }.toSet().size)
        }
    }

    // ------------------------------------------------------------------ ritmo
    /** Bombo en cada golpe y caja en los pares, desde [start]. */
    private fun beats(bpm: Double, seconds: Int, start: Double = 0.0, fs: Int = 44_100): Waveform {
        val b = Waveform.Builder(fs)
        val period = 60 / bpm
        val noise = java.util.Random(3)
        for (i in 0 until fs * seconds) {
            val t = i / fs.toDouble() - start
            if (t < 0) { b.add(0f); continue }
            val k = (t / period).toInt()
            val d = t - k * period
            var v = sin(2 * PI * 55 * d) * exp(-d * 18) * 0.8
            if (k % 2 == 1) v += noise.nextGaussian() * exp(-d * 40) * 0.2
            b.add(v.toFloat())
        }
        return b.build()
    }

    @Test fun `encuentra el tempo y los golpes`() {
        val w = beats(124.0, 60, start = 1.3)
        assertEquals(124.0, w.bpm, 0.6)
        assertEquals(1.3, w.first, 0.03)
        assertEquals(60.0, w.duration, 0.01)
        val g = w.beat(40.0)
        assertEquals(60 / 124.0, g.period, 0.0012)
        val period = 60 / 124.0
        val off = (g.snap(30.0) - 1.3) / period
        assertEquals(Math.rint(off) * period, off * period, 0.02)
    }

    @Test fun `una onda guardada se lee igual`() {
        val w = beats(124.0, 30, start = 1.3)
        val out = java.io.ByteArrayOutputStream()
        java.io.DataOutputStream(out).use(w::write)
        val got = Waveform.read(java.io.DataInputStream(out.toByteArray().inputStream()))!!
        assertEquals(w.bpm, got.bpm, 0.0)
        assertEquals(w.duration, got.duration, 0.0)
        assertEquals(w.beat(20.0).phase, got.beat(20.0).phase, 1e-3)
        assertArrayEquals(w.level, got.level, 1e-5f)
    }

    @Test fun `un tono no tiene ritmo`() {
        val b = Waveform.Builder(22_050)
        for (i in 0 until 22_050 * 20) b.add((sin(2 * PI * 440 * i / 22_050) * 0.5).toFloat())
        val w = b.build()
        assertEquals(0.0, w.bpm, 0.0)
        assertEquals(0.0, w.beat(5.0).period, 0.0)
    }

    @Test fun `la automática cuadra los ritmos si se puede`() {
        val a = beats(124.0, 60)
        val b = beats(120.0, 60, start = 0.5)
        val t = Mix.auto(song("a"), song("b"), a, b)
        assertEquals(MixStyle.BASS, t.style)
        assertTrue(t.sync)
        assertEquals(120 / 124.0, t.rate, 0.004)  // la que sale se pone al tempo de la que entra
        assertEquals(8.0, t.seconds, 0.1)
        assertTrue(t.out!! + t.seconds * t.rate <= a.last + 0.15)
        val slow = beats(95.0, 60)
        val plain = Mix.auto(song("a"), song("c"), a, slow)
        assertEquals(MixStyle.SMOOTH to 1.0, plain.style to plain.rate)
    }

    // ------------------------------------------------------------------ efectos
    private val fs = 48_000

    private fun level(hz: Double, deck: Deck): Double {
        val fx = MixFx(fs, 2)
        fx.set(deck)
        val x = FloatArray(fs * 2) { (sin(2 * PI * hz * (it / 2) / fs) * 0.5).toFloat() }
        x.toList().chunked(1024).map { it.toFloatArray() }.let { parts ->
            parts.forEach { fx.process(it, it.size / 2) }
            val end = parts.drop(parts.size / 2).flatMap { it.toList() }
            return 10 * log10(end.sumOf { (it * it).toDouble() } / end.size / 0.125)
        }
    }

    @Test fun `graves y filtros cortan lo que tienen que cortar`() {
        assertTrue(level(60.0, Deck(low = 0.0)) < -30)
        assertEquals(0.0, level(2000.0, Deck(low = 0.0)), 0.5)
        assertTrue(level(200.0, Deck(hp = 2000.0)) < -30)
        assertEquals(0.0, level(8000.0, Deck(hp = 1000.0)), 0.5)
        assertTrue(level(8000.0, Deck(lp = 800.0)) < -30)
        assertEquals(0.0, level(100.0, Deck(lp = 2000.0)), 0.5)
    }

    @Test fun `el eco repite lo último que sonó y se va apagando`() {
        val fx = MixFx(fs, 1)
        fx.set(Deck(), beat = 0.25)
        fx.process(FloatArray(fs / 2) { (sin(2 * PI * 500 * it / fs) * 0.5).toFloat() }, fs / 2)
        fx.set(Deck(gain = 0.0, echo = 1.0), dry = 0.0, beat = 0.25)
        val out = (0 until 20).flatMap { FloatArray(fs / 10).also { b -> fx.process(b, b.size) }.toList() }
        fun power(from: Double) = (0 until fs / 4).sumOf { i -> out[(from * fs).toInt() + i].toDouble().let { it * it } }
        assertTrue(power(0.0) > 100)
        assertEquals(Mix.ECHO_FEEDBACK * Mix.ECHO_FEEDBACK, power(0.75) / power(0.5), 0.05)
        fx.off()
        repeat(40) { fx.process(FloatArray(fs / 100), fs / 100) }
        assertFalse(fx.active)
    }
}
