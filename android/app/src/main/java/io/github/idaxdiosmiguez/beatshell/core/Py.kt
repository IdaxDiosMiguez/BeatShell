package io.github.idaxdiosmiguez.beatshell.core

import android.content.Context
import android.util.Log
import com.chaquo.python.PyException
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean

/** Objeto que Python llama durante las descargas (`progress.update(fraccion, texto)`). */
fun interface PyProgress {
    fun update(fraction: Float, label: String)
}

class BeatShellError(
    message: String,
    /** Sin conexión. */
    val network: Boolean = false,
    /** YouTube limita esta red: no es culpa de la canción ni sirve insistir. */
    val blocked: Boolean = false,
) : Exception(message)

data class SpotifyProfile(val name: String, val total: Int, val read: Int)

/** Una playlist pública de un perfil, todavía sin leer. */
data class SpotifyListRef(val ref: String, val name: String, val cover: String?, val url: String)

/** Perfil de Spotify con sus playlists para elegir. [total] puede ser más de las que Spotify enseña. */
data class SpotifyUserPage(val id: String, val name: String, val thumb: String?, val total: Int, val playlists: List<SpotifyListRef>)

data class SpotifyImport(val collections: List<Collection>, val profile: SpotifyProfile?, val failed: List<String>)

/** Stream directo de YouTube ya resuelto. */
data class StreamInfo(
    val url: String,
    val headers: Map<String, String>,
    /** Hora (ms) a la que caduca la URL. */
    val expireAt: Long,
    /** Hora (ms) desde la que YouTube sirve el audio (antes responde 403). */
    val availableAt: Long,
    val client: String,
    val format: String,
    val fast: Boolean,
)

/**
 * Acceso al núcleo Python (src/BeatShell) a través de Chaquopy. Python se arranca una vez;
 * todas las llamadas son bloqueantes y se hacen fuera del hilo principal.
 */
object Py {
    private const val TAG = "BeatShellPy"
    private val ready = CompletableDeferred<PyObject>()
    private val started = AtomicBoolean(false)
    @Volatile var ytdlpVersion: String = "?"
        private set

    /** Arranca Python en segundo plano (desde Application.onCreate y, por si acaso, el servicio). */
    fun start(context: Context) {
        if (!started.compareAndSet(false, true)) return
        val app = context.applicationContext
        Thread({
            try {
                if (!Python.isStarted()) {
                    repairRuntime(app)
                    Python.start(AndroidPlatform(app))
                }
                val mod = Python.getInstance().getModule("beatshell_android")
                ytdlpVersion = mod.callAttr("init", app.filesDir.absolutePath).toString()
                ready.complete(mod)
            } catch (t: Throwable) {
                Log.e(TAG, "No se pudo arrancar Python", t)
                ready.completeExceptionally(t)
            }
        }, "python-init").start()
    }

    /**
     * Si el móvil se apaga de golpe justo después de instalar, los archivos de Python pueden quedar
     * a 0 bytes aunque Chaquopy ya los haya apuntado como extraídos, y la app se cerraría siempre al
     * abrirse. Olvidando esos apuntes los vuelve a extraer del APK. Devuelve si hizo falta.
     */
    internal fun repairRuntime(context: Context): Boolean {
        val dir = java.io.File(context.filesDir, "chaquopy")
        val files = dir.listFiles().orEmpty().filter { it.isFile } +
            java.io.File(dir, "bootstrap-native").walkTopDown().filter { it.isFile }
        if (files.none { it.length() == 0L }) return false
        Log.w(TAG, "Archivos de Python vacíos: se extraen de nuevo")
        return context.getSharedPreferences("chaquopy", Context.MODE_PRIVATE).edit().clear().commit()
    }

    private fun module(): PyObject = try {
        // Bloquea solo hasta que Python termina de arrancar (una vez).
        kotlinx.coroutines.runBlocking { ready.await() }
    } catch (t: Throwable) {
        throw BeatShellError("No se pudo iniciar el motor de YouTube: ${t.message}")
    }

    /** Llamada bloqueante. Traduce las excepciones de Python a un mensaje legible. */
    fun callBlocking(fn: String, vararg args: Any?): String {
        val mod = module()
        try {
            return mod.callAttr(fn, *args)?.toString() ?: ""
        } catch (e: PyException) {
            Log.w(TAG, "$fn falló: ${e.message?.lineSequence()?.firstOrNull()}")
            val raw = e.message.orEmpty()
            throw BeatShellError(cleanMessage(raw), network = isType(raw, "ConnectionError"), blocked = isType(raw, "BlockedError"))
        }
    }

    suspend fun call(fn: String, vararg args: Any?): String = withContext(Dispatchers.IO) { callBlocking(fn, *args) }

    internal fun isType(raw: String, type: String) = raw.substringBefore(':').substringAfterLast('.') == type

    internal fun cleanMessage(raw: String?): String {
        val first = (raw ?: "Error desconocido").lineSequence().first()
        // "YouTubeError: mensaje" → "mensaje" (a veces con el módulo delante)
        return first.replace(Regex("^[A-Za-z_][\\w.]*: "), "").ifBlank { "Error desconocido" }
    }

