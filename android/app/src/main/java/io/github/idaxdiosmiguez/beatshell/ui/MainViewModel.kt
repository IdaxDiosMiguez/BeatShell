package io.github.idaxdiosmiguez.beatshell.ui

import android.app.Application
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.annotation.OptIn
import androidx.core.content.FileProvider
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.util.UnstableApi
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.KIND_ALBUM
import io.github.idaxdiosmiguez.beatshell.core.KIND_PLAYLIST
import io.github.idaxdiosmiguez.beatshell.core.LIKED_NAME
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Mix
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.PyProgress
import io.github.idaxdiosmiguez.beatshell.core.SharedPlaylist
import io.github.idaxdiosmiguez.beatshell.core.SpotifyImport
import io.github.idaxdiosmiguez.beatshell.core.SpotifyPage
import io.github.idaxdiosmiguez.beatshell.core.SpotifySync
import io.github.idaxdiosmiguez.beatshell.core.SpotifyUserPage
import io.github.idaxdiosmiguez.beatshell.core.SyncMode
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Transition
import io.github.idaxdiosmiguez.beatshell.core.between
import io.github.idaxdiosmiguez.beatshell.core.songId
import io.github.idaxdiosmiguez.beatshell.download.Downloads
import io.github.idaxdiosmiguez.beatshell.playback.PlaybackService
import io.github.idaxdiosmiguez.beatshell.playback.WaveformReader
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import kotlin.math.roundToInt

/** Segundos que suenan antes de la mezcla al probarla: los justos para cargarla y sincronizarla. */
private const val PREVIEW_LEAD = 8.0
private const val MAX_FILE = 20_000_000

private fun InputStream.readNBytesCompat(max: Int): ByteArray {
    val out = ByteArrayOutputStream()
    val buf = ByteArray(64 * 1024)
    while (true) {
        val n = read(buf)
        if (n < 0) return out.toByteArray()
        out.write(buf, 0, n)
        if (out.size() > max) throw BeatShellError("Ese archivo es demasiado grande")
    }
}

private val PROFILE_RE = Regex("""open\.spotify\.com/(?:intl-[a-z-]+/)?user/|spotify:user:""")

fun isSpotifyProfile(text: String) = PROFILE_RE.containsMatchIn(text)

private val SHORT_RE = Regex("""https?://spotify(?:\.app)?\.link/\S+""")

/** Enlace corto de Spotify (spotify.link/…): no dice si es un perfil o una playlist hasta abrirlo. */
fun isSpotifyShort(text: String) = SHORT_RE.containsMatchIn(text)

fun isSpotifyLink(text: String) = "open.spotify.com/" in text || text.trim().startsWith("spotify:") || isSpotifyShort(text)

private val SPOTIFY_LINK_RE = Regex("""https?://(?:open\.spotify\.com|spotify(?:\.app)?\.link)/\S+|spotify:(?:track|album|playlist|user):[^\s/?#]+""")

/** Primer enlace de Spotify dentro de un texto (p. ej. del portapapeles). */
fun spotifyLinkIn(text: String): String? = SPOTIFY_LINK_RE.find(text)?.value?.trimEnd(')', '.', ',', ';', '»', '"', '\'')

/** Lo escrito como nombre de una persona en Spotify (el que se ve en su perfil), o null si no puede serlo. */
fun spotifyName(text: String): String? =
    text.trim().removePrefix("@").trim().replace(Regex("""\s+"""), " ").takeIf { Regex("""[^/?#&:@]{2,64}""").matches(it) }

/** ¿Es un enlace lo que se ha escrito o compartido, aunque venga con texto alrededor? */
fun looksLikeLink(text: String) = Regex("""https?://\S+|spotify:(track|album|playlist):\w+""").containsMatchIn(text)

