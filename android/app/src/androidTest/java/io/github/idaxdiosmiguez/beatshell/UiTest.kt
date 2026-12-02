package io.github.idaxdiosmiguez.beatshell

import android.Manifest
import android.content.Intent
import android.os.Build
import androidx.compose.ui.test.assertIsDisplayed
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
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performImeAction
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.semantics.SemanticsActions
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.GrantPermissionRule
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Track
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
        switch("Arranque instantáneo").assertIsOn().performClick().assertIsOff()
        assertEquals(false, lib.fastStart)
        switch("Reducir transparencia").assertIsOff().performClick().assertIsOn()
        assertTrue(lib.reduceGlass.value)
        // Sin cristal se sigue pudiendo usar todo.
        back()
        desc("Más opciones").performClick()
        button("Importar playlists.json").assertIsDisplayed()
    }

    @Test fun el_icono_cambia_de_color_al_salir_de_la_app() {
        fun launcherIcons() = appContext.packageManager.queryIntentActivities(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setPackage(appContext.packageName), 0).map { it.activityInfo.name.substringAfterLast('.') }
        assertEquals(listOf("MainActivity"), launcherIcons())
        tab("Biblioteca").performClick()
        button("Ajustes").performClick()
        fun option(p: String) = rule.onNode(hasText(p) and hasClickAction())
        option("Game Boy").performScrollTo().assertIsSelected()
        option("Sunset").performScrollTo().performClick().assertIsSelected()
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
        waitText("Eso no es un enlace de Spotify")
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
}
