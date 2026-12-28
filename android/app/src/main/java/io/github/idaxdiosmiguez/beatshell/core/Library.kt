package io.github.idaxdiosmiguez.beatshell.core

import android.content.ContentUris
import android.content.Context
import android.provider.MediaStore
import androidx.annotation.VisibleForTesting
import androidx.core.content.edit
import androidx.core.net.toUri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

const val KIND_PLAYLIST = "playlist"
const val KIND_ALBUM = "album"

/** Elemento guardado (mismo formato que `playlists.json` de la versión de escritorio). */
data class Playlist(
    val name: String,
    val tracks: List<Track> = emptyList(),
    val id: String = UUID.randomUUID().toString().replace("-", "").take(8),
    val created: Double = System.currentTimeMillis() / 1000.0,
    val sourceUrl: String? = null,
    val kind: String = KIND_PLAYLIST,
    val parent: String? = null,
    val artist: String = "",
    val thumb: String? = null,
    /** Foto elegida por ti (file://…); manda sobre [thumb] mientras exista en este teléfono. */
    val customThumb: String? = null,
    /** Transiciones a medida entre pares de canciones. */
    val transitions: List<Transition> = emptyList(),
    /** Si se mantiene igual que la de Spotify. */
    val sync: SyncState? = null,
) {
    val isFolder: Boolean get() = kind == "folder"
    val image: String? get() = customThumb?.takeIf { localExists(it) } ?: thumb
    val cover: String? get() = image ?: tracks.firstNotNullOfOrNull { it.cover }

    fun toJson(): JSONObject = JSONObject().apply {
        put("name", name); put("id", id); put("created", created)
        put("source_url", sourceUrl ?: JSONObject.NULL); put("kind", kind)
        put("parent", parent ?: JSONObject.NULL); put("artist", artist)
        put("thumb", thumb ?: JSONObject.NULL)
        put("custom_thumb", customThumb ?: JSONObject.NULL)
        put("tracks", Track.listToJson(tracks.map { if (it.mix == null) it else it.copy(mix = null) }))
        if (transitions.isNotEmpty()) put("transitions", JSONArray().apply { transitions.forEach { put(it.toJson()) } })
        sync?.let { put("sync", it.toJson()) }
    }

    companion object {
        fun fromJson(o: JSONObject) = Playlist(
            name = o.getString("name"),
            id = o.getString("id"),
            created = o.optDouble("created", System.currentTimeMillis() / 1000.0),
            sourceUrl = o.optStringOrNull("source_url"),
            kind = o.optStringOrNull("kind") ?: KIND_PLAYLIST,
            parent = o.optStringOrNull("parent"),
            artist = o.optStringOrNull("artist") ?: "",
            thumb = o.optStringOrNull("thumb"),
            customThumb = o.optStringOrNull("custom_thumb"),
            tracks = Track.listFromJson(o.optJSONArray("tracks")),
            transitions = Transition.listFromJson(o.optJSONArray("transitions")),
            sync = SyncState.fromJson(o.optJSONObject("sync")),
        )
    }
}

/** ¿Existe en este dispositivo la foto local `uri` (file://… o ruta)? */
internal fun localExists(uri: String): Boolean = File(uri.removePrefix("file://")).isFile

/** Escritura atómica: se escribe a un temporal y se renombra. */
internal fun File.writeAtomic(text: String) {
    parentFile?.mkdirs()
    val tmp = File(parentFile, "$name.tmp")
    tmp.writeText(text)
    if (!tmp.renameTo(this)) {
        delete(); tmp.renameTo(this)
    }
}

/** Playlists guardadas, emparejados de Spotify y ajustes. Un único objeto para toda la app. */
class Library private constructor(private val context: Context) {
    private val dir = context.filesDir
    private val playlistsFile = File(dir, "playlists.json")
    private val matchesFile = File(dir, "matches-v2.json")  // los de antes colaban directos y otras versiones
    private val prefs = context.getSharedPreferences("beatshell", Context.MODE_PRIVATE)
    private val lock = Any()

    // Los archivos se escriben en un hilo aparte: con playlists de cientos de canciones, hacerlo en
    // el principal se notaba en la interfaz. Un solo hilo, así que el orden se respeta.
    private val disk = Executors.newSingleThreadExecutor { r -> Thread(r, "library-disk").apply { isDaemon = true } }

