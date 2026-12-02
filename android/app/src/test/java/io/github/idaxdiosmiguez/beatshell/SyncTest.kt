package io.github.idaxdiosmiguez.beatshell

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Collection
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.SpotifySync
import io.github.idaxdiosmiguez.beatshell.core.SyncMode
import io.github.idaxdiosmiguez.beatshell.core.Track
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/** Cuándo se mira Spotify y qué se hace con lo que se ve. */
@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(RobolectricTestRunner::class)
class SyncTest {
    private val lib = Library::class.java.getDeclaredConstructor(Context::class.java).apply { isAccessible = true }
        .newInstance(ApplicationProvider.getApplicationContext<Context>()).also { l -> l.playlists.value.forEach { l.delete(it.id) } }
    private var online = true
    private val remote = HashMap<String, String?>()
    private val reads = ArrayList<String>()
    private var failure: BeatShellError? = null
    private val notices = ArrayList<String>()

    private fun col(id: String, songs: String) = Collection(id, songs.map { Track("$it", "G", source = "spotify", spotifyUri = "spotify:track:$it") },
        "playlist", "spotify", url = "https://open.spotify.com/playlist/$id")

    private fun add(id: String, songs: String, mode: SyncMode): String {
        lib.importCollections(listOf(col(id, songs)), mode)
        remote[id] = songs
        return lib.playlists.value.last().id
    }

    private fun songs(id: String) = lib.playlist(id)!!.tracks.joinToString("") { it.title }

    /** Como si hiciera un rato que se miraron. */
    private fun old() {
        val f = Library::class.java.getDeclaredField("_playlists").apply { isAccessible = true }
        @Suppress("UNCHECKED_CAST")
        (f.get(lib) as kotlinx.coroutines.flow.MutableStateFlow<List<io.github.idaxdiosmiguez.beatshell.core.Playlist>>)
            .let { s -> s.value = s.value.map { it.copy(sync = it.sync?.copy(checked = 1.0)) } }
    }

    private fun TestScope.sync() = SpotifySync(lib, read = { ref, _, covers ->
        val id = ref.substringAfter(':')
        reads += id + if (covers) "+" else ""
        failure?.let { throw it }
        remote[id]?.let { col(id, it) }
    }, allowed = { online }, scope = CoroutineScope(UnconfinedTestDispatcher(testScheduler))).also { s ->
        backgroundScope.launch(UnconfinedTestDispatcher(testScheduler)) { s.notices.collect { notices += it } }
    }

    @Test fun `avisa en unas y pone al día otras`() = runTest {
        val ask = add("a", "AB", SyncMode.ASK)
        val auto = add("b", "XY", SyncMode.AUTO)
        val same = add("c", "PQ", SyncMode.AUTO)
        val s = sync()
        remote["a"] = "ABC"; remote["b"] = "YZ"
        s.checkAll(); advanceUntilIdle()
        assertTrue("se acaban de copiar", reads.isEmpty())
        old()
        online = false
        s.checkAll(); advanceUntilIdle()
        assertTrue("sin wifi no se gasta", reads.isEmpty())
        online = true
        s.checkAll(); s.checkAll(); advanceUntilIdle()
        assertEquals(listOf("a", "b", "b+", "c"), reads)  // las portadas, solo al aplicar
        assertEquals(listOf("AB", "YZ", "PQ"), listOf(ask, auto, same).map(::songs))
        assertEquals("1 nueva", lib.playlist(ask)!!.sync!!.pending.text)
        assertEquals(listOf("«b» (1 nueva y 1 menos) al día con Spotify"), notices)
        s.refresh(ask); advanceUntilIdle()
        assertEquals("ABC", songs(ask))
        assertFalse(lib.playlist(ask)!!.sync!!.pending.any)
        assertTrue(s.busy.value.isEmpty())
    }

    @Test fun `si algo falla la copia no se toca`() = runTest {
        val id = add("a", "AB", SyncMode.AUTO)
        add("b", "CD", SyncMode.AUTO)
        old()
        val s = sync()
        failure = BeatShellError("Sin conexión", network = true)
        s.checkAll(); advanceUntilIdle()
        assertEquals("sin red no se insiste con las demás", 1, reads.size)
        assertEquals("AB", songs(id))
        failure = null
        remote["a"] = null  // privada o borrada
        s.checkAll(); advanceUntilIdle()
        assertEquals("AB", songs(id))
        assertTrue(lib.playlist(id)!!.sync!!.gone)
        remote["a"] = "AB"
        s.checkNow(id); advanceUntilIdle()
        assertFalse(lib.playlist(id)!!.sync!!.gone)
        assertTrue(notices.last().contains("igual que en Spotify"))
        assertTrue(s.busy.value.isEmpty())
    }
}
