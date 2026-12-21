package io.github.idaxdiosmiguez.beatshell.ui

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.LibraryMusic
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.liked
import io.github.idaxdiosmiguez.beatshell.core.sameAs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class Tab(val label: String, val icon: ImageVector) {
    SEARCH("Buscar", Icons.Rounded.Search),
    LIBRARY("Biblioteca", Icons.Rounded.LibraryMusic),
    QUEUE("Cola", Icons.AutoMirrored.Rounded.QueueMusic),
}

class AppActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()
    private val pendingIntent = MutableStateFlow<Intent?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        // Los iconos de la barra de estado van con la paleta, no con el sistema («Claro» es clara siempre).
        // Se vuelve a preguntar al girar la pantalla, así que tiene que saber siempre la de ahora.
        var dark = true
        fun bars() = SystemBarStyle.auto(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT) { dark }.let { enableEdgeToEdge(it, it) }
        bars()
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) pendingIntent.value = intent
        setContent {
            val reduce by vm.library.reduceGlass.collectAsState()
            val palette by vm.library.palette.collectAsState()
            BeatShellTheme(AppPalette.of(palette), reduce) {
                val now = LocalBs.current.dark
                LaunchedEffect(now) {
                    dark = now
                    bars()
                    if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false
                }
                App(vm, pendingIntent)
            }
        }
    }

    /** Se ha abierto otra pantalla desde aquí (selector de fotos, de archivos, ajustes del sistema). */
    private var inOtherScreen = false

    override fun startActivityForResult(intent: Intent, requestCode: Int, options: Bundle?) {
        inOtherScreen = true
        super.startActivityForResult(intent, requestCode, options)
    }

    override fun onResume() {
        super.onResume()
        inOtherScreen = false
    }

    /**
     * El icono elegido en Ajustes se pone al salir: cambiarlo con la app delante la cierra, porque
     * Android descarta la tarea del icono que desaparece. La música sigue: va en su servicio.
     */
    override fun onStop() {
        super.onStop()
        val screenOn = getSystemService(PowerManager::class.java).isInteractive
        if (!isChangingConfigurations && !inOtherScreen && screenOn) {
            AppPalette.apply(this, AppPalette.of(vm.library.palette.value))
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        pendingIntent.value = intent
    }

    companion object {
        const val ACTION_OPEN_PLAYER = "io.github.idaxdiosmiguez.beatshell.OPEN_PLAYER"
        const val ACTION_OPEN_DOWNLOADS = "io.github.idaxdiosmiguez.beatshell.OPEN_DOWNLOADS"
    }
}

/** Archivo (una playlist compartida) que se ha abierto con BeatShell o mandado a ella. */
internal fun sharedFile(intent: Intent): Uri? = when (intent.action) {
    Intent.ACTION_SEND -> IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)
    Intent.ACTION_VIEW -> intent.data
    else -> null
}?.takeIf { it.scheme == "content" }

/** Texto o enlace que otra app ha compartido o abierto con BeatShell. */
internal fun sharedText(intent: Intent): String? = when (intent.action) {
    Intent.ACTION_SEND -> intent.getStringExtra(Intent.EXTRA_TEXT) ?: intent.getStringExtra(Intent.EXTRA_SUBJECT)
    Intent.ACTION_VIEW -> intent.dataString
    else -> null
}?.takeIf { it.isNotBlank() }

