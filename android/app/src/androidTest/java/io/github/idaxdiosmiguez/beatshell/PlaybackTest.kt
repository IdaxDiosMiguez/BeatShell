package io.github.idaxdiosmiguez.beatshell

import androidx.media3.common.Player
import androidx.test.ext.junit.runners.AndroidJUnit4
import io.github.idaxdiosmiguez.beatshell.core.Eq
import io.github.idaxdiosmiguez.beatshell.core.Library
import io.github.idaxdiosmiguez.beatshell.core.MixStyle
import io.github.idaxdiosmiguez.beatshell.core.Session
import io.github.idaxdiosmiguez.beatshell.core.Transition
import io.github.idaxdiosmiguez.beatshell.core.SoundSettings
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.songId
import io.github.idaxdiosmiguez.beatshell.playback.DjMixer
import io.github.idaxdiosmiguez.beatshell.ui.PlayerController
import io.github.idaxdiosmiguez.beatshell.ui.PlayerUi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.CopyOnWriteArrayList

/** El servicio de reproducción de verdad, manejado como lo hace la interfaz. Sin red. */
@RunWith(AndroidJUnit4::class)
class PlaybackTest : AppOnScreen() {
    private lateinit var player: PlayerController
    private val scope = CoroutineScope(Dispatchers.Default)
    private val messages = CopyOnWriteArrayList<String>()
    private val ui: PlayerUi get() = player.state.value
    private val names get() = ui.queue.joinToString("") { it.title }
    private fun songs(s: String, seconds: Int = 30) = s.map { localTrack(it.toString(), seconds) }

    private fun play(s: String, start: Int = 0, seconds: Int = 30) {
        onMain { player.playList(songs(s, seconds), start) }
        waitUntil("suena ${s[start]}") { ui.isPlaying && ui.current?.title == s[start].toString() && ui.queue.size == s.length }
    }

    @Before fun connect() {
        resetPlayer()
        onMain { cleanLibrary() }
        onMain { player = PlayerController(appContext).apply { connect() } }
        waitUntil("conectado") { ui.connected }
        scope.launch { player.messages.collect { messages += it } }
        scope.launch { player.progress.collect { } }
    }

    @After fun release() {
        scope.cancel()
        onMain { player.withEmptyQueue(); player.release() }
    }

    private fun PlayerController.withEmptyQueue() { clearQueue(); remove(0) }

    @Test fun reproducir_pausar_y_seguir() {
        play("AB")
        onMain { player.togglePlay() }
        waitUntil("pausa") { !ui.isPlaying }
        onMain { player.togglePlay() }
        waitUntil("sigue") { ui.isPlaying }
        waitUntil("avanza el tiempo") { player.progress.value.positionMs > 900 }
        assertEquals(30_000.0, player.progress.value.durationMs.toDouble(), 200.0)
    }

    @Test fun siguiente_y_anterior() {
        play("ABC")
        onMain { player.next() }
        waitUntil("B") { ui.current?.title == "B" }
        onMain { player.next() }
        waitUntil("C") { ui.current?.title == "C" && ui.currentIndex == 2 }
        onMain { player.next() }  // es la última: se queda
        onMain { player.previous() }
        waitUntil("vuelve a B") { ui.current?.title == "B" }
    }

    @Test fun anterior_a_mitad_de_cancion_la_reinicia() {
        play("AB", 1)
        onMain { player.seekTo(12_000) }
        waitUntil("12 s") { player.progress.value.positionMs >= 12_000 }
        onMain { player.previous() }
        waitUntil("al principio") { player.progress.value.positionMs < 3_000 }
        assertEquals("B", ui.current?.title)
    }

    @Test fun buscar_dentro_de_la_cancion() {
        play("A")
        onMain { player.seekTo(20_000) }
        waitUntil("20 s y sonando") { ui.isPlaying && player.progress.value.positionMs in 20_000..24_000 }
    }

    @Test fun al_acabar_una_empieza_la_siguiente() {
        play("AB", seconds = 2)
        waitUntil("pasa sola a B") { ui.current?.title == "B" }
        waitUntil("se acaba la cola") { !ui.isPlaying }
        onMain { player.togglePlay() }  // play con la cola acabada: desde el principio
        waitUntil("vuelve a empezar") { ui.isPlaying && ui.current?.title == "A" }
    }

