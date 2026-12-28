package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp

/** Colores de la interfaz. Salen de la paleta elegida y de si el teléfono está en claro u oscuro. */
@Immutable
data class BsColors(
    val dark: Boolean,
    val bg: Color,
    val hover: Color,
    val text: Color,
    val muted: Color,
    val faint: Color,
    val accent: Color,
    val accentText: Color,
    /** El cristal sin transparencia (Android 11 o anterior, o «Reducir transparencia»). */
    val solid: Color,
    /** Luces del fondo, de arriba abajo. */
    val lights: List<Color>,
    /** Acento vivo para dibujar sobre una portada oscurecida, también en claro. */
    val onCover: Color,
) {
    val error: Color = if (dark) Color(0xFFFF7A92) else Color(0xFFC62347)

    /** Tinte del cristal: barras, botones y hojas. */
    val glass: Color = if (dark) lerp(bg, solid, 0.6f).copy(alpha = 0.42f) else lerp(bg, Color.White, 0.7f).copy(alpha = 0.46f)
    val glassStrong: Color = if (dark) lerp(bg, solid, 0.6f).copy(alpha = 0.72f) else lerp(bg, Color.White, 0.7f).copy(alpha = 0.76f)

    /** Tarjetas y filas dentro del contenido: translúcidas, sin desenfoque (baratas al desplazar). */
    val frost: Color = if (dark) text.copy(alpha = 0.07f) else Color.White.copy(alpha = 0.55f)
    val hairline: Color = text.copy(alpha = if (dark) 0.12f else 0.09f)
}

private fun dark(bg: Long, solid: Long, text: Long, muted: Long, faint: Long, accent: Long, accentText: Long, vararg lights: Long) =
    BsColors(true, Color(bg), Color(solid), Color(text), Color(muted), Color(faint), Color(accent), Color(accentText),
        Color(solid), lights.map { Color(it) }, Color(accent))

private fun light(bg: Long, hover: Long, text: Long, muted: Long, faint: Long, accent: Long, onCover: Long, vararg lights: Long) =
    BsColors(false, Color(bg), Color(hover), Color(text), Color(muted), Color(faint), Color(accent), Color.White,
        Color.White, lights.map { Color(it) }, Color(onCover))

/** Neón: los colores de siempre de BeatShell (desktop/beatshell_desktop/style.py). */
private val NeonDark = dark(0xFF0B0B10, 0xFF1E1E27, 0xFFF5F5F8, 0xFFB4B4C0, 0xFF8E8E9B, 0xFFFF4FD8, 0xFF16060F, 0xFFFF4FD8, 0xFF5EE7FF, 0xFF7A5CFF)
private val NeonLight = light(0xFFF6F5FA, 0xFFE9E8F0, 0xFF131318, 0xFF55555F, 0xFF6A6A76, 0xFFC916A8, 0xFFFF4FD8, 0xFFFF4FD8, 0xFF5EE7FF, 0xFF7A5CFF)

