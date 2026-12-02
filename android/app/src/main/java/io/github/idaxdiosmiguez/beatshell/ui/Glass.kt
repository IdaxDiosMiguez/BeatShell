package io.github.idaxdiosmiguez.beatshell.ui

import android.graphics.Bitmap
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.CornerBasedShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.isSpecified
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.allowHardware
import coil3.request.transformations
import coil3.size.Size
import coil3.transform.Transformation
import com.kyant.backdrop.Backdrop
import com.kyant.backdrop.backdrops.LayerBackdrop
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberCombinedBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.drawBackdrop
import com.kyant.backdrop.effects.blur
import com.kyant.backdrop.effects.lens
import com.kyant.backdrop.effects.vibrancy
import com.kyant.backdrop.highlight.Highlight
import com.kyant.backdrop.isRenderEffectSupported
import com.kyant.backdrop.shadow.Shadow

/**
 * Cristal al estilo «liquid glass» para Android: desenfoca, satura y refracta de verdad lo que hay
 * detrás (biblioteca Backdrop). Según el teléfono:
 *  - Android 13+: desenfoque + refracción en los bordes + brillo.
 *  - Android 12: desenfoque, sin refracción.
 *  - Android 7–11, o con «Reducir transparencia»: superficie opaca con el mismo borde y sombra.
 */

/** Lo que hay detrás del cristal en este punto de la interfaz. */
val LocalBackdrop = compositionLocalOf<Backdrop?> { null }

enum class GlassLevel(val blur: Dp, val lensHeight: Dp, val lensAmount: Dp) {
    /** Botones sueltos: casi transparentes, mucha refracción. */
    Button(6.dp, 12.dp, 24.dp),

    /** Barra de pestañas, minirreproductor, buscador. */
    Bar(14.dp, 18.dp, 36.dp),

    /** Hojas y avisos: más opacos para leer texto encima. */
    Sheet(26.dp, 20.dp, 32.dp),
}

@Composable
fun glassEnabled(): Boolean = isRenderEffectSupported() && !LocalReduceGlass.current

/** Marca esto como «lo que se ve a través del cristal». */
@Composable
fun Modifier.backdropSource(backdrop: LayerBackdrop): Modifier =
    if (glassEnabled()) this.layerBackdrop(backdrop) else this

@Composable
fun Modifier.glass(
    shape: CornerBasedShape,
    level: GlassLevel = GlassLevel.Bar,
    tint: Color = Color.Unspecified,
): Modifier {
    val c = LocalBs.current
    val backdrop = LocalBackdrop.current
    if (backdrop == null || !glassEnabled()) {
        return this.shadow(if (level == GlassLevel.Button) 3.dp else 10.dp, shape, clip = false)
            .clip(shape)
            .background(if (tint.isSpecified) tint else c.solid)
            .border(1.dp, c.hairline, shape)
    }
    val shadow = remember(c.dark, level) {
        Shadow(radius = if (level == GlassLevel.Button) 12.dp else 24.dp, color = Color.Black.copy(alpha = if (c.dark) 0.28f else 0.12f))
    }
    val highlight = remember(c.dark) { Highlight.Default.copy(alpha = if (c.dark) 0.75f else 1f) }
    return this.drawBackdrop(
        backdrop = backdrop,
        shape = { shape },
        effects = {
            vibrancy()
            blur(level.blur.toPx())
            lens(level.lensHeight.toPx(), level.lensAmount.toPx())
        },
        highlight = { highlight },
        shadow = { shadow },
        onDrawSurface = {
            if (tint.isSpecified) {
                drawRect(tint, blendMode = BlendMode.Hue)
                drawRect(tint.copy(alpha = 0.82f))
            } else {
                drawRect(if (level == GlassLevel.Sheet) c.glassStrong else c.glass)
            }
        },
    )
}