    /** Espera a que se escriba lo pendiente (al parar el servicio y en las pruebas). */
    fun flush() {
        runCatching { disk.submit {}.get(5, TimeUnit.SECONDS) }
    }

    private val _playlists = MutableStateFlow(loadPlaylists())
    val playlists: StateFlow<List<Playlist>> = _playlists.asStateFlow()

    private val matches: MutableMap<String, JSONObject> = loadMatches()

    private val downloadsFile = File(dir, "downloads.json")
    private val _downloads = MutableStateFlow(loadDownloads())

    /** Canciones descargadas: identidad de la canción ([Track.key]) → URI del archivo. */
    val downloads: StateFlow<Map<String, String>> = _downloads.asStateFlow()

    // ------------------------------------------------------------------ ajustes
    /** Arranque al momento con el formato 18 (más datos) en vez de esperar ~5 s al m4a. */
    var fastStart: Boolean
        get() = prefs.getBoolean("fast_start", true)
        set(v) = prefs.edit { putBoolean("fast_start", v) }

    private val _reduceGlass = MutableStateFlow(prefs.getBoolean("reduce_glass", false))

    /** Superficies opacas en vez de cristal (más legible y gasta menos en móviles lentos). */
    val reduceGlass: StateFlow<Boolean> = _reduceGlass.asStateFlow()

    fun setReduceGlass(on: Boolean) {
        _reduceGlass.value = on
        prefs.edit { putBoolean("reduce_glass", on) }
    }

    private val _palette = MutableStateFlow(prefs.getString("palette", null))

    /** Id de la paleta de la app y de su icono (null: la de por defecto). */
    val palette: StateFlow<String?> = _palette.asStateFlow()

    fun setPalette(id: String) {
        _palette.value = id
        prefs.edit { putString("palette", id) }
    }

    /** Perfiles de Spotify ya abiertos (id → nombre): los que llevan un código solo se encuentran así. */
    val spotifyProfiles: Map<String, String>
        get() = runCatching { JSONObject(prefs.getString("spotify_profiles", null) ?: "{}") }.getOrDefault(JSONObject())
            .let { o -> o.keys().asSequence().associateWith { o.getString(it) } }

    fun rememberSpotifyProfile(id: String, name: String) {
        val all = (spotifyProfiles - id).entries.toList().takeLast(19).associate { it.key to it.value } + (id to name)
        prefs.edit { putString("spotify_profiles", JSONObject(all).toString()) }
    }

    @VisibleForTesting fun forgetSpotifyProfiles() = prefs.edit { remove("spotify_profiles") }

    private val _sound = MutableStateFlow(SoundSettings.fromJson(prefs.getString("sound", null)))

    /** Ecualizador y modo DJ. El servicio de reproducción lo escucha y lo aplica al momento. */
    val sound: StateFlow<SoundSettings> = _sound.asStateFlow()

    fun setSound(s: SoundSettings) {
        if (s == _sound.value) return
        _sound.value = s
        prefs.edit { putString("sound", s.toJson()) }
    }

    // ------------------------------------------------------------------ playlists
    private fun loadPlaylists(): List<Playlist> = runCatching {
        if (!playlistsFile.exists()) return emptyList()
        val a = runCatching { JSONArray(playlistsFile.readText()) }.getOrElse {
            // Archivo dañado: se aparta en vez de machacarlo al guardar la próxima vez.
            playlistsFile.copyTo(File(dir, "playlists.json.bak"), overwrite = true)
            return emptyList()
        }
        (0 until a.length()).mapNotNull { i -> runCatching { Playlist.fromJson(a.getJSONObject(i)) }.getOrNull() }
    }.getOrDefault(emptyList())

    private fun save(list: List<Playlist>) {
        synchronized(lock) {
            _playlists.value = list
            disk.execute {
                // Si hay otro cambio esperando, ya escribirá él la versión buena.
                if (_playlists.value === list) runCatching { playlistsFile.writeAtomic(toJson(list)) }
            }
        }
    }

    private fun toJson(list: List<Playlist>) = JSONArray().apply { list.forEach { put(it.toJson()) } }.toString(1)

    private fun edit(fn: (List<Playlist>) -> List<Playlist>) = synchronized(lock) { save(fn(_playlists.value)) }

