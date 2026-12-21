package io.github.idaxdiosmiguez.beatshell

import android.content.Intent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.toArgb
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.download.DownloadJob
import io.github.idaxdiosmiguez.beatshell.download.DownloadService
import io.github.idaxdiosmiguez.beatshell.download.DownloadState
import io.github.idaxdiosmiguez.beatshell.download.Downloads
import io.github.idaxdiosmiguez.beatshell.ui.AppPalette
import io.github.idaxdiosmiguez.beatshell.ui.LibPage
import io.github.idaxdiosmiguez.beatshell.ui.PlayerProgress
import io.github.idaxdiosmiguez.beatshell.ui.SoftBlur
import io.github.idaxdiosmiguez.beatshell.ui.colorsFor
import io.github.idaxdiosmiguez.beatshell.ui.filterTracks
import io.github.idaxdiosmiguez.beatshell.ui.humanDuration
import io.github.idaxdiosmiguez.beatshell.ui.isSpotifyLink
import io.github.idaxdiosmiguez.beatshell.ui.SpotifyWeb
import io.github.idaxdiosmiguez.beatshell.ui.isSpotifyProfile
import io.github.idaxdiosmiguez.beatshell.ui.isSpotifyShort
import io.github.idaxdiosmiguez.beatshell.ui.looksLikeLink
import io.github.idaxdiosmiguez.beatshell.ui.sharedText
import io.github.idaxdiosmiguez.beatshell.ui.spotifyLinkIn
import io.github.idaxdiosmiguez.beatshell.ui.spotifyName
import io.github.idaxdiosmiguez.beatshell.ui.summary
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class LogicTest {
    @Test fun `textos de duracion y numero de canciones`() {
        fun t(vararg s: Double?) = s.map { Track("x", duration = it) }
        assertEquals("0 canciones", summary(emptyList()))
        assertEquals("1 canción · 3 min", summary(t(199.0)))
        assertEquals("2 canciones · 1 h 1 min", summary(t(3600.0, 65.0)))
        assertEquals("", humanDuration(t(null, 20.0)))
    }

    @Test fun `filtro de la musica del telefono`() {
        val all = listOf(Track("Corazón Partío", "Alejandro Sanz", "Más"), Track("Vino Tinto", "Estopa"), Track("Malamente", "ROSALÍA"))
        fun f(q: String) = filterTracks(all, q).map { it.title }
        assertEquals(3, f("  ").size)
        assertEquals(listOf("Corazón Partío"), f("corazon"))
        assertEquals(listOf("Malamente"), f("rosalia"))
        assertEquals(listOf("Corazón Partío"), f("sanz partio"))
        assertEquals(listOf("Corazón Partío"), f("MÁS"))
        assertTrue(f("metallica").isEmpty())
    }

    @Test fun `enlaces`() {
        assertTrue(isSpotifyProfile("https://open.spotify.com/intl-es/user/31abc?si=1"))
        assertTrue(isSpotifyProfile("spotify:user:pepe"))
        assertFalse(isSpotifyProfile("https://open.spotify.com/playlist/1"))
        assertTrue(isSpotifyLink(" spotify:album:1"))
        assertFalse(isSpotifyLink("https://youtu.be/x"))
        assertEquals("https://open.spotify.com/playlist/1?si=2", spotifyLinkIn("Mira: (https://open.spotify.com/playlist/1?si=2)."))
        assertEquals("spotify:user:pepe", spotifyLinkIn("spotify:user:pepe"))
        assertNull(spotifyLinkIn("https://youtu.be/x"))
        assertTrue(looksLikeLink("Escucha https://youtu.be/x ya"))
        assertTrue(looksLikeLink("spotify:track:abc"))
        assertFalse(looksLikeLink("spotify: lo mejor"))
        assertFalse(looksLikeLink("estopa"))
    }

    @Test fun `enlaces cortos de Spotify`() {
        assertTrue(isSpotifyShort("Mira https://spotify.link/c1PSOk0RtXb"))
        assertTrue(isSpotifyLink("https://spotify.app.link/abc") && looksLikeLink("https://spotify.link/abc"))
        assertFalse(isSpotifyShort("https://open.spotify.com/user/pepe"))
        assertFalse(isSpotifyProfile("https://spotify.link/abc"))  // hasta abrirlo no se sabe
        assertEquals("https://spotify.link/abc", spotifyLinkIn("(https://spotify.link/abc)"))
    }

    @Test fun `la pagina de Spotify`() {
        assertEquals("https://open.spotify.com/user/a%20b", SpotifyWeb.profileIn("https://open.spotify.com/intl-es/user/a%20b/playlists?si=1"))
        assertNull(SpotifyWeb.profileIn("https://open.spotify.com/search/x/users"))
        assertNull(SpotifyWeb.profileIn("https://accounts.spotify.com/login?continue=https://open.spotify.com/user/x"))
        assertEquals(listOf("pepe", "31 abc"), SpotifyWeb.readPeople("""{"ids":["pepe","31%20abc"],"text":"x"}""", "Pepe"))
        assertEquals(emptyList<String>(), SpotifyWeb.readPeople("""{"ids":[],"text":"No hay perfiles para \"Pepe\""}""", "pepe"))
        assertNull(SpotifyWeb.readPeople("""{"ids":[],"text":"Cargando"}""", "Pepe"))
        assertNull(SpotifyWeb.readPeople(null, "Pepe"))
    }

    @Test fun `texto compartido desde otras apps`() {
        fun send(text: String?, subject: String? = null) = Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, text).putExtra(Intent.EXTRA_SUBJECT, subject)
        assertEquals("hola", sharedText(send("hola", "asunto")))
        assertEquals("asunto", sharedText(send(null, "asunto")))
        assertNull(sharedText(send("  ")))
        assertNull(sharedText(Intent(Intent.ACTION_MAIN)))
        assertEquals("spotify:track:1", sharedText(Intent(Intent.ACTION_VIEW, android.net.Uri.parse("spotify:track:1"))))
    }

    @Test fun `la pagina de la biblioteca se guarda y se recupera`() {
        for (p in listOf(LibPage.Home, LibPage.Local, LibPage.Downloads, LibPage.Settings, LibPage.Saved("ab12"))) assertEquals(p, LibPage.of(p.route))
        assertEquals(LibPage.Home, LibPage.of("algo viejo"))
    }

    @Test fun `que falta por descargar`() {
        fun t(n: Int) = Track("$n", url = "https://youtu.be/video%06d".format(n))
        val jobs = listOf(DownloadJob("a", t(1), DownloadState.RUNNING), DownloadJob("b", t(2), DownloadState.QUEUED),
            DownloadJob("c", t(3), DownloadState.FAILED), DownloadJob("d", t(4), DownloadState.DONE))
        val local = Track("local", path = "content://x")
        val got = Downloads.pendingOf(listOf(t(1), t(2), t(3), t(4), t(5), t(5), t(6), local), jobs) { it.title == "6" }
        // La que falló se reintenta, y la terminada cuyo archivo se borró se puede volver a bajar.
        assertEquals(listOf("3", "4", "5"), got.map { it.title })
    }

    @Test fun `nombres de archivo seguros`() {
        assertEquals("AC_DC - ¿Qué_ (En vivo)", DownloadService.safeName("AC/DC - ¿Qué? (En vivo)"))
        assertEquals("oculto", DownloadService.safeName("...oculto"))
        assertEquals("Canción", DownloadService.safeName("  . "))
        assertEquals(120, DownloadService.safeName("x".repeat(400)).length)
        assertFalse(DownloadService.safeName("a\nb\u0000c\\d|e").contains(Regex("[\\n\\u0000\\\\|]")))
    }

    @Test fun `errores de python en claro`() {
        assertEquals("Ese enlace no vale", Py.cleanMessage("RuntimeError: Ese enlace no vale\n  traza"))
        assertEquals("x", Py.cleanMessage("beatshell_android.BlockedError: x"))
        assertEquals("Espera: un minuto", Py.cleanMessage("RateLimited: Espera: un minuto"))
        assertEquals("Error desconocido", Py.cleanMessage(null))
        assertTrue(Py.isType("ConnectionError: Sin conexión", "ConnectionError"))
        assertTrue(Py.isType("beatshell_android.BlockedError: x: y", "BlockedError"))
        assertFalse(Py.isType("RuntimeError: BlockedError", "BlockedError"))
    }

    @Test fun `progreso acotado`() {
        assertEquals(0f, PlayerProgress(500, 0).fraction)
        assertEquals(0.5f, PlayerProgress(500, 1000).fraction)
        assertEquals(1f, PlayerProgress(5000, 1000).fraction)
    }

    @Test fun `el desenfoque del fondo reparte el color sin cambiar el brillo`() {
        val n = 32
        val flat = IntArray(n * n) { 0xFF336699.toInt() }
        assertTrue(SoftBlur.boxBlur(flat, n, 5).all { it == 0xFF336699.toInt() })
        val dot = IntArray(n * n) { 0xFF000000.toInt() }.also { it[16 * n + 16] = 0xFFFFFFFF.toInt() }
        val out = SoftBlur.boxBlur(SoftBlur.boxBlur(dot, n, 2), n, 2)
        assertTrue(out[16 * n + 16] and 255 in 1..20)
        assertEquals(out[16 * n + 14], out[16 * n + 18])
        assertEquals(out[14 * n + 16], out[18 * n + 16])
        assertEquals(0xFF000000.toInt(), out[0])
    }

    @Test fun `la paleta del icono se recuerda por su id`() {
        for (p in AppPalette.entries) assertEquals(p, AppPalette.of(p.id))
        assertEquals(AppPalette.GAMEBOY, AppPalette.of(null))
        assertEquals(AppPalette.GAMEBOY, AppPalette.of("una que ya no existe"))
    }

    @Test fun `los colores del icono coinciden con los recursos generados`() {
        val context = androidx.test.core.app.ApplicationProvider.getApplicationContext<android.content.Context>()
        for (p in AppPalette.entries) {
            val id = context.resources.getIdentifier("icon_bg_${p.id}", "color", context.packageName)
            assertEquals(p.id, p.background.toArgb(), context.getColor(id))
            val xml = java.io.File("src/main/res/drawable/ic_icon_${p.id}.xml").readText()
            for (c in listOf(p.prompt, p.pads, p.band)) assertTrue(p.id, "#%06X".format(c.toArgb() and 0xFFFFFF) in xml)
        }
    }

    @Test fun `todas las paletas se leen bien en claro y en oscuro`() {
        fun contrast(a: Color, b: Color): Float {
            val (hi, lo) = listOf(a.luminance(), b.luminance()).sortedDescending()
            return (hi + 0.05f) / (lo + 0.05f)
        }
        for (p in AppPalette.entries) for (night in listOf(true, false)) {
            val c = colorsFor(p, night)
            val where = "$p ${if (night) "oscuro" else "claro"}"
            for (surface in listOf(c.bg, c.solid)) {
                for ((name, fg) in mapOf("texto" to c.text, "secundario" to c.muted, "tenue" to c.faint, "acento" to c.accent, "error" to c.error)) {
                    assertTrue("$where: $name ${contrast(fg, surface)}", contrast(fg, surface) >= 4.5f)
                }
            }
            assertTrue("$where: texto del botón", contrast(c.accentText, c.accent) >= 4.5f)
            assertEquals(3, c.lights.size)
            assertEquals(where, night && p != AppPalette.LIGHT, c.dark)
        }
    }

    @Test fun `nombre visible de spotify`() {
        assertEquals("Pepe Pérez", spotifyName("  Pepe   Pérez "))
        assertEquals("Pepe.Perez", spotifyName(" @Pepe.Perez "))
        assertEquals("31abcxyz", spotifyName("31abcxyz"))
        for (bad in listOf("", " ", "a", "https://x.com", "a/b", "x?y", "spotify:user:a", "@")) assertNull(bad, spotifyName(bad))
    }
}
