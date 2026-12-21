package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.DownloadDone
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import coil3.compose.rememberAsyncImagePainter
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.liked
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.fmtTime

/** Hueco que dejan la barra de estado, el minirreproductor y las pestañas flotantes. */
val LocalScreenPadding = compositionLocalOf { PaddingValues() }

/** ¿Está descargada esta canción? (para el icono de las listas) */
val LocalIsDownloaded = compositionLocalOf<(Track) -> Boolean> { { false } }

/** ¿Le has dado a me gusta? */
val LocalIsLiked = compositionLocalOf<(Track) -> Boolean> { { false } }

/** Portada con el logo de respaldo mientras carga o si no hay. */
@Composable
fun Cover(url: String?, modifier: Modifier, radius: Dp = 12.dp, fallbackUrl: String? = null) {
    Box(modifier.clip(RoundedCornerShape(radius)).background(LocalBs.current.hover)) {
        LogoMark(Modifier.fillMaxSize())
        if (url != null) {
            AsyncImage(
                model = url,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                error = fallbackUrl?.let { rememberAsyncImagePainter(it, contentScale = ContentScale.Crop) },
                modifier = Modifier.fillMaxSize(),
            )
        }
    }
}

/** Barras de ecualizador animadas para la canción que suena (como en escritorio). */
@Composable
fun EqBars(playing: Boolean, modifier: Modifier = Modifier, color: Color = LocalBs.current.accent) {
    if (!playing) {
        Canvas(modifier.size(16.dp, 14.dp)) { eqBars(color) { listOf(0.45f, 0.8f, 0.6f)[it] } }
        return
    }
    val t = rememberInfiniteTransition(label = "eq")
    val phases = (0 until 3).map { i ->
        t.animateFloat(
            initialValue = 0.3f, targetValue = 1f,
            animationSpec = infiniteRepeatable(tween(420 + i * 130), RepeatMode.Reverse), label = "b$i",
        )
    }
    Canvas(modifier.size(16.dp, 14.dp)) { eqBars(color) { phases[it].value } }
}