    fun playlist(id: String?): Playlist? = _playlists.value.firstOrNull { it.id == id }

    fun uniqueName(base: String): String {
        val names = _playlists.value.map { it.name.lowercase() }.toSet()
        if (base.lowercase() !in names) return base
        var i = 2
        while ("$base ($i)".lowercase() in names) i++
        return "$base ($i)"
    }

    fun create(
        name: String, tracks: List<Track> = emptyList(), kind: String = KIND_PLAYLIST,
        sourceUrl: String? = null, artist: String = "", thumb: String? = null,
    ): Playlist {
        val p = Playlist(uniqueName(name.trim().ifEmpty { "Nueva playlist" }), tracks.map { it.copyNew().copy(mix = null) },
            kind = kind, sourceUrl = sourceUrl, artist = artist, thumb = thumb)
        edit { it + p }
        return p
    }

    fun findSaved(col: Collection): Playlist? = _playlists.value.firstOrNull {
        (col.url != null && it.sourceUrl == col.url) || (it.name == col.name && it.kind == col.kind)
    }

    /**
     * Guarda playlists importadas. Si una ya estaba (mismo enlace) se actualizan sus canciones en
     * vez de duplicarla, y las descargadas siguen usando el archivo. [sync] es el modo de sincronización
     * que se les pone (null: el que tuvieran). Devuelve (nuevas, actualizadas).
     */
    fun importCollections(cols: List<Collection>, sync: SyncMode? = null): Pair<Int, Int> {
        var created = 0
        var updated = 0
        fun ident(t: Track) = t.spotifyUri ?: t.url ?: "${t.artist}|${t.title}".lowercase()
        edit { cur ->
            val out = cur.toMutableList()
            fun keep(i: Int, col: Collection) {
                if (sync != null && out[i].spotifyRef != null)
                    out[i] = out[i].copy(sync = if (sync == SyncMode.OFF) null else SyncState.of(sync, col))
            }
            for (col in cols) {
                val kind = if (col.kind == "album") KIND_ALBUM else KIND_PLAYLIST
                val i = out.indexOfFirst { col.url != null && it.sourceUrl == col.url && it.kind == kind }
                if (i < 0) {
                    val names = out.map { it.name.lowercase() }.toSet()
                    var name = col.name.trim().ifEmpty { "Playlist" }
                    if (name.lowercase() in names) {
                        var n = 2
                        while ("$name ($n)".lowercase() in names) n++
                        name = "$name ($n)"
                    }
                    out += Playlist(name, col.tracks.map { it.copyNew() }, kind = kind, sourceUrl = col.url,
                        artist = col.owner, thumb = col.thumb)
                    created++
                    keep(out.lastIndex, col)
                } else if (out[i].sync != null) {  // conserva lo que has añadido tú
                    out[i] = synced(out[i], col, out)
                    updated++
                    keep(i, col)
                } else {
                    val old = out[i].tracks.associateBy(::ident)
                    val tracks = col.tracks.map { t ->
                        val prev = old[ident(t)]
                        t.copyNew().copy(path = t.path ?: prev?.path, url = t.url ?: prev?.url)
                    }
                    out[i] = out[i].copy(tracks = tracks, thumb = col.thumb ?: out[i].thumb,
                        artist = col.owner.ifBlank { out[i].artist })
                    updated++
                    keep(i, col)
                }
            }
            out
        }
        return created to updated
    }

    // ------------------------------------------------------------------ sincronizar con Spotify
    private fun synced(p: Playlist, col: Collection, all: List<Playlist>): Playlist {
        val s = p.sync ?: return p
        val name = col.name.trim()
        val taken = all.filter { it.id != p.id }.map { it.name.lowercase() }
        return p.copy(
            name = if (s.name.isNotEmpty() && p.name == s.name && name.isNotEmpty() && name.lowercase() !in taken) name else p.name,
            tracks = Syncing.merge(p.tracks, s.ids, col.tracks),
            thumb = col.thumb ?: p.thumb, artist = col.owner.ifBlank { p.artist },
            sync = SyncState.of(s.mode, col),
        )
    }

    private fun editSync(id: String, fn: (Playlist) -> Playlist) = edit { l -> l.map { if (it.id == id) fn(it) else it } }

