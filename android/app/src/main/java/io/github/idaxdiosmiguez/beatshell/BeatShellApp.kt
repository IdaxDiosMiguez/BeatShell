package io.github.idaxdiosmiguez.beatshell

import android.app.Application
import coil3.ImageLoader
import coil3.PlatformContext
import coil3.SingletonImageLoader
import coil3.request.crossfade
import io.github.idaxdiosmiguez.beatshell.core.Py
import io.github.idaxdiosmiguez.beatshell.core.SpotifySync

class BeatShellApp : Application(), SingletonImageLoader.Factory {
    override fun onCreate() {
        super.onCreate()
        // Python (yt-dlp y el núcleo de BeatShell) tarda un poco en arrancar: se hace ya, en segundo plano.
        Py.start(this)
        SpotifySync.watch(this)
    }

    /** Las portadas aparecen con un fundido en vez de de golpe. */
    override fun newImageLoader(context: PlatformContext): ImageLoader =
        ImageLoader.Builder(context).crossfade(220).build()
}