data class SearchUi(
    val loading: Boolean = false,
    val loadingText: String = "",
    val results: Collection? = null,
    val error: String? = null,
    /** Perfil de Spotify cuyas playlists se están eligiendo. */
    val profile: SpotifyUserPage? = null,
    /** Perfiles que encajan con el nombre buscado; se conservan al abrir uno para poder volver. */
    val people: List<SpotifyUserPage>? = null,
    val peopleName: String = "",
)

@OptIn(UnstableApi::class)
class MainViewModel(app: Application) : AndroidViewModel(app) {
    val library = Library.get(app)
    val player = PlayerController(app)
    val waves = WaveformReader(app, library)
    val sync = SpotifySync.get(app)

    /** Texto de la barra de búsqueda (también se rellena con los enlaces compartidos). */
    val query = MutableStateFlow("")

    /** El buscador está en «Perfil de Spotify»: lo que se escribe es el nombre de una persona. */
    val userMode = MutableStateFlow(false)

    private val _search = MutableStateFlow(SearchUi())
    val search: StateFlow<SearchUi> = _search.asStateFlow()

    private val _local = MutableStateFlow<List<Track>?>(null)
    val local: StateFlow<List<Track>?> = _local.asStateFlow()

    private val _toasts = MutableSharedFlow<String>(extraBufferCapacity = 8)
    val toasts: SharedFlow<String> = _toasts

    private var searchJob: Job? = null

    init {
        player.connect()
        viewModelScope.launch { player.messages.collect { _toasts.emit(it) } }
        viewModelScope.launch { PlaybackService.notices.collect { _toasts.emit(it) } }
        viewModelScope.launch { sync.notices.collect { _toasts.emit(it) } }
    }

    override fun onCleared() {
        player.release()
        waves.release()
    }

    fun toast(text: String) {
        _toasts.tryEmit(text)
    }

    // ------------------------------------------------------------------ buscar / abrir enlaces
    /** Buscar desde la barra: canciones o, en ese modo, perfiles de Spotify. */
    fun submitQuery() {
        val t = query.value.trim()
        if (userMode.value && t.isNotEmpty() && !looksLikeLink(t) && !isSpotifyProfile(t)) findPeople(t) else submit(t)
    }

    /** Busca a una persona por el nombre que se ve en Spotify: salen los perfiles que encajan y se elige uno. */
    fun findPeople(text: String) {
        val name = spotifyName(text)
        if (name == null) { toast("Escribe tu nombre de Spotify o pega el enlace de tu perfil"); return }
        query.value = text.trim()
        userMode.value = true
        showSearch.tryEmit(Unit)
        searchJob?.cancel()
        _search.value = SearchUi(loading = true, loadingText = "Buscando a «$name»…", peopleName = name)
        searchJob = viewModelScope.launch {
            try {
                // Con la sesión de Spotify iniciada, su buscador encuentra a cualquiera por el nombre visible.
                val found = if (SpotifyWeb.signedIn()) SpotifyWeb.people(getApplication(), name) else null
                _search.value = SearchUi(people = Py.findSpotifyUsers(name, library.spotifyProfiles, found.orEmpty()), peopleName = name)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _search.value = SearchUi(error = messageOf(e, "No se pudo buscar en Spotify"))
            }
        }
    }

    /** «Soy yo»: pasa a elegir las playlists de uno de los perfiles encontrados. */
    fun pickPerson(page: SpotifyUserPage) {
        if (page.playlists.isEmpty()) { toast("«${page.name}» no tiene playlists públicas"); return }
        selected.value = emptySet()
        library.rememberSpotifyProfile(page.id, page.name)
        _search.value = _search.value.copy(profile = page)
    }

    /** Nombre que se está buscando en la página de Spotify, abierta dentro de la app (null: no lo está). */
    val webSearch = MutableStateFlow<String?>(null)

    /** Ya ha entrado en Spotify: se repite la búsqueda, que ahora sí encuentra a cualquiera. */
    fun spotifySignedIn() {
        val name = webSearch.value ?: return
        webSearch.value = null
        toast("Ya puedes buscar a cualquiera por su nombre")
        findPeople(name)
    }