    /** Al activarlo en una que ya tenías se parte de lo que hay en ella. */
    fun setSync(id: String, mode: SyncMode) = editSync(id) { p ->
        when {
            p.spotifyRef == null -> p
            mode == SyncMode.OFF -> p.copy(sync = null)
            p.sync != null -> p.copy(sync = p.sync.copy(mode = mode))
            else -> p.copy(sync = SyncState(mode, p.tracks.filter { it.spotifyUri != null }.map { it.songId }, p.name))
        }
    }

    /** Apunta lo que ha cambiado en Spotify, sin tocar la playlist. */
    fun checkSync(id: String, col: Collection): SyncChange {
        var change = SyncChange()
        editSync(id) { p ->
            val s = p.sync ?: return@editSync p
            change = Syncing.compare(s.ids, col.tracks.map { it.songId })
            p.copy(sync = s.copy(pending = change, checked = System.currentTimeMillis() / 1000.0, gone = false))
        }
        return change
    }

    fun syncGone(id: String) = editSync(id) { p -> p.copy(sync = p.sync?.copy(gone = true, checked = System.currentTimeMillis() / 1000.0)) }

    /** Deja la playlist como está en Spotify. Devuelve lo que ha cambiado. */
    fun applySync(id: String, col: Collection): SyncChange {
        var change = SyncChange()
        edit { l ->
            l.map { p ->
                if (p.id != id || p.sync == null) return@map p
                change = Syncing.compare(p.sync.ids, col.tracks.map { it.songId })
                synced(p, col, l)
            }
        }
        return change
    }

    // ------------------------------------------------------------------ me gusta
    val likes: Playlist? get() = _playlists.value.firstOrNull { it.liked }

    /** Da o quita el me gusta. Devuelve cómo queda. */
    fun like(t: Track, on: Boolean? = null): Boolean {
        val same = t.sameAs
        val now = likes?.tracks.orEmpty().any { x -> x.sameAs.any { it in same } }
        val want = on ?: !now
        if (want && !now) {
            val p = likes ?: create(LIKED_NAME, sourceUrl = LIKED_URL)
            editSync(p.id) { it.copy(tracks = listOf(t.copyNew().copy(mix = null)) + it.tracks) }
        } else if (now && !want) {
            editSync(likes!!.id) { p -> p.copy(tracks = p.tracks.filterNot { x -> x.sameAs.any { it in same } }) }
        }
        return want
    }

    /** El último modo elegido al copiar playlists de Spotify: se ofrece ya marcado la próxima vez. */
    var syncMode: SyncMode
        get() = SyncMode.of(prefs.getString("sync_mode", null))
        set(v) = prefs.edit { putString("sync_mode", v.id) }

    /** Mirar si han cambiado también con datos móviles. */
    var syncOnMobile: Boolean
        get() = prefs.getBoolean("sync_mobile", false)
        set(v) = prefs.edit { putBoolean("sync_mobile", v) }

    // ------------------------------------------------------------------ fotos propias
    private val coversDir = File(dir, "covers")

