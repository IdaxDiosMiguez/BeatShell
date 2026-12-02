package io.github.idaxdiosmiguez.beatshell.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.fmtTime
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/** Una acción de un menú. */
data class MenuAction(val label: String, val icon: ImageVector, val danger: Boolean = false, val run: () -> Unit)

sealed interface OverlaySpec {
    data class Menu(
        val title: String, val subtitle: String, val thumb: String?, val tracks: List<Track>, val actions: List<MenuAction>,
    ) : OverlaySpec

    data class Input(
        val title: String, val initial: String, val confirm: String, val hint: String?, val placeholder: String?,
        val onConfirm: (String) -> Unit,
    ) : OverlaySpec

    data class Confirm(val title: String, val text: String, val confirm: String, val onConfirm: () -> Unit) : OverlaySpec

    data class PickPlaylist(val count: Int, val playlists: List<Playlist>, val onNew: () -> Unit, val onPick: (Playlist) -> Unit) : OverlaySpec

    data class PickVersion(
        val track: Track, val currentVideo: String?, val load: suspend () -> List<Track>, val onPick: (Track) -> Unit,
    ) : OverlaySpec

    data class Equalizer(val library: Library) : OverlaySpec

    /** Transición entre la canción [index] y la siguiente. [add]: si no había ninguna, se crea ya. */
    data class EditTransition(val vm: MainViewModel, val playlistId: String, val index: Int, val add: Boolean) : OverlaySpec

    data class SpotifySync(val vm: MainViewModel, val playlistId: String) : OverlaySpec
}

/** La hoja de cristal que esté abierta. Van dentro de la propia ventana para poder refractar lo de detrás. */
@Stable
class OverlayState {
    var current by mutableStateOf<OverlaySpec?>(null)
        private set

    fun show(spec: OverlaySpec) { current = spec }

    fun dismiss() { current = null }

    fun menu(title: String, subtitle: String, thumb: String?, tracks: List<Track> = emptyList(), actions: List<MenuAction>) =
        show(OverlaySpec.Menu(title, subtitle, thumb, tracks, actions))

    fun input(title: String, initial: String = "", confirm: String = "Aceptar", hint: String? = null,
              placeholder: String? = null, onConfirm: (String) -> Unit) =
        show(OverlaySpec.Input(title, initial, confirm, hint, placeholder, onConfirm))

    fun confirm(title: String, text: String, confirm: String, onConfirm: () -> Unit) =
        show(OverlaySpec.Confirm(title, text, confirm, onConfirm))
}

val LocalOverlay = staticCompositionLocalOf { OverlayState() }

@Composable
fun OverlayHost(state: OverlayState) {
    val spec = state.current
    // Se recuerda la última para que siga dibujada mientras se esconde.
    var last by remember { mutableStateOf<OverlaySpec?>(null) }
    if (spec != null) last = spec
    BackHandler(enabled = spec != null) { state.dismiss() }
    AnimatedVisibility(spec != null, enter = fadeIn(tween(180)), exit = fadeOut(tween(180))) {
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.38f))
            .pointerInput(Unit) { detectTapGestures { state.dismiss() } }
            .semantics { contentDescription = "Cerrar menú"; onClick { state.dismiss(); true } })
    }
    Box(Modifier.fillMaxSize().statusBarsPadding(), contentAlignment = Alignment.BottomCenter) {
        AnimatedVisibility(
            spec != null,
            enter = slideInVertically(spring(dampingRatio = 0.82f, stiffness = 420f)) { it } + fadeIn(tween(120)),
            exit = slideOutVertically(tween(200)) { it } + fadeOut(tween(200)),
        ) {
            last?.let { s ->
                androidx.compose.runtime.key(s) {
                    Sheet(title = titleOf(s), onDismiss = state::dismiss) {
                        when (s) {
                            is OverlaySpec.Menu -> MenuContent(s, state::dismiss)
                            is OverlaySpec.Input -> InputContent(s, state::dismiss)
                            is OverlaySpec.Confirm -> ConfirmContent(s, state::dismiss)
                            is OverlaySpec.PickPlaylist -> PickPlaylistContent(s, state::dismiss)
                            is OverlaySpec.PickVersion -> PickVersionContent(s, state::dismiss)
                            is OverlaySpec.Equalizer -> EqualizerContent(s.library)
                            is OverlaySpec.EditTransition -> TransitionContent(s.vm, s.playlistId, s.index, s.add, state::dismiss)
                            is OverlaySpec.SpotifySync -> SyncContent(s.vm, s.playlistId, state::dismiss)
                        }
                    }
                }
            }
        }
    }
}

