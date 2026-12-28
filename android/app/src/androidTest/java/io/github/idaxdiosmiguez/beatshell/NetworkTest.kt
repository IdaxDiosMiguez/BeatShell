package io.github.idaxdiosmiguez.beatshell

import android.net.Uri
import androidx.test.ext.junit.runners.AndroidJUnit4
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.SpotifyPage
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.download.DownloadState
import io.github.idaxdiosmiguez.beatshell.download.Downloads
import io.github.idaxdiosmiguez.beatshell.playback.WaveformReader
import io.github.idaxdiosmiguez.beatshell.ui.PlayerController
import io.github.idaxdiosmiguez.beatshell.ui.SpotifyWeb
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** YouTube y Spotify de verdad: puede fallar si limitan la red desde la que se prueba. */
@NeedsNetwork
@RunWith(AndroidJUnit4::class)
class NetworkTest : AppOnScreen() {
    private val video = "https://youtu.be/dQw4w9WgXcQ"

    @Before fun clean() = onMain { cleanLibrary() }

    @Test fun buscar_en_youtube() = runBlocking {
        val col = Py.search("estopa vino tinto")
        assertTrue(col.tracks.size > 5)
        assertTrue(col.tracks.all { it.videoId != null && it.title.isNotBlank() })
    }

    @Test fun abrir_un_video_compartido() = runBlocking {
        val col = Py.resolve("Escucha esto: $video?si=1")
        assertEquals("video", col.kind)
        assertEquals("Never Gonna Give You Up", col.tracks.single().title)
    }

    @Test fun un_video_que_no_existe_lo_dice_en_espanol() = runBlocking {
        val err = runCatching { Py.resolve("https://youtu.be/aaaaaaaaaaa") }.exceptionOrNull() as BeatShellError
        assertFalse(err.message, err.message!!.contains("unavailable"))
    }

    @Test fun album_de_spotify() = runBlocking {
        val col = Py.resolve("https://open.spotify.com/album/4aawyAB9vmqN3uQ7FjRGTy")
        assertEquals("album", col.kind)
        assertEquals(18, col.tracks.size)
        assertNotNull(col.thumb)
    }

    @Test fun playlist_de_spotify_de_mas_de_100_canciones_entera() = runBlocking {
        val cut = Py.resolve("https://open.spotify.com/playlist/37i9dQZF1DX4UtSsGT1Sbe")  // All Out 80s: 150
        assertEquals(100, cut.tracks.size)
        assertTrue(cut.total > 100)
        val col = SpotifyPage.complete(appContext, cut)
        assertEquals(cut.total, col.tracks.size)
        assertEquals(cut.tracks.map { it.spotifyUri }, col.tracks.take(100).map { it.spotifyUri })
        assertEquals(col.tracks.size, col.tracks.map { it.spotifyUri }.toSet().size)
        assertTrue(col.tracks.all { it.artist.isNotBlank() && it.duration != null })
    }

    @Test fun playlist_de_spotify_de_500_canciones_sin_huecos() = runBlocking {
        val cut = Py.resolve("https://open.spotify.com/playlist/4d85uUJksMuAfuHYfWx75G")
        assertTrue(cut.total > 400)
        // Varias veces: saltarse alguna solo pasa a ratos.
        repeat(3) { assertEquals(cut.total, SpotifyPage.complete(appContext, cut).tracks.size) }
    }

    @Test fun importar_playlist_de_spotify_dos_veces_no_la_duplica() = runBlocking {
        val lib = Library.get(appContext)
        val link = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
        repeat(2) { lib.importCollections(Py.importSpotify(link) { _, _ -> }.collections) }
        assertEquals(1, lib.playlists.value.size)
        assertTrue(lib.playlists.value[0].tracks.size >= 40)
    }

    @Test fun una_cancion_de_spotify_suena_con_su_grabacion_de_estudio() {
        val lib = Library.get(appContext)
        val t = Track("Hotel California - 2013 Remaster", "Eagles", duration = 391.0, source = "spotify", spotifyUri = "spotify:track:prueba${System.nanoTime()}")
        resetPlayer()
        lateinit var player: PlayerController
        onMain { player = PlayerController(appContext).apply { connect() } }
        onMain { player.playList(listOf(t)) }
        waitUntil("suena", 60_000) { player.state.value.isPlaying }
        val studio = lib.match(t.key)!!
        assertEquals(391.0, studio.duration!!, 4.0)
        // Otra versión elegida a mano: empieza a sonar esa.
        val live = runBlocking { Py.matchCandidates(t) }.first { it.videoId != studio.videoId && it.duration != null && kotlin.math.abs(it.duration!! - 391.0) > 15 }
        lib.putMatch(t.key, live)
        onMain { player.reload(t) }
        waitUntil("suena la otra (${live.title})", 60_000) {
            onMain { player.refreshPosition() }
            player.state.value.isPlaying && kotlin.math.abs(player.progress.value.durationMs / 1000.0 - live.duration!!) < 4
        }
        onMain { player.remove(0); player.release() }
    }