    /** Copia la imagen elegida (recortada en cuadrado, 640 px, JPEG) y la pone como foto. */
    suspend fun saveCover(id: String, source: android.net.Uri) = withContext(Dispatchers.IO) {
        val bmp = decodeSquare(source) ?: throw BeatShellError("No se pudo abrir esa imagen")
        coversDir.mkdirs()
        val out = File(coversDir, "$id-${System.nanoTime()}.jpg")
        out.outputStream().use { bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, 90, it) }
        bmp.recycle()
        setCustomThumb(id, "file://${out.absolutePath}")
    }

    fun setCustomThumb(id: String, uri: String?) {
        val old = playlist(id)?.customThumb
        if (old == uri) return
        edit { l -> l.map { if (it.id == id) it.copy(customThumb = uri) else it } }
        if (old != null && old != uri) {
            val f = File(old.removePrefix("file://"))
            if (f.parentFile?.canonicalPath == coversDir.canonicalPath) f.delete()
        }
    }

    private fun decodeSquare(uri: android.net.Uri, size: Int = 640): android.graphics.Bitmap? = runCatching {
        val src = if (android.os.Build.VERSION.SDK_INT >= 28) {
            // ImageDecoder respeta la orientación EXIF y reduce al decodificar (menos memoria).
            android.graphics.ImageDecoder.decodeBitmap(
                android.graphics.ImageDecoder.createSource(context.contentResolver, uri)) { dec, info, _ ->
                val side = minOf(info.size.width, info.size.height)
                if (side > size * 2) dec.setTargetSampleSize(side / (size * 2))
                dec.allocator = android.graphics.ImageDecoder.ALLOCATOR_SOFTWARE
            }
        } else {
            val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
            context.contentResolver.openInputStream(uri)?.use { android.graphics.BitmapFactory.decodeStream(it, null, bounds) }
            val side = minOf(bounds.outWidth, bounds.outHeight).coerceAtLeast(1)
            val opts = android.graphics.BitmapFactory.Options().apply { inSampleSize = maxOf(1, side / (size * 2)) }
            context.contentResolver.openInputStream(uri)?.use { android.graphics.BitmapFactory.decodeStream(it, null, opts) }
        } ?: return null
        val side = minOf(src.width, src.height)
        val sq = android.graphics.Bitmap.createBitmap(src, (src.width - side) / 2, (src.height - side) / 2, side, side)
        val out = if (side > size) android.graphics.Bitmap.createScaledBitmap(sq, size, size, true) else sq
        if (sq !== src) src.recycle()
        if (out !== sq) sq.recycle()
        out
    }.getOrNull()

    fun rename(id: String, name: String) {
        val n = name.trim()
        if (n.isNotEmpty()) edit { l -> l.map { if (it.id == id) it.copy(name = n) else it } }
    }

    fun delete(id: String) {
        setCustomThumb(id, null)  // borra también su foto
        edit { l -> l.filterNot { it.id == id || it.parent == id } }
    }

    fun addTo(id: String, tracks: List<Track>): Int {
        var added = 0
        edit { l ->
            l.map { p ->
                if (p.id != id) return@map p
                val keys = p.tracks.map { it.key }.toSet()
                val new = tracks.filter { it.key !in keys }.distinctBy { it.key }.map { it.copyNew().copy(mix = null) }
                added = new.size
                p.copy(tracks = if (p.liked) new + p.tracks else p.tracks + new)  // en los me gusta, la última va arriba
            }
        }
        return added
    }

    fun removeFrom(id: String, uid: String) =
        edit { l -> l.map { p -> if (p.id == id) p.copy(tracks = p.tracks.filterNot { it.uid == uid }) else p } }

    fun moveIn(id: String, index: Int, delta: Int) = edit { l ->
        l.map { p ->
            if (p.id != id || p.liked) return@map p  // los me gusta van por fecha
            val t = p.tracks.toMutableList()
            if (index !in t.indices) return@map p
            val j = (index + delta).coerceIn(0, t.lastIndex)
            if (j == index) return@map p
            t.add(j, t.removeAt(index))
            p.copy(tracks = t)
        }
    }

    // ------------------------------------------------------------------ transiciones a medida
    /** La guardada entre dos canciones de la cola que vienen de la misma playlist. */
    fun transition(a: Track, b: Track): Transition? =
        a.mix?.takeIf { it == b.mix }?.let(::playlist)?.transitions?.between(a, b)

    /** Añade o cambia las de esos pares de canciones; las demás se quedan. */
    fun setTransitions(id: String, items: List<Transition>) {
        val new = items.mapNotNull { Transition.fromJson(it.toJson()) }.associateBy { it.a to it.b }
        edit { l -> l.map { p -> if (p.id == id) p.copy(transitions = p.transitions.filterNot { (it.a to it.b) in new } + new.values) else p } }
    }

    /** Quita la de un par de canciones o, sin [pair], todas. */
    fun clearTransitions(id: String, pair: Pair<Track, Track>? = null) {
        val key = pair?.let { it.first.songId to it.second.songId }
        edit { l -> l.map { p -> if (p.id == id) p.copy(transitions = if (key == null) emptyList() else p.transitions.filterNot { (it.a to it.b) == key }) else p } }
    }

    /** Guarda una playlist que te han compartido. Si ya la tienes igual, devuelve esa y false. */
    fun addShared(s: SharedPlaylist): Pair<Playlist, Boolean> {
        _playlists.value.firstOrNull { p ->
            p.kind == s.kind && p.tracks.map { it.songId } == s.tracks.map { it.songId } && p.transitions.toSet() == s.transitions.toSet()
        }?.let { return it to false }
        val url = s.sourceUrl?.takeIf { u -> _playlists.value.none { it.sourceUrl == u } }
        val p = Playlist(uniqueName(s.name), s.tracks.map { it.copyNew() }, kind = s.kind, sourceUrl = url, artist = s.artist,
            thumb = s.thumb, transitions = s.transitions)
        edit { it + p }
        return p to true
    }

    /** El contenido de un archivo compartido → (playlist, si es nueva). null si el archivo es de otra cosa. */
    fun importShared(text: String): Pair<Playlist, Boolean>? =
        runCatching { JSONObject(text) }.getOrNull()?.takeIf { it.has("beatshell") }?.let { addShared(SharedPlaylist.fromJson(it)) }

    /** Exporta todas las playlists en el formato de escritorio. */
    fun exportJson(): String = toJson(_playlists.value)

    /** Importa un `playlists.json` (de escritorio o de otro teléfono). Devuelve cuántas añadió. */
    fun importJson(text: String): Int {
        val a = runCatching { JSONArray(text) }.getOrElse { throw BeatShellError("El archivo no es un playlists.json válido") }
        val incoming = (0 until a.length()).mapNotNull { runCatching { Playlist.fromJson(a.getJSONObject(it)) }.getOrNull() }
        var n = 0
        edit { cur ->
            val ids = cur.map { it.id }.toSet()
            val new = incoming.filter { it.id !in ids && !it.isFolder }.map {
                n++
                // Rutas de archivos de otro equipo no sirven aquí: se quedan como YouTube/Spotify.
                it.copy(customThumb = it.customThumb?.takeIf { u -> localExists(u) },
                    tracks = it.tracks.map { t -> if (t.path?.startsWith("content://") == false) t.copy(path = null) else t }
                    .filter { t -> t.path != null || t.url != null || t.spotifyUri != null })
            }
            // Solo hay una lista de me gusta: los de otro equipo se suman a los de aquí.
            val likes = new.filter { it.liked }.flatMap { it.tracks }
            if (cur.none { it.liked }) cur + new
            else cur.map { p -> if (p.liked) p.copy(tracks = (p.tracks + likes).distinctBy { it.songId }) else p } + new.filterNot { it.liked }
        }
        return n
    }

    // ------------------------------------------------------------------ Spotify → YouTube
    private fun loadMatches(): MutableMap<String, JSONObject> = runCatching {
        val o = JSONObject(matchesFile.readText())
        o.keys().asSequence().associateWith { o.getJSONObject(it) }.toMutableMap()
    }.getOrDefault(mutableMapOf())

    fun match(key: String): Track? = synchronized(matches) { matches[key] }?.let { Track.fromJson(it) }

    fun putMatch(key: String, track: Track) {
        synchronized(matches) {
            matches[key] = track.toJson()
            val text = JSONObject(matches as Map<*, *>).toString()
            disk.execute { runCatching { matchesFile.writeAtomic(text) } }
        }
    }

    // ------------------------------------------------------------------ descargadas
    private fun loadDownloads(): Map<String, String> = runCatching {
        val o = JSONObject(downloadsFile.readText())
        o.keys().asSequence().associateWith { o.getString(it) }
    }.getOrDefault(emptyMap())

    private fun editDownloads(fn: (Map<String, String>) -> Map<String, String>) = synchronized(lock) {
        val map = fn(_downloads.value)
        _downloads.value = map
        disk.execute { if (_downloads.value === map) runCatching { downloadsFile.writeAtomic(JSONObject(map).toString()) } }
    }

    /** Claves de una canción: la suya y la de su vídeo, para que la misma canción cuente por las dos vías. */
    private fun keysOf(t: Track) = setOfNotNull(t.key, t.videoId?.let { "y:$it" }, match(t.key)?.videoId?.let { "y:$it" })

    fun putDownload(t: Track, uri: String) = editDownloads { it + keysOf(t).associateWith { uri } }

    /** Archivo descargado de esta canción, si sigue en el teléfono. */
    fun downloaded(t: Track): String? {
        val uri = keysOf(t).firstNotNullOfOrNull { _downloads.value[it] } ?: return null
        val alive = runCatching {
            context.contentResolver.openAssetFileDescriptor(uri.toUri(), "r")?.use { true } ?: false
        }.getOrDefault(false)
        if (!alive) editDownloads { m -> m.filterValues { it != uri } }  // la borraste desde otra app
        return uri.takeIf { alive }
    }

    fun isDownloaded(t: Track): Boolean = keysOf(t).any { it in _downloads.value }

    /** Borra el archivo descargado; la canción sigue en tus playlists y vuelve a sonar por internet. */
    fun deleteDownload(t: Track): Boolean {
        val uri = keysOf(t).firstNotNullOfOrNull { _downloads.value[it] } ?: return false
        val ok = runCatching {
            if (uri.startsWith("file://")) File(uri.removePrefix("file://")).delete()
            else context.contentResolver.delete(uri.toUri(), null, null) > 0
        }.getOrDefault(false)
        val gone = ok || downloaded(t) == null
        if (gone) editDownloads { m -> m.filterValues { it != uri } }
        return gone
    }

    // ------------------------------------------------------------------ música del teléfono
    suspend fun localTracks(): List<Track> = withContext(Dispatchers.IO) {
        val uri = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
        val cols = arrayOf(
            MediaStore.Audio.Media._ID, MediaStore.Audio.Media.TITLE, MediaStore.Audio.Media.ARTIST,
            MediaStore.Audio.Media.ALBUM, MediaStore.Audio.Media.DURATION, MediaStore.Audio.Media.ALBUM_ID,
            MediaStore.Audio.Media.TRACK,
        )
        val sel = "${MediaStore.Audio.Media.IS_MUSIC} != 0"
        val out = mutableListOf<Track>()
        context.contentResolver.query(uri, cols, sel, null, "${MediaStore.Audio.Media.TITLE} COLLATE NOCASE")?.use { c ->
            while (c.moveToNext()) {
                val id = c.getLong(0)
                val artist = c.getString(2)?.takeUnless { it == MediaStore.UNKNOWN_STRING } ?: ""
                val albumId = c.getLong(5)
                out += Track(
                    title = c.getString(1) ?: "Sin título",
                    artist = artist,
                    album = c.getString(3) ?: "",
                    duration = c.getLong(4).takeIf { it > 0 }?.let { it / 1000.0 },
                    source = LOCAL,
                    path = ContentUris.withAppendedId(uri, id).toString(),
                    thumb = "content://media/external/audio/albumart/$albumId",
                    trackNo = c.getInt(6).takeIf { it > 0 }?.rem(1000),
                    uid = "local$id",
                )
            }
        }
        out
    }

    companion object {
        @Volatile private var instance: Library? = null
        fun get(context: Context): Library =
            instance ?: synchronized(this) { instance ?: Library(context.applicationContext).also { instance = it } }
    }
}

