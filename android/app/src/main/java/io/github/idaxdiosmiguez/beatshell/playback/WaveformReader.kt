package io.github.idaxdiosmiguez.beatshell.playback

import android.content.Context
import android.media.AudioFormat
import android.media.MediaCodec
import android.media.MediaFormat
import android.os.SystemClock
import android.util.Log
import android.util.LruCache
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.ResolvingDataSource
import androidx.media3.extractor.DefaultExtractorsFactory
import androidx.media3.inspector.MediaExtractorCompat
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Waveform
import io.github.idaxdiosmiguez.beatshell.core.songId
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.nio.ByteOrder
import java.security.MessageDigest

/** Lee canciones enteras (del teléfono o de YouTube) lo más deprisa que se pueda, para sacar su onda y su ritmo. */
@UnstableApi
class WaveformReader(private val context: Context, library: Library) {
    private val resolver = StreamResolver(library)
    private val http = DefaultHttpDataSource.Factory().setAllowCrossProtocolRedirects(true)
        .setConnectTimeoutMs(15_000).setReadTimeoutMs(20_000)
    private val source = ResolvingDataSource.Factory(DefaultDataSource.Factory(context, http), resolver)
    private val dir = File(context.cacheDir, "waves")
    private val cache = LruCache<String, Waveform>(8)
    private val locks = Array(8) { Mutex() }  // la misma canción no se lee dos veces a la vez

    fun ready(t: Track): Waveform? = cache.get(t.songId)

    /** [progress]: 0..1 según avanza. */
    suspend fun read(t: Track, progress: (Float) -> Unit = {}): Waveform = ready(t) ?: locks[t.songId.hashCode().mod(locks.size)].withLock {
        ready(t) ?: withContext(Dispatchers.IO) {
            try {
                stored(t)?.let { cache.put(t.songId, it); return@withContext it }
                val began = SystemClock.elapsedRealtime()
                decode(t, progress).also { w ->
                    cache.put(t.songId, w)
                    store(t, w)
                    Log.i(TAG, "«${t.title}»: ${w.duration.toInt()} s, ${"%.1f".format(w.bpm)} BPM, leída en ${SystemClock.elapsedRealtime() - began} ms")
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val why = generateSequence<Throwable>(e) { it.cause }.firstOrNull { it is ResolveException || it is OfflineException || it is BlockedException }
                throw BeatShellError(why?.message ?: "No se pudo leer «${t.title}»")
            }
        }
    }

    private fun file(t: Track) = File(dir, MessageDigest.getInstance("SHA-1").digest(t.songId.toByteArray()).joinToString("") { "%02x".format(it) })

    private fun stored(t: Track): Waveform? = runCatching {
        val f = file(t).takeIf { it.exists() } ?: return null
        f.setLastModified(System.currentTimeMillis())
        DataInputStream(f.inputStream().buffered()).use(Waveform::read)
    }.getOrNull()

    /** Ocupan unos 300 KB: se quedan las últimas que se han usado. */
    private fun store(t: Track, w: Waveform) {
        runCatching {
            dir.mkdirs()
            val tmp = File.createTempFile("onda", null, dir)
            DataOutputStream(tmp.outputStream().buffered()).use(w::write)
            tmp.renameTo(file(t))
            dir.listFiles()?.sortedByDescending { it.lastModified() }?.drop(KEEP)?.forEach { it.delete() }
        }
    }

    private suspend fun decode(t: Track, progress: (Float) -> Unit): Waveform {
        val extractor = MediaExtractorCompat(DefaultExtractorsFactory(), source)
        var codec: MediaCodec? = null
        try {
            extractor.setDataSource(t.playUri(), 0)
            val index = (0 until extractor.trackCount).first { extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)!!.startsWith("audio/") }
            extractor.selectTrack(index)
            val format = extractor.getTrackFormat(index)
            codec = MediaCodec.createDecoderByType(format.getString(MediaFormat.KEY_MIME)!!)
            codec.configure(format, null, null, 0)
            codec.start()
            val us = if (format.containsKey(MediaFormat.KEY_DURATION)) format.getLong(MediaFormat.KEY_DURATION) else 0
            return pump(extractor, codec) { at -> if (us > 0) progress((at.toFloat() / us).coerceIn(0f, 1f)) }
        } finally {
            codec?.run { runCatching { stop() }; release() }
            extractor.release()
        }
    }

    private suspend fun pump(extractor: MediaExtractorCompat, codec: MediaCodec, at: (Long) -> Unit): Waveform {
        val info = MediaCodec.BufferInfo()
        var builder: Waveform.Builder? = null
        var channels = 1
        var float = false
        var fed = false
        var chunk = ShortArray(0)
        var told = 0L
        while (true) {
            currentCoroutineContext().ensureActive()
            if (info.presentationTimeUs - told > 3_000_000) { told = info.presentationTimeUs; at(told) }
            // Se le da todo lo que admita y se le quita todo lo que tenga: esperar de uno en uno lo hace diez veces más lento.
            var idle = true
            while (!fed) {
                val i = codec.dequeueInputBuffer(0)
                if (i < 0) break
                val n = extractor.readSampleData(codec.getInputBuffer(i)!!, 0)
                if (n < 0) { codec.queueInputBuffer(i, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); fed = true }
                else { codec.queueInputBuffer(i, 0, n, extractor.sampleTime, 0); extractor.advance() }
                idle = false
            }
            while (true) {
                val o = codec.dequeueOutputBuffer(info, if (idle) 10_000 else 0)
                if (o == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    val f = codec.outputFormat
                    channels = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    float = f.containsKey(MediaFormat.KEY_PCM_ENCODING) && f.getInteger(MediaFormat.KEY_PCM_ENCODING) == AudioFormat.ENCODING_PCM_FLOAT
                    if (builder == null) builder = Waveform.Builder(f.getInteger(MediaFormat.KEY_SAMPLE_RATE))
                    continue
                }
                if (o < 0) break
                idle = false
                val b = codec.getOutputBuffer(o)!!.order(ByteOrder.nativeOrder())
                b.position(info.offset).limit(info.offset + info.size)
                builder?.let { w ->
                    if (float) b.asFloatBuffer().let { x -> while (x.remaining() >= channels) { var v = 0f; repeat(channels) { v += x.get() }; w.add(v / channels) } }
                    else {
                        val x = b.asShortBuffer()
                        val n = x.remaining()
                        if (chunk.size < n) chunk = ShortArray(n)
                        x.get(chunk, 0, n)
                        for (f in 0 until n / channels) { var v = 0; for (k in 0 until channels) v += chunk[f * channels + k]; w.add(v / (32768f * channels)) }
                    }
                }
                codec.releaseOutputBuffer(o, false)
                if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) return builder?.build() ?: throw BeatShellError("Sin audio")
            }
        }
    }

    fun release() = resolver.release()

    private companion object {
        const val TAG = "WaveformReader"
        const val KEEP = 300
    }
}
