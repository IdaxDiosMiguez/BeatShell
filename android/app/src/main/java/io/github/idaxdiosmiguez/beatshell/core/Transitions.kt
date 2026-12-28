package io.github.idaxdiosmiguez.beatshell.core

import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.round
import kotlin.math.sin

/** Cómo suena una transición. Lo mismo que `STYLES` en `src/BeatShell/transitions.py`. */
enum class MixStyle(val id: String, val label: String, val hint: String) {
    SMOOTH("smooth", "Suave", "Una baja mientras la otra sube"),
    BLEND("blend", "Mezcla", "Suenan las dos juntas antes de soltar la primera"),
    BASS("bass", "Graves", "Se solapan y en el cambio se intercambian los bajos, como en una cabina"),
    FILTER("filter", "Filtro", "La que sale se queda sin cuerpo hasta desaparecer"),
    RISE("rise", "Subida", "La que entra suena apagada y se va abriendo"),
    ECHO("echo", "Eco", "La que sale se corta y queda repitiéndose mientras entra la otra"),
    CUT("cut", "Corte", "Sin solaparse: de una a otra de golpe");

    companion object {
        fun of(id: String?) = entries.firstOrNull { it.id == id } ?: SMOOTH
    }
}

/** Mandos de un «plato» en un instante de la mezcla. */
data class Deck(
    val gain: Double = 1.0,
    /** Nivel de los graves (por debajo de [Mix.LOW_HZ]). */
    val low: Double = 1.0,
    /** Quita lo que hay por debajo de esta frecuencia… */
    val hp: Double = Mix.HP_OFF,
    /** …y por encima de esta. */
    val lp: Double = Mix.LP_OFF,
    /** Nivel de las repeticiones. */
    val echo: Double = 0.0,
)

/**
 * Transición a medida entre dos canciones de una playlist. Copia de `Transition` en
 * `src/BeatShell/transitions.py`: mismo JSON y mismas cuentas (una prueba las compara).
 */
data class Transition(
    /** [songId] de la que sale y de la que entra. */
    val a: String,
    val b: String,
    val style: MixStyle = MixStyle.SMOOTH,
    /** Segundos que se solapan. */
    val seconds: Double = 8.0,
    /** Segundo de la que sale en que empieza la mezcla (null: al final). */
    val out: Double? = null,
    /** Segundo de la que entra por el que empieza. */
    val start: Double = 0.0,
    /** En qué punto de la mezcla (0..1) manda ya la nueva. */
    val swap: Double = 0.5,
    /** A qué velocidad suena la que sale durante la mezcla, para igualar el ritmo. */
    val rate: Double = 1.0,
    /** Segundos por golpe (para el eco); 0 si no se sabe. */
    val beat: Double = 0.0,
    /** La mezcla va cuadrada con los golpes de las dos. */
    val sync: Boolean = false,
) {
    val length: Double get() = if (style == MixStyle.CUT) Mix.CUT_SECONDS else seconds

    /** (segundo de la que sale en que empieza, segundos que dura) con su duración real. */
    fun window(duration: Double): Pair<Double, Double> {
        val at = (out ?: (duration - length * rate)).coerceAtMost(duration - Mix.CUT_SECONDS).coerceAtLeast(0.0)
        return at to minOf(length, (duration - at) / rate).coerceAtLeast(Mix.CUT_SECONDS)
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("from", a); put("to", b); put("style", style.id)
        put("seconds", seconds.round(3)); put("in", start.round(3)); put("swap", swap.round(3))
        put("rate", rate.round(5)); put("beat", beat.round(5))
        if (sync) put("sync", true)
        out?.let { put("out", it.round(3)) }
    }

    companion object {
        /** Lee una guardada o compartida por otra persona: lo que no cuadre se corrige o se descarta. */
        fun fromJson(o: JSONObject?): Transition? {
            val from = o?.opt("from") as? String
            val to = o?.opt("to") as? String
            if (o == null || from.isNullOrEmpty() || to.isNullOrEmpty()) return null
            fun num(k: String, default: Double, lo: Double, hi: Double) =
                o.optDouble(k, default).let { if (it.isFinite()) it.coerceIn(lo, hi) else default }
            return Transition(from, to, MixStyle.of(o.opt("style") as? String),
                seconds = num("seconds", 8.0, Mix.SECONDS.start, Mix.SECONDS.endInclusive),
                out = if (o.isNull("out")) null else num("out", 0.0, 0.0, 36_000.0),
                start = num("in", 0.0, 0.0, 36_000.0),
                swap = num("swap", 0.5, Mix.SWAP.start, Mix.SWAP.endInclusive),
                rate = num("rate", 1.0, Mix.RATE.start, Mix.RATE.endInclusive),
                beat = num("beat", 0.0, 0.0, 2.0),
                sync = o.opt("sync") == true)
        }

        fun listFromJson(a: JSONArray?): List<Transition> =
            if (a == null) emptyList()
            else (0 until a.length()).mapNotNull { fromJson(a.optJSONObject(it)) }.associateBy { it.a to it.b }.values.toList()
    }
}