/** Cristal «barato» para tarjetas dentro de listas: translúcido y con borde, sin desenfocar nada. */
@Composable
fun Modifier.frost(shape: CornerBasedShape): Modifier {
    val c = LocalBs.current
    return this.clip(shape).background(c.frost).border(1.dp, c.hairline, shape)
}

/** Pulsación elástica: el cristal se hunde un poco bajo el dedo. */
@Composable
fun Modifier.pressable(
    onClick: () -> Unit,
    label: String? = null,
    role: Role? = Role.Button,
    shape: CornerBasedShape = CircleShape,
    level: GlassLevel? = GlassLevel.Button,
    tint: Color = Color.Unspecified,
): Modifier {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val scale by animateFloatAsState(if (pressed) 0.93f else 1f, spring(dampingRatio = 0.45f, stiffness = 500f), label = "press")
    return this
        .graphicsLayer { scaleX = scale; scaleY = scale }
        .then(if (level != null) Modifier.glass(shape, level, tint) else Modifier.clip(shape))
        .clickable(source, ripple(), onClickLabel = label, role = role, onClick = onClick)
}

@Composable
fun GlassIconButton(
    icon: ImageVector, label: String, modifier: Modifier = Modifier, size: Dp = 48.dp,
    iconSize: Dp = 24.dp, iconTint: Color = LocalBs.current.text, onClick: () -> Unit,
) {
    Box(modifier.size(size).pressable(onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = iconTint, modifier = Modifier.size(iconSize))
    }
}

@Composable
fun PillButton(
    text: String, modifier: Modifier = Modifier, primary: Boolean = false, icon: ImageVector? = null, onClick: () -> Unit,
) {
    val c = LocalBs.current
    val fg = if (primary) c.accentText else c.text
    val shape = RoundedCornerShape(50)
    Row(
        modifier.heightIn(min = 48.dp)
            // En las listas no hay cristal de verdad: el contenido no puede refractarse a sí mismo.
            .pressable(onClick, shape = shape, level = null)
            .then(if (primary) Modifier.background(c.accent) else Modifier.frost(shape))
            .padding(horizontal = 20.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = androidx.compose.foundation.layout.Arrangement.Center,
    ) {
        if (icon != null) {
            Icon(icon, null, tint = fg, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(8.dp))
        }
        Text(text, color = fg, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1)
    }
}

// ====================================================================== fondo
/**
 * Fondo de la app: la portada de lo que suena, muy desenfocada, que es lo que da color al cristal.
 * Sin nada sonando, las luces de la paleta.
 */
@Composable
fun Ambient(cover: String?, modifier: Modifier = Modifier, vivid: Boolean = false) {
    val c = LocalBs.current
    Box(modifier.fillMaxSize().background(c.bg)) {
        Lights(c, if (c.dark) 0.34f else 0.3f)
        Crossfade(cover, animationSpec = tween(900), label = "ambient") { url ->
            if (url != null) BlurredCover(url, Modifier.fillMaxSize(), alpha = if (vivid) 0.9f else 0.62f)
        }
        // Sobre la portada, otra vez las luces: la paleta elegida se nota también con música puesta.
        if (cover != null) Lights(c, if (vivid) 0.14f else 0.2f)
        // Velo para que el texto se lea sobre cualquier portada.
        val veil = if (c.dark) (if (vivid) 0.26f to 0.62f else 0.42f to 0.70f) else (if (vivid) 0.42f to 0.66f else 0.55f to 0.74f)
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(
            listOf(c.bg.copy(alpha = veil.first), c.bg.copy(alpha = veil.second)))))
    }
}

@Composable
private fun Lights(c: BsColors, alpha: Float) {
    Canvas(Modifier.fillMaxSize()) {
        val r = size.maxDimension * 0.55f
        val spots = listOf(Offset(size.width * 0.1f, size.height * 0.08f), Offset(size.width * 0.95f, size.height * 0.62f), Offset(size.width * 0.15f, size.height * 0.98f))
        c.lights.zip(spots).forEach { (color, at) ->
            drawCircle(Brush.radialGradient(listOf(color.copy(alpha = alpha), Color.Transparent), at, r), r, at)
        }
    }
}