/** Cola guardada para restaurarla al volver a abrir la app (o al pulsar play en los auriculares). */
object Session {
    private fun file(context: Context) = File(context.filesDir, "session.json")

    /** [order]: uids en el orden original, para poder quitar el aleatorio también tras reiniciar. */
    fun save(context: Context, tracks: List<Track>, index: Int, positionMs: Long, shuffle: Boolean, repeat: Int,
             order: List<String>? = null) {
        val o = JSONObject().apply {
            put("index", index); put("position_ms", positionMs)
            put("shuffle", shuffle); put("repeat", repeat)
            put("tracks", Track.listToJson(tracks))
            if (order != null) put("order", JSONArray(order))
        }
        runCatching { file(context).writeAtomic(o.toString()) }
    }

    data class Saved(val tracks: List<Track>, val index: Int, val positionMs: Long, val shuffle: Boolean, val repeat: Int,
                     val order: List<String>? = null)

    fun load(context: Context): Saved? = runCatching {
        val o = JSONObject(file(context).readText())
        val tracks = Track.listFromJson(o.optJSONArray("tracks"))
        if (tracks.isEmpty()) return null
        Saved(tracks, o.optInt("index").coerceIn(0, tracks.lastIndex), o.optLong("position_ms"),
            o.optBoolean("shuffle"), o.optInt("repeat").coerceIn(0, 2),
            o.optJSONArray("order")?.let { a -> (0 until a.length()).map { a.getString(it) } })
    }.getOrNull()
}
