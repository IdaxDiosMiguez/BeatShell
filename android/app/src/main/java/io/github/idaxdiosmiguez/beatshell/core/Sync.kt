package io.github.idaxdiosmiguez.beatshell.core

import org.json.JSONArray
import org.json.JSONObject

enum class SyncMode(val id: String, val label: String, val hint: String) {
    OFF("", "No", "Se queda como está al copiarla"),
    ASK("ask", "Avisarme", "Si cambia en Spotify, sale un botón para ponerla al día"),
    AUTO("auto", "Automática", "Se pone al día sola cuando cambia en Spotify");

    companion object {
        fun of(id: String?) = entries.firstOrNull { it.id == id } ?: OFF
    }
}

/** Qué ha cambiado en Spotify. */
data class SyncChange(val added: Int = 0, val removed: Int = 0, val moved: Boolean = false) {
    val any: Boolean get() = added > 0 || removed > 0 || moved
    val text: String
        get() = listOfNotNull(
            if (added > 0) "$added nueva${if (added > 1) "s" else ""}" else null,
            if (removed > 0) "$removed menos" else null,
        ).joinToString(" y ").ifEmpty { if (moved) "otro orden" else "" }
}

/**
 * Cómo se mantiene igual a su original una playlist copiada de Spotify. Copia de `src/BeatShell/sync.py`:
 * mismo JSON y misma lógica (`tests/sync.json` las compara).
 */
data class SyncState(
    val mode: SyncMode,
    /** Canciones que había en Spotify la última vez que se puso al día. */
    val ids: List<String> = emptyList(),
    /** Cómo se llamaba allí: si no la has renombrado tú, sigue su nombre. */
    val name: String = "",
    /** Última vez que se miró (segundos). */
    val checked: Double = 0.0,
    /** Cambios vistos y sin aplicar. */
    val pending: SyncChange = SyncChange(),
    /** Ya no se puede leer: la han borrado o es privada. */
    val gone: Boolean = false,
) {
    fun toJson(): JSONObject = JSONObject().apply {
        put("mode", mode.id); put("ids", JSONArray(ids)); put("name", name); put("checked", checked.toLong())
        if (pending.any) put("pending", JSONArray().put(pending.added).put(pending.removed).put(pending.moved))
        if (gone) put("gone", true)
    }

    companion object {
        fun fromJson(o: JSONObject?): SyncState? {
            val mode = SyncMode.of(o?.optString("mode")).takeIf { it != SyncMode.OFF } ?: return null
            val ids = o!!.optJSONArray("ids") ?: JSONArray()
            val p = o.optJSONArray("pending")
            return SyncState(mode, (0 until ids.length()).map { ids.getString(it) }, o.optString("name"), o.optDouble("checked", 0.0),
                if (p == null) SyncChange() else SyncChange(p.optInt(0), p.optInt(1), p.optBoolean(2)), o.optBoolean("gone"))
        }

        fun of(mode: SyncMode, col: Collection) =
            SyncState(mode, col.tracks.map { it.songId }, col.name, System.currentTimeMillis() / 1000.0)
    }
}

private val SPOTIFY_PLAYLIST = Regex("""open\.spotify\.com/(?:intl-[a-z-]+/)?playlist/([A-Za-z0-9]+)""")

/** `playlist:ID` si la copia viene de una playlist de Spotify. */
val Playlist.spotifyRef: String?
    get() = if (kind != KIND_PLAYLIST) null else sourceUrl?.let { SPOTIFY_PLAYLIST.find(it) }?.let { "playlist:" + it.groupValues[1] }

/** La playlist de los corazones se reconoce por su dirección. */
const val LIKED_URL = "beatshell:liked"
const val LIKED_NAME = "Me gusta"

/** Por qué se reconoce una canción: la de Spotify y su vídeo de YouTube cuentan como la misma. */
val Track.sameAs: Set<String> get() = setOfNotNull(songId, videoId?.let { "y:$it" })

val Playlist.liked: Boolean get() = sourceUrl == LIKED_URL

/** En una sincronizada con Spotify, ¿la has añadido tú? */
fun Playlist.onlyHere(t: Track): Boolean = sync != null && t.songId !in sync.ids

object Syncing {
    fun compare(base: List<String>, now: List<String>): SyncChange {
        fun minus(a: List<String>, b: List<String>): Map<String, Int> {
            val have = b.groupingBy { it }.eachCount()
            return a.groupingBy { it }.eachCount().mapValues { (k, n) -> n - (have[k] ?: 0) }.filterValues { it > 0 }
        }
        fun kept(ids: List<String>, without: Map<String, Int>): List<String> {
            val left = without.toMutableMap()
            return ids.asReversed().filter { i ->  // de las repetidas, la que sobra es la última
                val n = left[i] ?: 0
                if (n > 0) left[i] = n - 1
                n <= 0
            }
        }
        val added = minus(now, base)
        val removed = minus(base, now)
        return SyncChange(added.values.sum(), removed.values.sum(), kept(base, removed) != kept(now, added))
    }

    /**
     * La lista como está en Spotify, conservando lo tuyo: las descargas de cada canción y las que
     * añadiste tú, que siguen detrás de la misma canción que antes.
     */
    fun merge(mine: List<Track>, base: List<String>, remote: List<Track>): List<Track> {
        val have = mine.groupByTo(HashMap()) { it.songId }
        val used = HashSet<String>()
        val out = ArrayList<Track>()
        for (r in remote) {
            val prev = have[r.songId]?.let { if (it.size > 1) it.removeAt(0) else it[0] }
            if (prev == null) { out += r.copyNew(); continue }
            val t = if (used.add(prev.uid)) prev else prev.copyNew()
            out += t.copy(title = r.title, artist = r.artist, album = r.album.ifEmpty { t.album },
                duration = r.duration ?: t.duration, thumb = r.thumb ?: t.thumb)
        }
        val theirs = base.toHashSet().apply { remote.forEach { add(it.songId) } }
        val here = out.mapTo(HashSet()) { it.songId }
        var before: String? = null  // la anterior que sigue estando
        for (t in mine) {
            val id = t.songId
            if (id !in theirs) {
                out.add(if (before == null) 0 else out.indexOfLast { it.songId == before } + 1, t)
                here += id
            }
            if (id in here) before = id
        }
        return out
    }
}
