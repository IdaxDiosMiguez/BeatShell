package io.github.idaxdiosmiguez.beatshell.ui

import android.content.ClipboardManager
import android.content.Context
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.automirrored.rounded.PlaylistAdd
import androidx.compose.material.icons.automirrored.rounded.PlaylistPlay
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.ArrowDownward
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.AutoFixHigh
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.DoneAll
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.DownloadDone
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.FileDownload
import androidx.compose.material.icons.rounded.FileUpload
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.HeartBroken
import androidx.compose.material.icons.rounded.HideImage
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material.icons.rounded.JoinInner
import androidx.compose.material.icons.rounded.LayersClear
import androidx.compose.material.icons.rounded.LibraryAdd
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.PersonSearch
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.RemoveCircleOutline
import androidx.compose.material.icons.rounded.RemoveDone
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SearchOff
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.Sync
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.Saver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.idaxdiosmiguez.beatshell.BuildConfig
import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.KIND_ALBUM
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.SpotifyUserPage
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.between
import io.github.idaxdiosmiguez.beatshell.core.liked
import io.github.idaxdiosmiguez.beatshell.core.onlyHere
import io.github.idaxdiosmiguez.beatshell.core.sameAs
import io.github.idaxdiosmiguez.beatshell.core.spotifyRef
import io.github.idaxdiosmiguez.beatshell.download.DownloadJob
import io.github.idaxdiosmiguez.beatshell.download.DownloadState
import io.github.idaxdiosmiguez.beatshell.download.Downloads

fun humanDuration(tracks: List<Track>): String {
    val total = tracks.sumOf { it.duration ?: 0.0 }.toLong()
    val h = total / 3600
    val m = (total % 3600) / 60
    return when {
        h > 0 -> "$h h $m min"
        m > 0 -> "$m min"
        else -> ""
    }
}

fun summary(tracks: List<Track>): String {
    val n = tracks.size
    val d = humanDuration(tracks)
    return "$n canci${if (n == 1) "ón" else "ones"}" + if (d.isNotEmpty()) " · $d" else ""
}

/** Acciones comunes del menú de una canción. */
class TrackActions(
    val vm: MainViewModel,
    val addToPlaylist: (List<Track>) -> Unit,
    val chooseVersion: (Track) -> Unit,
) {
    fun common(t: Track, queueing: Boolean = true): List<MenuAction> = buildList {
        if (queueing) {
            add(MenuAction("Reproducir a continuación", Icons.AutoMirrored.Rounded.PlaylistPlay) { vm.enqueue(listOf(t), next = true) })
            add(MenuAction("Añadir a la cola", Icons.AutoMirrored.Rounded.QueueMusic) { vm.enqueue(listOf(t), next = false) })
        }
        add(MenuAction("Añadir a playlist…", Icons.AutoMirrored.Rounded.PlaylistAdd) { addToPlaylist(listOf(t)) })
        val liked = vm.library.likes?.tracks.orEmpty().any { x -> x.sameAs.any { it in t.sameAs } }
        add(MenuAction(if (liked) "Ya no me gusta" else "Me gusta", if (liked) Icons.Rounded.HeartBroken else Icons.Rounded.FavoriteBorder) { vm.like(t) })
        if (t.videoId == null && t.spotifyUri != null) add(MenuAction("Elegir otra versión…", Icons.Rounded.SwapHoriz) {
            chooseVersion(t)
        })
        if (!t.isLocal) {
            if (vm.library.isDownloaded(t)) add(MenuAction("Quitar descarga", Icons.Rounded.Delete, danger = true) { vm.deleteDownload(t) })
            else add(MenuAction("Descargar", Icons.Rounded.Download) { vm.download(listOf(t)) })
        }
    }

    fun forAll(tracks: List<Track>): List<MenuAction> = buildList {
        if (tracks.isEmpty()) return@buildList
        add(MenuAction("Añadir todo a la cola", Icons.AutoMirrored.Rounded.QueueMusic) { vm.enqueue(tracks, false) })
        add(MenuAction("Añadir a playlist…", Icons.AutoMirrored.Rounded.PlaylistAdd) { addToPlaylist(tracks) })
        if (tracks.any { !it.isLocal }) add(MenuAction("Descargar todo", Icons.Rounded.Download) { vm.download(tracks) })
    }
}

/** El hueco de la pantalla, con [extra] más arriba para los botones flotantes. */
@Composable
private fun screenPadding(extra: Dp = 0.dp): PaddingValues {
    val p = LocalScreenPadding.current
    val dir = LocalLayoutDirection.current
    return PaddingValues(p.calculateLeftPadding(dir), p.calculateTopPadding() + extra, p.calculateRightPadding(dir), p.calculateBottomPadding())
}

internal fun clipboardText(context: Context): String =
    (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager)
        .primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)?.toString().orEmpty()

// ====================================================================== Buscar
@Composable
fun SearchScreen(vm: MainViewModel, actions: TrackActions, ui: PlayerUi) {
    val c = LocalBs.current
    val state by vm.search.collectAsState()
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val context = LocalContext.current
    // Al llegar un enlace compartido (o al buscar) se esconde el teclado.
    LaunchedEffect(state.loading) {
        if (state.loading) { keyboard?.hide(); focus.clearFocus() }
    }
    // Atrás desde los resultados vuelve al principio en vez de cerrar la app.
    BackHandler(enabled = state != SearchUi()) { vm.searchBack() }

    val col = state.results
    var typing by remember { mutableStateOf(false) }
    // El selector se ve al empezar y mientras se escribe; con resultados en pantalla, deja sitio.
    val modes = typing || (col == null && state.profile == null && state.people == null && state.error == null && !state.loading)
    GlassScreen(chrome = {
        SearchField(vm, state.loading, modes) { typing = it }
        if (state.profile != null) AddSelectedButton(vm)
    }) {
        Box(Modifier.fillMaxSize().clearFocusAfterTouch()) {
        val pad = screenPadding(if (modes) 126.dp else 74.dp)
        val profile = state.profile
        val paste = {
            val clip = clipboardText(context)
            if (clip.isBlank()) vm.toast("El portapapeles está vacío") else vm.submit(clip)
        }
        when {
            profile != null -> ProfileView(vm, profile, pad, back = state.people != null)
            state.people != null -> PeopleView(vm, state.peopleName, state.people!!, pad, paste)
            state.error != null && (col == null || col.tracks.isEmpty()) ->
                Column(Modifier.fillMaxSize().padding(pad).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.Center) {
                    EmptyText(state.error ?: "", Icons.Rounded.SearchOff)
                }
            col == null && state.loading -> Column(Modifier.fillMaxSize().padding(pad), Arrangement.Center, Alignment.CenterHorizontally) {
                CircularProgressIndicator(color = c.accent)
                Spacer(Modifier.height(18.dp))
                Text(state.loadingText, color = c.muted, fontSize = 15.sp, textAlign = TextAlign.Center, maxLines = 2, modifier = Modifier.padding(horizontal = 40.dp))
            }
            col == null -> SearchWelcome(pad, vm.userMode.collectAsState().value, paste)
            else -> CollectionView(vm, actions, col, ui, if (state.loading) state.loadingText else null, pad)
        }
        }
    }
}

