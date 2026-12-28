package io.github.idaxdiosmiguez.beatshell.ui

import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DEFAULT
import android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DISABLED
import android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import kotlin.math.floor

/**
 * Paletas de la app. Aquí, los colores de su icono; los de la interfaz están en Theme.kt. Cada una tiene un `activity-alias` en el manifiesto con su icono: el
 * lanzador muestra el que esté activado. Los mismos valores que android/tools/make_icons.py.
 */
enum class AppPalette(
    val id: String, val label: String, val prompt: Color, val pads: Color, val band: Color, val background: Color,
    /** Nombre del alias. El de por defecto se llama como la actividad de antes, para no perder los accesos directos. */
    private val alias: String,
) {
    GAMEBOY("gameboy", "Game Boy", Color(0xFF9BBC0F), Color(0xFFE0F8D0), Color(0xFFC4DC8C), Color(0xFF10260F), "MainActivity"),
    NEON("neon", "Neón", Color(0xFFFF4FD8), Color(0xFF5EE7FF), Color(0xFFFFFFFF), Color(0xFF1A1430), "IconNeon"),
    SUNSET("sunset", "Sunset", Color(0xFFFF8A3D), Color(0xFFFFE066), Color(0xFFFFF1E0), Color(0xFF2A1218), "IconSunset"),
    ICE("ice", "Ice", Color(0xFF5AB8FF), Color(0xFF7FF0D8), Color(0xFFE6F1FF), Color(0xFF0D1830), "IconIce"),
    MONO("mono", "Mono", Color(0xFFFFFFFF), Color(0xFF8E8E9B), Color(0xFFFFFFFF), Color(0xFF0E0E11), "IconMono"),
    LIGHT("light", "Claro", Color(0xFFC916A8), Color(0xFF0A9CC2), Color(0xFF2A2440), Color(0xFFF6F5FA), "IconLight");

    fun component(context: Context) = ComponentName(context.packageName, "io.github.idaxdiosmiguez.beatshell.ui.$alias")

    private fun enabled(context: Context) = when (context.packageManager.getComponentEnabledSetting(component(context))) {
        COMPONENT_ENABLED_STATE_DEFAULT -> this == DEFAULT
        COMPONENT_ENABLED_STATE_ENABLED -> true
        else -> false
    }

    companion object {
        val DEFAULT = GAMEBOY

        fun of(id: String?): AppPalette = entries.firstOrNull { it.id == id } ?: DEFAULT

        /** El icono que enseña ahora mismo el lanzador. */
        fun shown(context: Context): AppPalette = entries.firstOrNull { it.enabled(context) } ?: DEFAULT

        /** Cambia el icono del lanzador. Devuelve si había algo que cambiar. */
        fun apply(context: Context, palette: AppPalette): Boolean {
            if (entries.all { it.enabled(context) == (it == palette) }) return false
            // Primero el nuevo: así nunca se queda la app sin icono.
            for (p in listOf(palette) + (entries - palette)) {
                context.packageManager.setComponentEnabledSetting(
                    p.component(context),
                    if (p == palette) COMPONENT_ENABLED_STATE_ENABLED else COMPONENT_ENABLED_STATE_DISABLED,
                    PackageManager.DONT_KILL_APP,
                )
            }
            return true
        }
    }
}

/** La paleta elegida. */
val LocalPalette = compositionLocalOf { AppPalette.DEFAULT }

/** Terminal con cascos. P: prompt · C: almohadillas · W: diadema. */
private val ART = """
......WWWWWWWW......
....WWWWWWWWWWWW....
...WWW........WWW...
..WWW..........WWW..
..WW............WW..
.CCC............CCC.
CCCC.PP.........CCCC
CCCC.PPPP.......CCCC
CCCC...PPPP.....CCCC
CCCC.....PP.....CCCC
CCCC...PPPP.....CCCC
CCCC.PPPP.......CCCC
CCCC.PP..PPPPPP.CCCC
.CCC.....PPPPPP.CCC.
""".trim().lines()

private data class Run(val x: Int, val y: Int, val length: Int, val key: Char)

private val RUNS = ART.flatMapIndexed { y, row ->
    Regex("P+|C+|W+").findAll(row).map { Run(it.range.first, y, it.value.length, it.value[0]) }.toList()
}

/** El icono de la app, con su fondo. */
@Composable
fun LogoMark(modifier: Modifier = Modifier, palette: AppPalette = LocalPalette.current) {
    Canvas(modifier) {
        drawRect(palette.background)
        // Píxeles de tamaño entero para que no se vean costuras ni bordes borrosos.
        val cell = floor(size.minDimension / 28f).coerceAtLeast(1f)
        val o = Offset(floor((size.width - ART[0].length * cell) / 2), floor((size.height - ART.size * cell) / 2))
        for (r in RUNS) {
            val color = when (r.key) { 'P' -> palette.prompt; 'C' -> palette.pads; else -> palette.band }
            drawRect(color, o + Offset(r.x * cell, r.y * cell), Size(r.length * cell, cell))
        }
    }
}
