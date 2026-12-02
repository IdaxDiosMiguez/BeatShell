package io.github.idaxdiosmiguez.beatshell.playback

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import io.github.idaxdiosmiguez.beatshell.core.Mix
import io.github.idaxdiosmiguez.beatshell.core.MixStyle
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Transition
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToLong

/**
 * Fundidos entre canciones: los del modo DJ (todos iguales, y radio cuando se acaba la cola) y las
 * transiciones a medida de cada playlist.
 *
 * El reproductor de la sesión ([main]) no cambia nunca. Un segundo reproductor ([tail]) carga el
 * final de la canción que suena, se pone en marcha en silencio y se sincroniza con el principal. Al
 * llegar el momento, el principal salta a la siguiente (subiendo) y [tail] sigue con el final de la
 * anterior (bajando). La cola, la notificación y los mandos solo ven un cambio de canción normal.
 */
@UnstableApi
class DjMixer(
    private val main: ExoPlayer,
    private val mainSound: SoundProcessor,
    private val tailSound: SoundProcessor,
    private val newTail: () -> ExoPlayer,
    private val onQueueEnding: (MediaItem) -> Unit,
    /** La transición a medida entre dos canciones de la cola, si la hay. */
    private val custom: (Track, Track) -> Transition?,
) {
    private enum class Phase { IDLE, PREPARED, SYNCING, FADING }

    /** Qué hacer al final de la canción que suena. Sin [custom], el fundido del modo DJ. */
    private class Plan(val outMs: Long, val fadeMs: Long, val custom: Transition?)

    private val handler = Handler(Looper.getMainLooper())
    private var tail: ExoPlayer? = null
    private var phase = Phase.IDLE
    private var settings = SoundSettings()
    private var uid: String? = null       // canción cuyo final hay en [tail]
    private var nextUid: String? = null   // la que entra durante el fundido
    private var failedFor: String? = null
    private var radioFor: String? = null
    private var startAt = 0L
    private var preparedOut = 0L
    private var mix: Transition? = null   // la que está sonando (null: fundido del modo DJ)
    private var fadeMs = 0L
    private var faded = 0L
    private var lastTick = 0L
    private var swappedAt = 0L
    private var startLag = 150L           // lo que tarda la siguiente en empezar a oírse tras pedirla
    private var tailLag = 100L            // y lo mismo con el final de la que sale
    private var tailLearn = false
    private var enteredAt = 0L            // por dónde ha entrado la siguiente
    private var outAt = 0L                // y por dónde iba entonces la que sale
    private var aligning = false          // queda por medir (y corregir) si los golpes caen a la vez
    private var learn = false
    private var nudgeUntil = 0L
    private val drifts = ArrayDeque<Pair<Long, Double>>()  // hora, diferencia entre las posiciones
    private var measured = 0L
    private var pair: Pair<MediaItem, MediaItem>? = null  // para no leer las pistas en cada paso
    private var tracks: Pair<Track, Track>? = null

    private val on get() = settings.dj || settings.customFades

    private val tick = object : Runnable {
        override fun run() {
            step()
            if (on) handler.postDelayed(this, when (phase) { Phase.IDLE -> 250; Phase.PREPARED -> 40; else -> 20 })
        }
    }

    init {
        main.addListener(object : Player.Listener {
            override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                if (phase != Phase.IDLE && !(phase == Phase.FADING && mediaItem?.mediaId == nextUid)) cancel()
            }

            override fun onPositionDiscontinuity(old: Player.PositionInfo, new: Player.PositionInfo, reason: Int) {
                // El usuario ha saltado a otro punto (nuestro propio salto llega justo después de pedirlo).
                val ours = phase == Phase.FADING && SystemClock.elapsedRealtime() - swappedAt < 250
                if (reason == Player.DISCONTINUITY_REASON_SEEK && phase != Phase.IDLE && !ours) cancel()
            }

            override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) = follow()

            override fun onPlaybackSuppressionReasonChanged(reason: Int) = follow()
        })
    }

    fun apply(s: SoundSettings) {
        val was = on
        settings = s
        if (on == was) return
        handler.removeCallbacks(tick)
        if (on) handler.post(tick) else { cancel(); tail?.release(); tail = null }
    }

    fun release() {
        handler.removeCallbacksAndMessages(null)
        phase = Phase.IDLE
        tail?.release()
        tail = null
    }

    private fun wantsToPlay() = main.playWhenReady && main.playbackSuppressionReason == Player.PLAYBACK_SUPPRESSION_REASON_NONE

    /** Si se pausa (o entra una llamada) en pleno fundido, se paran los dos. */
    private fun follow() {
        if (phase == Phase.FADING) tail?.playWhenReady = wantsToPlay()
        else if (phase == Phase.SYNCING && !wantsToPlay()) cancel()
    }

    private fun cancel() {
        phase = Phase.IDLE
        uid = null; nextUid = null; mix = null
        aligning = false
        if (main.playbackParameters.speed != 1f) main.playbackParameters = PlaybackParameters.DEFAULT
        main.volume = 1f
        mainSound.fx?.off()
        tailSound.fx?.off()
        tail?.run { stop(); clearMediaItems() }
    }

    private fun plan(item: MediaItem, durMs: Long): Plan? {
        val next = main.nextMediaItemIndex.takeIf { it != C.INDEX_UNSET }?.let(main::getMediaItemAt) ?: return null
        if (settings.customFades) {
            if (pair?.first !== item || pair?.second !== next) {
                pair = item to next
                val a = Track.fromMediaItem(item)
                val b = Track.fromMediaItem(next)
                tracks = if (a != null && b != null) a to b else null
            }
            tracks?.let { (a, b) -> custom(a, b) }?.let { t ->
                val (at, seconds) = t.window(durMs / 1000.0)
                return Plan((at * 1000).roundToLong(), (seconds * 1000).roundToLong(), t)
            }
        }
        if (!settings.dj || durMs < 30_000) return null
        val fade = (settings.crossfade * 1000L).coerceAtMost(durMs / 4)
        return Plan(durMs - fade, fade, null)
    }

    private fun step() {
        val item = main.currentMediaItem ?: return
        val now = SystemClock.elapsedRealtime()
        val dt = now - lastTick
        lastTick = now
        if (phase == Phase.FADING) { fade(dt); return }
        val dur = main.duration
        if (!main.isPlaying || dur == C.TIME_UNSET || dur <= 0) return
        val pos = main.currentPosition
        if (settings.dj && dur >= 30_000 && dur - pos < 75_000 && !main.hasNextMediaItem() && main.repeatMode == Player.REPEAT_MODE_OFF &&
            radioFor != item.mediaId) {
            radioFor = item.mediaId
            onQueueEnding(item)
        }
        val plan = if (main.repeatMode == Player.REPEAT_MODE_ONE) null else plan(item, dur)
        // Sin siguiente, o la transición ha cambiado mientras se preparaba.
        if (plan == null || (phase != Phase.IDLE && abs(plan.outMs - preparedOut) > 30)) { if (phase != Phase.IDLE) cancel(); return }
        val left = plan.outMs - pos
        when (phase) {
            Phase.IDLE -> when {
                left in MIN_LEAD_MS..(SYNC_MS + PREPARE_MS) && failedFor != item.mediaId -> {
                    preparedOut = plan.outMs
                    prepare(item, max(plan.outMs - SYNC_MS, pos + 1_500))
                }
                // Se ha saltado casi hasta la mezcla, o no se pudo cargar el final: cambio directo, pero en su sitio.
                plan.custom != null && left in -400..0 -> jump(plan.custom)
            }
            Phase.PREPARED -> {
                val t = tail ?: return cancel()
                if (pos >= startAt - tailLag && t.playbackState == Player.STATE_READY) {
                    t.play()
                    nudgeUntil = now + 1_000  // que arranque antes de medir
                    drifts.clear()
                    tailLearn = pos - startAt < 300  // si ha cargado tarde, no sirve de referencia
                    phase = Phase.SYNCING
                } else if (left < 0) { failedFor = item.mediaId; cancel() }  // no ha cargado a tiempo
            }
            Phase.SYNCING -> if (left <= 0) swap(plan, dur - pos) else sync(now)
            Phase.FADING -> Unit
        }
    }

    private fun prepare(item: MediaItem, at: Long) {
        val t = tail ?: newTail().also { p ->
            tail = p
            p.addListener(object : Player.Listener {
                override fun onPlayerError(error: PlaybackException) {
                    Log.w(TAG, "Sin fundido: no se pudo cargar el final", error)
                    failedFor = uid
                    cancel()
                }
            })
        }
        uid = item.mediaId
        startAt = at
        t.volume = 0f
        t.playbackParameters = PlaybackParameters.DEFAULT
        t.playWhenReady = false
        t.setMediaItem(item, at)
        t.prepare()
        phase = Phase.PREPARED
    }

    /** Acerca el segundo reproductor al principal, en silencio, antes de la mezcla. */
    private fun sync(now: Long) {
        val t = tail ?: return cancel()
        nudge(t, now, 0.2f) { (t.currentPosition - main.currentPosition).toDouble() }?.let {
            measured = it.roundToLong()
            if (tailLearn) { tailLearn = false; tailLag = (tailLag - it / 2).toLong().coerceIn(0, 600) }
            Log.d(TAG, "desfase $measured ms")
        }
    }

    /**
     * Con las dos sonando, comprueba que los golpes caen a la vez (la siguiente tarda en arrancar lo
     * que quiera el teléfono) y lo corrige mientras todavía se oye poco.
     */
    private fun align(now: Long, x: Double) {
        val t = tail ?: return
        val m = mix ?: return
        val d = nudge(main, now, 0.15f) { (main.currentPosition - enteredAt) - (t.currentPosition - outAt) / m.rate }
        if (d != null) {
            Log.d(TAG, "golpes a ${d.roundToLong()} ms")
            lastBeats = d.roundToLong()
            if (learn) { learn = false; startLag = (startLag - d / 2).toLong().coerceIn(0, 600) }
            if (abs(d) <= CLOSE_MS) aligning = false
        }
        // Lo que no se haya corregido para cuando manda la nueva, se queda como está.
        if (x > 0.6 * m.swap + 0.2 && main.playbackParameters.speed == 1f) aligning = false
    }

    /**
     * Mide cuánto se adelanta [p] según [drift] y lo corrige yendo un pelín más rápido o más lento.
     * La posición que da Android puede avanzar a escalones (de hasta 250 ms): una lectura suelta no
     * dice nada, pero la media de un segundo entero sí. Devuelve lo medido cuando lo hay.
     */
    private fun nudge(p: ExoPlayer, now: Long, most: Float, drift: () -> Double): Double? {
        if (now < nudgeUntil) return null
        if (p.playbackParameters.speed != 1f) {
            p.playbackParameters = PlaybackParameters.DEFAULT
            nudgeUntil = now + 600  // lo que tarda en notarse a la salida
            return null
        }
        drifts.addLast(now to drift())
        if (now - drifts.first().first < 1_000) return null
        val d = drifts.sumOf { it.second } / drifts.size
        drifts.clear()
        if (abs(d) > CLOSE_MS) {
            val step = if (abs(d) > 80) most else 0.1f
            p.playbackParameters = PlaybackParameters(if (d < 0) 1 + step else 1 - step)
            nudgeUntil = now + (abs(d) / step).toLong().coerceIn(40, 2_000)
        }
        return d
    }

    private fun swap(plan: Plan, leftMs: Long) {
        val t = tail ?: return cancel()
        if (t.playbackState != Player.STATE_READY || !t.isPlaying) { failedFor = uid; return cancel() }
        val custom = plan.custom
        t.playbackParameters = PlaybackParameters((custom?.rate ?: 1.0).toFloat())
        mainSound.leveler?.let { tailSound.leveler?.copyFrom(it) }
        mix = custom
        fadeMs = if (custom == null) leftMs.coerceAtLeast(500) else plan.fadeMs
        faded = 0
        t.volume = 1f
        main.volume = 0f
        Log.i(TAG, "${custom?.style ?: "Fundido"} de $fadeMs ms, desfase $measured ms")
        lastFade = Fade(fadeMs, measured, leftMs, custom?.style)
        // Cuadrada con el ritmo: la siguiente tarda un poco en oírse, así que entra por donde ya iría.
        val beats = custom?.sync == true
        outAt = plan.outMs
        goNext(custom?.start ?: 0.0, if (beats) startLag + measured else 0)
        enteredAt = ((custom?.start ?: 0.0) * 1000).roundToLong()
        aligning = beats
        learn = beats
        drifts.clear()
        nudgeUntil = 0
    }

    /** Cambio en seco a la siguiente, por donde diga la transición. */
    private fun jump(t: Transition) {
        Log.i(TAG, "${t.style}: sin tiempo para mezclar, cambio directo")
        cancel()
        goNext(t.start, 0)
        phase = Phase.IDLE
    }

    private fun goNext(start: Double, aheadMs: Long) {
        val next = main.nextMediaItemIndex
        nextUid = main.getMediaItemAt(next).mediaId
        swappedAt = SystemClock.elapsedRealtime()
        phase = Phase.FADING
        val at = (start * 1000).roundToLong()
        main.seekTo(next, if (at + aheadMs > 0) at + aheadMs else C.TIME_UNSET)
    }

    private fun fade(dt: Long) {
        // Mientras la siguiente termina de cargar, la anterior sigue a todo volumen.
        if (main.isPlaying) {
            faded += dt
            if (nudgeUntil == 0L) {  // acaba de arrancar
                val now = SystemClock.elapsedRealtime()
                if (now - swappedAt > 800) learn = false  // si ha sido la red, no sirve de referencia
                nudgeUntil = now + 250
            }
            if (aligning) align(SystemClock.elapsedRealtime(), faded.toDouble() / fadeMs)
        } else if (!wantsToPlay()) return
        val x = faded.toDouble() / fadeMs
        val style = mix?.style ?: MixStyle.SMOOTH
        val swap = mix?.swap ?: 0.5
        val (a, b) = Mix.automation(style, x, swap)
        main.volume = b.gain.toFloat()
        // Con eco, la que sale se corta dentro de los efectos: las repeticiones tienen que seguir.
        tail?.volume = if (style == MixStyle.ECHO) 1f else a.gain.toFloat()
        if (mix != null) {
            // Los efectos se aplican a audio que aún no se ha oído: se adelantan justo eso.
            tail?.let { t ->
                val d = Mix.automation(style, x + ahead(tailSound, t), swap).first
                if (style == MixStyle.ECHO) tailSound.fx?.set(d, dry = d.gain, beat = mix!!.let { (if (it.beat > 0) it.beat else Mix.ECHO_SECONDS) / it.rate })
                else tailSound.fx?.set(d)
            }
            mainSound.fx?.set(Mix.automation(style, x + ahead(mainSound, main), swap).second)
        }
        if (x >= 1) cancel()
    }

    private fun ahead(s: SoundProcessor, p: Player): Double = (s.processedMs - p.currentPosition).coerceIn(0, 600).toDouble() / fadeMs

    /** Datos del último fundido: duración, desfase entre reproductores y lo que le quedaba a la canción. */
    internal data class Fade(val ms: Long, val driftMs: Long, val leftMs: Long, val style: MixStyle? = null)

    internal companion object {
        private const val TAG = "DjMixer"
        private const val SYNC_MS = 10_000L
        private const val PREPARE_MS = 15_000L
        /** Con menos no da tiempo a cargar el final y sincronizarlo. */
        private const val MIN_LEAD_MS = 4_000L
        /** Por debajo de esto dos golpes suenan como uno. */
        private const val CLOSE_MS = 14

        /** Para las pruebas. */
        @Volatile var lastFade: Fade? = null
        /** Lo que se adelantaba la siguiente a los golpes de la que sale, la última vez que se midió. */
        @Volatile var lastBeats: Long? = null
    }
}