private val audioPermission =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) Manifest.permission.READ_MEDIA_AUDIO
    else Manifest.permission.READ_EXTERNAL_STORAGE

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun App(vm: MainViewModel, intents: MutableStateFlow<Intent?>) {
    val c = LocalBs.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val ui by vm.player.state.collectAsState()
    val downloads by vm.library.downloads.collectAsState()
    var tab by rememberSaveable { mutableStateOf(Tab.SEARCH) }
    var libPage by rememberSaveable(stateSaver = LibPage.saver) { mutableStateOf(LibPage.Home) }
    var expanded by rememberSaveable { mutableStateOf(false) }
    val overlay = remember { OverlayState() }
    val snackbar = remember { SnackbarHostState() }

    val playlists by vm.library.playlists.collectAsState()
    fun newPlaylist(tracks: List<Track>) = overlay.input("Nueva playlist", confirm = "Crear") { vm.newPlaylist(it, tracks) }
    val actions = remember(vm) {
        TrackActions(vm,
            addToPlaylist = { tracks ->
                overlay.show(OverlaySpec.PickPlaylist(tracks.size, vm.library.playlists.value.filterNot { it.isFolder },
                    onNew = { newPlaylist(tracks) }, onPick = { vm.addToPlaylist(it.id, tracks) }))
            },
            chooseVersion = { t ->
                overlay.show(OverlaySpec.PickVersion(t, vm.library.match(t.key)?.videoId, load = { Py.matchCandidates(t) }) { vm.chooseVersion(t, it) })
            })
    }
    LaunchedEffect(Unit) {
        // Al importar una sola playlist, se abre en la biblioteca.
        vm.imported.collect { id ->
            tab = Tab.LIBRARY; expanded = false
            libPage = if (id.isEmpty()) LibPage.Home else LibPage.Saved(id)
        }
    }

    // Al volver de Spotify con el enlace del perfil copiado (el portapapeles solo se lee con el foco).
    val focused = LocalWindowInfo.current.isWindowFocused
    var resumed by remember { mutableIntStateOf(0) }
    LaunchedEffect(focused, resumed) { if (focused) vm.takeCopiedProfile(context) }

    // Al cambiar de pantalla se deja de escribir: el teclado no se queda encima de otra.
    val focusManager = LocalFocusManager.current
    LaunchedEffect(tab, libPage, expanded) { focusManager.clearFocus() }

    LaunchedEffect(Unit) { vm.showSearch.collect { tab = Tab.SEARCH; expanded = false } }

    // ------------------------------------------------------------------ permisos
    fun audioGranted() = ContextCompat.checkSelfPermission(context, audioPermission) == PackageManager.PERMISSION_GRANTED
    var hasAudio by remember { mutableStateOf(audioGranted()) }
    LifecycleResumeEffect(Unit) {  // al volver de los ajustes del sistema
        hasAudio = audioGranted()
        resumed++
        vm.sync.checkAll()
        onPauseOrDispose { }
    }
    val audioLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        hasAudio = granted
        // Denegado para siempre: Android ya no pregunta, solo se puede cambiar en los ajustes.
        if (!granted && context is Activity && !ActivityCompat.shouldShowRequestPermissionRationale(context, audioPermission)) {
            runCatching {
                context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
            }
            vm.toast("Activa «Música y audio» en Permisos")
        }
    }
    val notifLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    LaunchedEffect(Unit) {
        // Android 13+: sin este permiso no se ve la notificación con los controles.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) notifLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    // ------------------------------------------------------------------ importar / exportar
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        scope.launch {
            runCatching {
                withContext(Dispatchers.IO) {
                    // "wt": si se elige un archivo que ya existía, que no quede su final pegado detrás.
                    context.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(vm.library.exportJson().toByteArray()) }
                }
            }.onSuccess { vm.toast("Playlists exportadas") }.onFailure { vm.toast("No se pudo exportar") }
        }
    }
    val importLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) vm.openFile(uri)
    }

    // ------------------------------------------------------------------ intents
    val pending by intents.collectAsState()
    LaunchedEffect(pending) {
        val intent = pending ?: return@LaunchedEffect
        intents.value = null
        when (intent.action) {
            AppActivity.ACTION_OPEN_PLAYER -> { overlay.dismiss(); expanded = true }
            AppActivity.ACTION_OPEN_DOWNLOADS -> { overlay.dismiss(); tab = Tab.LIBRARY; libPage = LibPage.Downloads; expanded = false }
            else -> sharedFile(intent)?.let { overlay.dismiss(); vm.openFile(it) } ?: sharedText(intent)?.let {
                overlay.dismiss()
                tab = Tab.SEARCH; expanded = false
                vm.submit(it)
            }
        }
    }

    LaunchedEffect(Unit) {
        vm.toasts.collect {
            snackbar.currentSnackbarData?.dismiss()
            launch { snackbar.showSnackbar(it, duration = if (it.length > 70) SnackbarDuration.Long else SnackbarDuration.Short) }
        }
    }

    // El último que se declara manda: primero las pestañas, luego la página y por último el reproductor.
    BackHandler(enabled = tab != Tab.SEARCH) { tab = Tab.SEARCH }
    BackHandler(enabled = tab == Tab.LIBRARY && libPage != LibPage.Home) { libPage = LibPage.Home }

    // ------------------------------------------------------------------ dibujo
    val ambient = rememberLayerBackdrop()   // fondo
    val screen = rememberLayerBackdrop()    // fondo + pantalla: lo ven las barras de abajo
    val everything = rememberLayerBackdrop()  // todo: lo ven las hojas y los avisos
    val density = LocalDensity.current
    var barsHeight by remember { mutableIntStateOf(0) }
    val top = WindowInsets.statusBars.union(WindowInsets.displayCutout).asPaddingValues().calculateTopPadding()
    val padding = PaddingValues(top = top, bottom = with(density) { barsHeight.toDp() } + 8.dp)
    val typing = WindowInsets.isImeVisible && overlay.current == null
    val isDownloaded: (Track) -> Boolean = remember(downloads) { { vm.library.isDownloaded(it) } }

    val liked = playlists.firstOrNull { it.liked }?.tracks
    val isLiked: (Track) -> Boolean = remember(liked) {
        val keys = liked.orEmpty().flatMapTo(HashSet()) { it.sameAs }
        val f: (Track) -> Boolean = { t -> keys.isNotEmpty() && t.sameAs.any { it in keys } }
        f
    }

    CompositionLocalProvider(LocalOverlay provides overlay, LocalIsDownloaded provides isDownloaded, LocalIsLiked provides isLiked) {
        Box(Modifier.fillMaxSize().background(c.bg)) {
            Box(
                Modifier.fillMaxSize()
                    .then(if (overlay.current != null || snackbar.currentSnackbarData != null) Modifier.backdropSource(everything) else Modifier)
                    .then(if (overlay.current != null) Modifier.clearAndSetSemantics { } else Modifier),  // con una hoja abierta, TalkBack solo la lee a ella
            ) {
                Box(
                    Modifier.fillMaxSize().backdropSource(screen)
                        .then(if (expanded && ui.current != null) Modifier.clearAndSetSemantics { } else Modifier),
                ) {
                    Ambient(ui.current?.cover, Modifier.backdropSource(ambient))
                    CompositionLocalProvider(LocalBackdrop provides ambient, LocalScreenPadding provides padding) {
                        Box(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.displayCutout).only(WindowInsetsSides.Horizontal))) {
                            Screens(vm, tab, libPage, actions, ui, hasAudio, open = { libPage = it },
                            requestAudio = { audioLauncher.launch(audioPermission) },
                            onNewPlaylist = { newPlaylist(emptyList()) },
                            onImport = { importLauncher.launch(arrayOf("application/json", "text/plain", "*/*")) },
                            onExport = {
                                if (vm.library.playlists.value.isEmpty()) vm.toast("No hay playlists que exportar")
                                else exportLauncher.launch("playlists.json")
                            },
                            onImportSpotify = {
                                overlay.input("Importar de Spotify", clipboardLink(context), "Importar",
                                    hint = "Tu nombre tal y como sale en Spotify, o el enlace de un perfil, una playlist o un álbum. De un perfil eliges qué playlists añadir.",
                                    placeholder = "Nombre o enlace") {
                                    when {
                                        isSpotifyLink(it) -> vm.importSpotify(it)
                                        spotifyName(it) != null && !looksLikeLink(it) -> vm.findPeople(it)
                                        else -> vm.toast("Eso no es un nombre ni un enlace de Spotify")
                                    }
                                }
                            })
                        }
                    }
                }
                CompositionLocalProvider(LocalBackdrop provides screen) {
                    Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                        .then(if (expanded && ui.current != null) Modifier.clearAndSetSemantics { } else Modifier)) {
                        // El contenido se funde con el fondo detrás de las barras.
                        Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(with(density) { barsHeight.toDp() } + 24.dp)
                            .background(Brush.verticalGradient(listOf(Color.Transparent, c.bg.copy(alpha = 0.72f)))))
                        BottomBars(vm, ui, tab, hidden = typing, modifier = Modifier.align(Alignment.BottomCenter).onSizeChanged { barsHeight = it.height },
                            onExpand = { expanded = true }) {
                            if (tab == it && it == Tab.LIBRARY) libPage = LibPage.Home
                            tab = it
                        }
                    }
                }
                AnimatedVisibility(
                    visible = expanded && ui.current != null,
                    enter = slideInVertically(spring(dampingRatio = 0.9f, stiffness = 380f)) { it },
                    exit = slideOutVertically(tween(260)) { it },
                ) {
                    BackHandler(enabled = overlay.current == null) { expanded = false }  // con un menú encima, Atrás es del menú
                    val sound by vm.library.sound.collectAsState()
                    FullPlayer(ui, vm.player, sound, onCollapse = { expanded = false }, onQueue = { expanded = false; tab = Tab.QUEUE },
                        onEqualizer = { overlay.show(OverlaySpec.Equalizer(vm.library)) }, onDj = vm::toggleDj,
                        onLike = { ui.current?.let(vm::like) }) {
                        ui.current?.let { t -> overlay.menu(t.title, t.displayArtist, t.cover, actions = actions.common(t, queueing = false)) }
                    }
                }
            }
            CompositionLocalProvider(LocalBackdrop provides everything) {
                OverlayHost(overlay)
                val searched by vm.webSearch.collectAsState()
                searched?.let { SpotifyWebSearch(it, onProfile = vm::takeWebProfile, onSignedIn = vm::spotifySignedIn, onToast = vm::toast, onClose = { vm.webSearch.value = null }) }
                // Con el reproductor abierto salen por arriba: abajo taparían sus botones.
                if (expanded && ui.current != null) Toasts(snackbar, Modifier.align(Alignment.TopCenter).padding(top = top + 64.dp))
                else Toasts(snackbar, Modifier.align(Alignment.BottomCenter).imePadding()
                    .padding(bottom = if (typing) 28.dp else with(density) { barsHeight.toDp() } + 10.dp))
            }
        }
    }
}

