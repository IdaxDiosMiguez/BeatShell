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

/** Mismos colores que la versión de escritorio (desktop/beatshell_desktop/style.py) más los del cristal. */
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
    val error: Color,
    /** Tinte del cristal: barras, botones y hojas. */
    val glass: Color,
    val glassStrong: Color,
    /** El mismo cristal sin transparencia (Android 11 o anterior, o «Reducir transparencia»). */
    val solid: Color,
    /** Tarjetas y filas dentro del contenido: translúcidas, sin desenfoque (baratas al desplazar). */
    val frost: Color,
    val hairline: Color,
)

val DarkColors = BsColors(
    dark = true, bg = Color(0xFF0B0B10), hover = Color(0xFF1A1A21), text = Color(0xFFF5F5F8),
    muted = Color(0xFFB4B4C0), faint = Color(0xFF8E8E9B), accent = Color(0xFFFF4FD8),
    accentText = Color(0xFF16060F), error = Color(0xFFFF7A92),
    glass = Color(0xFF15151D).copy(alpha = 0.42f), glassStrong = Color(0xFF15151D).copy(alpha = 0.72f),
    solid = Color(0xFF1E1E27), frost = Color.White.copy(alpha = 0.07f), hairline = Color.White.copy(alpha = 0.12f),
)

val LightColors = BsColors(
    dark = false, bg = Color(0xFFF6F5FA), hover = Color(0xFFE9E8F0), text = Color(0xFF131318),
    muted = Color(0xFF55555F), faint = Color(0xFF6E6E7A), accent = Color(0xFFC916A8),
    accentText = Color(0xFFFFFFFF), error = Color(0xFFC62347),
    glass = Color.White.copy(alpha = 0.46f), glassStrong = Color.White.copy(alpha = 0.76f),
    solid = Color(0xFFFFFFFF), frost = Color.White.copy(alpha = 0.55f), hairline = Color.Black.copy(alpha = 0.07f),
)

val Cyan = Color(0xFF5EE7FF)

val LocalBs = staticCompositionLocalOf { DarkColors }

/** Superficies opacas en vez de cristal (Ajustes → Reducir transparencia). */
val LocalReduceGlass = staticCompositionLocalOf { false }

@Composable
fun BeatShellTheme(reduceGlass: Boolean = false, content: @Composable () -> Unit) {
    val c = if (isSystemInDarkTheme()) DarkColors else LightColors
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
    CompositionLocalProvider(LocalBs provides c, LocalReduceGlass provides reduceGlass, LocalContentColor provides c.text) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
