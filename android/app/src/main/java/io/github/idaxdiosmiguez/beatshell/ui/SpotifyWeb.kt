package io.github.idaxdiosmiguez.beatshell.ui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebStorage
import android.webkit.WebView
import android.webkit.WebViewClient
import android.webkit.WebChromeClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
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
 * Spotify solo deja buscar personas con la sesión iniciada. Se entra una vez en su página, dentro de BeatShell,
 * y desde entonces se busca con ella.
 */
object SpotifyWeb {
    private const val HOME = "https://open.spotify.com/"

    /** La página de ordenador, que tiene una lista solo de perfiles. */
    fun peopleUrl(name: String) = "${HOME}search/${Uri.encode(name)}/users"

    /** La del móvil, para verla: lo que busca es el último trozo. */
    fun searchUrl(name: String) = "${HOME}search/results/${Uri.encode(name)}"

    /** La búsqueda o, la primera vez, la página de Spotify para entrar, que lleva luego a la búsqueda. */
    fun startUrl(name: String, signedIn: Boolean) =
        if (signedIn) searchUrl(name) else "https://accounts.spotify.com/login?continue=${Uri.encode(searchUrl(name))}"

    /** Perfil al que lleva una dirección (`open.spotify.com/user/ID` y lo que cuelgue de ella), o null. */
    fun profileIn(url: String?): String? =
        Regex("""^https://open\.spotify\.com/(?:intl-[a-z-]+/)?user/([^/?#]+)""").find(url.orEmpty())
            ?.let { "https://open.spotify.com/user/${it.groupValues[1]}" }

    /** Solo se comprueba si hay sesión: la contraseña y las cookies se quedan en la página de Spotify. */
    fun signedIn() = runCatching { CookieManager.getInstance().getCookie(HOME) }.getOrNull().orEmpty().contains("sp_dc=")

    fun signOut() {
        CookieManager.getInstance().removeAllCookies(null)
        WebStorage.getInstance().deleteAllData()
    }

    private const val READ = """(() => {
        const main = document.querySelector('main');
        const ids = main ? [...main.querySelectorAll('a[href*="/user/"]')].map(a => a.getAttribute('href').split('/user/')[1].split(/[?#\/]/)[0]) : [];
        return JSON.stringify({ids: [...new Set(ids)], text: main ? main.innerText : ''});
    })()"""