/** Al tocar el contenido se deja de escribir. Se espera a levantar el dedo: si no, la lista se movería a mitad del toque. */
@Composable
private fun Modifier.clearFocusAfterTouch(): Modifier {
    val focus = LocalFocusManager.current
    return pointerInput(focus) {
        awaitEachGesture {
            awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            do { val e = awaitPointerEvent(PointerEventPass.Final) } while (e.changes.any { it.pressed })
            focus.clearFocus()
        }
    }
}

@Composable
private fun BoxScope.SearchField(vm: MainViewModel, loading: Boolean, modes: Boolean, onFocus: (Boolean) -> Unit) {
    val c = LocalBs.current
    val query by vm.query.collectAsState()
    val userMode by vm.userMode.collectAsState()
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val style = TextStyle(color = c.text, fontSize = 16.sp)
    val placeholder = if (userMode) "Nombre, usuario o enlace" else "Busca o pega un enlace"
    Column(Modifier.align(Alignment.TopCenter).padding(top = LocalScreenPadding.current.calculateTopPadding() + 8.dp)
        .padding(horizontal = 16.dp).widthIn(max = 640.dp)) {
    BasicTextField(
        value = query, onValueChange = { vm.query.value = it },
        singleLine = true, textStyle = style, cursorBrush = SolidColor(c.accent),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(onSearch = { keyboard?.hide(); focus.clearFocus(); vm.submitQuery() }),
        modifier = Modifier.fillMaxWidth().onFocusChanged { onFocus(it.isFocused) }
            .semantics { contentDescription = if (userMode) "Nombre en Spotify" else "Buscar o pegar un enlace" },
    ) { field ->
        Row(Modifier.fillMaxWidth().height(54.dp).glass(RoundedCornerShape(50), GlassLevel.Bar).padding(start = 18.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            if (loading) CircularProgressIndicator(Modifier.size(22.dp), color = c.accent, strokeWidth = 2.5.dp)
            else Icon(if (userMode) Icons.Rounded.Person else Icons.Rounded.Search, null, tint = c.muted, modifier = Modifier.size(22.dp))
            Spacer(Modifier.width(12.dp))
            Box(Modifier.weight(1f)) {
                if (query.isEmpty()) Text(placeholder, color = c.faint, fontSize = 16.sp, maxLines = 1)
                field()
            }
            if (query.isNotEmpty()) {
                IconButton(onClick = { vm.query.value = "" }) { Icon(Icons.Rounded.Close, "Borrar", tint = c.muted) }
            }
        }
    }
    AnimatedVisibility(modes) {
        Row(Modifier.padding(top = 8.dp).selectableGroup(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SearchMode("Canciones", Icons.Rounded.MusicNote, !userMode) { vm.userMode.value = false }
            SearchMode("Perfil de Spotify", Icons.Rounded.Person, userMode) { vm.userMode.value = true }
        }
    }
    }
}

@Composable
private fun SearchMode(label: String, icon: ImageVector, on: Boolean, onClick: () -> Unit) {
    val c = LocalBs.current
    val shape = RoundedCornerShape(50)
    val fg = if (on) c.accentText else c.text
    Row(
        Modifier.height(44.dp).then(if (on) Modifier.clip(shape).background(c.accent) else Modifier.glass(shape, GlassLevel.Button))
            .selectable(on, role = Role.RadioButton, onClick = onClick).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = fg, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(7.dp))
        Text(label, color = fg, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

@Composable
private fun SearchWelcome(pad: PaddingValues, userMode: Boolean, onPaste: () -> Unit) {
    val c = LocalBs.current
    Column(
        Modifier.fillMaxSize().padding(pad).verticalScroll(rememberScrollState()).padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        LogoMark(Modifier.size(84.dp).clip(RoundedCornerShape(24.dp)))
        Spacer(Modifier.height(22.dp))
        Text(if (userMode) "Trae tus playlists de Spotify" else "Busca lo que quieras escuchar", fontWeight = FontWeight.ExtraBold, fontSize = 22.sp, lineHeight = 28.sp, color = c.text, textAlign = TextAlign.Center)
        Spacer(Modifier.height(8.dp))
        Text(if (userMode) "Escribe un nombre tal y como sale en Spotify, un usuario o pega el enlace de un perfil. Eliges el tuyo y marcas las playlists que quieras añadir."
            else "O pega un enlace de YouTube o Spotify: canciones, álbumes, playlists y perfiles. También puedes compartirlo con BeatShell desde otra app.",
            color = c.muted, fontSize = 15.sp, lineHeight = 21.sp, textAlign = TextAlign.Center, modifier = Modifier.widthIn(max = 420.dp))
        Spacer(Modifier.height(24.dp))
        PillButton("Pegar enlace", primary = true, icon = Icons.Rounded.Link, onClick = onPaste)
    }
}

/** Foto de un perfil de Spotify o, si no tiene, su inicial. */
@Composable
private fun Avatar(p: SpotifyUserPage, size: Dp) {
    val c = LocalBs.current
    if (p.thumb != null) Cover(p.thumb, Modifier.size(size), radius = size / 2)
    else Box(Modifier.size(size).clip(CircleShape).background(c.accent.copy(alpha = .22f)), contentAlignment = Alignment.Center) {
        Text(p.name.take(1).uppercase(), color = c.accent, fontSize = (size.value * .42f).sp, fontWeight = FontWeight.Bold)
    }
}

/** Perfiles que encajan con un nombre: se reconoce el propio por la foto y las portadas. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PeopleView(vm: MainViewModel, name: String, people: List<SpotifyUserPage>, pad: PaddingValues, onPaste: () -> Unit) {
    val c = LocalBs.current
    val signedIn = remember(people) { SpotifyWeb.signedIn() }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = pad, horizontalAlignment = Alignment.CenterHorizontally) {
        item(key = "header") {
            PageHeader(when { people.isNotEmpty() -> "¿Cuál es?"; signedIn -> "Nadie con ese nombre"; else -> "Falta un paso" },
                if (people.isEmpty()) (if (signedIn) "Spotify no encuentra a «$name»" else "«$name» no sale sin iniciar sesión en Spotify") else "Perfiles que encajan con «$name»", Modifier.widthIn(max = 720.dp))
        }
        items(people, key = { it.id }) { p ->
            val n = maxOf(p.total, p.playlists.size)
            val shape = RoundedCornerShape(26.dp)
            Column(Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(horizontal = 16.dp, vertical = 5.dp).frost(shape).clip(shape)
                .clickable(role = Role.Button) { vm.pickPerson(p) }.padding(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Avatar(p, 64.dp)
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(p.name, fontWeight = FontWeight.Bold, fontSize = 18.sp, lineHeight = 22.sp, color = c.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text(when (n) { 0 -> "Sin playlists públicas"; 1 -> "1 playlist pública"; else -> "$n playlists públicas" }, color = c.muted, fontSize = 14.sp)
                        Text("@${p.id}", color = c.faint, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    if (n > 0) Icon(Icons.Rounded.ChevronRight, null, tint = c.muted)
                }
                if (p.playlists.isNotEmpty()) {
                    Spacer(Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        p.playlists.take(4).forEach { l ->
                            Column(Modifier.weight(1f)) {
                                Cover(l.cover, Modifier.fillMaxWidth().aspectRatio(1f), radius = 14.dp)
                                Text(l.name, color = c.muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 4.dp))
                            }
                        }
                        repeat(4 - p.playlists.take(4).size) { Spacer(Modifier.weight(1f)) }
                    }
                }
            }
        }
        item(key = "link") {
            val context = LocalContext.current
            Column(Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp).frost(RoundedCornerShape(26.dp)).padding(20.dp)) {
                Text(when { signedIn -> "¿No está?"; people.isEmpty() -> "Busca a «$name» en Spotify"; else -> "¿No está? Búscalo en Spotify" },
                    color = c.text, fontSize = 17.sp, lineHeight = 22.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp))
                Text(if (signedIn) "Puedes mirar en la página de Spotify, sin salir de aquí: toca el perfil y verás sus playlists."
                    else "Spotify solo deja buscar personas con la sesión iniciada. Entra una vez en su página, sin salir de BeatShell, y podrás buscar a cualquiera por su nombre.",
                    color = c.muted, fontSize = 15.sp, lineHeight = 21.sp)
                Spacer(Modifier.height(14.dp))
                PillButton(if (signedIn) "Ver en Spotify" else "Entrar y buscar", primary = !signedIn, icon = Icons.Rounded.PersonSearch) { vm.webSearch.value = name }
                Spacer(Modifier.height(18.dp))
                Text("O con el enlace del perfil", color = c.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
                Text("En la app de Spotify, entra en el perfil y pulsa ⋯ → Compartir → Copiar enlace. Al volver se abre solo.",
                    color = c.muted, fontSize = 14.sp, lineHeight = 20.sp)
                Spacer(Modifier.height(12.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    PillButton("Abrir Spotify", icon = Icons.AutoMirrored.Rounded.OpenInNew) { vm.searchInSpotify(context, name) }
                    PillButton("Pegar enlace", icon = Icons.Rounded.Link, onClick = onPaste)
                }
            }
        }
    }
}

/** Las playlists públicas de un usuario de Spotify, para marcar las que se quieran añadir. */
@Composable
private fun ProfileView(vm: MainViewModel, page: SpotifyUserPage, pad: PaddingValues, back: Boolean) {
    val c = LocalBs.current
    val selected by vm.selected.collectAsState()
    val saved by vm.library.playlists.collectAsState()
    val mine = remember(saved) { saved.mapNotNull { it.sourceUrl }.toSet() }
    val dir = LocalLayoutDirection.current
    LazyColumn(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally,
        contentPadding = PaddingValues(pad.calculateLeftPadding(dir), pad.calculateTopPadding(), pad.calculateRightPadding(dir), pad.calculateBottomPadding() + 68.dp)) {
        item(key = "header") {
            Column(Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(horizontal = 20.dp, vertical = 10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Avatar(page, 72.dp)
                    Spacer(Modifier.width(16.dp))
                    Column {
                        Text(page.name, fontSize = 24.sp, lineHeight = 29.sp, fontWeight = FontWeight.ExtraBold, color = c.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Text("Elige las playlists que quieras añadir", color = c.muted, fontSize = 14.sp)
                    }
                }
                if (page.total > page.playlists.size) {
                    Spacer(Modifier.height(10.dp))
                    Text("Tiene ${page.total}, pero Spotify solo enseña las ${page.playlists.size} primeras. Para añadir otra, pega su enlace.",
                        color = c.muted, fontSize = 13.sp, lineHeight = 18.sp)
                }
                Spacer(Modifier.height(14.dp))
                var mode by remember { mutableStateOf(vm.library.syncMode) }
                SyncModePicker(mode, { mode = it; vm.library.syncMode = it })
                Spacer(Modifier.height(14.dp))
                val all = selected.size == page.playlists.size
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    PillButton(if (all) "Quitar todas" else "Elegir todas", icon = if (all) Icons.Rounded.RemoveDone else Icons.Rounded.DoneAll) {
                        vm.selected.value = if (all) emptySet() else page.playlists.map { it.ref }.toSet()
                    }
                    if (back) PillButton("No soy yo", icon = Icons.Rounded.PersonSearch, onClick = vm::searchBack)
                }
            }
        }
        items(page.playlists, key = { it.ref }) { p ->
            val on = p.ref in selected
            val shape = RoundedCornerShape(22.dp)
            Row(
                Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(horizontal = 8.dp).then(if (on) Modifier.frost(shape) else Modifier.clip(shape))
                    .toggleable(on, role = Role.Checkbox) { vm.toggleSelected(p.ref) }.padding(horizontal = 12.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Cover(p.cover, Modifier.size(58.dp), radius = 15.dp)
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(p.name, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    if (p.url in mine) Text("Ya está en tu biblioteca", color = c.muted, fontSize = 13.sp)
                }
                Spacer(Modifier.width(12.dp))
                Box(Modifier.size(28.dp).clip(CircleShape).background(if (on) c.accent else androidx.compose.ui.graphics.Color.Transparent)
                    .border(2.dp, if (on) c.accent else c.faint, CircleShape), contentAlignment = Alignment.Center) {
                    if (on) Icon(Icons.Rounded.Check, null, tint = c.accentText, modifier = Modifier.size(18.dp))
                }
            }
        }
    }
}

/** Botón flotante con cuántas playlists se van a añadir. */
@Composable
private fun BoxScope.AddSelectedButton(vm: MainViewModel) {
    val c = LocalBs.current
    val n = vm.selected.collectAsState().value.size
    AnimatedVisibility(n > 0, Modifier.align(Alignment.BottomCenter).padding(bottom = LocalScreenPadding.current.calculateBottomPadding())) {
        Row(Modifier.padding(6.dp).height(54.dp).pressable(vm::importSelected, shape = RoundedCornerShape(50), tint = c.accent).padding(horizontal = 26.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Rounded.LibraryAdd, null, tint = c.accentText, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(9.dp))
            Text(if (n == 1) "Añadir 1 playlist" else "Añadir $n playlists", color = c.accentText, fontSize = 16.sp, fontWeight = FontWeight.Bold)
        }
    }
}

@Composable
fun CollectionView(
    vm: MainViewModel, actions: TrackActions, col: Collection, ui: PlayerUi, loadingText: String? = null,
    padding: PaddingValues = LocalScreenPadding.current,
) {
    val overlay = LocalOverlay.current
    val label = when (col.kind) {
        "album" -> "Álbum"
        "playlist" -> when {
            col.url?.contains("/track/") == true -> "Canción de Spotify"
            col.source == "spotify" -> "Playlist de Spotify"
            else -> "Playlist de YouTube"
        }
        "video" -> "Vídeo de YouTube"
        else -> "YouTube"
    }
    val isList = col.kind == "playlist" || col.kind == "album"
    val more = {
        overlay.menu(if (col.kind == "search") "Resultados" else col.name, summary(col.tracks), col.thumb, col.tracks, buildList {
            if (col.kind != "search") add(MenuAction("Guardar en biblioteca", Icons.Rounded.LibraryAdd) { vm.saveCollection(col) })
            addAll(actions.forAll(col.tracks))
        })
    }
    // Cada búsqueda empieza arriba del todo; volver de otra pestaña conserva la posición.
    val list = androidx.compose.runtime.key(col.name, col.url) { rememberLazyListState() }
    val dir = LocalLayoutDirection.current
    TrackList(
        tracks = col.tracks,
        currentKey = ui.current?.key,
        playing = ui.isPlaying,
        onClick = { vm.playResult(col, it) },
        menu = { _, t -> actions.common(t) },
        state = list,
        // La cabecera con portada llega hasta arriba, por debajo del buscador.
        contentPadding = if (isList) PaddingValues(padding.calculateLeftPadding(dir), 0.dp, padding.calculateRightPadding(dir), padding.calculateBottomPadding()) else padding,
        header = {
            if (isList) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    CollectionHero(
                        title = col.name, owner = col.owner, info = "${loadingText ?: label} · ${summary(col.tracks)}",
                        thumb = col.thumb, tracks = col.tracks, topPadding = padding.calculateTopPadding(),
                        onPlay = { vm.player.playList(col.tracks) }, onShuffle = { vm.player.shuffleList(col.tracks) },
                    )
                    Row(Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        PillButton("Guardar", icon = Icons.Rounded.LibraryAdd) { vm.saveCollection(col) }
                        PillButton("Más", icon = Icons.Rounded.MoreVert, onClick = more)
                    }
                }
            } else {
                Row(Modifier.widthIn(max = 720.dp), verticalAlignment = Alignment.CenterVertically) {
                    PageHeader(if (col.kind == "search") "Resultados" else col.name,
                        listOfNotNull(loadingText ?: label, summary(col.tracks)).joinToString(" · "), Modifier.weight(1f))
                    IconButton(onClick = more, modifier = Modifier.padding(end = 10.dp)) {
                        Icon(Icons.Rounded.MoreVert, "Opciones de la lista", tint = LocalBs.current.muted)
                    }
                }
            }
        },
        empty = "Sin resultados",
        emptyIcon = Icons.Rounded.SearchOff,
    )
}

// ====================================================================== Biblioteca
sealed interface LibPage {
    data object Home : LibPage
    data object Local : LibPage
    data object Downloads : LibPage
    data object Settings : LibPage
    data class Saved(val id: String) : LibPage

    val route: String
        get() = when (this) {
            Home -> "home"; Local -> "local"; Downloads -> "downloads"; Settings -> "settings"
            is Saved -> "saved:$id"
        }

    companion object {
        fun of(route: String): LibPage = when {
            route.startsWith("saved:") -> Saved(route.removePrefix("saved:"))
            route == "local" -> Local
            route == "downloads" -> Downloads
            route == "settings" -> Settings
            else -> Home
        }

        val saver = Saver<LibPage, String>(save = { it.route }, restore = { of(it) })
    }
}

@Composable
fun LibraryHome(
    vm: MainViewModel,
    open: (LibPage) -> Unit,
    onNewPlaylist: () -> Unit,
    onImport: () -> Unit,
    onExport: () -> Unit,
    onImportSpotify: () -> Unit,
) {
    val c = LocalBs.current
    val overlay = LocalOverlay.current
    val playlists by vm.library.playlists.collectAsState()
    val importing by vm.importing.collectAsState()
    val jobs by Downloads.jobs.collectAsState()
    val visible = playlists.filterNot { it.isFolder }.sortedByDescending { it.liked }  // los me gusta, arriba del todo
    GlassScreen(chrome = {
        Row(Modifier.align(Alignment.TopEnd).padding(top = LocalScreenPadding.current.calculateTopPadding() + 8.dp, end = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            GlassIconButton(Icons.Rounded.Add, "Nueva playlist", onClick = onNewPlaylist)
            GlassIconButton(Icons.Rounded.MoreVert, "Más opciones") {
                overlay.menu("Biblioteca", "${visible.size} playlist${if (visible.size == 1) "" else "s"}", null, actions = listOf(
                    MenuAction("Nueva playlist", Icons.Rounded.Add, run = onNewPlaylist),
                    MenuAction("Importar de Spotify…", Icons.Rounded.Link, run = onImportSpotify),
                    MenuAction("Importar archivo de playlists", Icons.Rounded.FileDownload, run = onImport),
                    MenuAction("Exportar playlists.json", Icons.Rounded.FileUpload, run = onExport),
                    MenuAction("Ajustes", Icons.Rounded.Settings) { open(LibPage.Settings) },
                ))
            }
        }
    }) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = screenPadding(), horizontalAlignment = Alignment.CenterHorizontally) {
            item(key = "title") { PageHeader("Biblioteca") }
            item(key = "nav") {
                Column(Modifier.widthIn(max = 720.dp).padding(horizontal = 16.dp).fillMaxWidth().frost(RoundedCornerShape(26.dp)).padding(6.dp)) {
                    val busy = importing
                    if (busy != null) {
                        Column(Modifier.fillMaxWidth().padding(14.dp)) {
                            Text(busy, color = c.text, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Spacer(Modifier.height(10.dp))
                            LinearProgressIndicator(Modifier.fillMaxWidth(), color = c.accent, trackColor = c.frost)
                        }
                    } else {
                        NavRow(Icons.Rounded.Link, "Importar de Spotify", "Con tu usuario, o el enlace de una playlist", onImportSpotify)
                    }
                    NavRow(Icons.Rounded.MusicNote, "Música del teléfono", "Canciones guardadas en este dispositivo") { open(LibPage.Local) }
                    val active = jobs.count { it.state == DownloadState.RUNNING || it.state == DownloadState.QUEUED }
                    NavRow(Icons.Rounded.Download, "Descargas", when {
                        active > 0 -> "$active en curso"
                        jobs.any { it.state == DownloadState.FAILED } -> "Algunas han fallado"
                        else -> "Suenan sin conexión"
                    }) { open(LibPage.Downloads) }
                    NavRow(Icons.Rounded.Settings, "Ajustes", "Sonido, aspecto y yt-dlp") { open(LibPage.Settings) }
                }
            }
            item(key = "playlists") {
                Text("Playlists", color = c.text, fontSize = 20.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 26.dp, bottom = 8.dp).semantics { heading() })
            }
            if (visible.isEmpty()) {
                item(key = "empty") { EmptyText("Guarda playlists y álbumes desde la búsqueda, o crea una nueva con «+»", Icons.AutoMirrored.Rounded.QueueMusic) }
            }
            items(visible, key = { it.id }) { p -> PlaylistRow(p, Modifier.animateItem().widthIn(max = 720.dp)) { open(LibPage.Saved(p.id)) } }
        }
    }
}

@Composable
private fun NavRow(icon: ImageVector, title: String, subtitle: String, onClick: () -> Unit) {
    val c = LocalBs.current
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable(role = Role.Button, onClick = onClick).padding(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(44.dp).clip(RoundedCornerShape(14.dp)).background(c.accent.copy(alpha = 0.16f)), contentAlignment = Alignment.Center) {
            Icon(icon, null, tint = c.accent)
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text)
            Text(subtitle, color = c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun PlaylistRow(p: Playlist, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val c = LocalBs.current
    Row(
        modifier.fillMaxWidth().padding(horizontal = 8.dp).clip(RoundedCornerShape(22.dp)).clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        PlaylistCover(p, Modifier.size(64.dp), radius = 16.dp)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(p.name, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(3.dp))
            val kind = if (p.kind == KIND_ALBUM) "Álbum" else "Playlist"
            val who = p.artist.ifBlank { if (p.tracks.size == 1) "1 canción" else "${p.tracks.size} canciones" }
            val pending = p.sync?.pending
            if (pending?.any == true) Text("En Spotify: ${pending.text}", color = c.accent, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            else Text("$kind · $who", color = c.muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (p.sync != null) {
            Spacer(Modifier.width(10.dp))
            Icon(Icons.Rounded.Sync, "Sincronizada con Spotify", tint = if (p.sync.pending.any) c.accent else c.faint, modifier = Modifier.size(19.dp))
            Spacer(Modifier.width(4.dp))
        }
    }
}

/** Botones flotantes de las páginas de la biblioteca: volver y, si hay, opciones. */
@Composable
private fun BoxScope.PageChrome(onBack: () -> Unit, onMore: (() -> Unit)? = null) {
    Row(Modifier.align(Alignment.TopCenter).fillMaxWidth().padding(horizontal = 16.dp)
        .padding(top = LocalScreenPadding.current.calculateTopPadding() + 8.dp)) {
        GlassIconButton(Icons.AutoMirrored.Rounded.ArrowBack, "Atrás", onClick = onBack)
        Spacer(Modifier.weight(1f))
        if (onMore != null) GlassIconButton(Icons.Rounded.MoreVert, "Opciones de la playlist", onClick = onMore)
    }
}

@Composable
fun SavedPlaylistScreen(vm: MainViewModel, actions: TrackActions, id: String, ui: PlayerUi, onBack: () -> Unit) {
    val playlists by vm.library.playlists.collectAsState()
    val overlay = LocalOverlay.current
    val p = playlists.firstOrNull { it.id == id }
    // Selector de fotos del sistema: no necesita permisos.
    val pickPhoto = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) vm.changePhoto(id, uri)
    }
    if (p == null) {
        LaunchedEffect(Unit) { onBack() }
        return
    }
    val context = LocalContext.current
    val sound by vm.library.sound.collectAsState()
    val mixing by vm.mixing.collectAsState()
    var editing by rememberSaveable(id) { mutableStateOf(false) }
    val tracks = remember(p.tracks, id) { vm.tracksOf(p) }
    val canMix = sound.customFades && p.tracks.size > 1
    val choosePhoto = { pickPhoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
    val more = {
        overlay.menu(p.name, summary(p.tracks), p.image, p.tracks, buildList {
            addAll(actions.forAll(tracks))
            if (tracks.isNotEmpty()) add(MenuAction("Compartir", Icons.Rounded.Share) { vm.share(context, p) })
            if (p.spotifyRef != null) add(MenuAction("Sincronizar con Spotify…", Icons.Rounded.Sync) { overlay.show(OverlaySpec.SpotifySync(vm, p.id)) })
            if (p.transitions.isNotEmpty() && sound.customFades) add(MenuAction("Quitar todas las transiciones", Icons.Rounded.LayersClear, danger = true) {
                overlay.confirm("¿Quitar las transiciones?", "«${p.name}» volverá a sonar sin mezclas a medida. Las canciones se quedan.", "Quitar") { vm.library.clearTransitions(p.id) }
            })
            if (!p.liked) add(MenuAction("Renombrar", Icons.Rounded.Edit) { overlay.input("Renombrar", p.name, "Guardar") { vm.library.rename(p.id, it) } })
            add(MenuAction("Cambiar foto", Icons.Rounded.Image) { choosePhoto() })
            if (p.customThumb != null) add(MenuAction("Quitar foto", Icons.Rounded.HideImage) { vm.removePhoto(p.id) })
            add(MenuAction("Eliminar playlist", Icons.Rounded.Delete, danger = true) {
                overlay.confirm("¿Eliminar «${p.name}»?", "Se borrará de tu biblioteca. Las canciones descargadas no se tocan.", "Eliminar") {
                    vm.library.delete(p.id)
                    onBack()
                }
            })
        })
    }
    GlassScreen(chrome = { PageChrome(onBack, more) }) {
        val pad = LocalScreenPadding.current
        TrackList(
            tracks = tracks,
            currentKey = ui.current?.key,
            playing = ui.isPlaying,
            onClick = { vm.player.playList(tracks, it) },
            menu = { i, t ->
                actions.common(t) + listOfNotNull(
                    MenuAction("Subir", Icons.Rounded.ArrowUpward) { vm.library.moveIn(p.id, i, -1) }.takeIf { i > 0 && !p.liked },
                    MenuAction("Bajar", Icons.Rounded.ArrowDownward) { vm.library.moveIn(p.id, i, 1) }.takeIf { i < p.tracks.lastIndex && !p.liked },
                    MenuAction("Quitar de la playlist", Icons.Rounded.RemoveCircleOutline, danger = true) { vm.library.removeFrom(p.id, t.uid) }.takeIf { !p.liked },
                )
            },
            contentPadding = PaddingValues(bottom = pad.calculateBottomPadding()),
            onlyHere = p::onlyHere, showLikes = !p.liked,
            between = if (!canMix || !editing) null else { i ->
                val t = remember(p.transitions, tracks, i) { p.transitions.between(tracks[i], tracks[i + 1]) }
                TransitionChip(t, { overlay.show(OverlaySpec.EditTransition(vm, p.id, i, add = t == null)) }, Modifier.widthIn(max = 720.dp))
            },
            header = {
                val spotify = p.sourceUrl?.contains("spotify.com") == true
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                CollectionHero(
                    title = p.name,
                    owner = p.artist,
                    info = listOf(if (p.kind == KIND_ALBUM) "Álbum" else if (spotify) "Playlist de Spotify" else "Playlist", summary(p.tracks)).joinToString(" · "),
                    thumb = p.image,
                    tracks = p.tracks,
                    onPlay = { vm.player.playList(tracks) },
                    onShuffle = { vm.player.shuffleList(tracks) },
                    topPadding = pad.calculateTopPadding() + 40.dp,
                    onCoverClick = { choosePhoto() },
                )
                if (canMix || p.spotifyRef != null) Row(Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (canMix) ToggleChip("Transiciones", Icons.Rounded.JoinInner, editing) { editing = !editing }
                    if (p.spotifyRef != null) ToggleChip(if (p.sync != null) "Sincronizada" else "Sincronizar", Icons.Rounded.Sync, p.sync != null, toggle = false) {
                        overlay.show(OverlaySpec.SpotifySync(vm, p.id))
                    }
                }
                SyncBanner(vm, p, Modifier.padding(bottom = 12.dp))
                AnimatedVisibility(canMix && editing) { MixCard(vm, p, mixing) }
                }
            },
            empty = if (p.liked) "Toca el corazón de una canción y aparecerá aquí." else "Esta playlist está vacía. Añade canciones desde su menú «⋮».",
            emptyIcon = Icons.Rounded.MusicNote,
        )
    }
}

/** Una píldora que se queda encendida. */
@Composable
private fun ToggleChip(text: String, icon: ImageVector, on: Boolean, toggle: Boolean = true, onClick: () -> Unit) {
    val c = LocalBs.current
    val shape = RoundedCornerShape(50)
    Row(Modifier.heightIn(min = 46.dp).then(if (on) Modifier.clip(shape).background(c.accent.copy(alpha = 0.18f)).border(1.dp, c.accent.copy(alpha = 0.35f), shape) else Modifier.frost(shape))
        .then(if (toggle) Modifier.toggleable(on, role = Role.Switch) { onClick() } else Modifier.clickable(role = Role.Button, onClick = onClick))
        .padding(horizontal = 17.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = if (on) c.accent else c.text, modifier = Modifier.size(19.dp))
        Spacer(Modifier.width(8.dp))
        Text(text, color = if (on) c.accent else c.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

/** Al editar las transiciones: cuántas hay y el botón para hacerlas todas de una vez. */
@Composable
private fun MixCard(vm: MainViewModel, p: Playlist, mixing: MainViewModel.Mixing?) {
    val c = LocalBs.current
    val pairs = p.tracks.size - 1
    val have = remember(p.tracks, p.transitions) { p.tracks.zipWithNext().count { (a, b) -> p.transitions.between(a, b) != null } }
    val here = mixing?.takeIf { it.playlistId == p.id }
    Column(Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 12.dp).frost(RoundedCornerShape(26.dp)).padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(if (here != null) "Mezclando ${here.done + 1} de ${here.total}…" else if (have == 0) "Sin transiciones" else "$have de $pairs transiciones",
                    color = c.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                Text(if (here != null) "Escucha cada canción para cuadrar los ritmos" else if (have == pairs) "Toca una para cambiarla" else "Toca entre dos canciones o hazlas todas a la vez",
                    color = c.muted, fontSize = 13.sp, lineHeight = 17.sp)
            }
            Spacer(Modifier.width(10.dp))
            if (here != null) PillButton("Parar", onClick = vm::stopMixing)
            else if (have < pairs) PillButton("Mezclar todas", primary = have == 0, icon = Icons.Rounded.AutoFixHigh) { vm.mixAll(p.id) }
        }
        if (here != null) {
            Spacer(Modifier.height(12.dp))
            LinearProgressIndicator({ here.done.toFloat() / here.total }, Modifier.fillMaxWidth().height(4.dp), color = c.accent, trackColor = c.frost, drawStopIndicator = {})
        }
    }
}

@Composable
fun LocalScreen(vm: MainViewModel, actions: TrackActions, ui: PlayerUi, hasPermission: Boolean, requestPermission: () -> Unit, onBack: () -> Unit) {
    val c = LocalBs.current
    val all by vm.local.collectAsState()
    var filter by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(hasPermission) { if (hasPermission) vm.loadLocal() }
    GlassScreen(chrome = { PageChrome(onBack) }) {
        val pad = screenPadding(56.dp)
        if (!hasPermission) {
            Column(Modifier.fillMaxSize().padding(pad).verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
                PageHeader("Música del teléfono")
                EmptyText("BeatShell necesita permiso para leer la música de este teléfono", Icons.Rounded.MusicNote)
                PillButton("Dar permiso", primary = true, onClick = requestPermission)
            }
            return@GlassScreen
        }
        val tracks = all
        val shown = remember(tracks, filter) { filterTracks(tracks.orEmpty(), filter) }
        TrackList(
            tracks = shown,
            currentKey = ui.current?.key,
            playing = ui.isPlaying,
            onClick = { vm.player.playList(shown, it) },
            menu = { _, t -> actions.common(t) },
            contentPadding = pad,
            header = {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    PageHeader("Música del teléfono", if (tracks == null) "Leyendo tu música…" else summary(shown))
                    if (!tracks.isNullOrEmpty()) {
                        if (shown.isNotEmpty()) PlayButtons({ vm.player.playList(shown) }, { vm.player.shuffleList(shown) })
                        TextField(
                            value = filter, onValueChange = { filter = it }, singleLine = true,
                            placeholder = { Text("Filtrar por título, artista o álbum", color = c.faint, maxLines = 1) },
                            leadingIcon = { Icon(Icons.Rounded.Search, null, tint = c.muted) },
                            trailingIcon = if (filter.isEmpty()) null else {
                                { IconButton(onClick = { filter = "" }) { Icon(Icons.Rounded.Close, "Borrar el filtro", tint = c.muted) } }
                            },
                            shape = RoundedCornerShape(50), colors = glassFieldColors(),
                            modifier = Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                        )
                    }
                }
            },
            empty = when {
                tracks == null -> "Leyendo tu música…"
                tracks.isEmpty() -> "No hay canciones en el teléfono"
                else -> "Nada coincide con «$filter»"
            },
            emptyIcon = Icons.Rounded.MusicNote,
        )
    }
}

/** Filtro sin distinguir mayúsculas ni tildes; todas las palabras tienen que aparecer. */
fun filterTracks(tracks: List<Track>, filter: String): List<Track> {
    fun plain(s: String) = java.text.Normalizer.normalize(s.lowercase(), java.text.Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "")
    val words = plain(filter).split(Regex("\\s+")).filter { it.isNotEmpty() }
    if (words.isEmpty()) return tracks
    return tracks.filter { t -> plain("${t.title} ${t.artist} ${t.album}").let { hay -> words.all { it in hay } } }
}

@Composable
fun DownloadsScreen(onBack: () -> Unit) {
    val jobs by Downloads.jobs.collectAsState()
    val context = LocalContext.current
    GlassScreen(chrome = { PageChrome(onBack) }) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = screenPadding(56.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            item(key = "header") {
                val failed = jobs.any { it.state == DownloadState.FAILED }
                val finished = failed || jobs.any { it.state == DownloadState.DONE }
                PageHeader("Descargas", "En Música/BeatShell (M4A). Suenan sin conexión desde cualquier lista.",
                    actions = if (!finished) null else ({
                        if (failed) PillButton("Reintentar", primary = true) { Downloads.retryFailed(context) }
                        PillButton("Limpiar lista") { Downloads.clearFinished() }
                    }))
            }
            if (jobs.isEmpty()) item(key = "empty") { EmptyText("No hay descargas en curso. Descarga canciones desde su menú «⋮».", Icons.Rounded.Download) }
            items(jobs, key = { it.id }) { DownloadRow(it, Modifier.animateItem().widthIn(max = 720.dp)) }
        }
    }
}

@Composable
private fun DownloadRow(j: DownloadJob, modifier: Modifier) {
    val c = LocalBs.current
    Row(modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp).frost(RoundedCornerShape(22.dp)).padding(start = 10.dp, top = 10.dp, bottom = 10.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Cover(j.track.cover, Modifier.size(48.dp))
        Spacer(Modifier.width(13.dp))
        Column(Modifier.weight(1f).padding(end = 8.dp)) {
            Text(j.track.title, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(j.error ?: "${j.label} · ${j.track.displayArtist}", color = if (j.error != null) c.error else c.muted, fontSize = 13.sp,
                maxLines = if (j.error != null) 3 else 1, overflow = TextOverflow.Ellipsis)
            if (j.state == DownloadState.RUNNING) {
                Spacer(Modifier.height(7.dp))
                LinearProgressIndicator(progress = { j.progress }, modifier = Modifier.fillMaxWidth().height(4.dp),
                    color = c.accent, trackColor = c.frost, drawStopIndicator = {})
            }
        }
        when (j.state) {
            DownloadState.DONE -> Icon(Icons.Rounded.DownloadDone, "Descargada", tint = c.accent, modifier = Modifier.padding(12.dp))
            DownloadState.FAILED -> IconButton(onClick = { Downloads.cancel(j.id) }) { Icon(Icons.Rounded.Close, "Quitar de la lista", tint = c.faint) }
            else -> {
                if (j.state == DownloadState.RUNNING) Text("${(j.progress * 100).toInt()} %", color = c.muted, fontSize = 12.sp)
                IconButton(onClick = { Downloads.cancel(j.id) }) { Icon(Icons.Rounded.Close, "Cancelar descarga", tint = c.faint) }
            }
        }
    }
}

@Composable
fun SettingsScreen(vm: MainViewModel, onBack: () -> Unit) {
    val c = LocalBs.current
    var fast by remember { mutableStateOf(vm.library.fastStart) }
    val reduce by vm.library.reduceGlass.collectAsState()
    GlassScreen(chrome = { PageChrome(onBack) }) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(screenPadding(56.dp)), horizontalAlignment = Alignment.CenterHorizontally) {
            PageHeader("Ajustes")
            SettingsGroup("Sonido") {
                val sound by vm.library.sound.collectAsState()
                val overlay = LocalOverlay.current
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).clickable(role = Role.Button) { overlay.show(OverlaySpec.Equalizer(vm.library)) }
                    .heightIn(min = 56.dp).padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Ecualizador", fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text)
                        Text(if (sound.preset == io.github.idaxdiosmiguez.beatshell.core.Eq.FLAT) "Sin cambios en el sonido" else sound.preset, color = c.muted, fontSize = 13.sp)
                    }
                    Icon(Icons.Rounded.GraphicEq, null, tint = if (sound.eqOn) c.accent else c.muted)
                }
                SwitchRow("Modo DJ", "Funde el final de cada canción con la siguiente, iguala el volumen entre canciones y, " +
                    "cuando se acaba la cola, añade otras parecidas.", sound.dj) { vm.library.setSound(sound.copy(dj = it)) }
                AnimatedVisibility(sound.dj) {
                    Row(Modifier.fillMaxWidth().padding(start = 14.dp, end = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("Fundido de ${sound.crossfade} s", color = c.text, fontSize = 14.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                        val range = SoundSettings.CROSSFADE_RANGE
                        IconButton({ vm.library.setSound(sound.copy(crossfade = sound.crossfade - 1)) }, enabled = sound.crossfade > range.first) {
                            Icon(Icons.Rounded.Remove, "Fundido más corto", tint = if (sound.crossfade > range.first) c.text else c.faint.copy(alpha = 0.4f))
                        }
                        IconButton({ vm.library.setSound(sound.copy(crossfade = sound.crossfade + 1)) }, enabled = sound.crossfade < range.last) {
                            Icon(Icons.Rounded.Add, "Fundido más largo", tint = if (sound.crossfade < range.last) c.text else c.faint.copy(alpha = 0.4f))
                        }
                    }
                }
                SwitchRow("Transiciones personalizadas", "Añade un botón en tus playlists para elegir cómo se mezcla cada canción con la siguiente, como un DJ. " +
                    "Se guardan con la playlist y se comparten con ella.", sound.customFades) { vm.library.setSound(sound.copy(customFades = it)) }
                SwitchRow("Arranque instantáneo", "La canción que eliges empieza al momento, aunque gasta más datos. Sin esto tarda unos 5 s, " +
                    "pero siempre suena en calidad alta. Las siguientes de la cola siempre van en calidad alta.", fast) { fast = it; vm.library.fastStart = it }
            }
            SettingsGroup("Spotify") {
                var mobile by remember { mutableStateOf(vm.library.syncOnMobile) }
                SwitchRow("Sincronizar también con datos móviles", "Las playlists sincronizadas se miran al abrir la app y al conectarte a una wifi. Con esto, también sin wifi.", mobile) {
                    mobile = it
                    vm.library.syncOnMobile = it
                    if (it) vm.sync.checkAll()
                }
            }
            SettingsGroup("Aspecto") {
                val supported = com.kyant.backdrop.isRenderEffectSupported()
                SwitchRow("Reducir transparencia", if (supported) "Cambia el cristal por superficies opacas: se lee mejor y gasta menos batería."
                    else "El cristal necesita Android 12 o superior: aquí ya se usan superficies opacas.", reduce || !supported, enabled = supported) { vm.library.setReduceGlass(it) }
                PalettePicker(vm)
            }
            SettingsGroup("YouTube") {
                val updating by vm.updating.collectAsState()
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).clickable(enabled = !updating, role = Role.Button) { vm.updateYtdlp() }.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Actualizar yt-dlp", fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text)
                        Text("Versión ${Py.ytdlpVersion}. Pruébalo si YouTube deja de funcionar.", color = c.muted, fontSize = 13.sp, lineHeight = 18.sp)
                    }
                    if (updating) CircularProgressIndicator(Modifier.size(22.dp), color = c.accent, strokeWidth = 2.5.dp)
                }
            }
            Spacer(Modifier.height(22.dp))
            Text("BeatShell ${BuildConfig.VERSION_NAME}", fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = c.muted)
            Text("Software libre (GPL-2.0)\ngithub.com/IdaxDiosMiguez/BeatShell", color = c.faint, fontSize = 13.sp, lineHeight = 19.sp, textAlign = TextAlign.Center)
            Spacer(Modifier.height(16.dp))
        }
    }
}