    // ------------------------------------------------------------------ API
    suspend fun search(query: String): Collection = Collection.fromJson(call("search", query, 25))

    /** Texto escrito o compartido: búsqueda, vídeo, playlist de YouTube o enlace de Spotify. */
    suspend fun resolve(text: String): Collection = Collection.fromJson(call("resolve", text))

    /** Enlace de Spotify (playlist, álbum o perfil entero) → playlists para guardar. */
    suspend fun importSpotify(link: String, progress: PyProgress): SpotifyImport =
        importResult(call("import_spotify", link, progress))

    /** El enlace entero al que lleva uno corto (spotify.link/…). */
    suspend fun fullLink(text: String): String = call("full_link", text)

    /** Quién es un usuario de Spotify y qué playlists públicas tiene. */
    suspend fun spotifyProfile(link: String): SpotifyUserPage = userPage(JSONObject(call("spotify_profile", link)))

    /** Perfiles de Spotify que encajan con un nombre visible; los más probables, primero. */
    suspend fun findSpotifyUsers(name: String, known: Map<String, String> = emptyMap(), found: List<String> = emptyList()): List<SpotifyUserPage> =
        JSONArray(call("find_users", name, JSONObject(known).toString(), JSONArray(found).toString())).let { a -> (0 until a.length()).map { userPage(a.getJSONObject(it)) } }

    private fun userPage(o: JSONObject): SpotifyUserPage {
        val a = o.getJSONArray("playlists")
        return SpotifyUserPage(o.getString("id"), o.getString("name"), o.optStringOrNull("thumb"), o.optInt("total"), (0 until a.length()).map { i ->
            a.getJSONObject(i).let { SpotifyListRef(it.getString("ref"), it.getString("name"), it.optStringOrNull("cover"), it.getString("url")) }
        })
    }

    /** Lee las playlists elegidas de un perfil. */
    suspend fun importSpotifyPlaylists(lists: List<SpotifyListRef>, progress: PyProgress): SpotifyImport =
        importResult(call("import_spotify_playlists", JSONArray(lists.map { JSONArray(listOf(it.ref, it.name)) }).toString(), progress))

    /**
     * Cómo está ahora una playlist de Spotify ([have]: canciones que tenía la última vez), para sincronizar la
     * copia. null: ya no se puede leer. Las portadas tardan más: solo hacen falta al aplicar los cambios.
     */
    suspend fun spotifyPlaylist(ref: String, have: Int, covers: Boolean): Collection? =
        call("spotify_playlist", ref, have, covers).takeIf { it != "null" }?.let { Collection.fromJson(it) }

    private fun importResult(json: String): SpotifyImport {
        val o = JSONObject(json)
        val cols = o.getJSONArray("collections")
        val failed = o.optJSONArray("failed")
        return SpotifyImport(
            collections = (0 until cols.length()).map { Collection.fromJson(cols.getJSONObject(it).toString()) },
            profile = o.optJSONObject("profile")?.let {
                SpotifyProfile(it.getString("name"), it.optInt("total"), it.optInt("read"))
            },
            failed = (0 until (failed?.length() ?: 0)).map { failed!!.getString(it) },
        )
    }

    fun extractLink(text: String): String? = runCatching { callBlocking("extract_link", text) }
        .getOrNull()?.takeIf { it.isNotBlank() && it != "None" }

    fun streamBlocking(videoId: String, fast: Boolean): StreamInfo {
        val o = JSONObject(callBlocking("stream", videoId, fast))
        val headers = buildMap {
            o.optJSONObject("headers")?.let { h -> h.keys().forEach { put(it, h.getString(it)) } }
        }
        return StreamInfo(
            url = o.getString("url"),
            headers = headers,
            expireAt = (o.optDouble("expire", 0.0) * 1000).toLong(),
            availableAt = (o.optDouble("available_at", 0.0) * 1000).toLong(),
            client = o.optString("client"),
            format = o.optString("format"),
            fast = o.optString("format") == "18",
        )
    }

    /** Busca en YouTube la mejor versión de una canción de Spotify. */
    fun matchBlocking(track: Track, exclude: String = ""): Track =
        Track.fromJson(callBlocking("match", track.toJson().toString(), exclude))

    /** Canciones parecidas a un vídeo de YouTube. */
    suspend fun radio(videoId: String): List<Track> = Collection.fromJson(call("radio", videoId)).tracks

    /** Versiones posibles de una canción de Spotify para elegir a mano. */
    suspend fun matchCandidates(track: Track): List<Track> =
        Collection.fromJson(call("match_candidates", track.toJson().toString())).tracks

    fun downloadBlocking(videoId: String, outBase: String, meta: JSONObject, progress: PyProgress): String =
        callBlocking("download", videoId, outBase, meta.toString(), progress)

    suspend fun updateYtdlp(): Pair<String, Boolean> {
        val o = JSONObject(call("update_ytdlp"))
        return o.getString("version") to o.getBoolean("updated")
    }

    suspend fun resetYtdlp() {
        call("reset_ytdlp")
    }
}
