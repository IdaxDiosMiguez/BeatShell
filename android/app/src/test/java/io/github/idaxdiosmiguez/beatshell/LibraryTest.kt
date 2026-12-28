package io.github.idaxdiosmiguez.beatshell

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.KIND_ALBUM
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.MixStyle
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.Session
import io.github.idaxdiosmiguez.beatshell.core.SharedPlaylist
import io.github.idaxdiosmiguez.beatshell.core.SyncChange
import io.github.idaxdiosmiguez.beatshell.core.SyncMode
import io.github.idaxdiosmiguez.beatshell.core.LIKED_URL
import io.github.idaxdiosmiguez.beatshell.core.liked
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Transition
import io.github.idaxdiosmiguez.beatshell.core.songId
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.GraphicsMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class LibraryTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private lateinit var lib: Library

    /** Biblioteca leída de disco, como al volver a abrir la app. */
    private fun reopen(): Library {
        if (::lib.isInitialized) lib.flush()
        return Library::class.java.getDeclaredConstructor(Context::class.java).apply { isAccessible = true }.newInstance(context).also { lib = it }
    }

    private fun track(n: Int) = Track("Canción $n", "Artista", url = "https://www.youtube.com/watch?v=video%06d".format(n))
    private fun titles(id: String) = lib.playlist(id)!!.tracks.map { it.title.substringAfter(' ') }.joinToString("")

    @Before fun clean() {
        if (::lib.isInitialized) lib.flush()  // antes de borrar: una escritura en cola volvería a crear el archivo
        context.filesDir.listFiles()?.forEach { it.deleteRecursively() }
        reopen()
    }

    @Test fun `crear, renombrar y borrar sobrevive a reabrir`() {
        val a = lib.create("Fiesta", listOf(track(1)))
        val b = lib.create("  fiesta ")
        assertEquals("fiesta (2)", b.name)
        assertEquals("Nueva playlist", lib.create("   ").name)
        lib.rename(a.id, " Verano ")
        lib.rename(a.id, "   ")  // vacío: se ignora
        lib.delete(b.id)
        reopen()
        assertEquals(listOf("Verano", "Nueva playlist"), lib.playlists.value.map { it.name })
        assertEquals(1, lib.playlist(a.id)!!.tracks.size)
    }

    @Test fun `anadir no repite canciones`() {
        val p = lib.create("P", listOf(track(1)))
        assertEquals(2, lib.addTo(p.id, listOf(track(1), track(2), track(2), track(3))))
        assertEquals(0, lib.addTo(p.id, listOf(track(3))))
        assertEquals("123", titles(p.id))
        assertEquals(0, lib.addTo("no-existe", listOf(track(3))))
    }

    @Test fun `mover y quitar canciones`() {
        val p = lib.create("P", (1..4).map(::track))
        lib.moveIn(p.id, 0, 1); assertEquals("2134", titles(p.id))
        lib.moveIn(p.id, 3, -1); assertEquals("2143", titles(p.id))
        lib.moveIn(p.id, 0, -1); lib.moveIn(p.id, 3, 1); lib.moveIn(p.id, 9, 1)  // fuera de rango: nada
        assertEquals("2143", titles(p.id))
        lib.removeFrom(p.id, lib.playlist(p.id)!!.tracks[1].uid)
        assertEquals("243", titles(p.id))
        val empty = lib.create("Vacía")
        lib.moveIn(empty.id, 0, 1)
    }

    @Test fun `importar de spotify dos veces actualiza y conserva lo propio`() {
        fun col(vararg n: Int) = Collection("Mix", n.map { Track("C $it", spotifyUri = "spotify:track:$it") }, "playlist", "spotify", "Ana", "https://t", "https://open.spotify.com/playlist/1")
        assertEquals(1 to 0, lib.importCollections(listOf(col(1, 2))))
        val id = lib.playlists.value.single().id
        assertEquals(0 to 1, lib.importCollections(listOf(col(2, 3))))
        assertEquals(listOf("C 2", "C 3"), lib.playlist(id)!!.tracks.map { it.title })
        assertEquals("Ana", lib.playlist(id)!!.artist)
        // Otra con el mismo nombre pero de otro enlace: se guarda aparte.
        lib.importCollections(listOf(col(9).copy(url = "https://open.spotify.com/playlist/2")))
        assertEquals(listOf("Mix", "Mix (2)"), lib.playlists.value.map { it.name })
        assertEquals(id, lib.findSaved(col(1))!!.id)
    }

    @Test fun `exportar e importar playlists json`() {
        lib.create("P", listOf(track(1), Track("Local", path = "content://media/7")), kind = KIND_ALBUM, artist = "Yo", sourceUrl = "https://x")
        val text = lib.exportJson()
        assertEquals(0, lib.importJson(text))  // ya están
        clean()
        assertEquals(1, lib.importJson(text))
        val p = lib.playlists.value.single()
        assertEquals(listOf("P", KIND_ALBUM, "Yo", "https://x"), listOf(p.name, p.kind, p.artist, p.sourceUrl))
        assertEquals(2, p.tracks.size)
    }

    @Test fun `importar el json de escritorio descarta lo que aqui no sirve`() {
        val json = """[
          {"name":"Carpeta","id":"c1","kind":"folder","tracks":[]},
          {"name":"De PC","id":"p1","parent":"c1","custom_thumb":"file:///Users/x/foto.jpg","tracks":[
            {"title":"Solo en el PC","path":"/Users/x/a.mp3"},
            {"title":"Con enlace","path":"/Users/x/b.mp3","url":"https://youtu.be/dQw4w9WgXcQ"}]},
          {"sin":"nombre"}, 5]"""
        assertEquals(1, lib.importJson(json))
        val p = lib.playlists.value.single()
        assertNull(p.customThumb)
        assertEquals(listOf("Con enlace"), p.tracks.map { it.title })
        assertNull(p.tracks[0].path)
        for (bad in listOf("", "hola", "{}")) assertThrows(BeatShellError::class.java) { lib.importJson(bad) }
    }

    @Test fun `un playlists json danado se aparta en vez de perderse`() {
        File(context.filesDir, "playlists.json").writeText("[{rot")
        reopen()
        assertTrue(lib.playlists.value.isEmpty())
        lib.create("Nueva")
        lib.flush()
        assertEquals("[{rot", File(context.filesDir, "playlists.json.bak").readText())
        assertEquals(1, JSONArray(File(context.filesDir, "playlists.json").readText()).length())
    }

    @Test fun `muchos cambios seguidos acaban todos en disco`() {
        val p = lib.create("P")
        repeat(200) { lib.addTo(p.id, listOf(track(it))) }
        reopen()
        assertEquals(200, lib.playlist(p.id)!!.tracks.size)
    }

    @Test fun `foto propia se recorta, se cambia y se borra con la playlist`() = runBlocking {
        val p = lib.create("P")
        fun image(w: Int, h: Int) = File(context.cacheDir, "i$w.png").also { f ->
            f.outputStream().use { Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
        fun covers() = File(context.filesDir, "covers").listFiles().orEmpty()
        lib.saveCover(p.id, Uri.fromFile(image(1800, 1000)))
        val first = covers().single()
        BitmapFactory.decodeFile(first.path).let { assertEquals(640 to 640, it.width to it.height) }
        assertEquals("file://${first.absolutePath}", lib.playlist(p.id)!!.image)
        lib.saveCover(p.id, Uri.fromFile(image(300, 500)))
        assertFalse(first.exists())
        assertEquals(1, covers().size)
        lib.delete(p.id)
        assertEquals(0, covers().size)
        val q = lib.create("Q")
        val bad = File(context.cacheDir, "x.txt").apply { writeText("no es una imagen") }
        val err = runCatching { lib.saveCover(q.id, Uri.fromFile(bad)) }.exceptionOrNull()
        assertEquals("No se pudo abrir esa imagen", err?.message)
    }

    @Test fun `foto que ya no existe cae a la portada original`() {
        val p = Playlist("P", thumb = "https://t", customThumb = "file:///no/existe.jpg")
        assertEquals("https://t", p.image)
    }

    @Test fun `descargadas se reconocen por la cancion de spotify y por su video`() {
        val sp = Track("A", spotifyUri = "spotify:track:1")
        lib.putMatch(sp.key, track(1))
        val f = File(context.filesDir, "a.m4a").apply { writeText("x") }
        assertFalse(lib.isDownloaded(sp))
        lib.putDownload(sp, "file://$f")
        reopen()
        for (t in listOf(sp, track(1))) {
            assertTrue(lib.isDownloaded(t))
            assertEquals("file://$f", lib.downloaded(t))
        }
        assertNull(lib.downloaded(track(2)))
        assertTrue(lib.deleteDownload(track(1)))
        assertFalse(f.exists())
        assertFalse(lib.isDownloaded(sp))
        assertFalse(lib.deleteDownload(sp))
    }

    @Test fun `si borras el archivo desde otra app se olvida la descarga`() {
        val f = File(context.filesDir, "a.m4a").apply { writeText("x") }
        lib.putDownload(track(1), "file://$f")
        f.delete()
        assertNull(lib.downloaded(track(1)))
        assertFalse(lib.isDownloaded(track(1)))
    }

    private fun sp(id: String) = Track("Canción $id", "Grupo", source = "spotify", spotifyUri = "spotify:track:$id")
    private fun spotify(ids: String, name: String = "Verano") =
        Collection(name, ids.map { sp("$it") }, "playlist", "spotify", url = "https://open.spotify.com/playlist/abc123")

    @Test fun `una playlist sincronizada conserva lo tuyo`() {
        lib.importCollections(listOf(spotify("ABC")), SyncMode.ASK)
        val id = lib.playlists.value.single().id
        lib.addTo(id, listOf(sp("Z")))
        val uid = lib.playlist(id)!!.tracks[1].uid
        assertEquals("1 nueva y 1 menos", lib.checkSync(id, spotify("CBD")).text)
        assertEquals("ABCZ", titles(id))  // mirar no toca nada
        reopen()
        assertEquals(SyncChange(1, 1, true), lib.playlist(id)!!.sync!!.pending)
        lib.applySync(id, spotify("CBD", "Otoño"))
        assertEquals("CZBD", titles(id))
        assertEquals(uid, lib.playlist(id)!!.tracks[2].uid)
        assertEquals("Otoño", lib.playlist(id)!!.name)
        assertFalse(lib.playlist(id)!!.sync!!.pending.any)
        lib.rename(id, "La mía")
        lib.importCollections(listOf(spotify("CBD", "Invierno")))  // volver a importarla es ponerla al día
        assertEquals("La mía" to SyncMode.ASK, lib.playlist(id)!!.let { it.name to it.sync!!.mode })
        assertEquals("CZBD", titles(id))
        lib.setSync(id, SyncMode.OFF)
        assertNull(lib.playlist(id)!!.sync)
        lib.setSync(id, SyncMode.AUTO)
        assertEquals(listOf("s:C", "s:Z", "s:B", "s:D"), lib.playlist(id)!!.sync!!.ids)
        val other = lib.create("No es de Spotify")
        lib.setSync(other.id, SyncMode.AUTO)
        assertNull(lib.playlist(other.id)!!.sync)
    }

    @Test fun `las transiciones se guardan, se aplican en su playlist y se comparten`() {
        val p = lib.create("Fiesta", listOf(sp("A"), sp("B"), track(1).copy(path = "content://media/7", thumb = "file:///x.jpg")))
        val (a, b, c) = lib.playlist(p.id)!!.tracks
        lib.setTransitions(p.id, listOf(Transition(a.songId, b.songId, MixStyle.ECHO, 12.0, out = 100.0), Transition(b.songId, c.songId)))
        reopen()
        assertEquals(MixStyle.ECHO, lib.transition(a.copy(mix = p.id), b.copy(mix = p.id))?.style)
        assertNull(lib.transition(a, b))  // suenan sueltas, no desde la playlist
        assertNull(lib.transition(b.copy(mix = p.id), a.copy(mix = p.id)))
        val saved = lib.playlist(p.id)!!
        val json = SharedPlaylist.of(saved).toJson().toString()
        listOf("content://", "file://", a.uid, c.uid).forEach { assertFalse(it, it in json) }
        assertEquals(saved to false, lib.importShared(json))  // ya la tienes igual
        lib.clearTransitions(p.id, a to b)
        assertEquals(1, lib.playlist(p.id)!!.transitions.size)
        val (copy, new) = lib.importShared(json)!!
        assertTrue(new)
        assertEquals("Fiesta (2)" to 2, copy.name to copy.transitions.size)
        assertNull(lib.importShared("[]"))  // es un playlists.json, no una compartida
        assertThrows(BeatShellError::class.java) { lib.importShared("{\"beatshell\":\"playlist\",\"playlist\":{}}") }
        lib.clearTransitions(p.id)
        assertTrue(lib.playlist(p.id)!!.transitions.isEmpty())
    }

    @Test fun `ajustes se recuerdan`() {
        assertTrue(lib.fastStart)
        assertFalse(lib.reduceGlass.value)
        lib.fastStart = false
        lib.setReduceGlass(true)
        reopen()
        assertFalse(lib.fastStart)
        assertTrue(lib.reduceGlass.value)
    }

    @Test fun `la cola guardada se recupera con su orden original`() {
        assertNull(Session.load(context))
        val q = (1..3).map(::track)
        Session.save(context, q, 2, 41_000, true, 1, q.map { it.uid }.reversed())
        val s = Session.load(context)!!
        assertEquals(q, s.tracks)
        assertEquals(listOf(2, 41_000L, true, 1), listOf(s.index, s.positionMs, s.shuffle, s.repeat))
        assertEquals(q.map { it.uid }.reversed(), s.order)
        Session.save(context, q, 99, 0, false, 7)  // valores imposibles: se acotan
        assertEquals(2 to 2, Session.load(context)!!.let { it.index to it.repeat })
        File(context.filesDir, "session.json").writeText("{")
        assertNull(Session.load(context))
        Session.save(context, emptyList(), 0, 0, false, 0)
        assertNull(Session.load(context))
        assertNotNull(lib)
    }

    @Test fun los_me_gusta_van_a_su_playlist_sin_repetirse() {
        val video = Track("Maqueta", "Canal", url = "https://www.youtube.com/watch?v=abcdefghijk")
        val song = Track("Creep", "Radiohead", source = "spotify", spotifyUri = "spotify:track:C")
        assertTrue(lib.like(video)); assertTrue(lib.like(song)); assertTrue(lib.like(song, true))
        val p = lib.likes!!
        assertEquals("la última, arriba", listOf("Creep", "Maqueta"), p.tracks.map { it.title })
        lib.moveIn(p.id, 0, 1)
        assertEquals("van por fecha", listOf("Creep", "Maqueta"), lib.likes!!.tracks.map { it.title })
        val found = song.copy(url = "https://www.youtube.com/watch?v=abcdefghijk")
        assertFalse("la de Spotify con ese mismo vídeo es la misma", lib.like(found))
        assertEquals(emptyList<Track>(), lib.likes!!.tracks)
        // Los de otro equipo se suman: no puede haber dos listas de me gusta.
        lib.like(video)
        val other = JSONArray().put(Playlist("Me gusta", listOf(video, song), sourceUrl = LIKED_URL).toJson())
        lib.importJson(other.toString())
        assertEquals(1, lib.playlists.value.count { it.liked })
        assertEquals(listOf("Maqueta", "Creep"), lib.likes!!.tracks.map { it.title })
    }
}