    @Test fun repetir_todo_y_repetir_una() {
        play("AB", 1, seconds = 2)
        onMain { player.cycleRepeat() }
        waitUntil("repetir todo") { ui.repeat == Player.REPEAT_MODE_ALL }
        waitUntil("da la vuelta a A") { ui.current?.title == "A" }
        onMain { player.cycleRepeat() }
        waitUntil("repetir una") { ui.repeat == Player.REPEAT_MODE_ONE }
        Thread.sleep(3_500)
        assertEquals("A", ui.current?.title)
        assertTrue(ui.isPlaying)
    }

    @Test fun anadir_a_continuacion_y_al_final() {
        play("AB")
        onMain { player.enqueue(songs("X"), next = true) }
        waitUntil("AXB") { names == "AXB" }
        onMain { player.enqueue(songs("YZ"), next = false) }
        waitUntil("AXBYZ") { names == "AXBYZ" }
        assertEquals("A", ui.current?.title)
    }

    @Test fun anadir_con_la_cola_vacia_empieza_a_sonar() {
        onMain { player.enqueue(songs("AB"), next = false) }
        waitUntil("suena A") { ui.isPlaying && ui.current?.title == "A" }
    }

    @Test fun tocar_un_resultado_suena_ya_sin_perder_la_cola() {
        play("AB")
        onMain { player.playNow(songs("X")[0]) }
        waitUntil("suena X") { ui.isPlaying && ui.current?.title == "X" && names == "AXB" }
    }

    @Test fun saltar_mover_quitar_y_vaciar() {
        play("ABCD")
        onMain { player.jump(2) }
        waitUntil("C") { ui.isPlaying && ui.current?.title == "C" }
        onMain { player.move(3, 0) }
        waitUntil("DABC") { names == "DABC" && ui.currentIndex == 3 }
        onMain { player.move(0, 9) }  // fuera de rango: nada
        onMain { player.remove(1) }
        waitUntil("DBC") { names == "DBC" && ui.currentIndex == 2 }
        onMain { player.clearQueue() }
        waitUntil("solo la que suena") { names == "C" && ui.isPlaying }
        onMain { player.remove(0) }
        waitUntil("cola vacía") { ui.current == null && ui.currentIndex == -1 }
        onMain { player.togglePlay(); player.next(); player.previous() }  // sin cola no rompe
    }

    @Test fun aleatorio_no_corta_y_al_quitarlo_vuelve_el_orden() {
        val abc = "ABCDEFGHIJ"
        play(abc, 2)
        val uid = ui.current!!.uid
        onMain { player.toggleShuffle() }
        waitUntil("aleatorio") { ui.shuffle && names != abc }
        assertEquals(uid, ui.current?.uid)
        assertEquals("ABC", names.take(3))  // lo que ya ha sonado no se toca
        assertEquals(abc.toList(), names.toList().sorted())
        onMain { player.enqueue(songs("X"), next = true) }
        waitUntil("X a continuación") { names[3] == 'X' }
        onMain { player.toggleShuffle() }
        waitUntil("orden original") { !ui.shuffle && names == abc + "X" }
        assertEquals(uid, ui.current?.uid)
        assertTrue(ui.isPlaying)
    }

    @Test fun reproducir_una_lista_en_aleatorio() {
        onMain { player.shuffleList(songs("ABCDEFGH")) }
        waitUntil("suena") { ui.isPlaying && ui.shuffle && ui.queue.size == 8 && ui.currentIndex == 0 }
        onMain { player.toggleShuffle() }
        waitUntil("ordenada") { names == "ABCDEFGH" }
    }

    @Test fun la_cola_se_guarda_para_la_proxima_vez() {
        play("ABC", 1)
        onMain { player.seekTo(9_000) }
        onMain { player.toggleShuffle() }
        waitUntil("aleatorio") { ui.shuffle }
        onMain { player.togglePlay() }
        waitUntil("guardada") {
            Session.load(appContext)?.let { s ->
                s.tracks.size == 3 && s.tracks[s.index].title == "B" && s.positionMs >= 9_000 && s.shuffle && s.order?.size == 3
            } == true
        }
    }

    @Test fun mientras_suena_se_guarda_por_donde_va() {
        play("A")
        waitUntil("guarda la posición sola", 15_000) { (Session.load(appContext)?.positionMs ?: 0) > 8_000 }
    }

    @Test fun un_archivo_que_ya_no_esta_lo_explica() {
        onMain { player.playList(listOf(Track("Rota", path = "file:///no/existe.mp3"))) }
        waitUntil("mensaje") { messages.isNotEmpty() }
        assertEquals("Ese archivo ya no está en el teléfono", messages.last())
        assertFalse(ui.isPlaying)
        play("A")  // y después se puede seguir usando
    }

