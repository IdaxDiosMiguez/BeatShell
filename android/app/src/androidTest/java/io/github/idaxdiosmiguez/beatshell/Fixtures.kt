package io.github.idaxdiosmiguez.beatshell

import android.Manifest
import android.content.Context
import android.os.Build
import android.os.SystemClock
import androidx.media3.common.Player
import androidx.test.ext.junit.rules.ActivityScenarioRule
import androidx.test.rule.GrantPermissionRule
import androidx.test.platform.app.InstrumentationRegistry
import io.github.idaxdiosmiguez.beatshell.core.LOCAL
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.SyncMode
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.download.Downloads
import io.github.idaxdiosmiguez.beatshell.ui.AppActivity
import io.github.idaxdiosmiguez.beatshell.ui.AppPalette
import io.github.idaxdiosmiguez.beatshell.ui.PlayerController
import org.junit.Rule
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.sin

/** Estas pruebas necesitan internet (YouTube y Spotify de verdad). */
annotation class NeedsNetwork

val appContext: Context get() = InstrumentationRegistry.getInstrumentation().targetContext

/** Un WAV con un tono flojito: canciones locales de mentira, sin depender de la red. */
fun tone(name: String, seconds: Int = 30): File {
    val f = File(appContext.cacheDir, "tone-$name-$seconds.wav")
    if (f.exists()) return f
    val rate = 8000
    val n = rate * seconds
    val b = ByteBuffer.allocate(44 + n * 2).order(ByteOrder.LITTLE_ENDIAN)
    b.put("RIFF".toByteArray()).putInt(36 + n * 2).put("WAVEfmt ".toByteArray()).putInt(16).putShort(1).putShort(1)
        .putInt(rate).putInt(rate * 2).putShort(2).putShort(16).put("data".toByteArray()).putInt(n * 2)
    val hz = 300 + name.hashCode().mod(400)
    for (i in 0 until n) b.putShort((sin(2 * PI * hz * i / rate) * 900).toInt().toShort())
    f.writeBytes(b.array())
    return f
}

fun localTrack(name: String, seconds: Int = 30) =
    Track(name, "Prueba", duration = seconds.toDouble(), source = LOCAL, path = "file://${tone(name, seconds)}")

/** Un WAV con un bombo en cada golpe y una caja en los pares: para lo que necesita ritmo. */
fun beats(name: String, bpm: Double, seconds: Int = 40): File {
    val f = File(appContext.cacheDir, "beats-$name-$bpm-$seconds.wav")
    if (f.exists()) return f
    val rate = 22_050
    val n = rate * seconds
    val b = ByteBuffer.allocate(44 + n * 2).order(ByteOrder.LITTLE_ENDIAN)
    b.put("RIFF".toByteArray()).putInt(36 + n * 2).put("WAVEfmt ".toByteArray()).putInt(16).putShort(1).putShort(1)
        .putInt(rate).putInt(rate * 2).putShort(2).putShort(16).put("data".toByteArray()).putInt(n * 2)
    val noise = java.util.Random(name.hashCode().toLong())
    val period = 60 / bpm
    for (i in 0 until n) {
        val k = (i / rate.toDouble() / period).toInt()
        val d = i / rate.toDouble() - k * period
        var v = sin(2 * PI * 55 * d) * kotlin.math.exp(-d * 18) * 2500
        if (k % 2 == 1) v += noise.nextGaussian() * kotlin.math.exp(-d * 40) * 700
        b.putShort(v.toInt().coerceIn(-32768, 32767).toShort())
    }
    f.writeBytes(b.array())
    return f
}

fun beatTrack(name: String, bpm: Double, seconds: Int = 40) =
    Track(name, "Prueba", duration = seconds.toDouble(), source = LOCAL, path = "file://${beats(name, bpm, seconds)}")

fun waitUntil(what: String, timeoutMs: Long = 10_000, cond: () -> Boolean) {
    val end = SystemClock.uptimeMillis() + timeoutMs
    while (SystemClock.uptimeMillis() < end) {
        if (cond()) return
        SystemClock.sleep(40)
    }
    throw AssertionError("No ha pasado a tiempo: $what")
}

fun onMain(fn: () -> Unit) = InstrumentationRegistry.getInstrumentation().runOnMainSync(fn)

fun cleanLibrary() {
    val lib = Library.get(appContext)
    lib.playlists.value.forEach { lib.delete(it.id) }
    lib.setReduceGlass(false)
    lib.fastStart = true
    lib.setSound(SoundSettings())
    lib.syncMode = SyncMode.OFF
    lib.syncOnMobile = false
    lib.setPalette(AppPalette.DEFAULT.id)
    AppPalette.apply(appContext, AppPalette.DEFAULT)
    Downloads.jobs.value.forEach { Downloads.cancel(it.id) }
}

/** Cola vacía, sin aleatorio ni repetir: el servicio recuerda lo que dejó la prueba anterior. */
fun resetPlayer() {
    lateinit var p: PlayerController
    onMain { p = PlayerController(appContext).apply { connect() } }
    waitUntil("conectado") { p.state.value.connected }
    onMain { p.setShuffle(false); p.clearQueue(); p.remove(0) }
    while (p.state.value.repeat != Player.REPEAT_MODE_OFF) {
        val r = p.state.value.repeat
        onMain { p.cycleRepeat() }
        waitUntil("cambia repetir") { p.state.value.repeat != r }
    }
    waitUntil("limpio") { p.state.value.queue.isEmpty() && !p.state.value.shuffle }
    onMain { p.release() }
}

/** Con la app abierta: desde Android 15 el sistema no da el audio a una app que no se ve. */
open class AppOnScreen {
    @get:Rule(order = 0) val notifications: GrantPermissionRule =
        if (Build.VERSION.SDK_INT >= 33) GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS) else GrantPermissionRule.grant()
    @get:Rule(order = 1) val activity = ActivityScenarioRule(AppActivity::class.java)
}