    @Test fun onda_y_ritmo_de_una_cancion_entera() = runBlocking {
        val waves = WaveformReader(appContext, Library.get(appContext))
        val t = runBlocking { Py.resolve(video).tracks[0] }
        val w = waves.read(t)
        assertEquals(213.0, w.duration, 2.0)
        assertEquals(113.0, w.bpm, 1.5)
        assertTrue(waves.read(t) === w)
        waves.release()
    }

    @Test fun perfiles_de_spotify_por_su_nombre_visible() = runBlocking {
        // Sin iniciar sesión solo salen los muy conocidos, pero la página es la misma.
        val ids = SpotifyWeb.people(appContext, "playlists")!!
        assertTrue("$ids", ids.size > 4)
        val people = Py.findSpotifyUsers("playlists", found = ids.take(3))
        assertTrue(people.map { it.id }.containsAll(ids.take(3)))
        assertEquals(emptyList<String>(), SpotifyWeb.people(appContext, "noexiste99881 xq"))
    }

    @Test fun enlace_corto_de_spotify() = runBlocking {
        assertEquals("https://open.spotify.com/playlist/6HwGlfCYKIiTGJGFnKp7LY", Py.fullLink("Mira https://spotify.link/c1PSOk0RtXb"))
    }

    @Test fun una_playlist_de_spotify_se_lee_para_sincronizarla() = runBlocking {
        val col = Py.spotifyPlaylist("playlist:37i9dQZF1DXcBWIGoYBM5M", 0, false)!!
        assertTrue(col.tracks.size >= 40 && col.tracks.all { it.spotifyUri != null })
        assertNull(Py.spotifyPlaylist("playlist:0000000000000000000000", 0, false))
    }

    @Test fun radio_con_canciones_parecidas() = runBlocking {
        val found = Py.radio("dQw4w9WgXcQ")
        assertTrue("${found.size}", found.size > 8)
        assertTrue(found.all { it.videoId != null && it.title.isNotBlank() })
    }

    @Test fun streaming_de_youtube_y_busqueda_dentro() {
        lateinit var player: PlayerController
        onMain { player = PlayerController(appContext).apply { connect() } }
        val t = runBlocking { Py.resolve(video).tracks[0] }
        onMain { player.setShuffle(false); player.playList(listOf(t)) }
        waitUntil("suena", 40_000) { player.state.value.isPlaying && player.state.value.current?.title == t.title }
        onMain { player.seekTo(100_000) }
        waitUntil("sigue desde 1:40", 30_000) { onMain { player.refreshPosition() }; player.state.value.isPlaying && player.progress.value.positionMs > 100_500 }
        onMain { player.remove(0); player.release() }
    }

    @Test fun descargar_borrar_y_cancelar() {
        val lib = Library.get(appContext)
        val t = runBlocking { Py.resolve(video).tracks[0] }
        lib.deleteDownload(t)
        assertEquals(1, Downloads.enqueue(appContext, listOf(t, t)))
        assertEquals(0, Downloads.enqueue(appContext, listOf(t)))  // ya está en marcha
        waitUntil("descargada", 120_000) {
            Downloads.jobs.value.single().also { if (it.state == DownloadState.FAILED) throw AssertionError(it.error) }.state == DownloadState.DONE
        }
        val uri = lib.downloaded(t)!!
        assertTrue(appContext.contentResolver.openInputStream(Uri.parse(uri))!!.use { it.readBytes().size } > 1_000_000)
        assertEquals(0, Downloads.enqueue(appContext, listOf(t)))  // ya está descargada
        // Aparece en la música del teléfono con sus etiquetas.
        val local = runBlocking { lib.localTracks() }
        assertTrue(local.any { it.title == "Never Gonna Give You Up" && it.artist == "Rick Astley" })
        assertTrue(lib.deleteDownload(t))
        assertNull(lib.downloaded(t))

        Downloads.enqueue(appContext, listOf(t))
        waitUntil("en marcha", 60_000) { Downloads.jobs.value.any { it.state == DownloadState.RUNNING } }
        Downloads.cancel(Downloads.jobs.value.first { it.state == DownloadState.RUNNING }.id)
        Thread.sleep(15_000)
        assertTrue(Downloads.jobs.value.none { it.state == DownloadState.RUNNING })
        assertFalse(lib.isDownloaded(t))
        assertEquals(0, java.io.File(appContext.cacheDir, "downloads").listFiles().orEmpty().size)
    }
}