    @Test fun tras_un_error_siguiente_vuelve_a_sonar() {
        onMain { player.playList(listOf(Track("Rota", path = "file:///no/existe.mp3"), localTrack("B"))) }
        waitUntil("mensaje") { messages.isNotEmpty() }
        onMain { player.next() }
        waitUntil("suena B") { ui.isPlaying && ui.current?.title == "B" }
    }

    @Test fun una_cancion_descargada_suena_sin_tocar_internet() {
        val lib = Library.get(appContext)
        // Vídeo y pista de Spotify que no existen: si se usara la red, fallaría.
        val yt = Track("YT", url = "https://www.youtube.com/watch?v=zzzzzzzzzzz")
        val sp = Track("SP", source = "spotify", spotifyUri = "spotify:track:noexiste")
        lib.putDownload(yt, "file://${tone("dl1", 5)}")
        lib.putDownload(sp, "file://${tone("dl2", 5)}")
        onMain { player.playList(listOf(yt, sp)) }
        waitUntil("suena la de YouTube") { ui.isPlaying && ui.current?.title == "YT" && player.progress.value.positionMs > 300 }
        onMain { player.seekTo(4_000) }
        waitUntil("pasa a la de Spotify") { ui.isPlaying && ui.current?.title == "SP" && player.progress.value.positionMs > 300 }
        assertTrue(messages.isEmpty())
    }

    // ------------------------------------------------------------------ ecualizador y modo DJ
    private fun sound(fn: (SoundSettings) -> SoundSettings) = Library.get(appContext).let { it.setSound(fn(it.sound.value)) }

    /** A falta de [ms] para que acabe la canción que suena. */
    private fun jumpToEnd(ms: Long) = onMain { player.seekTo(40_000 - ms) }

    @Test fun cambiar_el_ecualizador_en_marcha_no_corta_el_sonido() {
        play("A")
        for (p in Eq.PRESETS) {
            sound { it.copy(preset = p.name) }
            Thread.sleep(120)
            assertTrue(p.name, ui.isPlaying)
        }
        val before = player.progress.value.positionMs
        waitUntil("sigue avanzando") { player.progress.value.positionMs > before + 600 }
    }

    @Test fun modo_dj_funde_una_cancion_con_la_siguiente() {
        DjMixer.lastFade = null
        sound { it.copy(dj = true, crossfade = 4) }
        play("AB", seconds = 40)
        jumpToEnd(18_000)
        waitUntil("entra B antes de que acabe A", 19_000) { ui.current?.title == "B" }
        val f = DjMixer.lastFade!!
        assertTrue("$f", f.ms in 3_700..4_000 && f.leftMs <= 4_000)
        assertTrue("desfase: $f", kotlin.math.abs(f.driftMs) <= 25)
        waitUntil("B suena desde el principio", 3_000) { ui.isPlaying && player.progress.value.positionMs in 100..3_500 }
        waitUntil("y sigue tras el fundido", 9_000) { ui.isPlaying && player.progress.value.positionMs > 5_000 }
        assertTrue(messages.isEmpty())
    }

    @Test fun modo_dj_se_puede_pausar_y_saltar_en_pleno_fundido() {
        DjMixer.lastFade = null
        sound { it.copy(dj = true, crossfade = 6) }
        play("ABC", seconds = 40)
        jumpToEnd(20_000)
        waitUntil("fundido", 22_000) { DjMixer.lastFade != null && ui.isPlaying && ui.current?.title == "B" }
        onMain { player.togglePlay() }
        waitUntil("pausa") { !ui.isPlaying }
        Thread.sleep(1_500)
        assertEquals("B", ui.current?.title)
        onMain { player.togglePlay() }
        waitUntil("sigue") { ui.isPlaying }
        onMain { player.next() }
        waitUntil("C") { ui.isPlaying && ui.current?.title == "C" }
    }

    @Test fun modo_dj_cancela_el_fundido_si_vuelves_atras() {
        DjMixer.lastFade = null
        sound { it.copy(dj = true, crossfade = 4) }
        play("AB", seconds = 40)
        jumpToEnd(16_500)
        Thread.sleep(5_000)
        onMain { player.seekTo(5_000) }  // justo mientras se sincroniza
        Thread.sleep(4_000)
        assertEquals("A", ui.current?.title)
        assertTrue(ui.isPlaying && DjMixer.lastFade == null)
        jumpToEnd(18_000)
        waitUntil("funde igualmente la próxima vez", 19_000) { ui.current?.title == "B" && DjMixer.lastFade != null }
    }

