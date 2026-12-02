package io.github.idaxdiosmiguez.beatshell

import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.LOCAL
import io.github.idaxdiosmiguez.beatshell.core.SPOTIFY
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.fmtTime
import io.github.idaxdiosmiguez.beatshell.core.youtubeId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class TrackTest {
    private val yt = Track("Vino Tinto", "Estopa", duration = 199.0, url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    private val sp = Track("Vino Tinto", "Estopa", "Estopa", 199.5, SPOTIFY, spotifyUri = "spotify:track:abc", trackNo = 3)

    @Test fun `json de ida y vuelta conserva todo`() {
        val local = Track("A", path = "content://media/1", source = LOCAL, thumb = "content://art/1")
        for (t in listOf(yt, sp, local)) assertEquals(t, Track.fromJson(t.toJson().toString()))
    }

    @Test fun `json con nulos o vacio no rompe`() {
        val t = Track.fromJson("""{"title":null,"artist":null,"album":null,"duration":null,"source":null,"track_no":null,"otra":1}""")
        assertEquals("Sin título", t.title)
        assertEquals("", t.artist)
        assertNull(t.duration)
        assertNull(t.trackNo)
        assertEquals("Artista desconocido", t.displayArtist)
        assertEquals("youtube", t.source)
    }

    @Test fun `la identidad es la cancion y no la entrada`() {
        assertEquals("y:dQw4w9WgXcQ", yt.key)
        assertEquals("s:abc", sp.key)
        assertEquals("f:/a.mp3", Track("A", path = "/a.mp3").key)
        assertEquals("t:Estopa|X", Track("X", "Estopa").key)
        assertEquals(yt.key, yt.copyNew().key)
        assertNotEquals(yt.uid, yt.copyNew().uid)
    }

    @Test fun `id de youtube en todas sus formas`() {
        val id = "dQw4w9WgXcQ"
        for (u in listOf("https://www.youtube.com/watch?v=$id&t=3", "https://youtu.be/$id?si=1", "https://m.youtube.com/shorts/$id",
            "https://music.youtube.com/watch?v=$id", "https://www.youtube.com/live/$id", "https://www.youtube.com/embed/$id")) assertEquals(u, id, youtubeId(u))
        for (u in listOf(null, "", "https://vimeo.com/1", "https://youtu.be/corto", "https://www.youtube.com/@canal", "no es un enlace")) assertNull(u, youtubeId(u))
    }

    @Test fun `el media item lleva la pista entera`() {
        for (t in listOf(yt, sp)) {
            val item = t.toMediaItem()
            assertEquals(t, Track.fromMediaItem(item))
            assertEquals(t.uid, item.mediaId)
            assertEquals("beatshell", item.localConfiguration!!.uri.scheme)
            assertEquals(t.uid, item.localConfiguration!!.uri.getQueryParameter("uid"))
        }
        assertEquals("content://x/1", Track("A", path = "content://x/1").toMediaItem().localConfiguration!!.uri.toString())
    }

    @Test fun `portadas`() {
        assertEquals("https://i.ytimg.com/vi/dQw4w9WgXcQ/mqdefault.jpg", yt.cover)
        assertEquals("https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg", yt.bigCover)
        val own = yt.copy(thumb = "https://i.scdn.co/image/x")
        assertEquals("https://i.scdn.co/image/x", own.bigCover)
        assertNull(sp.cover)
    }

    @Test fun `tiempos`() {
        assertEquals("0:00", fmtTime(0.0))
        assertEquals("3:33", fmtTime(213.9))
        assertEquals("1:00:05", fmtTime(3605.0))
        for (d in listOf(null, -1.0, Double.NaN)) assertEquals("--:--", fmtTime(d))
    }

    @Test fun `coleccion con campos nulos`() {
        val c = Collection.fromJson("""{"name":"P","owner":null,"thumb":null,"url":null,"tracks":[{"title":"A"},7]}""")
        assertEquals("", c.owner)
        assertNull(c.thumb)
        assertEquals(1, c.tracks.size)
        assertTrue(Collection.fromJson("{}").tracks.isEmpty())
        assertFalse(c.tracks[0].isLocal)
    }
}