private fun androidx.compose.ui.graphics.drawscope.DrawScope.eqBars(color: Color, level: (Int) -> Float) {
    val w = size.width / 5
    for (i in 0 until 3) {
        val h = size.height * level(i)
        drawRoundRect(color, Offset(i * 2 * w, size.height - h), Size(w, h), CornerRadius(w / 3))
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun TrackRow(
    track: Track,
    current: Boolean,
    playing: Boolean,
    onClick: () -> Unit,
    onMenu: () -> Unit,
    modifier: Modifier = Modifier,
    dim: Boolean = false,
    /** Añadida por ti a una playlist sincronizada con Spotify: allí no está. */
    onlyHere: Boolean = false,
    showLike: Boolean = true,
) {
    val c = LocalBs.current
    val shape = RoundedCornerShape(20.dp)
    Row(
        modifier
            .fillMaxWidth().padding(horizontal = 8.dp)
            .then(if (current) Modifier.frost(shape) else Modifier.clip(shape))
            .combinedClickable(onClick = onClick, onClickLabel = "Reproducir", onLongClick = onMenu, onLongClickLabel = "Opciones")
            .semantics { if (current) stateDescription = if (playing) "Sonando" else "En pausa" }
            .heightIn(min = 66.dp).padding(start = 10.dp, top = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        // Portada de la canción; la que suena lleva las barras encima.
        Box(Modifier.size(50.dp), contentAlignment = Alignment.Center) {
            Cover(track.cover, Modifier.fillMaxSize(), radius = 12.dp)
            if (current) {
                Box(Modifier.fillMaxSize().clip(RoundedCornerShape(12.dp)).background(Color(0x99000000)),
                    contentAlignment = Alignment.Center) { EqBars(playing, color = c.onCover) }
            }
        }
        Spacer(Modifier.width(13.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.Center) {
            Text(
                track.title, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1,
                overflow = TextOverflow.Ellipsis, color = if (current) c.accent else if (dim) c.faint else c.text,
            )
            Spacer(Modifier.height(2.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (onlyHere) {
                    Icon(Icons.Rounded.CloudOff, "Solo en BeatShell", tint = c.accent, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(5.dp))
                }
                if (LocalIsDownloaded.current(track)) {
                    Icon(Icons.Rounded.DownloadDone, "Descargada", tint = c.accent, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(4.dp))
                }
                Text(track.displayArtist, color = if (dim) c.faint else c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        Spacer(Modifier.width(8.dp))
        if (showLike && LocalIsLiked.current(track)) {
            Icon(Icons.Rounded.Favorite, "Te gusta", tint = c.accent, modifier = Modifier.size(15.dp))
            Spacer(Modifier.width(8.dp))
        }
        if (track.duration != null) Text(fmtTime(track.duration), color = c.faint, fontSize = 12.sp)
        IconButton(onClick = onMenu) { Icon(Icons.Rounded.MoreVert, "Opciones de ${track.title}", tint = c.faint) }
    }
}

@Composable
fun TrackList(
    tracks: List<Track>,
    currentKey: String?,
    playing: Boolean,
    onClick: (Int) -> Unit,
    menu: (Int, Track) -> List<MenuAction>,
    header: (@Composable () -> Unit)? = null,
    empty: String = "Nada por aquí",
    emptyIcon: ImageVector? = null,
    /** Índice de la que suena, cuando la lista es la cola (la misma canción puede estar dos veces). */
    currentIndex: Int = -1,
    queue: Boolean = false,
    state: LazyListState = rememberLazyListState(),
    contentPadding: PaddingValues = LocalScreenPadding.current,
    /** Lo que va entre la canción i y la siguiente. */
    between: (@Composable (Int) -> Unit)? = null,
    onlyHere: (Track) -> Boolean = { false },
    showLikes: Boolean = true,
) {
    val overlay = LocalOverlay.current
    LazyColumn(Modifier.fillMaxSize(), state = state, contentPadding = contentPadding,
        horizontalAlignment = Alignment.CenterHorizontally) {
        header?.let { item(key = "header", contentType = "header") { it() } }
        if (tracks.isEmpty()) item(key = "empty") { EmptyText(empty, emptyIcon) }
        items(tracks.size, key = { "${tracks[it].uid}-$it" }, contentType = { "track" }) { i ->
            val t = tracks[i]
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
            TrackRow(
                t, current = if (queue) i == currentIndex else currentKey != null && t.key == currentKey, playing = playing,
                onClick = { onClick(i) },
                onMenu = { overlay.menu(t.title, t.displayArtist, t.cover, actions = menu(i, t)) },
                modifier = Modifier.widthIn(max = 720.dp),
                dim = queue && i < currentIndex, onlyHere = onlyHere(t), showLike = showLikes,
            )
            if (between != null && i < tracks.lastIndex) between(i)
            }
        }
    }
}

@Composable
fun EmptyText(text: String, icon: ImageVector? = null) {
    val c = LocalBs.current
    Column(Modifier.fillMaxWidth().padding(vertical = 56.dp, horizontal = 40.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (icon != null) {
            Box(Modifier.size(72.dp).frost(CircleShape), contentAlignment = Alignment.Center) {
                Icon(icon, null, tint = c.muted, modifier = Modifier.size(32.dp))
            }
            Spacer(Modifier.height(16.dp))
        }
        Text(text, color = c.muted, fontSize = 15.sp, lineHeight = 21.sp, textAlign = TextAlign.Center)
    }
}

/** Portada de una playlist en las listas; la de los me gusta es un corazón. */
@Composable
fun PlaylistCover(p: Playlist, modifier: Modifier, radius: Dp) {
    if (!p.liked || p.image != null) { MosaicCover(p.image, p.tracks, modifier, radius); return }
    val c = LocalBs.current
    Box(modifier.clip(RoundedCornerShape(radius)).background(Brush.linearGradient(listOf(c.accent, c.accent.copy(alpha = .55f)))), contentAlignment = Alignment.Center) {
        Icon(Icons.Rounded.Favorite, null, tint = c.accentText, modifier = Modifier.fillMaxSize(.46f))
    }
}

/**
 * Portada de una playlist: la suya, o un mosaico 2×2 con las portadas de sus cuatro primeras
 * canciones distintas.
 */
@Composable
fun MosaicCover(thumb: String?, tracks: List<Track>, modifier: Modifier, radius: Dp = 14.dp) {
    val tiles = remember(thumb, tracks) {
        if (thumb != null) emptyList() else tracks.asSequence().mapNotNull { it.cover }.distinct().take(4).toList()
    }
    if (thumb != null || tiles.size < 4) {
        Cover(thumb ?: tiles.firstOrNull(), modifier, radius)
        return
    }
    Column(modifier.clip(RoundedCornerShape(radius)).background(LocalBs.current.hover)) {
        for (r in 0..1) Row(Modifier.weight(1f)) {
            for (k in 0..1) Cover(tiles[r * 2 + k], Modifier.weight(1f).fillMaxSize(), 0.dp)
        }
    }
}

/**
 * Cabecera de playlist/álbum: su portada en grande sobre ella misma desenfocada, que se funde con
 * el fondo, y debajo nombre, autor y los botones de reproducir.
 */
@Composable
fun CollectionHero(
    title: String,
    owner: String,
    info: String,
    thumb: String?,
    tracks: List<Track>,
    onPlay: () -> Unit,
    onShuffle: () -> Unit,
    topPadding: Dp,
    onCoverClick: (() -> Unit)? = null,
) {
    val c = LocalBs.current
    val art = thumb ?: tracks.firstNotNullOfOrNull { it.cover }
    Box(Modifier.fillMaxWidth()) {
        if (art != null) {
            BlurredCover(art, Modifier.fillMaxWidth().height(topPadding + 300.dp)
                .graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }
                .drawWithContent {
                    drawContent()
                    drawRect(Brush.verticalGradient(0f to Color.Black, 0.45f to Color.Black.copy(alpha = 0.7f), 1f to Color.Transparent),
                        blendMode = BlendMode.DstIn)
                }, alpha = if (c.dark) 0.75f else 0.6f)
        }
        Column(Modifier.fillMaxWidth().padding(top = topPadding + 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            val shape = RoundedCornerShape(28.dp)
            Box(Modifier.size(224.dp).shadow(28.dp, shape)
                .then(if (onCoverClick != null) Modifier.clip(shape).clickable(onClickLabel = "Cambiar foto", role = Role.Button, onClick = onCoverClick) else Modifier)) {
                MosaicCover(thumb, tracks, Modifier.fillMaxSize(), radius = 28.dp)
                if (onCoverClick != null) {
                    // Lápiz discreto: la portada se puede tocar para cambiar la foto.
                    Box(Modifier.align(Alignment.BottomEnd).padding(10.dp).size(34.dp).clip(CircleShape)
                        .background(Color(0x99000000)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Rounded.Edit, "Cambiar foto", tint = Color.White, modifier = Modifier.size(18.dp))
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
            Text(title, fontSize = 25.sp, lineHeight = 30.sp, fontWeight = FontWeight.ExtraBold, color = c.text, maxLines = 2,
                overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 24.dp))
            if (owner.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(owner, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = c.accent, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(horizontal = 24.dp))
            }
            Spacer(Modifier.height(4.dp))
            Text(info, color = c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(horizontal = 24.dp))
            if (tracks.isNotEmpty()) PlayButtons(onPlay, onShuffle, Modifier.padding(top = 18.dp))
            Spacer(Modifier.height(14.dp))
        }
    }
}

@Composable
fun PlayButtons(onPlay: () -> Unit, onShuffle: () -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.widthIn(max = 480.dp).fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        PillButton("Reproducir", Modifier.weight(1f), primary = true, icon = Icons.Rounded.PlayArrow, onClick = onPlay)
        PillButton("Aleatorio", Modifier.weight(1f), icon = Icons.Rounded.Shuffle, onClick = onShuffle)
    }
}

@Composable
fun PageHeader(title: String, subtitle: String? = null, modifier: Modifier = Modifier, actions: (@Composable () -> Unit)? = null) {
    val c = LocalBs.current
    Column(modifier.widthIn(max = 720.dp).fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 10.dp, bottom = 12.dp)) {
        Text(title, fontSize = 32.sp, lineHeight = 38.sp, fontWeight = FontWeight.ExtraBold, color = c.text, maxLines = 2,
            overflow = TextOverflow.Ellipsis)
        if (!subtitle.isNullOrBlank()) {
            Spacer(Modifier.height(2.dp))
            Text(subtitle, color = c.muted, fontSize = 14.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        if (actions != null) {
            Spacer(Modifier.height(14.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) { actions() }
        }
    }
}
