package io.github.idaxdiosmiguez.beatshell.core

import org.json.JSONArray
import org.json.JSONObject

/** Bandas, ajustes y textos del ecualizador: los mismos que `src/BeatShell/eq.py`. */
object Eq {
    val BANDS = intArrayOf(31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
    val LABELS = listOf("31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k")
    const val RANGE_DB = 12f
    const val FLAT = "Plano"
    const val CUSTOM = "Personalizado"

    data class Preset(val name: String, val hint: String, val gains: List<Float>)

    private fun p(name: String, hint: String, vararg g: Int) = Preset(name, hint, g.map { it.toFloat() })

    val PRESETS = listOf(
        p(FLAT, "Sin cambios: el sonido tal cual", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        p("Graves+", "Más pegada en los bajos", 6, 5, 4, 2, 0, 0, 0, 0, 0, 0),
        p("Agudos+", "Más brillo y detalle", 0, 0, 0, 0, 0, 1, 2, 4, 5, 6),
        p("Rock", "Bajos y agudos marcados, medios recogidos", 5, 4, 3, 1, -1, -1, 1, 3, 4, 5),
        p("Pop", "Medios presentes, voces delante", -1, 1, 3, 4, 3, 0, -1, -1, 1, 2),
        p("Electrónica", "Sub-bajos profundos y agudos brillantes", 6, 5, 2, 0, -2, 0, 1, 3, 4, 5),
        p("Hip-hop", "Bajos gordos, voces claras", 6, 5, 3, 1, -1, -1, 1, 1, 2, 3),
        p("Reggaetón", "Mucho bajo para el dembow", 6, 6, 3, 0, -1, 0, 1, 2, 3, 3),
        p("Jazz", "Cálido y natural", 3, 2, 1, 2, -1, -1, 0, 1, 2, 3),
        p("Clásica", "Amplio, con aire en los agudos", 4, 3, 2, 1, -1, -1, 0, 2, 3, 4),
        p("Acústica", "Guitarras y voces con cuerpo", 3, 3, 2, 1, 1, 1, 2, 3, 2, 1),
        p("Voces", "Para podcasts y canciones habladas", -2, -2, -1, 1, 3, 4, 4, 3, 1, 0),
        p("Noche", "Compensa graves y agudos a volumen bajo", 5, 4, 2, 0, 0, 0, 0, 1, 3, 4),
    )

    fun preset(name: String): Preset? = PRESETS.firstOrNull { it.name == name }
}

/** Ajustes de sonido: ecualizador y modo DJ. */
data class SoundSettings(
    val preset: String = Eq.FLAT,
    /** Ganancias del ajuste «Personalizado», en dB. */
    val custom: List<Float> = List(Eq.BANDS.size) { 0f },
    val dj: Boolean = false,
    /** Segundos de fundido entre canciones en modo DJ. */
    val crossfade: Int = 8,
    /** Transiciones a medida en las playlists, aunque el modo DJ esté apagado. */
    val customFades: Boolean = false,
) {
    val gains: List<Float> get() = if (preset == Eq.CUSTOM) custom else (Eq.preset(preset) ?: Eq.PRESETS[0]).gains
    val eqOn: Boolean get() = gains.any { it != 0f }

    /** Mueve una banda: parte de lo que esté sonando y pasa a «Personalizado». */
    fun withBand(band: Int, db: Float): SoundSettings =
        copy(preset = Eq.CUSTOM, custom = gains.mapIndexed { i, g -> if (i == band) db.coerceIn(-Eq.RANGE_DB, Eq.RANGE_DB) else g })

    fun toJson(): String = JSONObject().apply {
        put("preset", preset); put("custom", JSONArray(custom.map { it.toDouble() })); put("dj", dj); put("crossfade", crossfade)
        put("custom_fades", customFades)
    }.toString()

    companion object {
        val CROSSFADE_RANGE = 2..12

        /** Lee lo guardado saneándolo: un valor raro no puede dejar la app sin sonido. */
        fun fromJson(text: String?): SoundSettings = runCatching {
            val o = JSONObject(text!!)
            val a = o.optJSONArray("custom")
            SoundSettings(
                preset = o.optString("preset").takeIf { it == Eq.CUSTOM || Eq.preset(it) != null } ?: Eq.FLAT,
                custom = List(Eq.BANDS.size) { i ->
                    (a?.optDouble(i, 0.0)?.takeIf { it.isFinite() } ?: 0.0).toFloat().coerceIn(-Eq.RANGE_DB, Eq.RANGE_DB)
                },
                dj = o.optBoolean("dj"),
                crossfade = o.optInt("crossfade", 8).coerceIn(CROSSFADE_RANGE),
                customFades = o.optBoolean("custom_fades"),
            )
        }.getOrDefault(SoundSettings())
    }
}