    /**
     * Usuarios que encuentra Spotify con ese nombre visible, en su orden. Abre su página de resultados sin
     * enseñarla y lee a qué perfiles enlaza. Null si no se ha podido leer.
     */
    @SuppressLint("SetJavaScriptEnabled")
    suspend fun people(context: Context, name: String, limit: Int = 10): List<String>? = withContext(Dispatchers.Main) {
        val web = WebView(context)
        try {
            web.settings.javaScriptEnabled = true
            web.settings.domStorageEnabled = true
            web.settings.loadsImagesAutomatically = false
            val chrome = Regex("""Chrome/\S+""").find(web.settings.userAgentString)?.value ?: "Chrome/131.0.0.0"
            web.settings.userAgentString = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) $chrome Safari/537.36"
            web.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = request.url.host != "open.spotify.com"
            }
            // Con tamaño aunque no se vea: la lista solo pone las filas que cabrían en pantalla.
            web.measure(View.MeasureSpec.makeMeasureSpec(1400, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(2400, View.MeasureSpec.EXACTLY))
            web.layout(0, 0, 1400, 2400)
            web.loadUrl(peopleUrl(name))
            var last: List<String>? = null
            withTimeoutOrNull(20_000) {
                while (true) {
                    delay(500)
                    val seen = readPeople(web.eval(READ), name) ?: continue
                    if (seen == last) break  // dos veces igual: ya ha terminado de cargar
                    last = seen
                }
            }
            last?.take(limit)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w("SpotifyWeb", "No se pudo leer la búsqueda: ${e.message}")
            null
        } finally {
            web.stopLoading()
            web.destroy()
        }
    }

    /** Lo leído de la página → los usuarios; vacío si dice que no hay nadie, y null si aún está cargando. */
    internal fun readPeople(json: String?, name: String): List<String>? {
        val o = runCatching { JSONObject(json.orEmpty()) }.getOrNull() ?: return null
        val ids = o.getJSONArray("ids").let { a -> (0 until a.length()).map { Uri.decode(a.getString(it)) } }
        // «No hay perfiles para "Nombre"»: repite lo buscado en cualquier idioma.
        return ids.takeIf { it.isNotEmpty() || name.lowercase() in o.getString("text").lowercase() }
    }

    private suspend fun WebView.eval(js: String): String? = suspendCancellableCoroutine { c ->
        evaluateJavascript(js) { raw -> if (c.isActive) c.resume(runCatching { JSONTokener(raw).nextValue() as? String }.getOrNull()) }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun SpotifyWebSearch(name: String, onProfile: (String) -> Unit, onSignedIn: () -> Unit, onToast: (String) -> Unit, onClose: () -> Unit) {
    val c = LocalBs.current
    var progress by remember { mutableIntStateOf(0) }
    var signedIn by remember { mutableStateOf(SpotifyWeb.signedIn()) }
    var web by remember { mutableStateOf<WebView?>(null) }
    BackHandler { web?.takeIf { it.canGoBack() }?.goBack() ?: onClose() }
    Column(Modifier.fillMaxSize().background(c.bg)
        .windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.displayCutout).union(WindowInsets.ime))) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            GlassIconButton(Icons.Rounded.Close, "Cerrar", onClick = onClose)
            Spacer(Modifier.padding(start = 6.dp))
            Column(Modifier.weight(1f)) {
                Text(if (signedIn) "Toca el perfil que buscas" else "Entra en Spotify", color = c.text, fontSize = 17.sp,
                    fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (signedIn) "Se abrirá en BeatShell con sus playlists" else "Solo la primera vez. Es su página: BeatShell no guarda tu contraseña",
                    color = c.muted, fontSize = 13.sp, lineHeight = 17.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            if (signedIn) GlassIconButton(Icons.AutoMirrored.Rounded.Logout, "Salir de Spotify") {
                SpotifyWeb.signOut(); signedIn = false
                web?.loadUrl(SpotifyWeb.startUrl(name, false))
            }
        }
        Box(Modifier.fillMaxWidth().height(3.dp)) {
            if (progress in 1..99) LinearProgressIndicator({ progress / 100f }, Modifier.fillMaxWidth(), color = c.accent, trackColor = Color.Transparent)
        }
        AndroidView(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            factory = { context ->
                WebView(context).apply {
                    layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                    settings.javaScriptEnabled = true   // la página de Spotify no funciona sin él
                    settings.domStorageEnabled = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    var taken = false
                    fun look(url: String?): Boolean {
                        val before = signedIn
                        signedIn = SpotifyWeb.signedIn()
                        if (signedIn && !before && !taken) { taken = true; post { onSignedIn() }; return true }
                        val profile = SpotifyWeb.profileIn(url) ?: return false
                        if (!taken) { taken = true; post { onProfile(profile) } }
                        return true
                    }
                    webViewClient = object : WebViewClient() {
                        // Nada de abrir la app de Spotify ni la tienda: solo páginas web.
                        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                            if (request.url.host == "accounts.google.com" && request.isForMainFrame) {
                                onToast("Google no deja entrar desde otras apps. Escribe el correo de tu cuenta y Spotify te mandará un código")
                                return true
                            }
                            return request.url.scheme != "https" || (request.isForMainFrame && look(request.url.toString()))
                        }

                        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) { look(url) }

                        override fun doUpdateVisitedHistory(view: WebView, url: String?, isReload: Boolean) { look(url) }
                    }
                    webChromeClient = object : WebChromeClient() {
                        override fun onProgressChanged(view: WebView, p: Int) { progress = p }
                    }
                    loadUrl(SpotifyWeb.startUrl(name, signedIn))
                    web = this
                }
            },
            onRelease = { it.stopLoading(); it.destroy() },
        )
    }
}
