package com.image2icon.domain

import android.graphics.Bitmap
import android.os.Build
import android.util.Base64
import com.image2icon.data.IconEntry
import com.image2icon.data.IconStore
import java.io.ByteArrayOutputStream
import java.io.OutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

enum class ExportFormat(val label: String, val ext: String) {
    PNG("PNG", "png"), ICO("ICO", "ico"), SVG("SVG", "svg"), WEBP("WebP", "webp")
}

class Exporter(private val store: IconStore) {

    /** SVG-sourced icons are re-rendered from the vector, so large sizes stay sharp. */
    private fun render(entry: IconEntry, master: Bitmap, size: Int): Bitmap {
        if (entry.hasSvg && size > master.width) {
            runCatching { return IconProcessor.resize(ImageLoader.renderSvg(store.svgFile(entry.id).readText(), size), size) }
        }
        return IconProcessor.resize(master, size)
    }

    fun png(b: Bitmap): ByteArray = ByteArrayOutputStream().also { b.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()

    @Suppress("DEPRECATION")
    fun webp(b: Bitmap): ByteArray = ByteArrayOutputStream().also {
        val f = if (Build.VERSION.SDK_INT >= 30) Bitmap.CompressFormat.WEBP_LOSSLESS else Bitmap.CompressFormat.WEBP
        b.compress(f, 100, it)
    }.toByteArray()

    /** PNG-compressed .ico containing every size in [sizes] (each at most 256). */
    fun ico(master: Bitmap, sizes: List<Int>): ByteArray {
        val imgs = sizes.map { it.coerceIn(16, 256) }.distinct().sorted()
            .map { it to png(IconProcessor.resize(master, it)) }
        val out = ByteBuffer.allocate(6 + 16 * imgs.size + imgs.sumOf { it.second.size }).order(ByteOrder.LITTLE_ENDIAN)
        out.putShort(0.toShort())
        out.putShort(1.toShort())
        out.putShort(imgs.size.toShort())
        var offset = 6 + 16 * imgs.size
        for ((s, data) in imgs) {
            val dim: Byte = if (s >= 256) 0 else s.toByte()
            out.put(dim)
            out.put(dim)
            out.put(0.toByte())
            out.put(0.toByte())
            out.putShort(1.toShort())
            out.putShort(32.toShort())
            out.putInt(data.size)
            out.putInt(offset)
            offset += data.size
        }
        imgs.forEach { out.put(it.second) }
        return out.array()
    }

    fun svg(entry: IconEntry, master: Bitmap): ByteArray {
        if (entry.hasSvg) return store.svgFile(entry.id).readBytes()
        val b64 = Base64.encodeToString(png(master), Base64.NO_WRAP)
        val s = master.width
        return ("""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="$s" height="$s" viewBox="0 0 $s $s">
<image width="$s" height="$s" href="data:image/png;base64,$b64" xlink:href="data:image/png;base64,$b64"/>
</svg>
""").toByteArray()
    }

    /** One file, used when a single icon is exported in a single format at a single size. */
    fun single(entry: IconEntry, format: ExportFormat, size: Int): ByteArray {
        val master = store.loadBitmap(entry.id) ?: error("Missing icon ${entry.name}")
        return when (format) {
            ExportFormat.PNG -> png(render(entry, master, size))
            ExportFormat.WEBP -> webp(render(entry, master, size))
            ExportFormat.ICO -> ico(master, listOf(16, 32, 48, 64, 128, 256))
            ExportFormat.SVG -> svg(entry, master)
        }
    }

    fun zip(
        entries: List<IconEntry>,
        formats: Set<ExportFormat>,
        sizes: List<Int>,
        out: OutputStream,
        onProgress: (Int) -> Unit = {}
    ) {
        val used = HashSet<String>()
        ZipOutputStream(out.buffered()).use { zip ->
            fun put(path: String, data: ByteArray) {
                zip.putNextEntry(ZipEntry(path)); zip.write(data); zip.closeEntry()
            }
            entries.forEachIndexed { i, e ->
                val master = store.loadBitmap(e.id) ?: return@forEachIndexed
                var base = safeName(e.name)
                if (!used.add(base)) base = "${base}_${e.id.take(4)}".also { used.add(it) }
                for (f in formats) when (f) {
                    ExportFormat.PNG -> sizes.forEach { put("png/$it/$base.png", png(render(e, master, it))) }
                    ExportFormat.WEBP -> sizes.forEach { put("webp/$it/$base.webp", webp(render(e, master, it))) }
                    ExportFormat.ICO -> put("ico/$base.ico", ico(master, listOf(16, 32, 48, 64, 128, 256)))
                    ExportFormat.SVG -> put("svg/$base.svg", svg(e, master))
                }
                onProgress(i + 1)
            }
        }
    }

    private fun safeName(n: String) = n.replace(Regex("[^A-Za-z0-9._-]+"), "_").trim('_', '.').ifEmpty { "icon" }.take(80)
}