    @Test fun modo_dj_respeta_repetir_una_y_el_final_de_la_cola() {
        DjMixer.lastFade = null
        sound { it.copy(dj = true, crossfade = 4) }
        play("AB", start = 1, seconds = 40)
        jumpToEnd(15_000)
        waitUntil("acaba la cola sin fundido", 20_000) { !ui.isPlaying }
        assertEquals(null, DjMixer.lastFade)
        assertEquals("B", ui.current?.title)
    }

    // ------------------------------------------------------------------ transiciones a medida
    /** Una playlist con ritmo y su transición de la primera a la segunda, ya sonando. */
    private fun playMix(t: (Transition) -> Transition, bpm: Double = 122.0) {
        DjMixer.lastFade = null
        DjMixer.lastBeats = null
        val lib = Library.get(appContext)
        lib.playlists.value.forEach { lib.delete(it.id) }
        val p = lib.create("Mezcla", listOf(beatTrack("A", 120.0), beatTrack("B", bpm)))
        val (a, b) = lib.playlist(p.id)!!.tracks
        lib.setTransitions(p.id, listOf(t(Transition(a.songId, b.songId))))
        onMain { player.playList(lib.playlist(p.id)!!.tracks.map { it.copy(mix = p.id) }, 0) }
        waitUntil("suena A") { ui.isPlaying && ui.current?.title == "A" && ui.queue.size == 2 }
    }

    @Test fun cada_estilo_de_transicion_sale_y_entra_por_donde_se_ha_dicho() {
        sound { it.copy(customFades = true) }
        for (style in MixStyle.entries) {
            playMix({ it.copy(style = style, seconds = 4.0, out = 20.0, start = 6.0) })
            onMain { player.seekTo(11_000) }
            waitUntil("$style: entra B", 14_000) { ui.current?.title == "B" }
            val f = DjMixer.lastFade!!
            assertEquals(style, f.style)
            assertTrue("$style: $f", f.leftMs in 19_300..20_100)  // a mitad de la canción, no al final
            waitUntil("$style: B desde el segundo 6", 4_000) { ui.isPlaying && player.progress.value.positionMs in 6_000..10_500 }
            waitUntil("$style: y sigue", 8_000) { ui.isPlaying && player.progress.value.positionMs > 11_500 }
        }
        assertTrue(messages.isEmpty())
    }

    @Test fun con_el_ritmo_igualado_los_golpes_caen_a_la_vez() {
        sound { it.copy(customFades = true) }
        repeat(3) {  // aprende lo que tarda este teléfono en arrancar
            playMix({ it.copy(style = MixStyle.BASS, seconds = 10.0, out = 20.0, start = 4.0, rate = 122 / 120.0, beat = 0.5, sync = true) })
            onMain { player.seekTo(8_000) }
            waitUntil("entra B", 16_000) { ui.current?.title == "B" }
            waitUntil("medido", 6_000) { DjMixer.lastBeats != null }
            Thread.sleep(6_000)
        }
        assertTrue("golpes a ${DjMixer.lastBeats} ms", kotlin.math.abs(DjMixer.lastBeats!!) <= 60)
        assertTrue(ui.isPlaying)
    }

    @Test fun con_el_ajuste_apagado_las_transiciones_no_se_aplican() {
        playMix({ it.copy(style = MixStyle.BASS, seconds = 4.0, out = 12.0) })
        onMain { player.seekTo(9_000) }
        waitUntil("pasa de largo", 9_000) { player.progress.value.positionMs > 14_000 }
        assertEquals("A", ui.current?.title)
        assertEquals(null, DjMixer.lastFade)
    }

    @Test fun al_saltar_justo_antes_de_la_mezcla_cambia_en_su_sitio() {
        sound { it.copy(customFades = true) }
        playMix({ it.copy(style = MixStyle.FILTER, seconds = 6.0, out = 20.0, start = 9.0) })
        onMain { player.seekTo(18_500) }
        waitUntil("B, por donde entra", 5_000) { ui.isPlaying && ui.current?.title == "B" && player.progress.value.positionMs in 9_000..12_000 }
        onMain { player.previous() }  // de vuelta, nada se queda a medias
        waitUntil("sigue sonando", 3_000) { ui.isPlaying && player.progress.value.positionMs < 4_000 }
    }
}