private fun clipboardLink(context: android.content.Context): String {
    val clip = (context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
        .primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)?.toString().orEmpty()
    return spotifyLinkIn(clip).orEmpty()
}

@Composable
private fun Screens(
    vm: MainViewModel, tab: Tab, libPage: LibPage, actions: TrackActions, ui: PlayerUi, hasAudio: Boolean,
    open: (LibPage) -> Unit, requestAudio: () -> Unit, onNewPlaylist: () -> Unit, onImport: () -> Unit,
    onExport: () -> Unit, onImportSpotify: () -> Unit,
) {
    val saved = rememberSaveableStateHolder()  // cada pantalla recuerda por dónde iba
    val home = { open(LibPage.Home) }
    AnimatedContent(
        tab to (if (tab == Tab.LIBRARY) libPage else LibPage.Home),
        transitionSpec = { fadeIn(tween(200, 40)) + scaleIn(tween(240), initialScale = 0.98f) togetherWith fadeOut(tween(110)) },
        contentKey = { (t, p) -> "$t/${p.route}" }, label = "screen",
    ) { (t, page) ->
        saved.SaveableStateProvider("$t/${page.route}") {
            when (t) {
                Tab.SEARCH -> SearchScreen(vm, actions, ui)
                Tab.QUEUE -> QueueScreen(vm, actions, ui)
                Tab.LIBRARY -> when (page) {
                    LibPage.Home -> LibraryHome(vm, open, onNewPlaylist, onImport, onExport, onImportSpotify)
                    LibPage.Local -> LocalScreen(vm, actions, ui, hasAudio, requestAudio, home)
                    LibPage.Downloads -> DownloadsScreen(home)
                    LibPage.Settings -> SettingsScreen(vm, home)
                    is LibPage.Saved -> SavedPlaylistScreen(vm, actions, page.id, ui, home)
                }
            }
        }
    }
}

