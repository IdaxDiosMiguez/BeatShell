package io.github.idaxdiosmiguez.beatshell

import android.app.Application
import android.content.Context
import androidx.test.core.app.ApplicationProvider
import io.github.idaxdiosmiguez.beatshell.core.Py
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class RuntimeRepairTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private val prefs = context.getSharedPreferences("chaquopy", Context.MODE_PRIVATE)
    private val dir = File(context.filesDir, "chaquopy").apply { mkdirs() }

    @Test
    fun `sin archivos o con archivos sanos no toca nada`() {
        prefs.edit().putString("asset.bootstrap.imy", "abc").commit()
        assertFalse(Py.repairRuntime(context))
        File(dir, "bootstrap.imy").writeText("contenido")
        // Dentro de AssetFinder un archivo vacío es normal (los __init__.py).
        File(dir, "AssetFinder/app").apply { mkdirs() }.resolve("__init__.py").writeText("")
        assertFalse(Py.repairRuntime(context))
        assertEquals("abc", prefs.getString("asset.bootstrap.imy", null))
    }

    @Test
    fun `con un archivo a cero bytes se vuelve a extraer todo`() {
        prefs.edit().putString("asset.bootstrap.imy", "abc").commit()
        File(dir, "bootstrap.imy").writeText("")
        assertTrue(Py.repairRuntime(context))
        assertTrue(prefs.all.isEmpty())
    }
}
