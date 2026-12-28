package io.github.idaxdiosmiguez.beatshell

import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.SPOTIFY
import io.github.idaxdiosmiguez.beatshell.core.SpotifyPage
import io.github.idaxdiosmiguez.beatshell.core.Track
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class SpotifyPageTest {
    @Test
    fun readsTheRowsOfThePage() {
        val json = """{"2": {"title": "We Belong", "id": "665Jxlgi1HamPKbW1vwzx4", "artists": ["Pat Benatar", "Otro"],
            "album": "Tropico", "time": "3:41", "img": "https://i.scdn.co/image/ab67616d00004851ba70"},
            "3": {"title": "", "id": "665Jxlgi1HamPKbW1vwzx5"}, "4": {"title": "Sin id", "id": ""}}"""
        val rows = SpotifyPage.rows(json)
        assertEquals(setOf(2), rows.keys)
        val t = rows.getValue(2)
        assertEquals("Pat Benatar, Otro", t.artist)
        assertEquals("spotify:track:665Jxlgi1HamPKbW1vwzx4", t.spotifyUri)
        assertEquals(221.0, t.duration!!, 0.0)
        assertEquals("https://i.scdn.co/image/ab67616d0000b273ba70", t.thumb)
        assertTrue(SpotifyPage.rows("no es json").isEmpty())
    }

    @Test
    fun durations() {
        assertEquals(3723.0, SpotifyPage.duration("1:02:03")!!, 0.0)
        assertNull(SpotifyPage.duration("hace 4 semanas"))
    }

    @Test
    fun onlyLongSpotifyPlaylistsGoToTheWeb() {
        val songs = List(100) { Track("T$it", source = SPOTIFY) }
        val cut = Collection("x", songs, kind = "playlist", source = SPOTIFY, url = "https://open.spotify.com/playlist/a", total = 150)
        assertTrue(SpotifyPage.isCut(cut))
        assertFalse(SpotifyPage.isCut(cut.copy(total = 0)))
        assertFalse(SpotifyPage.isCut(cut.copy(kind = "album")))
        assertFalse(SpotifyPage.isCut(cut.copy(url = null)))
    }

    @Test fun vuelve_a_la_primera_fila_que_falta() {
        val filas = (2..501).toSet()  // 500 filas; la primera es la 2
        assertEquals(null, SpotifyPage.firstGap(filas, 500))
        assertEquals(null, SpotifyPage.firstGap(emptySet(), 500))
        assertEquals(458.0 / 500, SpotifyPage.firstGap(filas - setOf(460, 461, 470), 500)!!, 1e-9)
        assertEquals(98.0 / 500, SpotifyPage.firstGap((2..99).toSet(), 500)!!, 1e-9)
    }
}
