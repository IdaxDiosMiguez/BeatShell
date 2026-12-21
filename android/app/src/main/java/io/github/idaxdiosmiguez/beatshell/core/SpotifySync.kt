package io.github.idaxdiosmiguez.beatshell.core

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * Mira si han cambiado en Spotify las playlists sincronizadas: al conectarse a una wifi y al abrir la app.
 * Las automáticas se ponen al día solas; las otras se quedan con el aviso y su botón.
 */
class SpotifySync(
    private val library: Library,
    private val read: suspend (ref: String, have: Int, covers: Boolean) -> Collection? = Py::spotifyPlaylist,
    /** ¿Hay una red con la que se puede gastar? */
    private val allowed: () -> Boolean,
    private val scope: CoroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.Main),
) {
    private val _busy = MutableStateFlow(emptySet<String>())

    /** Playlists que se están mirando o poniendo al día ahora. */
    val busy: StateFlow<Set<String>> = _busy.asStateFlow()

    private val _notices = MutableSharedFlow<String>(extraBufferCapacity = 8)
    val notices: SharedFlow<String> = _notices

    private var job: Job? = null

    /** Mira las que no se hayan mirado hace poco. */
    fun checkAll() {
        if (job?.isActive == true || !allowed()) return
        job = scope.launch {
            delay(1_500)  // recién conectado, la red todavía falla a veces
            val old = System.currentTimeMillis() / 1000.0 - FRESH
            val updated = ArrayList<String>()
            for (p in library.playlists.value.filter { it.sync != null && it.spotifyRef != null && it.sync.checked < old }) {
                if (!allowed()) break
                try {
                    val change = check(p.id)
                    if (change.any && library.playlist(p.id)?.sync?.pending?.any == false) updated += "«${p.name}» (${change.text})"
                } catch (e: BeatShellError) {
                    Log.w(TAG, "${p.name}: ${e.message}")
                    if (e.network) break
                }
                delay(400)  // sin atosigar a Spotify
            }
            when (updated.size) {
                0 -> Unit
                1 -> _notices.emit("${updated[0]} al día con Spotify")
                else -> _notices.emit("${updated.size} playlists al día con Spotify")
            }
        }
    }

    /** Mira una ahora mismo. Si es automática y ha cambiado, la deja al día. */
    private suspend fun check(id: String): SyncChange = working(id) { p, ref, have ->
        val col = read(ref, have, false)
        if (col == null) { library.syncGone(id); return@working SyncChange() }
        val change = library.checkSync(id, col)
        if (change.any && library.playlist(id)?.sync?.mode == SyncMode.AUTO) read(ref, have, true)?.let { library.applySync(id, it) }
        change
    } ?: SyncChange()

    private suspend fun <T> working(id: String, block: suspend (Playlist, String, Int) -> T): T? {
        val p = library.playlist(id) ?: return null
        val ref = p.spotifyRef ?: return null
        if (p.sync == null || id in _busy.value) return null
        _busy.update { it + id }
        try {
            return block(p, ref, p.sync.ids.size)
        } finally {
            _busy.update { it - id }
        }
    }

    private fun manual(id: String, work: suspend () -> String?) {
        scope.launch {
            try {
                work()?.let { _notices.emit(it) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _notices.emit("No se pudo leer Spotify: ${(e as? BeatShellError)?.message ?: "respuesta inesperada"}")
            }
        }
    }

    private val goneText = "Ya no se puede leer en Spotify: puede que sea privada o la hayan borrado"

    /** «Comprobar ahora». */
    fun checkNow(id: String) = manual(id) {
        val change = check(id)
        val p = library.playlist(id)
        when {
            p?.sync == null -> null
            p.sync.gone -> goneText
            !change.any -> "«${p.name}» está igual que en Spotify"
            p.sync.pending.any -> null  // ya sale el botón
            else -> "«${p.name}» al día: ${change.text}"
        }
    }

    /** El botón «Actualizar»: la deja como está en Spotify. */
    fun refresh(id: String) = manual(id) {
        working(id) { p, ref, have ->
            val col = read(ref, have, true)
            if (col == null) { library.syncGone(id); goneText }
            else library.applySync(id, col).let { if (it.any) "«${p.name}» al día: ${it.text}" else "«${p.name}» está igual que en Spotify" }
        }
    }

    companion object {
        private const val TAG = "SpotifySync"
        private const val FRESH = 10 * 60.0  // segundos

        @Volatile private var instance: SpotifySync? = null

        fun get(context: Context): SpotifySync = instance ?: synchronized(this) {
            instance ?: run {
                val app = context.applicationContext
                val net = app.getSystemService(ConnectivityManager::class.java)
                val library = Library.get(app)
                SpotifySync(library, read = { ref, have, covers -> readFull(app, ref, have, covers) }, allowed = {
                    val caps = runCatching { net.getNetworkCapabilities(net.activeNetwork) }.getOrNull()
                    caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) && (library.syncOnMobile || isWifi(caps))
                }).also { instance = it }
            }
        }

        /** Como está en Spotify; si pasa de 100 canciones, completa con su web. Nunca una lista cortada que comparar. */
        private suspend fun readFull(context: Context, ref: String, have: Int, covers: Boolean): Collection? {
            val col = Py.spotifyPlaylist(ref, have, covers)?.let { SpotifyPage.complete(context, it) } ?: return null
            if (col.total > col.tracks.size && have > col.tracks.size) {
                throw BeatShellError("Solo se han podido leer ${col.tracks.size} de ${col.total} canciones")
            }
            return col
        }

        internal fun isWifi(caps: NetworkCapabilities) = caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ||
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)

        /** Mira cada vez que el teléfono se conecta a una wifi. */
        fun watch(context: Context) {
            val net = context.getSystemService(ConnectivityManager::class.java)
            runCatching {
                net.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                    private var seen: Network? = null

                    override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                        if (network == seen || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) return
                        seen = network
                        val sync = get(context)
                        sync.scope.launch { sync.checkAll() }
                    }

                    override fun onLost(network: Network) { seen = null }
                })
            }
        }
    }
}
