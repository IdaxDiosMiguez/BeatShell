package io.github.idaxdiosmiguez.beatshell.playback

import android.net.Uri
import android.util.Log
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DataSpec
import androidx.media3.datasource.ResolvingDataSource
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.SPOTIFY
import io.github.idaxdiosmiguez.beatshell.core.StreamInfo
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.YOUTUBE
import java.io.IOException
import java.io.InterruptedIOException
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.Future

/** Error al sacar el stream (no es de red): no tiene sentido que ExoPlayer lo reintente. */
class ResolveException(message: String) : IOException(message)

/** YouTube limita esta red: ni se reintenta ni se salta a otra canción (pasaría lo mismo). */
class BlockedException(message: String) : IOException(message)

/** Sin conexión al sacar el stream: se reintenta y, si sigue, se para (no se salta la canción). */
class OfflineException(message: String) : IOException(message)

/**
 * Traduce las URI `beatshell://youtube/<id>` y `beatshell://spotify/<id>` al stream real de
 * YouTube, con sus cabeceras. Se llama desde los hilos de carga de ExoPlayer (puede bloquear).
 *
 * YouTube sirve el audio m4a de calidad unos 5 s después de pedirlo (antes responde 403). Para que
 * la canción que el usuario pulsa empiece al momento se usa el formato 18 (sin espera); las demás
 * de la cola se resuelven por adelantado en calidad alta y la espera no se nota.
 */
@UnstableApi
class StreamResolver(private val library: Library) : ResolvingDataSource.Resolver {
    /** uid de la entrada que suena ahora (la que el usuario está esperando). */
    @Volatile var currentUid: String? = null

    /** Llamado (en otro hilo) cuando una canción de Spotify se empareja con un vídeo. */
    var onMatched: ((uid: String, matched: Track) -> Unit)? = null

    // Stream usado por cada entrada de la cola: al buscar dentro de la canción hay que seguir
    // pidiendo el mismo archivo (los bytes de otro formato no casarían).
    private val pinned = ConcurrentHashMap<String, StreamInfo>()
    private val localPinned = ConcurrentHashMap<String, String>()
    private val pending = ConcurrentHashMap<String, Future<*>>()
    private val matching = ConcurrentHashMap<String, Any>()

    /** Hasta cuándo no se adelanta nada porque YouTube está limitando esta red. */
    @Volatile private var quietUntil = 0L
    private val pool = Executors.newFixedThreadPool(2) { r -> Thread(r, "stream-prefetch").apply { isDaemon = true } }

    override fun resolveDataSpec(dataSpec: DataSpec): DataSpec {
        val uri = dataSpec.uri
        if (uri.scheme != Track.SCHEME) return dataSpec
        val uid = uri.getQueryParameter("uid") ?: uri.toString()
        // Si está descargada suena desde el teléfono (salvo que ya hubiera empezado por internet).
        if (pinned[uid] == null) {
            val local = localPinned[uid] ?: trackOf(uri)?.let(library::downloaded)
            if (local != null) {
                localPinned[uid] = local
                return dataSpec.buildUpon().setUri(Uri.parse(local)).build()
            }
        }
        val stream = try {
            open(uri, uid)
        } catch (e: InterruptedException) {
            throw InterruptedIOException("cancelado")
        } catch (e: IOException) {
            throw e
        } catch (e: BeatShellError) {
            val msg = e.message ?: "No se pudo abrir la canción"
            throw when {
                e.network -> OfflineException(msg)
                e.blocked -> BlockedException(msg)
                else -> ResolveException(msg)
            }
        } catch (e: Exception) {
            throw ResolveException(e.message ?: "No se pudo abrir la canción")
        }
        // Sin «Range», YouTube manda el audio a cuentagotas (poco más rápido de lo que suena). ExoPlayer
        // no lo pone al pedir una canción desde el principio.
        val range = if (dataSpec.position == 0L && dataSpec.length == C.LENGTH_UNSET.toLong()) mapOf("Range" to "bytes=0-") else emptyMap()
        return dataSpec.buildUpon()
            .setUri(Uri.parse(stream.url))
            .setHttpRequestHeaders(dataSpec.httpRequestHeaders + stream.headers + range)
            .build()
    }

    /** La pista (o lo justo para identificarla) que hay detrás de una URI beatshell://. */
    private fun trackOf(uri: Uri): Track? = runCatching {
        if (uri.authority == YOUTUBE) Track(title = "", url = "https://www.youtube.com/watch?v=${uri.lastPathSegment}")
        else Track.fromJson(uri.getQueryParameter("j")!!)
    }.getOrNull()

    private fun open(uri: Uri, uid: String): StreamInfo {
        val vid = videoIdFor(uri, uid)
        return try {
            streamFor(uid, vid)
        } catch (e: BeatShellError) {
            // El vídeo emparejado ya no está (borrado, bloqueado en este país…): se busca otro, una vez.
            if (uri.authority != SPOTIFY || e.network || e.blocked) throw e
            val track = trackOf(uri) ?: throw e
            val other = runCatching { Py.matchBlocking(track, exclude = vid) }.getOrNull() ?: throw e
            library.putMatch(track.key, other)
            onMatched?.invoke(uid, other)
            streamFor(uid, other.videoId ?: throw e)
        }
    }