/** Las demás oscuras, del tema con el mismo nombre de la terminal (src/BeatShell/ui/app.py). */
fun colorsFor(palette: AppPalette, systemDark: Boolean): BsColors = when (palette) {
    AppPalette.GAMEBOY ->
        if (systemDark) dark(0xFF0A170A, 0xFF1B2F1B, 0xFFEBF7DC, 0xFFB7CCA2, 0xFF91A97E, 0xFF9BBC0F, 0xFF0D1A0D, 0xFF9BBC0F, 0xFFC4DC8C, 0xFF4C8A3C)
        else light(0xFFEDF5DF, 0xFFDCE8C8, 0xFF14240F, 0xFF42563A, 0xFF576A4D, 0xFF3D6711, 0xFF9BBC0F, 0xFF9BBC0F, 0xFFC4DC8C, 0xFF4C8A3C)
    AppPalette.NEON -> if (systemDark) NeonDark else NeonLight
    AppPalette.SUNSET ->
        if (systemDark) dark(0xFF160B0E, 0xFF2C191E, 0xFFFFF3E6, 0xFFDBC1B6, 0xFFB0948A, 0xFFFF8A3D, 0xFF241006, 0xFFFF8A3D, 0xFFFFE066, 0xFFFF4F6D)
        else light(0xFFFFF5EC, 0xFFF6E4D6, 0xFF2A1410, 0xFF694A3F, 0xFF7A5D52, 0xFFB0450A, 0xFFFF8A3D, 0xFFFF8A3D, 0xFFFFE066, 0xFFFF4F6D)
    AppPalette.ICE ->
        if (systemDark) dark(0xFF080E1C, 0xFF17223B, 0xFFEAF3FF, 0xFFB3C3DB, 0xFF899BB7, 0xFF5AB8FF, 0xFF04182B, 0xFF5AB8FF, 0xFF7FF0D8, 0xFFA78BFA)
        else light(0xFFEFF5FD, 0xFFDDE8F6, 0xFF0B1830, 0xFF43536D, 0xFF596983, 0xFF0B62B2, 0xFF5AB8FF, 0xFF5AB8FF, 0xFF7FF0D8, 0xFFA78BFA)
    AppPalette.MONO ->
        if (systemDark) dark(0xFF0B0B0D, 0xFF1F1F23, 0xFFF5F5F7, 0xFFB6B6BE, 0xFF8F8F98, 0xFFFFFFFF, 0xFF0B0B0D, 0xFF9A9AA6, 0xFF6C6C78, 0xFF83838F)
        else light(0xFFF6F6F7, 0xFFE8E8EA, 0xFF131316, 0xFF55555C, 0xFF6A6A72, 0xFF1B1B1F, 0xFFFFFFFF, 0xFFA5A5AF, 0xFFC5C5CD, 0xFF8E8E9B)
    AppPalette.LIGHT -> NeonLight  // «Claro» es clara siempre
}

val LocalBs = staticCompositionLocalOf { NeonDark }

/** Superficies opacas en vez de cristal (Ajustes → Reducir transparencia). */
val LocalReduceGlass = staticCompositionLocalOf { false }

@Composable
fun BeatShellTheme(palette: AppPalette = AppPalette.DEFAULT, reduceGlass: Boolean = false, content: @Composable () -> Unit) {
    val c = colorsFor(palette, isSystemInDarkTheme())
    val scheme = if (c.dark) {
        darkColorScheme(
            primary = c.accent, onPrimary = c.accentText, secondary = c.accent, onSecondary = c.accentText,
            background = c.bg, onBackground = c.text, surface = c.bg, onSurface = c.text,
            surfaceVariant = c.hover, onSurfaceVariant = c.muted, surfaceContainer = c.solid,
            surfaceContainerHigh = c.solid, surfaceContainerHighest = c.hover, surfaceContainerLow = c.solid,
            outline = c.faint, outlineVariant = c.hairline, error = c.error, inverseSurface = c.text,
            inverseOnSurface = c.bg,
        )
    } else {
        lightColorScheme(
            primary = c.accent, onPrimary = c.accentText, secondary = c.accent, onSecondary = c.accentText,
            background = c.bg, onBackground = c.text, surface = c.bg, onSurface = c.text,
            surfaceVariant = c.hover, onSurfaceVariant = c.muted, surfaceContainer = c.solid,
            surfaceContainerHigh = c.solid, surfaceContainerHighest = c.hover, surfaceContainerLow = c.solid,
            outline = c.faint, outlineVariant = c.hairline, error = c.error, inverseSurface = c.text,
            inverseOnSurface = c.bg,
        )
    }
    CompositionLocalProvider(LocalBs provides c, LocalPalette provides palette, LocalReduceGlass provides reduceGlass, LocalContentColor provides c.text) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