/** Paleta de la app: la interfaz cambia al momento y el icono del lanzador, al salir. */
@Composable
private fun PalettePicker(vm: MainViewModel) {
    val c = LocalBs.current
    val selected = LocalPalette.current
    Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)) {
        Text("Color de la app", fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text)
        Text("Cambia toda la interfaz y también el icono. El de la pantalla de inicio se actualiza al salir de BeatShell.", color = c.muted, fontSize = 13.sp, lineHeight = 18.sp)
        Spacer(Modifier.height(12.dp))
        Column(Modifier.widthIn(max = 420.dp).fillMaxWidth().selectableGroup(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            AppPalette.entries.chunked(3).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    row.forEach { p ->
                        val on = p == selected
                        Column(
                            Modifier.weight(1f).clip(RoundedCornerShape(20.dp))
                                .background(if (on) c.accent.copy(alpha = 0.16f) else androidx.compose.ui.graphics.Color.Transparent)
                                .selectable(on, role = Role.RadioButton) { vm.library.setPalette(p.id) }
                                .padding(vertical = 10.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            val shape = RoundedCornerShape(17.dp)
                            LogoMark(Modifier.size(62.dp).clip(shape)
                                .border(if (on) 2.dp else 1.dp, if (on) c.accent else c.hairline, shape), p)
                            Spacer(Modifier.height(7.dp))
                            Text(p.label, color = if (on) c.accent else c.text, fontSize = 13.sp, maxLines = 1,
                                fontWeight = if (on) FontWeight.SemiBold else FontWeight.Medium)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingsGroup(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.widthIn(max = 720.dp).padding(horizontal = 16.dp)) {
        Text(title, color = LocalBs.current.muted, fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(start = 14.dp, top = 14.dp, bottom = 7.dp).semantics { heading() })
        Column(Modifier.fillMaxWidth().frost(RoundedCornerShape(26.dp)).padding(4.dp), content = content)
    }
}

@Composable
private fun SwitchRow(title: String, text: String, checked: Boolean, enabled: Boolean = true, onChange: (Boolean) -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).toggleable(checked, enabled = enabled, role = Role.Switch, onValueChange = onChange).heightIn(min = 56.dp).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = c.text)
            Text(text, color = c.muted, fontSize = 13.sp, lineHeight = 18.sp)
        }
        Spacer(Modifier.width(14.dp))
        BsSwitch(checked, enabled)
    }
}

@Composable
internal fun BsSwitch(checked: Boolean, enabled: Boolean = true) {
    val c = LocalBs.current
    Switch(checked = checked, onCheckedChange = null, enabled = enabled,
        colors = SwitchDefaults.colors(checkedTrackColor = c.accent, checkedThumbColor = c.accentText,
            uncheckedTrackColor = c.frost, uncheckedBorderColor = c.faint, uncheckedThumbColor = c.faint))
}

// ====================================================================== Cola
@Composable
fun QueueScreen(vm: MainViewModel, actions: TrackActions, ui: PlayerUi) {
    // Se abre por la canción que suena, con las dos anteriores a la vista.
    val list = rememberLazyListState(initialFirstVisibleItemIndex = if (ui.currentIndex > 3) ui.currentIndex - 1 else 0)
    GlassScreen(chrome = {}) {
        TrackList(
            tracks = ui.queue,
            currentKey = null,
            currentIndex = ui.currentIndex,
            queue = true,
            state = list,
            playing = ui.isPlaying,
            onClick = { vm.player.jump(it) },
            menu = { i, t ->
                actions.common(t, queueing = false) + listOfNotNull(
                    MenuAction("Subir", Icons.Rounded.ArrowUpward) { vm.player.move(i, i - 1) }.takeIf { i > 0 },
                    MenuAction("Bajar", Icons.Rounded.ArrowDownward) { vm.player.move(i, i + 1) }.takeIf { i < ui.queue.lastIndex },
                    MenuAction("Quitar de la cola", Icons.Rounded.RemoveCircleOutline, danger = true) { vm.player.remove(i) },
                )
            },
            header = {
                PageHeader("Cola", if (ui.queue.isEmpty()) null else summary(ui.queue) + (if (ui.shuffle) " · aleatorio" else ""),
                    actions = if (ui.queue.isEmpty()) null else ({
                        PillButton("Guardar", icon = Icons.Rounded.LibraryAdd) { actions.addToPlaylist(ui.queue) }
                        if (ui.queue.size > 1) PillButton("Vaciar") { vm.player.clearQueue() }
                    }))
            },
            empty = "La cola está vacía. Busca algo para empezar.",
            emptyIcon = Icons.AutoMirrored.Rounded.QueueMusic,
        )
    }
}
