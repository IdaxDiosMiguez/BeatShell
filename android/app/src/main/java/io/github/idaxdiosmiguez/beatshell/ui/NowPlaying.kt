package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Album
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Repeat
import androidx.compose.material.icons.rounded.RepeatOne
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material.icons.rounded.SkipPrevious
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.media3.common.Player
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.fmtTime
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.roundToInt

/** Cápsula de cristal sobre las pestañas con lo que suena. */
@Composable
fun MiniPlayer(ui: PlayerUi, player: PlayerController, onExpand: () -> Unit, modifier: Modifier = Modifier) {
    val c = LocalBs.current
    val t = ui.current ?: return
    val progress by player.progress.collectAsState()
    val shape = RoundedCornerShape(50)
    Box(modifier.fillMaxWidth().height(60.dp).pressable(onExpand, "Abrir el reproductor", shape = shape, level = GlassLevel.Bar)) {
        Row(Modifier.fillMaxSize().padding(start = 9.dp, end = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Cover(t.cover, Modifier.size(42.dp), radius = 21.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(t.title, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(t.displayArtist, color = c.muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            MiniButton(ui, player)
            Box(Modifier.size(48.dp).clip(CircleShape).clickable(role = Role.Button, onClick = player::next), contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.SkipNext, "Siguiente", tint = c.text, modifier = Modifier.size(28.dp))
            }
        }
        // Hilo de progreso en el borde inferior.
        Canvas(Modifier.align(Alignment.BottomCenter).padding(horizontal = 30.dp).fillMaxWidth().height(2.5.dp)) {
            val r = CornerRadius(size.height / 2)
            drawRoundRect(c.text.copy(alpha = 0.12f), cornerRadius = r)
            drawRoundRect(c.accent, size = Size(size.width * progress.fraction, size.height), cornerRadius = r)
        }
    }
}

@Composable
private fun MiniButton(ui: PlayerUi, player: PlayerController) {
    Box(Modifier.size(48.dp).clip(CircleShape).clickable(role = Role.Button, onClick = player::togglePlay), contentAlignment = Alignment.Center) {
        PlayGlyph(ui, 28, LocalBs.current.text)
    }
}

@Composable
private fun PlayGlyph(ui: PlayerUi, size: Int, tint: androidx.compose.ui.graphics.Color) {
    Box(contentAlignment = Alignment.Center) {
        if (ui.buffering) {
            CircularProgressIndicator(Modifier.size((size * 1.35f).dp), color = tint.copy(alpha = 0.7f), strokeWidth = 2.dp)
        }
        Icon(
            if (ui.isPlaying || ui.buffering) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
            contentDescription = if (ui.isPlaying || ui.buffering) "Pausa" else "Reproducir",
            tint = tint, modifier = Modifier.size((if (ui.buffering) size * 0.8f else size.toFloat()).dp),
        )
    }
}

/** Barra de progreso: se toca o se arrastra para buscar; engorda mientras se arrastra. */
@Composable
fun SeekBar(fraction: Float, label: String, onDrag: (Float?) -> Unit, name: String = "Posición de la canción", onSeek: (Float) -> Unit) {
    val c = LocalBs.current
    var width by remember { mutableFloatStateOf(1f) }
    var drag by remember { mutableStateOf<Float?>(null) }
    val seek by rememberUpdatedState(onSeek)
    val notify by rememberUpdatedState(onDrag)
    val thick by animateDpAsState(if (drag != null) 12.dp else 6.dp, spring(0.6f, 600f), label = "seek")
    val shown = drag ?: fraction
    fun frac(x: Float) = (x / width).coerceIn(0f, 1f)
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(40.dp)
            .semantics {
                contentDescription = name
                stateDescription = label
                progressBarRangeInfo = ProgressBarRangeInfo(shown, 0f..1f)
                setProgress { seek(it.coerceIn(0f, 1f)); true }
            }
            .pointerInput(Unit) { detectTapGestures { width = size.width.toFloat(); seek(frac(it.x)) } }
            .draggable(
                rememberDraggableState { d -> drag = ((drag ?: 0f) + d / width).coerceIn(0f, 1f); notify(drag) },
                Orientation.Horizontal, startDragImmediately = false,
                onDragStarted = { drag = frac(it.x); notify(drag) },
                onDragStopped = { drag?.let { v -> seek(v) }; drag = null; notify(null) },
            ),
    ) {
        width = size.width.coerceAtLeast(1f)
        val h = thick.toPx()
        val y = (size.height - h) / 2
        val r = CornerRadius(h / 2)
        drawRoundRect(c.text.copy(alpha = 0.18f), Offset(0f, y), Size(size.width, h), r)
        val w = size.width * shown
        if (w > 0f) drawRoundRect(if (drag != null) c.accent else c.text, Offset(0f, y), Size(w.coerceAtLeast(h), h), r)
    }
}

@Composable
fun FullPlayer(
    ui: PlayerUi, player: PlayerController, sound: SoundSettings, onCollapse: () -> Unit, onQueue: () -> Unit,
    onEqualizer: () -> Unit, onDj: () -> Unit, onLike: () -> Unit = {}, onMenu: () -> Unit,
) {
    val c = LocalBs.current
    val t = ui.current
    val scope = rememberCoroutineScope()
    val down = remember { Animatable(0f) }
    val behind = rememberLayerBackdrop()
    val corner = if (down.value > 0f) 36.dp else 0.dp
    Box(
        Modifier.fillMaxSize()
            .offset { IntOffset(0, down.value.roundToInt()) }
            .clip(RoundedCornerShape(topStart = corner, topEnd = corner))
            .semantics { paneTitle = "Reproductor" }
            .pointerInput(Unit) { detectTapGestures { } }  // lo de debajo no recibe toques
            .draggable(  // arrastrar hacia abajo lo cierra
                rememberDraggableState { d -> scope.launch { down.snapTo((down.value + d).coerceAtLeast(0f)) } },
                Orientation.Vertical,
                onDragStopped = { v -> if (down.value > 380f || v > 1800f) onCollapse() else down.animateTo(0f, spring(0.8f)) },
            ),
    ) {
        Ambient(t?.cover, Modifier.backdropSource(behind), vivid = true)
        CompositionLocalProvider(LocalBackdrop provides behind) {
            BoxWithConstraints(Modifier.fillMaxSize().safeDrawingPadding()) {
                // En horizontal (o con poca altura) la portada va al lado de los controles.
                if (maxWidth > maxHeight && maxHeight < 560.dp) {
                    Row(Modifier.fillMaxSize().padding(horizontal = 24.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Artwork(ui, player, Modifier.weight(0.8f).fillMaxHeight())
                        Spacer(Modifier.width(28.dp))
                        Column(Modifier.weight(1.2f).fillMaxHeight(), verticalArrangement = Arrangement.Center) {
                            PlayerTop(ui, onCollapse, onMenu)
                            Spacer(Modifier.weight(1f))
                            Controls(ui, player, sound, onQueue, onEqualizer, onDj, onLike, compact = true)
                        }
                    }
                } else {
                    Column(Modifier.fillMaxSize().padding(horizontal = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Spacer(Modifier.height(6.dp))
                        PlayerTop(ui, onCollapse, onMenu)
                        Artwork(ui, player, Modifier.weight(1f).fillMaxWidth())
                        Column(Modifier.widthIn(max = 480.dp)) { Controls(ui, player, sound, onQueue, onEqualizer, onDj, onLike, compact = this@BoxWithConstraints.maxHeight < 620.dp) }
                    }
                }
            }
        }
    }
}

@Composable
private fun PlayerTop(ui: PlayerUi, onCollapse: () -> Unit, onMenu: () -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        GlassIconButton(Icons.Rounded.KeyboardArrowDown, "Cerrar", iconSize = 28.dp, onClick = onCollapse)
        Text(
            if (ui.queue.size > 1 && ui.currentIndex >= 0) "${ui.currentIndex + 1} de ${ui.queue.size}" else "",
            color = c.muted, fontSize = 13.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f), textAlign = TextAlign.Center,
        )
        GlassIconButton(Icons.Rounded.MoreVert, "Opciones de la canción", onClick = onMenu)
    }
}

/** La portada: respira con la reproducción y se desliza a los lados para cambiar de canción. */
@Composable
private fun Artwork(ui: PlayerUi, player: PlayerController, modifier: Modifier) {
    val t = ui.current
    val scope = rememberCoroutineScope()
    val x = remember { Animatable(0f) }
    val scale by animateFloatAsState(if (ui.isPlaying || ui.buffering) 1f else 0.86f, spring(0.55f, 220f), label = "art")
    val latest by rememberUpdatedState(ui)
    BoxWithConstraints(modifier.padding(vertical = 16.dp), contentAlignment = Alignment.Center) {
        val side = minOf(maxWidth, maxHeight, 420.dp)
        val shape = RoundedCornerShape(32.dp)
        Box(
            Modifier.size(side)
                .graphicsLayer {
                    translationX = x.value
                    rotationZ = x.value / size.width * 4f
                    alpha = 1f - (abs(x.value) / size.width * 0.7f).coerceIn(0f, 0.7f)
                    scaleX = scale; scaleY = scale
                }
                .shadow(36.dp, shape)
                .draggable(
                    rememberDraggableState { d -> scope.launch { x.snapTo(x.value + d) } }, Orientation.Horizontal,
                    onDragStopped = { v ->
                        val go = when {
                            x.value < -side.value * 0.6f || v < -1500f -> 1
                            x.value > side.value * 0.6f || v > 1500f -> -1
                            else -> 0
                        }
                        val can = if (go > 0) latest.currentIndex < latest.queue.lastIndex || latest.repeat == Player.REPEAT_MODE_ALL else go < 0
                        if (can) {
                            x.animateTo(-go * 1400f, tween(160))
                            if (go > 0) player.next() else player.previous()
                            x.snapTo(go * 700f)
                        }
                        x.animateTo(0f, spring(0.75f, 320f))
                    },
                ),
        ) {
            Cover(t?.bigCover, Modifier.fillMaxSize(), radius = 32.dp, fallbackUrl = t?.cover)
        }
    }
}

@Composable
private fun Controls(
    ui: PlayerUi, player: PlayerController, sound: SoundSettings, onQueue: () -> Unit, onEqualizer: () -> Unit, onDj: () -> Unit,
    onLike: () -> Unit, compact: Boolean,
) {
    val c = LocalBs.current
    val t = ui.current
    val progress by player.progress.collectAsState()
    var dragging by remember { mutableStateOf<Float?>(null) }
    // Al soltar, la barra se queda donde la dejaste hasta que el reproductor llega.
    var target by remember { mutableStateOf<Float?>(null) }
    LaunchedEffect(progress.positionMs, t?.uid) { target = null }
    val fraction = dragging ?: target ?: progress.fraction
    val dur = progress.durationMs
    val at = fmtTime(fraction * dur / 1000.0)
    val total = if (dur > 0) fmtTime(dur / 1000.0) else "--:--"

    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(t?.title ?: "Nada sonando", fontWeight = FontWeight.ExtraBold, fontSize = if (compact) 20.sp else 24.sp,
                lineHeight = if (compact) 25.sp else 30.sp, color = c.text, maxLines = if (compact) 1 else 2, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(3.dp))
            Text(t?.displayArtist ?: "Busca algo para empezar", color = c.muted, fontSize = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (t != null) {
            Spacer(Modifier.width(10.dp))
            LikeButton(LocalIsLiked.current(t), onLike)
        }
    }
    Spacer(Modifier.height(if (compact) 4.dp else 12.dp))
    SeekBar(fraction, "$at de $total", onDrag = { dragging = it }) {
        if (dur > 0) { target = it; player.seekTo((it * dur).toLong()) }
    }
    Row(Modifier.fillMaxWidth()) {
        Text(at, color = c.muted, fontSize = 12.sp)
        Spacer(Modifier.weight(1f))
        Text(total, color = c.muted, fontSize = 12.sp)
    }
    Spacer(Modifier.height(if (compact) 6.dp else 16.dp))
    val main = if (compact) 64.dp else 80.dp
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
        GlassIconButton(Icons.Rounded.SkipPrevious, "Anterior", size = 60.dp, iconSize = 34.dp, onClick = player::previous)
        Box(Modifier.size(main).pressable(player::togglePlay, level = GlassLevel.Button, tint = c.accent), contentAlignment = Alignment.Center) {
            PlayGlyph(ui, if (compact) 36 else 44, c.accentText)
        }
        GlassIconButton(Icons.Rounded.SkipNext, "Siguiente", size = 60.dp, iconSize = 34.dp, onClick = player::next)
    }
    Spacer(Modifier.height(if (compact) 10.dp else 24.dp))
    // Aleatorio, repetir, ecualizador, modo DJ y cola en una cápsula.
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
        Row(Modifier.glass(RoundedCornerShape(50), GlassLevel.Button).padding(horizontal = 6.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.spacedBy(3.dp)) {
            Toggle(Icons.Rounded.Shuffle, "Aleatorio", ui.shuffle, if (ui.shuffle) "Activado" else "Desactivado", player::toggleShuffle)
            Toggle(
                if (ui.repeat == Player.REPEAT_MODE_ONE) Icons.Rounded.RepeatOne else Icons.Rounded.Repeat, "Repetir",
                ui.repeat != Player.REPEAT_MODE_OFF,
                when (ui.repeat) {
                    Player.REPEAT_MODE_ONE -> "Una canción"
                    Player.REPEAT_MODE_ALL -> "Toda la cola"
                    else -> "Desactivado"
                }, player::cycleRepeat,
            )
            Toggle(Icons.Rounded.GraphicEq, "Ecualizador", sound.eqOn, sound.preset, onEqualizer)
            Toggle(Icons.Rounded.Album, "Modo DJ", sound.dj, if (sound.dj) "Activado" else "Desactivado", onDj)
            Toggle(Icons.AutoMirrored.Rounded.QueueMusic, "Ver la cola", false, null, onQueue)
        }
    }
    Spacer(Modifier.height(if (compact) 8.dp else 22.dp))
}

/** El corazón: da un salto al ponerlo. */
@Composable
private fun LikeButton(on: Boolean, onClick: () -> Unit) {
    val c = LocalBs.current
    val size = remember { Animatable(1f) }
    var was by remember { mutableStateOf(on) }
    LaunchedEffect(on) {
        if (on && !was) { size.snapTo(0.6f); size.animateTo(1f, spring(dampingRatio = 0.35f, stiffness = 420f)) }
        was = on
    }
    Box(Modifier.size(50.dp).clip(CircleShape)
        .toggleable(on, role = Role.Switch) { onClick() }, contentAlignment = Alignment.Center) {
        Icon(if (on) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder, "Me gusta", tint = if (on) c.accent else c.text,
            modifier = Modifier.size(29.dp).graphicsLayer { scaleX = size.value; scaleY = size.value })
    }
}

@Composable
private fun Toggle(icon: ImageVector, label: String, on: Boolean, state: String?, onClick: () -> Unit) {
    val c = LocalBs.current
    Box(
        Modifier.size(54.dp, 46.dp).clip(RoundedCornerShape(50))
            .background(if (on) c.accent.copy(alpha = 0.24f) else androidx.compose.ui.graphics.Color.Transparent)
            .clickable(role = Role.Button, onClick = onClick)
            .semantics { if (state != null) stateDescription = state },
        contentAlignment = Alignment.Center,
    ) { Icon(icon, label, tint = if (on) c.accent else c.text, modifier = Modifier.size(22.dp)) }
}