private fun Double.round(digits: Int): Double = 10.0.pow(digits).let { round(this * it) / it }

/** Identidad de la canción que no cambia al descargarla ni al pasarla a otro equipo. */
val Track.songId: String
    get() = when {
        spotifyUri != null -> "s:" + spotifyUri.substringAfterLast(':')
        source == YOUTUBE && videoId != null -> "y:$videoId"
        else -> "t:" + "$artist|$title".lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
    }

fun List<Transition>.between(a: Track, b: Track): Transition? {
    if (isEmpty()) return null
    val ka = a.songId
    val kb = b.songId
    return firstOrNull { it.a == ka && it.b == kb }
}

object Mix {
    const val HP_OFF = 20.0
    const val LP_OFF = 20_000.0
    const val LOW_HZ = 180.0
    const val ECHO_FEEDBACK = 0.58
    /** Separación del eco si no se sabe el ritmo: queda bien con casi todo. */
    const val ECHO_SECONDS = 0.375
    const val CUT_SECONDS = 0.06
    val SECONDS = 1.0..30.0
    val SWAP = 0.15..0.85
    val RATE = 0.92..1.08

    private fun ramp(x: Double, a: Double, b: Double) = if (b <= a) (if (x >= b) 1.0 else 0.0) else ((x - a) / (b - a)).coerceIn(0.0, 1.0)
    private fun up(u: Double) = sin(u * PI / 2)  // igual potencia: la suma suena siempre igual de fuerte
    private fun down(u: Double) = if (u < 1) cos(u * PI / 2) else 0.0

    /** Los dos platos en el punto [at] (0..1) de la mezcla: (la que sale, la que entra). */
    fun automation(style: MixStyle, at: Double, swap: Double = 0.5): Pair<Deck, Deck> {
        val x = at.coerceIn(0.0, 1.0)
        val s = swap.coerceIn(SWAP)
        val change = ramp(x, s - 0.05, s + 0.05)
        return when (style) {
            MixStyle.BLEND -> Deck(down(ramp(x, s, 1.0))) to Deck(up(ramp(x, 0.0, s)))
            MixStyle.BASS -> Deck(down(ramp(x, s, 1.0)), low = 1 - change) to Deck(up(ramp(x, 0.0, s * 0.6)), low = change)
            MixStyle.FILTER -> Deck(down(ramp(x, 0.6, 1.0)), hp = HP_OFF * (5000 / HP_OFF).pow(ramp(x, 0.0, 0.9))) to
                Deck(up(ramp(x, 0.0, s)), low = change)
            MixStyle.RISE -> Deck(down(ramp(x, s, 1.0)), low = 1 - change) to
                Deck(up(ramp(x, 0.0, 0.25)), lp = 300 * (LP_OFF / 300).pow(ramp(x, 0.0, s)))
            MixStyle.ECHO -> Deck(1 - ramp(x, s - 0.02, s), echo = ramp(x, s - 0.02, s) * down(ramp(x, 0.75, 1.0))) to
                Deck(up(ramp(x, s - 0.1, s)))
            MixStyle.CUT -> Deck(down(x)) to Deck(up(x))
            MixStyle.SMOOTH -> x.pow(ln(0.5) / ln(s)).let { Deck(down(it)) to Deck(up(it)) }  // el cruce cae justo en `swap`
        }
    }

    // ------------------------------------------------------------------ ritmo
    /**
     * A qué velocidad hay que poner la que sale (un golpe cada [a] segundos) para que cuadre con la que
     * entra. Vale ir a la mitad o al doble. 0 si los ritmos están demasiado lejos: forzarlo sonaría mal.
     */
    fun matchRate(a: Double, b: Double): Double {
        if (a <= 0 || b <= 0) return 0.0
        val r = listOf(0.5, 1.0, 2.0).map { a / (b * it) }.minBy { abs(ln(it)) }
        return if (r in RATE) r else 0.0
    }

    /** Lleva las dos puntas de la mezcla a un golpe y calcula el tempo. */
    fun fit(t: Transition, wa: Rhythm, wb: Rhythm): Transition {
        val at = t.window(wa.duration).first
        val a = wa.beat(at)
        val b = wb.beat(t.start)
        val rate = if (t.sync) matchRate(a.period, b.period) else 0.0
        if (rate == 0.0) return t.copy(rate = 1.0, beat = a.period, sync = false)
        val start = b.snap(t.start)
        return t.copy(out = a.snap(at).coerceAtLeast(0.0), start = if (start >= 0) start else start + b.period, rate = rate, beat = a.period)
    }

