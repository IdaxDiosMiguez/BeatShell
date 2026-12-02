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
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.roundToLong
import kotlin.math.sin

/**
 * Modo DJ: fundido entre canciones y radio cuando se acaba la cola.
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
) {
    private enum class Phase { IDLE, PREPARED, SYNCING, FADING }

    private val handler = Handler(Looper.getMainLooper())
    private var tail: ExoPlayer? = null
    private var phase = Phase.IDLE
    private var settings = SoundSettings()
    private var uid: String? = null       // canción cuyo final hay en [tail]
    private var nextUid: String? = null   // la que entra durante el fundido
    private var failedFor: String? = null
    private var radioFor: String? = null
    private var startAt = 0L
    private var fadeMs = 0L
    private var faded = 0L
    private var lastTick = 0L
    private var swappedAt = 0L
    private var nudgeUntil = 0L
    private val drifts = ArrayDeque<Pair<Long, Long>>()  // hora, diferencia entre las posiciones
    private var measured = 0L

    private val tick = object : Runnable {
        override fun run() {
            step()
            if (settings.dj) handler.postDelayed(this, when (phase) { Phase.IDLE -> 250; Phase.SYNCING -> 20; else -> 40 })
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
        val was = settings.dj
        settings = s
        if (s.dj == was) return
        handler.removeCallbacks(tick)
        if (s.dj) handler.post(tick) else { cancel(); tail?.release(); tail = null }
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
        uid = null; nextUid = null
        main.volume = 1f
        tail?.run { stop(); clearMediaItems() }
    }

    private fun step() {
        val item = main.currentMediaItem ?: return
        val now = SystemClock.elapsedRealtime()
        val dt = now - lastTick
        lastTick = now
        if (phase == Phase.FADING) { fade(dt); return }
        val dur = main.duration
        if (!main.isPlaying || dur == C.TIME_UNSET || dur < 30_000) return
        val left = dur - main.currentPosition
        if (left < 75_000 && !main.hasNextMediaItem() && main.repeatMode == Player.REPEAT_MODE_OFF && radioFor != item.mediaId) {
            radioFor = item.mediaId
            onQueueEnding(item)
        }
        if (!main.hasNextMediaItem() || main.repeatMode == Player.REPEAT_MODE_ONE) { if (phase != Phase.IDLE) cancel(); return }
        val fade = (settings.crossfade * 1000L).coerceAtMost(dur / 4)
        when (phase) {
            Phase.IDLE -> if (left in (fade + SYNC_MS + 1_000)..(fade + SYNC_MS + PREPARE_MS) && failedFor != item.mediaId) prepare(item, dur - fade - SYNC_MS)
            Phase.PREPARED -> {
                val t = tail ?: return cancel()
                if (main.currentPosition >= startAt && t.playbackState == Player.STATE_READY) {
                    t.play()
                    nudgeUntil = now + 1_000  // que arranque antes de medir
                    drifts.clear()
                    phase = Phase.SYNCING
                } else if (left < fade) cancel()  // no ha cargado a tiempo: cambio normal
            }
            Phase.SYNCING -> if (left <= fade) swap(left) else sync(now)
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

    /**
     * Acerca el segundo reproductor al principal yendo un pelín más rápido o más lento (en silencio).
     * La posición que da Android puede avanzar a escalones (de hasta 250 ms): una lectura suelta no
     * dice nada, pero la media de un segundo entero sí.
     */
    private fun sync(now: Long) {
        val t = tail ?: return cancel()
        if (now < nudgeUntil) return
        if (t.playbackParameters.speed != 1f) {
            t.playbackParameters = PlaybackParameters.DEFAULT
            nudgeUntil = now + 600  // lo que tarda en notarse a la salida
            return
        }
        drifts.addLast(now to t.currentPosition - main.currentPosition)
        if (now - drifts.first().first < 1_000) return
        val drift = drifts.sumOf { it.second }.toDouble() / drifts.size
        drifts.clear()
        measured = drift.roundToLong()
        Log.d(TAG, "desfase $measured ms")
        if (abs(drift) <= 14) return
        val step = if (abs(drift) > 80) 0.2f else 0.1f
        t.playbackParameters = PlaybackParameters(if (drift < 0) 1 + step else 1 - step)
        nudgeUntil = now + (abs(drift) / step).toLong().coerceIn(40, 2_000)
    }

    private fun swap(left: Long) {
        val t = tail ?: return cancel()
        if (t.playbackState != Player.STATE_READY || !t.isPlaying) return cancel()
        t.playbackParameters = PlaybackParameters.DEFAULT
        mainSound.leveler?.let { tailSound.leveler?.copyFrom(it) }
        nextUid = main.getMediaItemAt(main.nextMediaItemIndex).mediaId
        fadeMs = left.coerceAtLeast(500)
        faded = 0
        swappedAt = SystemClock.elapsedRealtime()
        phase = Phase.FADING
        t.volume = 1f
        main.volume = 0f
        Log.i(TAG, "Fundido de $fadeMs ms, desfase $measured ms")
        lastFade = Fade(fadeMs, measured, left)
        main.seekToNextMediaItem()
    }

    private fun fade(dt: Long) {
        // Mientras la siguiente termina de cargar, la anterior sigue a todo volumen.
        if (main.isPlaying) faded += dt
        else if (!wantsToPlay()) return
        val x = (faded.toFloat() / fadeMs).coerceIn(0f, 1f)
        main.volume = sin(x * PI / 2).toFloat()  // igual potencia: la suma suena siempre igual de fuerte
        tail?.volume = cos(x * PI / 2).toFloat()
        if (x >= 1f) cancel()
    }

    /** Datos del último fundido: duración, desfase entre reproductores y lo que le quedaba a la canción. */
    internal data class Fade(val ms: Long, val driftMs: Long, val leftMs: Long)

    internal companion object {
        private const val TAG = "DjMixer"
        private const val SYNC_MS = 10_000L
        private const val PREPARE_MS = 15_000L

        /** Para las pruebas. */
        @Volatile var lastFade: Fade? = null
    }
}