private fun titleOf(s: OverlaySpec) = when (s) {
    is OverlaySpec.Menu -> s.title
    is OverlaySpec.Input -> s.title
    is OverlaySpec.Confirm -> s.title
    is OverlaySpec.PickPlaylist -> "Añadir a playlist"
    is OverlaySpec.PickVersion -> "Elegir versión"
    is OverlaySpec.Equalizer -> "Ecualizador"
    is OverlaySpec.EditTransition -> "Transición"
    is OverlaySpec.SpotifySync -> "Sincronizar con Spotify"
}

@Composable
private fun Sheet(title: String, onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val c = LocalBs.current
    val scope = rememberCoroutineScope()
    val drag = remember { Animatable(0f) }
    Column(
        Modifier
            .imePadding().navigationBarsPadding()
            .padding(horizontal = 10.dp, vertical = 10.dp)
            .widthIn(max = 520.dp).fillMaxWidth()
            .offset { IntOffset(0, drag.value.roundToInt()) }
            .glass(RoundedCornerShape(32.dp), GlassLevel.Sheet)
            .semantics { paneTitle = title }
            .pointerInput(Unit) { detectTapGestures { } }  // tocar la hoja no la cierra
            .draggable(
                rememberDraggableState { d -> scope.launch { drag.snapTo((drag.value + d).coerceAtLeast(0f)) } },
                Orientation.Vertical,
                onDragStopped = { v -> if (drag.value > 220f || v > 1400f) onDismiss() else drag.animateTo(0f, spring(0.7f)) },
            ),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.padding(top = 10.dp, bottom = 6.dp).size(36.dp, 4.dp).clip(CircleShape).background(c.text.copy(alpha = 0.28f)))
        content()
        Spacer(Modifier.height(10.dp))
    }
}

@Composable
private fun ColumnScope.MenuContent(s: OverlaySpec.Menu, dismiss: () -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        MosaicCover(s.thumb, s.tracks, Modifier.size(52.dp), radius = 12.dp)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(s.title, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = c.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (s.subtitle.isNotBlank()) {
                Text(s.subtitle, color = c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
    Box(Modifier.fillMaxWidth().padding(horizontal = 20.dp).height(1.dp).background(c.hairline))
    Spacer(Modifier.height(4.dp))
    LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = false)) {
        items(s.actions) { a ->
            val tint = if (a.danger) c.error else c.text
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp).clip(RoundedCornerShape(18.dp))
                    .clickable(role = Role.Button) { dismiss(); a.run() }
                    .heightIn(min = 50.dp).padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(a.icon, null, tint = if (a.danger) c.error else c.muted, modifier = Modifier.size(22.dp))
                Spacer(Modifier.width(16.dp))
                Text(a.label, color = tint, fontSize = 15.sp, fontWeight = FontWeight.Medium)
            }
        }
    }
}

@Composable
internal fun SheetTitle(title: String, hint: String? = null) {
    val c = LocalBs.current
    Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp, vertical = 8.dp)) {
        Text(title, fontWeight = FontWeight.ExtraBold, fontSize = 20.sp, color = c.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
        if (hint != null) {
            Spacer(Modifier.height(4.dp))
            Text(hint, color = c.muted, fontSize = 14.sp, lineHeight = 19.sp)
        }
    }
}

@Composable
private fun SheetButtons(confirm: String, danger: Boolean = false, enabled: Boolean = true, dismiss: () -> Unit, onConfirm: () -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        SheetButton("Cancelar", c.frost, c.text, Modifier.weight(1f), onClick = dismiss)
        val bg = if (danger) c.error else c.accent
        val fg = if (danger) (if (c.dark) Color(0xFF2A0610) else Color.White) else c.accentText
        SheetButton(confirm, if (enabled) bg else bg.copy(alpha = 0.35f), fg, Modifier.weight(1f), enabled, onConfirm)
    }
}

@Composable
private fun SheetButton(text: String, bg: Color, fg: Color, modifier: Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Box(modifier.clip(RoundedCornerShape(50)).background(bg).clickable(enabled, role = Role.Button, onClick = onClick)
        .heightIn(min = 50.dp).padding(horizontal = 12.dp), contentAlignment = Alignment.Center) {
        Text(text, color = fg, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1)
    }
}