    /** Una transición que suele quedar bien: con los ritmos cuadrados si se puede y, si no, un fundido suave. */
    fun auto(a: Track, b: Track, wa: Rhythm, wb: Rhythm): Transition {
        val base = Transition(a.songId, b.songId, start = wb.first)
        val beat = wb.beat(wb.first + 8).period
        if (matchRate(wa.beat(wa.last - 12).period, beat) != 0.0) {
            val seconds = listOf(8, 16, 32).map { it * beat }.minBy { abs(it - 8) }
            var t = fit(base.copy(style = MixStyle.BASS, seconds = seconds, out = (wa.last - seconds).coerceAtLeast(0.0), sync = true), wa, wb)
            if (t.sync) {
                while (t.out!! + t.seconds * t.rate > wa.last + 0.1 && t.out!! > t.beat) t = t.copy(out = t.out!! - t.beat)
                return t
            }
        }
        return base.copy(seconds = 6.0, out = (wa.last - 6).coerceAtLeast(0.0))
    }
}

/** Una playlist con sus transiciones en un archivo para mandar a otra persona (o leída de uno). */
data class SharedPlaylist(
    val name: String, val tracks: List<Track>, val transitions: List<Transition>,
    val sourceUrl: String? = null, val kind: String = KIND_PLAYLIST, val artist: String = "", val thumb: String? = null,
) {
    /** Sin rutas de este teléfono ni nada que no haga falta para volver a montarla. */
    fun toJson(): JSONObject {
        val ids = tracks.map { it.songId }.toSet()
        return JSONObject().apply {
            put("beatshell", "playlist"); put("version", 1)
            put("playlist", JSONObject().apply {
                put("name", name)
                if (kind != KIND_PLAYLIST) put("kind", kind)
                sourceUrl?.let { put("source_url", it) }
                if (artist.isNotEmpty()) put("artist", artist)
                web(thumb)?.let { put("thumb", it) }
                put("tracks", JSONArray().apply {
                    tracks.forEach { t -> put(t.copy(path = null, thumb = web(t.thumb), mix = null).toJson().apply { remove("uid") }) }
                })
                put("transitions", JSONArray().apply { transitions.filter { it.a in ids && it.b in ids }.forEach { put(it.toJson()) } })
            })
        }
    }

    companion object {
        const val EXT = ".beatshell.json"

        fun of(p: Playlist) = SharedPlaylist(p.name, p.tracks, p.transitions, p.sourceUrl.takeUnless { p.liked }, p.kind, p.artist, p.thumb)

        private fun web(s: String?): String? = s?.takeIf { it.startsWith("https://") || it.startsWith("http://") }

        fun isShared(o: JSONObject?): Boolean = o?.opt("beatshell") == "playlist" && o.opt("playlist") is JSONObject

        /** No se fía de nada: el archivo lo ha hecho otra persona. */
        fun fromJson(o: JSONObject): SharedPlaylist {
            if (!isShared(o)) throw BeatShellError("No es una playlist compartida de BeatShell")
            val p = o.getJSONObject("playlist")
            fun JSONObject.text(k: String) = (opt(k) as? String)?.trim()?.take(500).orEmpty()
            val raw = p.optJSONArray("tracks") ?: JSONArray()
            val tracks = (0 until raw.length()).mapNotNull { raw.optJSONObject(it) }.filter { it.text("title").isNotEmpty() }.map { t ->
                Track(
                    title = t.text("title"), artist = t.text("artist"), album = t.text("album"),
                    duration = t.optDouble("duration").takeIf { it.isFinite() && it > 0 },
                    source = t.text("source").takeIf { it in setOf(YOUTUBE, SPOTIFY, LOCAL) } ?: YOUTUBE,
                    url = web(t.text("url"))?.takeIf { youtubeId(it) != null },
                    spotifyUri = t.text("spotify_uri").takeIf { it.startsWith("spotify:track:") },
                    thumb = web(t.text("thumb")),
                )
            }
            if (tracks.isEmpty()) throw BeatShellError("Esa playlist no tiene canciones")
            return SharedPlaylist(p.text("name").ifEmpty { "Playlist" }, tracks, Transition.listFromJson(p.optJSONArray("transitions")),
                web(p.text("source_url")), if (p.text("kind") == KIND_ALBUM) KIND_ALBUM else KIND_PLAYLIST, p.text("artist"), web(p.text("thumb")))
        }
    }
}
