package com.image2icon.domain

import android.content.ContextWrapper
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.test.platform.app.InstrumentationRegistry
import com.image2icon.data.IconStore
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ExporterTest {
    @Test
    fun largeSvgExportsKeepTheImportedFraming() {
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val dir = File(target.cacheDir, "exporter-test-${System.nanoTime()}")
        val context = object : ContextWrapper(target) {
            override fun getFilesDir(): File = dir
        }
        try {
            val svg = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200" viewBox="0 0 400 200"><rect x="40" y="60" width="80" height="80" fill="red"/></svg>"""
            val store = IconStore(context)
            val master = IconProcessor.normalize(ImageLoader.renderSvg(svg))
            val entry = store.add("vector", emptyList(), IconStore.CREATED, master, svg)
            val exporter = Exporter(store)
            for (format in listOf(ExportFormat.PNG, ExportFormat.WEBP)) {
                val bytes = exporter.single(entry, format, 1024)
                val output = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                val smallBounds = alphaBounds(master)
                val largeBounds = alphaBounds(output)
                for ((small, large) in smallBounds.zip(largeBounds)) {
                    assertTrue("$format framing differs: $smallBounds vs $largeBounds", kotlin.math.abs(2 * small - large) <= 5)
                }
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    private fun alphaBounds(bitmap: Bitmap): List<Int> {
        var left = bitmap.width
        var top = bitmap.height
        var right = -1
        var bottom = -1
        for (y in 0 until bitmap.height) {
            for (x in 0 until bitmap.width) {
                if (bitmap.getPixel(x, y) ushr 24 > 25) {
                    left = minOf(left, x)
                    top = minOf(top, y)
                    right = maxOf(right, x)
                    bottom = maxOf(bottom, y)
                }
            }
        }
        assertTrue("image has no visible pixels", right >= left && bottom >= top)
        return listOf(left, top, right, bottom)
    }
}
