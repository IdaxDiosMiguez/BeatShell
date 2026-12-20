package io.github.idaxdiosmiguez.beatshell.core

import android.annotation.SuppressLint
import android.content.Context
import android.util.Log
import android.view.View
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import kotlin.coroutines.resume
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONObject
import org.json.JSONTokener

/**
 * Playlists de Spotify de más de 100 canciones. Sin credenciales de API, Spotify solo da las 100 primeras;
 * su web, en cambio, las enseña todas aunque no haya sesión. Para esas se abre la página en una WebView
 * sin enseñarla, se baja por la lista como haría uno y se leen las filas que va pintando.
 */
object SpotifyPage {
    private const val TAG = "SpotifyPage"

    /** ¿Se quedó corta? Python lo sabe al leerla: [Collection.total] es lo que tiene de verdad. */
    fun isCut(col: Collection) = col.source == SPOTIFY && col.kind == "playlist" && col.total > col.tracks.size && col.url != null

    /** La playlist con todas sus canciones si se quedó corta; si la web no deja leerlas, tal cual. */
    suspend fun complete(context: Context, col: Collection, onProgress: (Int) -> Unit = {}): Collection {
        if (!isCut(col)) return col
        val all = tracks(context, col.url!!, col.total, onProgress) ?: return col
        if (all.size <= col.tracks.size) return col
        Log.i(TAG, "«${col.name}»: ${all.size} de ${col.total} canciones desde la web")
        return col.copy(tracks = all, total = if (all.size >= col.total) 0 else col.total)
    }

    // Lee las filas que hay pintadas (la lista solo pinta las que caben) y baja un poco más.
    private const val STEP = """(() => {
        const rows = {};
        let loading = 0;
        for (const r of document.querySelectorAll('[data-testid="tracklist-row"]')) {
            const i = +(r.parentElement.getAttribute('aria-rowindex') || 0);
            const link = r.querySelector('a[href*="/track/"]');
            if (!i || !link) { loading++; continue; }
            const cells = [...r.querySelectorAll('[role="gridcell"]')].map(c => c.innerText.trim());
            rows[i] = {
                title: link.innerText.trim(),
                id: link.getAttribute('href').split('/track/')[1].split(/[?#\/]/)[0],
                artists: [...r.querySelectorAll('a[href*="/artist/"]')].map(a => a.innerText.trim()),
                album: (r.querySelector('a[href*="/album/"]') || {}).innerText || '',
                time: cells.reverse().find(t => /^\d+:\d\d(:\d\d)?$/.test(t)) || '',
                img: (r.querySelector('img') || {}).src || '',
            };
        }
        let s = document.querySelector('[data-testid="tracklist-row"]');
        while (s && !(s.scrollHeight > s.clientHeight + 10 && /auto|scroll/.test(getComputedStyle(s).overflowY))) s = s.parentElement;
        // Con filas aún a medio cargar no se baja: se las saltaría.
        if (!loading) (s || document.scrollingElement).scrollTop += (s || document.documentElement).clientHeight * 0.6;
        return JSON.stringify(rows);
    })()"""

    // Para una segunda pasada desde arriba, si se ha saltado alguna.
    private const val TOP = """(() => { let s = document.querySelector('[data-testid="tracklist-row"]');
        while (s && !(s.scrollHeight > s.clientHeight + 10)) s = s.parentElement;
        (s || document.scrollingElement).scrollTop = 0; return ''; })()"""

    /** Todas las canciones de la página de una playlist, en su orden. Null si no se ha podido leer. */
    @SuppressLint("SetJavaScriptEnabled")
    suspend fun tracks(context: Context, url: String, total: Int, onProgress: (Int) -> Unit = {}): List<Track>? = withContext(Dispatchers.Main) {
        val web = WebView(context)
        try {
            web.settings.javaScriptEnabled = true
            web.settings.domStorageEnabled = true
            val chrome = Regex("""Chrome/\S+""").find(web.settings.userAgentString)?.value ?: "Chrome/131.0.0.0"
            web.settings.userAgentString = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) $chrome Safari/537.36"
            web.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = request.url.host != "open.spotify.com"
            }
            // Con tamaño aunque no se vea: sin él no pinta ninguna fila.
            web.measure(View.MeasureSpec.makeMeasureSpec(1400, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(2400, View.MeasureSpec.EXACTLY))
            web.layout(0, 0, 1400, 2400)
            web.loadUrl(url)
            val seen = sortedMapOf<Int, Track>()
            var still = 0
            var rewound = false
            // Unos 30 s por cada 100 canciones, como mucho.
            withTimeoutOrNull(20_000L + total * 300L) {
                while (seen.size < total && still < 20) {
                    delay(350)
                    val before = seen.size
                    seen.putAll(rows(web.eval(STEP)))
                    // Sin filas nuevas un buen rato: ha llegado al final (o la web no carga).
                    still = if (seen.size == before && seen.isNotEmpty()) still + 1 else 0
                    if (seen.size != before) onProgress(seen.size)
                    if (still >= 20 && seen.size < total && !rewound) {
                        rewound = true
                        still = 0
                        web.eval(TOP)
                        delay(500)
                    }
                }
            }
            seen.values.toList().takeIf { it.isNotEmpty() }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w(TAG, "No se pudo leer la playlist: ${e.message}")
            null
        } finally {
            web.stopLoading()
            web.destroy()
        }
    }

    /** Lo leído de la página → canciones por su posición en la lista. */
    internal fun rows(json: String?): Map<Int, Track> {
        val o = runCatching { JSONObject(json.orEmpty()) }.getOrNull() ?: return emptyMap()
        return o.keys().asSequence().mapNotNull { k ->
            val r = o.optJSONObject(k) ?: return@mapNotNull null
            val id = r.optString("id").takeIf { it.matches(Regex("[A-Za-z0-9]{10,}")) } ?: return@mapNotNull null
            val title = r.optString("title").takeIf { it.isNotBlank() } ?: return@mapNotNull null
            val artists = r.optJSONArray("artists")?.let { a -> (0 until a.length()).map { a.getString(it) }.filter { it.isNotBlank() } }.orEmpty()
            k.toIntOrNull()?.let {
                it to Track(
                    title = title,
                    artist = artists.joinToString(", "),
                    album = r.optString("album"),
                    duration = duration(r.optString("time")),
                    source = SPOTIFY,
                    spotifyUri = "spotify:track:$id",
                    // La miniatura de 64 px; el mismo id con este prefijo es la de 640.
                    thumb = r.optString("img").takeIf { u -> u.startsWith("https://") }?.replace("ab67616d00004851", "ab67616d0000b273"),
                )
            }
        }.toMap()
    }

    /** "3:41" o "1:02:03" → segundos. */
    internal fun duration(text: String): Double? {
        val parts = text.split(':').map { it.toIntOrNull() ?: return null }
        if (parts.size !in 2..3) return null
        return parts.fold(0) { acc, n -> acc * 60 + n }.toDouble()
    }

    private suspend fun WebView.eval(js: String): String? = suspendCancellableCoroutine { c ->
        evaluateJavascript(js) { raw -> if (c.isActive) c.resume(runCatching { JSONTokener(raw).nextValue() as? String }.getOrNull()) }
    }
}