/** Portada desenfocada en la propia imagen (una vez): vale en cualquier Android y no cuesta por fotograma. */
@Composable
fun BlurredCover(url: String, modifier: Modifier = Modifier, alpha: Float = 1f) {
    val context = LocalContext.current
    AsyncImage(
        model = remember(url) {
            ImageRequest.Builder(context).data(url).size(Size(SoftBlur.SIDE, SoftBlur.SIDE))
                .allowHardware(false).transformations(SoftBlur).build()
        },
        contentDescription = null, contentScale = ContentScale.Crop, alpha = alpha, modifier = modifier,
    )
}

/** Tres pasadas de desenfoque de caja (≈ gaussiano) sobre la imagen reducida. */
object SoftBlur : Transformation() {
    const val SIDE = 96
    private const val RADIUS = 11
    override val cacheKey = "beatshell-soft-blur-$SIDE-$RADIUS"

    override suspend fun transform(input: Bitmap, size: Size): Bitmap {
        val small = Bitmap.createScaledBitmap(input, SIDE, SIDE, true).let {
            if (it.config == Bitmap.Config.ARGB_8888) it else it.copy(Bitmap.Config.ARGB_8888, false)
        }
        var px = IntArray(SIDE * SIDE)
        small.getPixels(px, 0, SIDE, 0, 0, SIDE, SIDE)
        repeat(3) { px = boxBlur(boxBlur(px, SIDE, RADIUS), SIDE, RADIUS) }
        return Bitmap.createBitmap(px, SIDE, SIDE, Bitmap.Config.ARGB_8888)
    }

    /** Desenfoque horizontal de una imagen cuadrada que devuelve traspuesta: dos pasadas = las dos direcciones. */
    internal fun boxBlur(src: IntArray, n: Int, radius: Int): IntArray {
        val out = IntArray(src.size)
        val div = radius * 2 + 1
        for (y in 0 until n) {
            var r = 0; var g = 0; var b = 0
            fun at(x: Int) = src[y * n + x.coerceIn(0, n - 1)]
            for (x in -radius..radius) at(x).let { r += it shr 16 and 255; g += it shr 8 and 255; b += it and 255 }
            for (x in 0 until n) {
                out[x * n + y] = (255 shl 24) or ((r / div) shl 16) or ((g / div) shl 8) or (b / div)
                val gone = at(x - radius); val come = at(x + radius + 1)
                r += (come shr 16 and 255) - (gone shr 16 and 255)
                g += (come shr 8 and 255) - (gone shr 8 and 255)
                b += (come and 255) - (gone and 255)
            }
        }
        return out
    }
}

// ====================================================================== pantalla con cristal flotante
/**
 * Una pantalla cuyo contenido se desliza por debajo de sus botones de cristal ([chrome]): lo que
 * ven los botones a través es el fondo de la app más el propio contenido.
 */
@Composable
fun GlassScreen(chrome: @Composable BoxScope.() -> Unit, content: @Composable () -> Unit) {
    val c = LocalBs.current
    val behind = LocalBackdrop.current
    val own = rememberLayerBackdrop()
    val seen = if (behind != null) rememberCombinedBackdrop(behind, own) else own
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Box(Modifier.fillMaxSize()) {
        Box(Modifier.fillMaxSize().backdropSource(own)) { content() }
        // El texto que pasa bajo la barra de estado se funde con el fondo.
        Box(Modifier.fillMaxWidth().height(top + 20.dp).background(
            Brush.verticalGradient(0f to c.bg.copy(alpha = 0.85f), 0.55f to c.bg.copy(alpha = 0.55f), 1f to Color.Transparent)))
        CompositionLocalProvider(LocalBackdrop provides seen) { chrome() }
    }
}