    /** Se ha tocado un perfil en la página de Spotify. */
    fun takeWebProfile(link: String) {
        webSearch.value = null
        openProfile(link)
    }

    /** Desde cuándo se espera el enlace del perfil que se está buscando en Spotify (0 = no se espera). */
    private var waitingSince = 0L
    private var clipBefore = ""

    /**
     * Busca a esa persona en Spotify, que solo encuentra perfiles con la sesión iniciada: en su app o,
     * si no está, en la web. Al volver con el enlace copiado, [takeCopiedProfile] lo abre solo.
     */
    fun searchInSpotify(context: Context, name: String) {
        val q = Uri.encode(name)
        val app = Intent(Intent.ACTION_VIEW, Uri.parse("spotify:search:$q")).setPackage("com.spotify.music")
        // Al navegador: BeatShell también abre enlaces de open.spotify.com y podría quedárselo.
        val web = Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_BROWSER)
            .setData(Uri.parse("https://open.spotify.com/search/$q/users"))
        clipBefore = if (Build.VERSION.SDK_INT < 26) clipboardText(context) else ""
        waitingSince = System.currentTimeMillis()
        if (listOf(app, web).none { runCatching { context.startActivity(it) }.isSuccess }) {
            waitingSince = 0
            toast("No hay ninguna app que abra Spotify")
        }
    }

    /** Al volver a la app: si se ha copiado el enlace de un perfil mientras se buscaba, se abre. */
    fun takeCopiedProfile(context: Context) {
        if (waitingSince == 0L) return
        val clips = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        // Solo se lee lo copiado después de salir; lo que hubiera antes en el portapapeles no se mira.
        if (Build.VERSION.SDK_INT >= 26 && (clips.primaryClipDescription?.timestamp ?: 0) < waitingSince) return
        val link = spotifyLinkIn(clipboardText(context).takeIf { it != clipBefore }.orEmpty()) ?: return
        if (isSpotifyShort(link)) { waitingSince = 0; expand(link) { submit(it) }; return }
        if (!isSpotifyProfile(link)) { toast("Ese enlace no es de un perfil: copia el de tu perfil"); return }
        waitingSince = 0
        openProfile(link)
    }

    /** Atrás en el buscador: del perfil elegido a la lista de perfiles y, si no, al principio. */
    fun searchBack() {
        val s = _search.value
        if (s.profile != null && s.people != null) _search.value = s.copy(profile = null) else clearSearch()
    }

    /** Texto de la barra o compartido desde otra app: búsqueda o enlace de YouTube/Spotify. */
    fun submit(text: String, autoplay: Boolean = false) {
        val t = text.trim()
        if (t.isEmpty()) return
        query.value = t
        if (isSpotifyShort(t)) { expand(t) { submit(it, autoplay) }; return }
        if (isSpotifyProfile(t)) { openProfile(t); return }  // un perfil no suena: se eligen sus playlists
        searchJob?.cancel()
        val isLink = looksLikeLink(t)
        val label = when {
            "spotify" in t -> "Leyendo Spotify…"
            isLink && "list=" in t -> "Abriendo la playlist…"
            isLink -> "Abriendo el enlace…"
            else -> "Buscando «$t»…"
        }
        _search.value = SearchUi(loading = true, loadingText = label, results = _search.value.results)
        searchJob = viewModelScope.launch {
            try {
                var col = if (isLink) Py.resolve(t) else Py.search(t)
                if (SpotifyPage.isCut(col)) {
                    _search.value = SearchUi(loading = true, loadingText = "Leyendo las ${col.total} canciones…", results = _search.value.results)
                    col = SpotifyPage.complete(getApplication(), col) { n -> _search.value = _search.value.copy(loadingText = "Leyendo canciones… $n/${col.total}") }
                }
                _search.value = SearchUi(results = col)
                if (col.tracks.isEmpty()) {
                    _search.value = SearchUi(results = col, error = "Sin resultados")
                } else if (autoplay || col.kind == "video") {
                    if (col.kind == "video") player.playNow(col.tracks[0]) else player.playList(col.tracks)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _search.value = SearchUi(error = messageOf(e, "No se pudo abrir"), results = null)
            }
        }
    }

    /** Averigua a dónde lleva un enlace corto de Spotify y sigue con el de verdad. */
    private fun expand(text: String, then: (String) -> Unit) {
        showSearch.tryEmit(Unit)
        searchJob?.cancel()
        _search.value = SearchUi(loading = true, loadingText = "Abriendo el enlace…")
        searchJob = viewModelScope.launch {
            val full = try {
                Py.fullLink(text)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _search.value = SearchUi(error = messageOf(e, "No se pudo abrir ese enlace"))
                return@launch
            }
            _search.value = SearchUi()
            then(full)
        }
    }

    /** Vuelve a la pantalla de inicio de la búsqueda. */
    fun clearSearch() {
        searchJob?.cancel()
        query.value = ""
        _search.value = SearchUi()
    }

    private fun messageOf(e: Exception, fallback: String) = (e as? BeatShellError)?.message ?: fallback

    // ------------------------------------------------------------------ importar de Spotify
    /** Texto de la importación en curso (null si no hay ninguna). */
    private val _importing = MutableStateFlow<String?>(null)
    val importing: StateFlow<String?> = _importing.asStateFlow()

    /** Id del elemento importado para abrirlo ("" = abrir la biblioteca). */
    val imported = MutableSharedFlow<String>(extraBufferCapacity = 1)

    /** Enlace de Spotify: una playlist o un álbum se añaden; de un perfil se eligen sus playlists. */
    fun importSpotify(link: String) {
        if (isSpotifyShort(link)) { expand(link) { importSpotify(it) }; return }
        if (isSpotifyProfile(link)) { openProfile(link); return }
        runImport("Leyendo Spotify…", { Py.importSpotify(link, it) }) { res, updated ->
            val col = res.collections.first()
            "«${col.name}» ${if (updated > 0) "actualizada" else "importada"}: ${col.tracks.size} canciones" +
                if (col.total > col.tracks.size) " de ${col.total} (Spotify no ha dejado leer el resto)" else ""
        }
    }

    /** Añade a la biblioteca las playlists marcadas del perfil que se está viendo. */
    fun importSelected() {
        val page = _search.value.profile ?: return
        val lists = page.playlists.filter { it.ref in selected.value }
        if (lists.isEmpty()) return
        runImport("Leyendo las playlists…", { Py.importSpotifyPlaylists(lists, it) }) { res, updated ->
            val n = res.collections.size
            selected.value = emptySet()
            buildString {
                append(if (n == 1) "«${res.collections[0].name}» añadida" else "$n playlists de ${page.name} añadidas")
                if (updated > 0) append(if (n == 1) " (ya la tenías: actualizada)" else " ($updated ya las tenías: actualizadas)")
                if (res.failed.isNotEmpty()) append(". No se pudieron leer: ${res.failed.joinToString()}")
            }
        }
    }

    private fun runImport(label: String, read: suspend (PyProgress) -> SpotifyImport, done: (SpotifyImport, Int) -> String) {
        if (_importing.value != null) { toast("Ya hay una importación en curso"); return }
        _importing.value = label
        imported.tryEmit("")  // a la biblioteca, donde se ve el progreso
        viewModelScope.launch {
            try {
                val first = read { _, name -> _importing.value = "Importando $name" }
                // Las de más de 100 canciones se completan con la web de Spotify.
                val res = first.copy(collections = first.collections.map { col ->
                    if (!SpotifyPage.isCut(col)) col
                    else SpotifyPage.complete(getApplication(), col) { n -> _importing.value = "Leyendo «${col.name}»: $n/${col.total}" }
                })
                val (_, updated) = library.importCollections(res.collections, library.syncMode.takeIf { it != SyncMode.OFF })
                toast(done(res, updated))
                // Una sola playlist se abre directamente; varias se ven en la biblioteca ("").
                imported.tryEmit(res.collections.singleOrNull()?.let { col -> library.playlists.value.firstOrNull { it.sourceUrl == col.url }?.id } ?: "")
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                toast("No se pudo importar: ${messageOf(e, "Spotify respondió algo inesperado")}")
            } finally {
                _importing.value = null
            }
        }
    }

    // ------------------------------------------------------------------ perfil de Spotify
    /** Playlists marcadas en el perfil que se está viendo (por su `ref`). */
    val selected = MutableStateFlow<Set<String>>(emptySet())

    fun toggleSelected(ref: String) { selected.value = selected.value.let { if (ref in it) it - ref else it + ref } }

    /** Se emite para llevar al buscador (el perfil se puede abrir desde otra pantalla o compartiéndolo). */
    val showSearch = MutableSharedFlow<Unit>(extraBufferCapacity = 1)

    /** Enseña las playlists públicas de un perfil para elegir cuáles añadir. */
    private fun openProfile(link: String) {
        showSearch.tryEmit(Unit)
        searchJob?.cancel()
        selected.value = emptySet()
        _search.value = SearchUi(loading = true, loadingText = "Buscando el perfil en Spotify…")
        searchJob = viewModelScope.launch {
            try {
                val page = Py.spotifyProfile(link)
                library.rememberSpotifyProfile(page.id, page.name)
                _search.value = SearchUi(profile = page)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _search.value = SearchUi(error = messageOf(e, "No se pudo leer ese perfil"))
            }
        }
    }

    fun playResult(col: Collection, index: Int) {
        if (col.kind == "search" || col.kind == "video") player.playNow(col.tracks[index]) else player.playList(col.tracks, index)
    }

    fun saveCollection(col: Collection) {
        if (library.findSaved(col) != null) {
            toast("Ya está en tu biblioteca"); return
        }
        val kind = if (col.kind == "album") KIND_ALBUM else KIND_PLAYLIST
        val p = library.create(col.name, col.tracks, kind = kind, sourceUrl = col.url,
            artist = col.owner, thumb = col.thumb)
        toast("«${p.name}» guardada en tu biblioteca")
    }

    fun like(t: Track) {
        val on = library.like(t)
        toast(if (on) "Añadida a «$LIKED_NAME»" else "Quitada de «$LIKED_NAME»")
    }

    // ------------------------------------------------------------------ cola
    fun enqueue(tracks: List<Track>, next: Boolean) {
        player.enqueue(tracks, next)
        val what = if (tracks.size == 1) "«${tracks[0].title}»" else "${tracks.size} canciones"
        toast(if (next) "$what a continuación" else "$what en la cola")
    }

    // ------------------------------------------------------------------ sonido
    fun toggleDj() {
        val s = library.sound.value.let { it.copy(dj = !it.dj) }
        library.setSound(s)
        toast(if (s.dj) "Modo DJ: fundidos de ${s.crossfade} s, volumen nivelado y radio al acabarse la cola" else "Modo DJ desactivado")
    }

    // ------------------------------------------------------------------ playlists guardadas
    /** Sus canciones, sabiendo de qué playlist vienen: así suenan con sus transiciones. */
    fun tracksOf(p: Playlist): List<Track> = p.tracks.map { it.copy(mix = p.id) }

    fun setSync(id: String, mode: SyncMode) {
        val was = library.playlist(id)?.sync
        library.setSync(id, mode)
        library.syncMode = mode
        // Recién activada (o pasada a automática con cambios pendientes): se mira ya.
        if (mode != SyncMode.OFF && (was == null || (mode == SyncMode.AUTO && was.pending.any))) sync.checkNow(id)
    }

    // ------------------------------------------------------------------ transiciones
    /** Suena el final de una canción y la mezcla con la siguiente. */
    fun preview(id: String, index: Int) {
        val p = library.playlist(id) ?: return
        val a = p.tracks[index]
        val t = p.transitions.between(a, p.tracks[index + 1]) ?: return
        val at = t.window(waves.ready(a)?.duration ?: a.duration ?: return).first
        player.playList(tracksOf(p), index, ((at - PREVIEW_LEAD) * 1000).toLong().coerceAtLeast(0))
    }

    /** Pone en todas el estilo, la duración y el punto de cambio de una; cada cual conserva su sitio. */
    fun sameForAll(id: String, t: Transition) {
        val p = library.playlist(id) ?: return
        val all = p.tracks.zipWithNext { a, b ->
            val old = p.transitions.between(a, b) ?: Transition(a.songId, b.songId)
            val beats = if (t.sync && t.beat > 0 && old.sync && old.beat > 0) (t.seconds * t.rate / t.beat).roundToInt() * old.beat / old.rate else t.seconds
            old.copy(style = t.style, seconds = beats, swap = t.swap)
        }
        library.setTransitions(id, all)
        toast("«${t.style.label}» en las ${all.size} transiciones")
    }

    /** Mezclando una playlist entera: cuál y cuántas lleva. */
    data class Mixing(val playlistId: String, val done: Int, val total: Int)

    private val _mixing = MutableStateFlow<Mixing?>(null)
    val mixing: StateFlow<Mixing?> = _mixing.asStateFlow()
    private var mixJob: Job? = null

    /** Crea las transiciones que falten, escuchando cada canción para cuadrar los ritmos. */
    fun mixAll(id: String) {
        if (mixJob?.isActive == true) { toast("Ya se está mezclando una playlist"); return }
        val p = library.playlist(id) ?: return
        val todo = p.tracks.zipWithNext().filter { (a, b) -> p.transitions.between(a, b) == null }
        if (todo.isEmpty()) { toast("Ya tiene todas las transiciones"); return }
        mixJob = viewModelScope.launch {
            var made = 0
            var problem: String? = null
            try {
                for ((i, pair) in todo.withIndex()) {
                    _mixing.value = Mixing(id, i, todo.size)
                    val (a, b) = pair
                    try {
                        val t = Mix.auto(a, b, waves.read(a), waves.read(b))
                        library.setTransitions(id, listOf(t))
                        made++
                    } catch (e: BeatShellError) {
                        problem = e.message
                        if (e.network || e.blocked) break
                    }
                }
                toast(when {
                    made == todo.size -> "Playlist mezclada: $made transiciones nuevas"
                    made == 0 -> problem ?: "No se pudo mezclar"
                    else -> "$made transiciones nuevas; ${todo.size - made} no se pudieron hacer"
                })
            } finally {
                _mixing.value = null
            }
        }
    }

    fun stopMixing() { mixJob?.cancel() }

    /** Manda la playlist con sus transiciones a otra persona, como archivo. */
    fun share(context: Context, p: Playlist) {
        viewModelScope.launch {
            runCatching {
                val uri = withContext(Dispatchers.IO) {
                    val dir = File(context.cacheDir, "shared").apply { deleteRecursively(); mkdirs() }
                    val name = p.name.replace(Regex("""[\\/:*?"<>|\p{Cntrl}]"""), " ").trim().take(60).ifEmpty { "Playlist" }
                    val f = File(dir, name + SharedPlaylist.EXT)
                    f.writeText(SharedPlaylist.of(p).toJson().toString(1))
                    FileProvider.getUriForFile(context, "${context.packageName}.files", f)
                }
                val send = Intent(Intent.ACTION_SEND).setType("application/json").putExtra(Intent.EXTRA_STREAM, uri)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                send.clipData = ClipData.newRawUri(p.name, uri)
                context.startActivity(Intent.createChooser(send, "Compartir «${p.name}»"))
            }.onFailure { toast("No se pudo compartir") }
        }
    }

    /** Un archivo elegido o recibido: una playlist compartida o un `playlists.json` entero. */
    fun openFile(uri: Uri) {
        viewModelScope.launch {
            try {
                val text = withContext(Dispatchers.IO) {
                    getApplication<Application>().contentResolver.openInputStream(uri)!!.use { it.readNBytesCompat(MAX_FILE) }.decodeToString()
                }
                val shared = withContext(Dispatchers.Default) { library.importShared(text) }
                if (shared == null) {
                    val n = withContext(Dispatchers.Default) { library.importJson(text) }
                    toast(when (n) { 0 -> "No había playlists nuevas en ese archivo"; 1 -> "1 playlist importada"; else -> "$n playlists importadas" })
                    imported.tryEmit("")
                    return@launch
                }
                val (p, new) = shared
                val n = p.transitions.size
                toast(when {
                    !new -> "Ya tenías «${p.name}»"
                    n == 0 -> "«${p.name}» añadida"
                    library.sound.value.customFades -> "«${p.name}» añadida con ${if (n == 1) "1 transición" else "$n transiciones"}"
                    else -> "«${p.name}» añadida. Para oír sus transiciones, activa «Transiciones personalizadas» en Ajustes"
                })
                imported.tryEmit(p.id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                toast(messageOf(e, "No se pudo abrir ese archivo"))
            }
        }
    }

    // ------------------------------------------------------------------ versión de YouTube
    /** Cambia a mano el vídeo con el que suena una canción de Spotify. */
    fun chooseVersion(t: Track, version: Track) {
        if (library.match(t.key)?.videoId == version.videoId) return
        val hadDownload = library.isDownloaded(t)
        if (hadDownload) library.deleteDownload(t)  // era de la otra versión
        library.putMatch(t.key, version)
        player.reload(t)
        if (hadDownload) download(listOf(t))
        toast("«${t.title}» sonará con esta versión")
    }

    // ------------------------------------------------------------------ playlists
    fun addToPlaylist(id: String, tracks: List<Track>) {
        val p = library.playlist(id) ?: return
        val n = library.addTo(id, tracks)
        toast(if (n == 0) "Ya estaba en «${p.name}»" else "Añadida${if (n > 1) "s $n canciones" else ""} a «${p.name}»")
    }

    fun changePhoto(id: String, uri: android.net.Uri) {
        viewModelScope.launch {
            try {
                library.saveCover(id, uri)
                toast("Foto cambiada")
            } catch (e: BeatShellError) {
                toast(e.message ?: "No se pudo usar esa imagen")
            }
        }
    }

    fun removePhoto(id: String) = library.setCustomThumb(id, null)

    fun newPlaylist(name: String, tracks: List<Track> = emptyList()) {
        val p = library.create(name, tracks)
        toast("Playlist «${p.name}» creada")
    }

    // ------------------------------------------------------------------ descargas
    fun download(tracks: List<Track>) {
        val n = Downloads.enqueue(getApplication(), tracks)
        toast(when (n) {
            0 -> "Ya está descargado o en camino"
            1 -> if (tracks.size == 1) "Descargando «${tracks[0].title}»" else "Descargando 1 canción"
            else -> "Descargando $n canciones"
        })
    }

    fun deleteDownload(t: Track) = toast(if (library.deleteDownload(t)) "Descarga borrada" else "No se pudo borrar el archivo")

    // ------------------------------------------------------------------ música local
    fun loadLocal() {
        viewModelScope.launch {
            _local.value = runCatching { library.localTracks() }.getOrElse { emptyList() }
        }
    }

    // ------------------------------------------------------------------ yt-dlp
    private val _updating = MutableStateFlow(false)
    val updating: StateFlow<Boolean> = _updating.asStateFlow()

    fun updateYtdlp() {
        if (_updating.value) return
        _updating.value = true
        viewModelScope.launch {
            try {
                val (v, updated) = Py.updateYtdlp()
                toast(if (updated) "yt-dlp $v descargado: se usará al volver a abrir la app" else "yt-dlp ya está al día ($v)")
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                toast("No se pudo actualizar: ${messageOf(e, "respuesta inesperada")}")
            } finally {
                _updating.value = false
            }
        }
    }
}