    private fun videoIdFor(uri: Uri, uid: String): String {
        if (uri.authority == YOUTUBE) return uri.lastPathSegment ?: throw ResolveException("Enlace no válido")
        if (uri.authority != SPOTIFY) throw ResolveException("Fuente desconocida")
        val track = Track.fromJson(uri.getQueryParameter("j") ?: throw ResolveException("Canción no válida"))
        return matchSpotify(track, uid)
    }

    private fun matchSpotify(track: Track, uid: String): String {
        library.match(track.key)?.videoId?.let { return it }
        // La que suena y la que se adelanta pueden ser la misma: se busca una sola vez.
        val found = synchronized(matching.getOrPut(track.key) { Any() }) {
            library.match(track.key) ?: Py.matchBlocking(track).also { library.putMatch(track.key, it) }
        }
        matching.remove(track.key)
        onMatched?.invoke(uid, found)
        return found.videoId ?: throw ResolveException("No se encontró «${track.title}» en YouTube")
    }

    private fun valid(s: StreamInfo) = s.expireAt - 10 * 60_000 > System.currentTimeMillis()

    private fun streamFor(uid: String, vid: String): StreamInfo {
        pinned[uid]?.let { if (valid(it)) return waitAvailable(it) }
        val previous = pinned[uid]
        val stream = when {
            previous != null -> {
                // La URL caducó a mitad de canción: mismo formato, para que los bytes casen.
                val again = if (previous.fast) Py.streamBlocking(vid, true) else highQuality(vid)
                if (again.format != previous.format) throw ResolveException("El formato del audio cambió")
                again
            }
            uid == currentUid && library.fastStart -> {
                val ready = hq[vid]?.takeIf { valid(it) && it.availableAt <= System.currentTimeMillis() + 300 }
                ready ?: run {
                    prefetchVideo(vid) // para la próxima vez que suene
                    Py.streamBlocking(vid, true)
                }
            }
            else -> highQuality(vid)
        }
        pinned[uid] = stream
        val wait = (stream.availableAt - System.currentTimeMillis()).coerceAtLeast(0)
        Log.i(TAG, "$vid (${if (uid == currentUid) "actual" else "siguiente"}): ${stream.client} formato ${stream.format}" +
            if (wait > 0) ", espera $wait ms" else "")
        return waitAvailable(stream)
    }

    private fun highQuality(vid: String): StreamInfo {
        hq[vid]?.let { if (valid(it)) return it }
        pending[vid]?.let { runCatching { it.get() } }
        hq[vid]?.let { if (valid(it)) return it }
        return Py.streamBlocking(vid, false).also { hq[vid] = it }
    }

    private fun waitAvailable(s: StreamInfo): StreamInfo {
        val wait = s.availableAt - System.currentTimeMillis()
        if (wait > 0) Thread.sleep(wait + 250)
        return s
    }

    private fun prefetchVideo(vid: String) {
        if (System.currentTimeMillis() < quietUntil) return
        if (hq[vid]?.let(::valid) == true || pending.containsKey(vid)) return
        pending[vid] = pool.submit {
            try {
                hq[vid] = Py.streamBlocking(vid, false)
                Log.i(TAG, "$vid: calidad alta preparada (${hq[vid]?.client} ${hq[vid]?.format})")
            } catch (e: Exception) {
                if (e is BeatShellError && e.blocked) quietUntil = System.currentTimeMillis() + 120_000
                Log.w(TAG, "prefetch $vid: ${e.message}")
            } finally {
                pending.remove(vid)
            }
        }
    }

    /** Resuelve con antelación (emparejado de Spotify incluido) una canción que va a sonar. */
    fun prefetch(track: Track) {
        if (track.isLocal || library.isDownloaded(track)) return
        track.videoId?.let { prefetchVideo(it); return }
        if (track.spotifyUri == null || System.currentTimeMillis() < quietUntil) return
        library.match(track.key)?.videoId?.let { prefetchVideo(it); return }
        pool.submit {
            try {
                prefetchVideo(matchSpotify(track, track.uid))
            } catch (e: Exception) {
                Log.w(TAG, "prefetch ${track.title}: ${e.message}")
            }
        }
    }

    /** Tras un 403 a mitad de canción: olvida los streams de esa entrada. */
    fun invalidate(uid: String, track: Track?) {
        forget(uid)
        track?.videoId?.let { hq.remove(it) }
        track?.let { library.match(it.key) }?.videoId?.let { hq.remove(it) }
    }

    fun forget(uid: String) {
        pinned.remove(uid)
        localPinned.remove(uid)
    }

    /** Quita lo guardado de canciones que ya no están en la cola (las URL caducan y ocupan). */
    fun retain(uids: Set<String>) {
        pinned.keys.retainAll(uids)
        localPinned.keys.retainAll(uids)
    }

    fun release() {
        pool.shutdownNow()
    }

    companion object {
        private const val TAG = "StreamResolver"
        // Lo comparten el reproductor y el editor de transiciones: YouTube se pregunta una vez por canción.
        private val hq = ConcurrentHashMap<String, StreamInfo>()
    }
}