/** Minirreproductor y pestañas, flotando. En horizontal se ponen en la misma fila. */
@Composable
private fun BottomBars(
    vm: MainViewModel, ui: PlayerUi, tab: Tab, hidden: Boolean, modifier: Modifier, onExpand: () -> Unit, onTab: (Tab) -> Unit,
) {
    val insets = WindowInsets.systemBars.union(WindowInsets.displayCutout).only(WindowInsetsSides.Horizontal)
        .union(WindowInsets.navigationBars.only(WindowInsetsSides.Bottom))
    AnimatedVisibility(!hidden, modifier, enter = fadeIn() + slideInVertically { it / 2 }, exit = fadeOut(tween(90))) {
        BoxWithConstraints(Modifier.fillMaxWidth().windowInsetsPadding(insets).padding(horizontal = 14.dp).padding(top = 8.dp, bottom = 8.dp),
            contentAlignment = Alignment.BottomCenter) {
            if (maxWidth > 600.dp) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (ui.current != null) MiniPlayer(ui, vm.player, onExpand, Modifier.weight(1f, fill = false).widthIn(max = 460.dp))
                    TabBar(tab, onTab, Modifier.width(320.dp))
                }
            } else {
                Column(Modifier.widthIn(max = 480.dp)) {
                    AnimatedVisibility(ui.current != null, enter = fadeIn() + expandVertically(), exit = fadeOut() + shrinkVertically()) {
                        Column { MiniPlayer(ui, vm.player, onExpand); Spacer(Modifier.height(10.dp)) }
                    }
                    TabBar(tab, onTab)
                }
            }
        }
    }
}