@Composable
private fun InputContent(s: OverlaySpec.Input, dismiss: () -> Unit) {
    val c = LocalBs.current
    var value by remember { mutableStateOf(TextFieldValue(s.initial, TextRange(0, s.initial.length))) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    fun confirm() {
        val t = value.text.trim()
        if (t.isNotEmpty()) { dismiss(); s.onConfirm(t) }
    }
    SheetTitle(s.title, s.hint)
    TextField(
        value = value, onValueChange = { value = it }, singleLine = true,
        placeholder = s.placeholder?.let { { Text(it, color = c.faint, maxLines = 1) } },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done,
            capitalization = if (s.placeholder == null) KeyboardCapitalization.Sentences else KeyboardCapitalization.None),
        keyboardActions = KeyboardActions(onDone = { confirm() }),
        shape = RoundedCornerShape(20.dp), colors = glassFieldColors(),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 6.dp).focusRequester(focus)
            .semantics { contentDescription = s.title },
    )
    SheetButtons(s.confirm, enabled = value.text.isNotBlank(), dismiss = dismiss, onConfirm = ::confirm)
}

@Composable
fun glassFieldColors() = LocalBs.current.let { c ->
    TextFieldDefaults.colors(
        focusedContainerColor = c.frost, unfocusedContainerColor = c.frost,
        focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent,
        cursorColor = c.accent, focusedTextColor = c.text, unfocusedTextColor = c.text,
    )
}

@Composable
private fun ConfirmContent(s: OverlaySpec.Confirm, dismiss: () -> Unit) {
    SheetTitle(s.title, s.text)
    SheetButtons(s.confirm, danger = true, dismiss = dismiss) { dismiss(); s.onConfirm() }
}

@Composable
private fun ColumnScope.PickPlaylistContent(s: OverlaySpec.PickPlaylist, dismiss: () -> Unit) {
    val c = LocalBs.current
    SheetTitle("Añadir a playlist", if (s.count > 1) "${s.count} canciones" else null)
    LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = false)) {
        item {
            PickRow("Nueva playlist", null, onClick = { dismiss(); s.onNew() }) {
                Box(Modifier.size(46.dp).clip(RoundedCornerShape(12.dp)).background(c.accent), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.Add, null, tint = c.accentText)
                }
            }
        }
        items(s.playlists, key = { it.id }) { p ->
            PickRow(p.name, summary(p.tracks), onClick = { dismiss(); s.onPick(p) }) {
                MosaicCover(p.image, p.tracks, Modifier.size(46.dp), radius = 12.dp)
            }
        }
    }
}

@Composable
private fun ColumnScope.PickVersionContent(s: OverlaySpec.PickVersion, dismiss: () -> Unit) {
    val c = LocalBs.current
    var found by remember { mutableStateOf<List<Track>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(s) {
        try {
            found = s.load()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            error = (e as? BeatShellError)?.message ?: "No se pudo buscar"
        }
    }
    SheetTitle("Elegir versión", "${s.track.title} · ${s.track.displayArtist}" +
        (s.track.duration?.let { " · en Spotify dura ${fmtTime(it)}" } ?: ""))
    val list = found
    when {
        error != null || list?.isEmpty() == true ->
            Text(error ?: "No hay otras versiones", color = c.muted, fontSize = 15.sp, modifier = Modifier.padding(horizontal = 22.dp, vertical = 20.dp))
        list == null -> Box(Modifier.fillMaxWidth().height(160.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = c.accent) }
        else -> LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = false)) {
            items(list, key = { it.uid }) { v ->
                val detail = listOf(v.artist, v.album, fmtTime(v.duration)).filter { it.isNotBlank() }.joinToString(" · ")
                PickRow(v.title, detail, onClick = { dismiss(); s.onPick(v) }, selected = v.videoId == s.currentVideo) {
                    Cover(v.cover, Modifier.size(46.dp))
                }
            }
        }
    }
}

@Composable
private fun PickRow(title: String, subtitle: String?, onClick: () -> Unit, selected: Boolean = false, art: @Composable () -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).clip(RoundedCornerShape(18.dp)).clickable(role = Role.Button, onClick = onClick)
        .padding(horizontal = 14.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        art()
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, color = if (selected) c.accent else c.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (subtitle != null) Text(subtitle, color = c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (selected) Icon(Icons.Rounded.Check, "Versión actual", tint = c.accent)
    }
}
