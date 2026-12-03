package io.github.idaxdiosmiguez.beatshell

import android.Manifest
import android.content.Intent
import android.os.Build
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.assertIsNotFocused
import androidx.compose.ui.test.assertIsOff
import androidx.compose.ui.test.assertIsOn
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasStateDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isToggleable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performImeAction
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.click
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.semantics.SemanticsActions
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.GrantPermissionRule
import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.MixStyle
import io.github.idaxdiosmiguez.beatshell.core.SharedPlaylist
import io.github.idaxdiosmiguez.beatshell.core.SyncMode
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Transition
import io.github.idaxdiosmiguez.beatshell.ui.AppActivity
import io.github.idaxdiosmiguez.beatshell.ui.AppPalette
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** La app entera, tocándola como un usuario. Sin red. */
@RunWith(AndroidJUnit4::class)
class UiTest {
    @get:Rule(order = 0) val permissions: GrantPermissionRule =
        if (Build.VERSION.SDK_INT >= 33) GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS, Manifest.permission.READ_MEDIA_AUDIO)
        else GrantPermissionRule.grant(Manifest.permission.READ_EXTERNAL_STORAGE)
    @get:Rule(order = 1) val rule = createAndroidComposeRule<AppActivity>()

    private val lib get() = Library.get(appContext)
    private fun tab(name: String) = rule.onNode(hasText(name) and androidx.compose.ui.test.SemanticsMatcher.keyIsDefined(androidx.compose.ui.semantics.SemanticsProperties.Selected))
    private fun button(text: String) = rule.onNode(hasText(text) and hasClickAction())
    private fun waitText(text: String) = rule.waitUntil("«$text»", 10_000) { rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty() }
    private fun desc(d: String) = rule.onNodeWithContentDescription(d)
    private fun waitDesc(d: String) = rule.waitUntil("[$d]", 10_000) { rule.onAllNodes(hasContentDescription(d)).fetchSemanticsNodes().isNotEmpty() }

    private fun back() { rule.waitForIdle(); onMain { rule.activity.onBackPressedDispatcher.onBackPressed() }; rule.waitForIdle() }

    @Before fun clean() {
        resetPlayer()
        onMain { cleanLibrary() }
    }

    private fun openPlaylist(vararg names: String): String {
        val p = lib.create("Mi lista", names.map { localTrack(it) })
        tab("Biblioteca").performClick()
        waitText("Mi lista")
        button("Mi lista").performScrollTo().performClick()
        waitText("Reproducir")
        return p.id
    }

    @Test fun pestanas_y_boton_atras() {
        tab("Buscar").assertIsSelected()
        tab("Cola").performClick(); tab("Cola").assertIsSelected()
        tab("Biblioteca").performClick()
        button("Ajustes").performClick(); waitText("Arranque instantáneo")
        back(); waitText("Playlists")
        back(); tab("Buscar").assertIsSelected()
    }

    @Test fun crear_renombrar_y_eliminar_playlist() {
        tab("Biblioteca").performClick()
        desc("Nueva playlist").performClick()
        rule.onNode(hasSetTextAction()).performTextInput("Verano")
        button("Crear").performClick()
        waitText("«Verano» creada")
        button("Verano").performClick()
        waitText("Esta playlist está vacía")
        desc("Opciones de la playlist").performClick()
        button("Renombrar").performClick()
        rule.onNode(hasSetTextAction()).performTextReplacement("Invierno")
        rule.onNode(hasSetTextAction()).performImeAction()
        waitText("Invierno")
        desc("Opciones de la playlist").performClick()
        button("Eliminar playlist").performClick()
        button("Cancelar").performClick()
        assertEquals(1, lib.playlists.value.size)
        desc("Opciones de la playlist").performClick()
        button("Eliminar playlist").performClick()
        button("Eliminar").performClick()
        waitText("Guarda playlists")
        assertTrue(lib.playlists.value.isEmpty())
    }

    @Test fun el_dialogo_no_acepta_un_nombre_vacio() {
        tab("Biblioteca").performClick()
        desc("Nueva playlist").performClick()
        rule.onNode(hasSetTextAction()).performTextInput("   ")
        rule.onNode(hasSetTextAction()).performImeAction()
        rule.onNodeWithText("Nueva playlist").assertIsDisplayed()
        button("Cancelar").performClick()
        assertTrue(lib.playlists.value.isEmpty())
    }

    @Test fun reproducir_una_playlist_y_manejar_el_reproductor() {
        openPlaylist("Uno", "Dos", "Tres")
        button("Reproducir").performClick()
        waitDesc("Pausa")
        rule.onNode(hasStateDescription("Sonando")).assertExists()
        // Se abre desde la cápsula de abajo.
        rule.onNode(androidx.compose.ui.test.SemanticsMatcher("abre el reproductor") {
            it.config.getOrElseNullable(SemanticsActions.OnClick) { null }?.label == "Abrir el reproductor"
        }).performClick()
        waitText("1 de 3")
        desc("Siguiente").performClick(); waitText("2 de 3")
        desc("Anterior").performClick(); waitText("1 de 3")
        desc("Pausa").performClick(); waitDesc("Reproducir")
        desc("Reproducir").performClick(); waitDesc("Pausa")
        desc("Repetir").performClick(); rule.waitUntil(5_000) { rule.onAllNodes(hasStateDescription("Toda la cola")).fetchSemanticsNodes().isNotEmpty() }
        desc("Repetir").performClick(); rule.waitUntil(5_000) { rule.onAllNodes(hasStateDescription("Una canción")).fetchSemanticsNodes().isNotEmpty() }
        desc("Repetir").performClick()
        desc("Aleatorio").performClick(); rule.waitUntil(5_000) { rule.onAllNodes(hasStateDescription("Activado")).fetchSemanticsNodes().isNotEmpty() }
        desc("Aleatorio").performClick()
        // La barra se puede tocar y también mover con TalkBack.
        desc("Posición de la canción").performSemanticsAction(SemanticsActions.SetProgress) { it(0.5f) }
        waitText("0:15")
        desc("Posición de la canción").performTouchInput { down(centerLeft); up() }
        waitText("0:00")
        desc("Ver la cola").performClick()
        tab("Cola").assertIsSelected()
    }

    @Test fun cerrar_el_reproductor_arrastrando_y_con_atras() {
        openPlaylist("Uno", "Dos")
        button("Reproducir").performClick()
        waitDesc("Pausa")
        fun expand() {
            rule.onNode(androidx.compose.ui.test.SemanticsMatcher("abre") { it.config.getOrElseNullable(SemanticsActions.OnClick) { null }?.label == "Abrir el reproductor" }).performClick()
            waitText("de 2")
        }
        fun gone() = rule.waitUntil("cerrado", 5_000) { rule.onAllNodes(hasContentDescription("Posición de la canción")).fetchSemanticsNodes().isEmpty() }
        expand(); back(); gone()
        expand(); desc("Cerrar").performClick(); gone()
        expand(); rule.onNodeWithText("1 de 2").performTouchInput { swipeDown(startY = 0f, endY = 1500f, durationMillis = 200) }; gone()
    }

    @Test fun menu_de_una_cancion() {
        val id = openPlaylist("Uno", "Dos", "Tres")
        fun order() = lib.playlist(id)!!.tracks.joinToString { it.title }
        desc("Opciones de Uno").performScrollTo().performClick()
        button("Bajar").performClick()
        rule.waitUntil { order() == "Dos, Uno, Tres" }
        desc("Opciones de Tres").performScrollTo().performClick()
        button("Subir").performClick()
        rule.waitUntil { order() == "Dos, Tres, Uno" }
        // Pulsación larga abre el mismo menú.
        rule.onNode(hasText("Uno") and hasClickAction()).performScrollTo().performTouchInput { longClick() }
        button("Quitar de la playlist").performClick()
        rule.waitUntil { order() == "Dos, Tres" }
        desc("Opciones de Dos").performScrollTo().performClick()
        button("Añadir a playlist…").performClick()
        button("Nueva playlist").performClick()
        rule.onNode(hasSetTextAction()).performTextInput("Otra")
        button("Crear").performClick()
        rule.waitUntil { lib.playlists.value.any { it.name == "Otra" && it.tracks.single().title == "Dos" } }
        // Añadirla otra vez avisa en vez de duplicarla.
        desc("Opciones de Dos").performScrollTo().performClick()
        button("Añadir a playlist…").performClick()
        button("Otra").performClick()
        waitText("Ya estaba en «Otra»")
        // El menú se cierra con Atrás sin hacer nada.
        desc("Opciones de Dos").performScrollTo().performClick()
        back()
        rule.waitUntil { rule.onAllNodesWithText("Quitar de la playlist").fetchSemanticsNodes().isEmpty() }
        assertEquals("Dos, Tres", order())
    }

    @Test fun la_cola() {
        openPlaylist("Uno", "Dos", "Tres")
        button("Reproducir").performClick()
        waitDesc("Pausa")
        tab("Cola").performClick()
        waitText("3 canciones")
        desc("Opciones de Tres").performClick()
        button("Quitar de la cola").performClick()
        waitText("2 canciones")
        rule.onNode(hasText("Dos") and hasClickAction()).performClick()
        rule.waitUntil(5_000) { rule.onAllNodes(hasText("Dos") and hasStateDescription("Sonando")).fetchSemanticsNodes().isNotEmpty() }
        button("Guardar").performClick()
        button("Nueva playlist").performClick()
        rule.onNode(hasSetTextAction()).performTextInput("De la cola")
        button("Crear").performClick()
        rule.waitUntil { lib.playlists.value.any { it.name == "De la cola" && it.tracks.size == 2 } }
        button("Vaciar").performClick()
        waitText("1 canción")
    }

    @Test fun ajustes_cambian_al_momento() {
        tab("Biblioteca").performClick()
        button("Ajustes").performClick()
        waitText("Arranque instantáneo")
        fun switch(t: String) = rule.onNode(isToggleable() and hasText(t))
        switch("Arranque instantáneo").performScrollTo().assertIsOn().performClick().assertIsOff()
        assertEquals(false, lib.fastStart)
        switch("Reducir transparencia").assertIsOff().performSemanticsAction(SemanticsActions.OnClick).assertIsOn()
        assertTrue(lib.reduceGlass.value)
        // Sin cristal se sigue pudiendo usar todo.
        back()
        desc("Más opciones").performClick()
        button("Importar archivo de playlists").assertIsDisplayed()
    }

    @Test fun ecualizador_y_modo_dj_desde_el_reproductor_y_ajustes() {
        openPlaylist("Uno", "Dos")
        button("Reproducir").performClick()
        waitDesc("Pausa")
        rule.onNode(androidx.compose.ui.test.SemanticsMatcher("abre") { it.config.getOrElseNullable(SemanticsActions.OnClick) { null }?.label == "Abrir el reproductor" }).performClick()
        waitDesc("Ecualizador")
        desc("Ecualizador").performClick()
        waitText("Sin cambios: el sonido tal cual")
        button("Graves+").performClick()
        waitText("Más pegada en los bajos")
        assertEquals("Graves+", lib.sound.value.preset)
        // Tocar una banda parte del ajuste elegido.
        desc("1k hercios").performSemanticsAction(SemanticsActions.SetProgress) { it(-4f) }
        waitText("Tu propio ajuste")
        assertEquals(listOf(6f, 5f, 4f, 2f, 0f, -4f, 0f, 0f, 0f, 0f), lib.sound.value.gains)
        desc("31 hercios").performTouchInput { down(center); moveBy(androidx.compose.ui.geometry.Offset(0f, -60f)); moveBy(androidx.compose.ui.geometry.Offset(0f, -400f)); up() }
        rule.waitUntil { lib.sound.value.gains[0] == 12f }
        back()
        desc("Modo DJ").performClick()
        waitText("Modo DJ: fundidos de 8 s")
        assertTrue(lib.sound.value.dj)
        back()
        back()  // de la playlist a la biblioteca
        button("Ajustes").performClick()
        rule.onNode(isToggleable() and hasText("Modo DJ")).performScrollTo().assertIsOn()
        desc("Fundido más corto").performScrollTo().performClick()
        waitText("Fundido de 7 s")
        rule.onNode(isToggleable() and hasText("Modo DJ")).performScrollTo().performClick().assertIsOff()
        assertEquals(7, lib.sound.value.crossfade)
    }

    @Test fun el_icono_cambia_de_color_al_salir_de_la_app() {
        fun launcherIcons() = appContext.packageManager.queryIntentActivities(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(appContext.packageName), 0).map { it.activityInfo.name.substringAfterLast('.') }
        assertEquals(listOf("MainActivity"), launcherIcons())
        tab("Biblioteca").performClick()
        button("Ajustes").performClick()
        fun option(p: String) = rule.onNode(hasText(p) and hasClickAction())
        option("Game Boy").performScrollTo().assertIsSelected()
        rule.onNodeWithText("Software libre", substring = true).performScrollTo()  // que no quede debajo de las pestañas
        option("Sunset").performClick().assertIsSelected()
        assertEquals(listOf("MainActivity"), launcherIcons())  // con la app delante no se toca
        rule.activityRule.scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
        waitUntil("icono nuevo") { launcherIcons() == listOf("IconSunset") }
        // Siempre hay exactamente uno, sea cual sea la paleta.
        for (p in AppPalette.entries) {
            AppPalette.apply(appContext, p)
            assertEquals(p, AppPalette.shown(appContext))
            assertEquals(1, launcherIcons().size)
            assertEquals(false, AppPalette.apply(appContext, p))
        }
        AppPalette.apply(appContext, AppPalette.DEFAULT)
        rule.activityRule.scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED)
    }

    @Test fun importar_de_spotify_rechaza_otros_enlaces() {
        tab("Biblioteca").performClick()
        button("Importar de Spotify").performClick()
        rule.onNode(hasSetTextAction()).performTextReplacement("https://example.com")
        button("Importar").performClick()
        waitText("Eso no es un nombre ni un enlace de Spotify")
    }

    @Test fun compartir_un_enlace_que_no_vale_lo_explica() {
        val launch = rule.activity.intent
        rule.activity.startActivity(Intent(rule.activity, AppActivity::class.java).setAction(Intent.ACTION_SEND)
            .setType("text/plain").putExtra(Intent.EXTRA_TEXT, "Mira https://example.com/x"))
        rule.waitUntil("error", 40_000) { rule.onAllNodesWithText("no es de YouTube ni de Spotify", substring = true).fetchSemanticsNodes().isNotEmpty() }
        back()  // atrás limpia la búsqueda en vez de cerrar la app
        waitText("Busca lo que quieras escuchar")
        rule.activity.intent = launch  // ActivityScenario reconoce la actividad por su intent
    }

    @NeedsNetwork
    @Test fun buscar_por_nombre_de_spotify_y_elegir_playlists() {
        button("Perfil de Spotify").performClick().assertIsSelected()
        val field = rule.onNode(hasSetTextAction())
        field.performTextInput("a/b")
        field.performImeAction()
        waitText("Escribe tu nombre de Spotify")
        field.performTextReplacement("Spotify España")  // el nombre que se ve, no el usuario
        field.performImeAction()
        rule.waitUntil("perfiles", 60_000) { rule.onAllNodesWithText("¿Cuál es?").fetchSemanticsNodes().isNotEmpty() }
        val me = hasText("@spotifyespaña") and hasClickAction()
        rule.onNode(me).performClick()
        waitText("Elige las playlists")
        button("No soy yo").performClick()  // vuelve a la lista de perfiles sin buscar otra vez
        waitText("¿Cuál es?")
        rule.onNode(me).performClick()
        rule.waitUntil("perfil", 60_000) { rule.onAllNodesWithText("Elige las playlists", substring = true).fetchSemanticsNodes().isNotEmpty() }
        assertTrue(rule.onAllNodes(hasText("Añadir", substring = true) and hasClickAction()).fetchSemanticsNodes().isEmpty())  // aún no hay nada marcado
        button("Elegir todas").performClick()
        button("Añadir 2 playlists").assertIsDisplayed()
        button("Favoritos").performClick().assertIsOff()  // está vacía
        button("Eighties").assertIsOn()
        button("Añadir 1 playlist").performClick()
        rule.waitUntil("añadida", 60_000) { lib.playlists.value.size == 1 }
        assertEquals("Eighties", lib.playlists.value[0].name)
        waitText("Reproducir")  // se abre la que se ha añadido
        // Al volver, el perfil sigue ahí y dice cuál tienes ya.
        tab("Buscar").performClick()
        waitText("Ya está en tu biblioteca")
        rule.onNode(hasSetTextAction()).performTextReplacement("noexisteesteusuario99881")
        rule.onNode(hasSetTextAction()).performImeAction()
        rule.waitUntil("nadie", 60_000) { rule.onAllNodesWithText("Falta un paso").fetchSemanticsNodes().isNotEmpty() }
        button("Pegar enlace").performScrollTo().assertIsDisplayed()
        button("Entrar y buscar").performScrollTo().performClick()
        waitText("Entra en Spotify")
        desc("Cerrar").performClick()
        waitText("Falta un paso")
    }

    @Test fun volver_de_spotify_con_el_enlace_copiado_abre_el_perfil() {
        val clips = appContext.getSystemService(android.content.ClipboardManager::class.java)
        fun copy(text: String) = rule.runOnUiThread { clips.setPrimaryClip(android.content.ClipData.newPlainText("", text)) }
        fun leaveAndBack() = rule.activityRule.scenario.run {
            moveToState(androidx.lifecycle.Lifecycle.State.STARTED); moveToState(androidx.lifecycle.Lifecycle.State.RESUMED)
        }
        val link = "https://open.spotify.com/user/spotifyespa%C3%B1a?si=abc"
        copy(link)  // de antes de buscar: no se toca
        // Spotify no se llega a abrir: solo se mira qué se le pide.
        val monitor = android.app.Instrumentation.ActivityMonitor(android.content.IntentFilter(Intent.ACTION_VIEW).apply {
            addDataScheme("spotify"); addDataScheme("https")
        }, android.app.Instrumentation.ActivityResult(0, null), true)
        val ins = androidx.test.platform.app.InstrumentationRegistry.getInstrumentation()
        ins.addMonitor(monitor)
        try {
            button("Perfil de Spotify").performClick()
            rule.onNode(hasSetTextAction()).performTextInput("noexiste99881 xq")
            rule.onNode(hasSetTextAction()).performImeAction()
            rule.waitUntil("nadie", 60_000) { rule.onAllNodesWithText("Falta un paso").fetchSemanticsNodes().isNotEmpty() }
            button("Abrir Spotify").performScrollTo().performClick()
            rule.waitForIdle()
            assertEquals(1, monitor.hits)
            leaveAndBack()
            button("Abrir Spotify").performScrollTo().assertIsDisplayed()
            copy("Mírame en Spotify $link")
            leaveAndBack()
            rule.waitUntil("perfil", 60_000) { rule.onAllNodesWithText("Elige las playlists", substring = true).fetchSemanticsNodes().isNotEmpty() }
            assertTrue("spotifyespaña" in lib.spotifyProfiles)
        } finally {
            ins.removeMonitor(monitor)
            lib.forgetSpotifyProfiles()
        }
    }

    @Test fun el_teclado_no_se_queda_al_cambiar_de_pantalla() {
        val field = rule.onNode(hasSetTextAction())
        field.performClick().assertIsFocused()
        field.performTextInput("estopa")
        // Con el gesto de atrás se esconde el teclado, pero el cursor sigue en el buscador.
        rule.runOnUiThread { rule.activity.window.run { androidx.core.view.WindowCompat.getInsetsController(this, decorView) }.hide(androidx.core.view.WindowInsetsCompat.Type.ime()) }
        rule.waitUntil("pestañas", 10_000) { rule.onAllNodes(hasText("Cola") and isSelectable()).fetchSemanticsNodes().isNotEmpty() }
        rule.onNode(hasSetTextAction()).assertIsFocused()
        tab("Cola").performClick()
        tab("Buscar").performClick()
        rule.onNode(hasSetTextAction()).assertIsNotFocused()
        // Al tocar lo de abajo también se deja de escribir.
        rule.onNode(hasSetTextAction()).performClick().assertIsFocused()
        rule.onNodeWithText("Busca lo que quieras escuchar").performTouchInput { click() }
        rule.onNode(hasSetTextAction()).assertIsNotFocused()
    }

    @Test fun borrar_el_texto_del_buscador() {
        val field = rule.onNode(hasSetTextAction())
        field.performTextInput("estopa")
        desc("Borrar").performClick()
        rule.onNodeWithText("Busca o pega un enlace").assertIsDisplayed()
    }

    @Test fun descarga_marcada_y_borrable_desde_el_menu() {
        val t = Track("Bajada", "Prueba", url = "https://www.youtube.com/watch?v=yyyyyyyyyyy", thumb = "file:///x")
        lib.putDownload(t, "file://${tone("bajada", 3)}")
        lib.create("Con descarga", listOf(t))
        tab("Biblioteca").performClick()
        button("Con descarga").performScrollTo().performClick()
        waitDesc("Descargada")
        desc("Opciones de Bajada").performClick()
        button("Quitar descarga").performClick()
        waitText("Descarga borrada")
        rule.waitUntil { rule.onAllNodes(hasContentDescription("Descargada")).fetchSemanticsNodes().isEmpty() }
        desc("Opciones de Bajada").performClick()
        button("Descargar").assertIsDisplayed()
    }

    @Test fun girar_la_pantalla_conserva_donde_estabas() {
        openPlaylist("Uno")
        rule.activityRule.scenario.recreate()
        waitText("Mi lista")
        desc("Opciones de la playlist").assertExists()
    }

    @Test fun musica_del_telefono() {
        tab("Biblioteca").performClick()
        button("Música del teléfono").performClick()
        rule.waitUntil("lista leída", 10_000) { rule.onAllNodesWithText("Leyendo", substring = true).fetchSemanticsNodes().isEmpty() }
        desc("Atrás").performClick()
        waitText("Playlists")
    }

    // ------------------------------------------------------------------ transiciones y sincronización
    private fun count(text: String) = rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().size
    private fun waitGone(text: String) = rule.waitUntil("sin «$text»", 10_000) { count(text) == 0 }

    @Test fun editar_transiciones_solo_con_el_ajuste_encendido() {
        val p = lib.create("Sesión", listOf(beatTrack("Uno", 120.0), beatTrack("Dos", 122.0), beatTrack("Tres", 124.0)))
        tab("Biblioteca").performClick()
        button("Sesión").performScrollTo().performClick()
        waitText("Reproducir")
        assertEquals(0, count("Transiciones"))
        back()
        button("Ajustes").performScrollTo().performClick()
        rule.onNode(hasText("Transiciones personalizadas") and isToggleable()).performScrollTo().performClick().assertIsOn()
        back()
        button("Sesión").performScrollTo().performClick()
        button("Transiciones").performClick()
        waitText("Sin transiciones")
        rule.onAllNodesWithText("Añadir transición")[0].performClick()
        waitText("Igualar el ritmo")  // leídas las dos canciones, la primera propuesta va con los golpes cuadrados
        var t = lib.playlist(p.id)!!.transitions.single()
        assertTrue("$t", t.sync && t.beat in 0.49..0.51)
        rule.onNode(hasText("Filtro") and hasClickAction()).performScrollTo().performClick()
        desc("Entra un poco después").performClick()
        desc("Duración").performSemanticsAction(SemanticsActions.SetProgress) { it(0.5f) }
        rule.waitUntil("guardada", 5_000) { lib.playlist(p.id)!!.transitions.single().let { it.style == MixStyle.FILTER && it.start > t.start && it.seconds > 12 } }
        t = lib.playlist(p.id)!!.transitions.single()
        desc("Transición siguiente").performClick()
        waitText("2 de 2")
        waitText("Añadir transición")
        back()
        waitText("Filtro · ")
        button("Mezclar todas").performScrollTo().performClick()
        rule.waitUntil("todas", 20_000) { lib.playlist(p.id)!!.transitions.size == 2 }
        assertTrue("la hecha a mano no se toca", t in lib.playlist(p.id)!!.transitions)
        waitText("2 de 2 transiciones")
        rule.onAllNodes(hasText("Filtro · ", substring = true) and hasClickAction())[0].performClick()
        waitText("Escuchar")
        button("Escuchar").performScrollTo().performClick()
        rule.waitUntil("se oye", 10_000) { rule.onAllNodes(hasText("Parar") and hasClickAction()).fetchSemanticsNodes().isNotEmpty() }
        desc("Quitar transición").performScrollTo().performClick()
        rule.waitUntil("quitada", 5_000) { lib.playlist(p.id)!!.transitions.size == 1 }
    }

    @Test fun abrir_una_playlist_compartida_con_sus_transiciones() {
        val tracks = listOf(Track("Uno", "G", source = "spotify", spotifyUri = "spotify:track:1"), Track("Dos", "G", source = "spotify", spotifyUri = "spotify:track:2"))
        val mix = Transition("s:1", "s:2", MixStyle.ECHO, seconds = 5.0)
        val dir = java.io.File(appContext.cacheDir, "shared").apply { mkdirs() }
        val f = java.io.File(dir, "De un amigo.beatshell.json")
        f.writeText(SharedPlaylist("De un amigo", tracks, listOf(mix)).toJson().toString())
        val uri = androidx.core.content.FileProvider.getUriForFile(appContext, "${appContext.packageName}.files", f)
        val launch = rule.activity.intent
        fun open() = rule.activity.startActivity(Intent(rule.activity, AppActivity::class.java).setAction(Intent.ACTION_VIEW)
            .setDataAndType(uri, "application/json").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
        open()
        waitText("Reproducir")  // se abre la playlist
        val p = lib.playlists.value.single()
        assertEquals("De un amigo", p.name)
        assertEquals(listOf(mix), p.transitions)
        open()  // otra vez: ya la tienes
        waitText("Ya tenías")
        assertEquals(1, lib.playlists.value.size)
        rule.activity.intent = launch
    }

    @Test fun playlist_sincronizada_avisa_de_los_cambios_y_se_puede_dejar() {
        fun col(songs: String) = Collection("Semanal", songs.map { Track("Canción $it", "G", source = "spotify", spotifyUri = "spotify:track:$it") },
            "playlist", "spotify", url = "https://open.spotify.com/playlist/beatshellprueba")
        lib.importCollections(listOf(col("ABC")), SyncMode.ASK)
        val id = lib.playlists.value.single().id
        tab("Biblioteca").performClick()
        button("Semanal").performScrollTo().performClick()
        waitText("Sincronizada")
        assertEquals(0, count("Ha cambiado en Spotify"))
        lib.checkSync(id, col("ACDE"))
        waitText("Ha cambiado en Spotify")
        waitText("2 nuevas y 1 menos")
        button("Actualizar").assertIsDisplayed()
        lib.applySync(id, col("ACDE"))  // lo que hace el botón cuando Spotify contesta
        waitGone("Ha cambiado en Spotify")
        waitText("Canción E")
        button("Sincronizada").performClick()
        waitText("Sincronizar con Spotify")
        button("No sincronizar").performClick()
        rule.waitUntil("suelta", 5_000) { lib.playlist(id)!!.sync == null }
        assertEquals(4, lib.playlist(id)!!.tracks.size)
    }

    @Test fun icono_de_solo_en_beatshell_y_me_gusta() {
        val song = Track("Canción A", "G", source = "spotify", spotifyUri = "spotify:track:A")
        lib.importCollections(listOf(Collection("Semanal", listOf(song), "playlist", "spotify", url = "https://open.spotify.com/playlist/beatshellprueba")), SyncMode.ASK)
        val p = lib.playlists.value.single()
        lib.addTo(p.id, listOf(Track("Maqueta casera", "Canal", url = "https://www.youtube.com/watch?v=beatshell00")))
        tab("Biblioteca").performClick()
        assertEquals("sin inicio de sesión", 0, count("Entrar con Spotify"))
        button("Semanal").performScrollTo().performClick()
        waitDesc("Solo en BeatShell")
        assertEquals("solo la añadida", 1, rule.onAllNodes(hasContentDescription("Solo en BeatShell")).fetchSemanticsNodes().size)
        desc("Opciones de Maqueta casera").performScrollTo().performClick()
        button("Me gusta").performClick()
        waitDesc("Te gusta")
        assertEquals(listOf("Maqueta casera"), lib.likes!!.tracks.map { it.title })
        desc("Opciones de Maqueta casera").performClick()
        button("Ya no me gusta").performClick()
        rule.waitUntil("sin me gusta", 5_000) { lib.likes!!.tracks.isEmpty() }
    }
}