@Composable
private fun TabBar(selected: Tab, onTab: (Tab) -> Unit, modifier: Modifier = Modifier) {
    val c = LocalBs.current
    val shape = RoundedCornerShape(50)
    BoxWithConstraints(modifier.fillMaxWidth().height(62.dp).glass(shape).padding(5.dp)) {
        val cell = maxWidth / Tab.entries.size
        // La gota que marca la pestaña se estira hacia donde va.
        val pos by animateFloatAsState(selected.ordinal.toFloat(), spring(dampingRatio = 0.68f, stiffness = 380f), label = "tab")
        val stretch = kotlin.math.abs(pos - selected.ordinal).coerceAtMost(1f)
        Box(Modifier.offset { androidx.compose.ui.unit.IntOffset((cell.toPx() * pos).toInt(), 0) }.width(cell).fillMaxHeight()
            .graphicsLayer { scaleX = 1f + stretch * 0.12f; scaleY = 1f - stretch * 0.1f }
            .clip(shape).background(c.text.copy(alpha = if (c.dark) 0.13f else 0.08f)))
        Row(Modifier.fillMaxSize().selectableGroup()) {
            Tab.entries.forEach { t ->
                val on = t == selected
                Column(
                    Modifier.weight(1f).fillMaxHeight().clip(shape)
                        .selectable(on, remember { MutableInteractionSource() }, indication = null, role = Role.Tab) { onTab(t) },
                    horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
                ) {
                    Icon(t.icon, null, tint = if (on) c.accent else c.text, modifier = Modifier.size(24.dp))
                    Text(t.label, color = if (on) c.accent else c.text, fontSize = 11.sp, lineHeight = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                }
            }
        }
    }
}

@Composable
private fun Toasts(state: SnackbarHostState, modifier: Modifier) {
    val c = LocalBs.current
    SnackbarHost(state, modifier.padding(horizontal = 16.dp)) { data ->
        Box(Modifier.widthIn(max = 480.dp).glass(RoundedCornerShape(26.dp), GlassLevel.Sheet)
            .semantics { liveRegion = LiveRegionMode.Polite }.padding(horizontal = 20.dp, vertical = 14.dp)) {
            Text(data.visuals.message, color = c.text, fontSize = 14.sp, lineHeight = 19.sp, fontWeight = FontWeight.Medium)
        }
    }
}
