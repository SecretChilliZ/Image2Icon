package com.image2icon.domain

import android.content.ContentResolver
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.net.Uri
import android.provider.OpenableColumns
import com.caverock.androidsvg.SVG
import java.nio.ByteBuffer
import java.nio.ByteOrder

class UnsupportedImageException(message: String) : Exception(message)

/** A decoded upload: raster pixels plus the original SVG text when the source was vector. */
class Decoded(val bitmap: Bitmap, val svg: String?, val name: String, val opaqueSource: Boolean)

object ImageLoader {
    private const val MAX_BYTES = 40 * 1024 * 1024
    private const val MAX_SIDE = 2048
    private const val SVG_RENDER = 1024

    fun displayName(resolver: ContentResolver, uri: Uri): String {
        var name: String? = null
        runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst()) name = it.getString(0)
            }
        }
        val raw = name ?: uri.lastPathSegment ?: "icon"
        return raw.substringAfterLast('/').substringBeforeLast('.').ifBlank { "icon" }
    }

    fun decode(context: Context, uri: Uri): Decoded {
        val resolver = context.contentResolver
        val bytes = resolver.openInputStream(uri)?.use { readLimited(it) }
            ?: throw UnsupportedImageException("Cannot open $uri")
        return decodeBytes(bytes, displayName(resolver, uri))
    }

    fun decodeBytes(bytes: ByteArray, name: String): Decoded {
        val text = sniffSvg(bytes)
        if (text != null) return Decoded(renderSvg(text), text, name, false)
        val bmp = if (isIco(bytes)) decodeIco(bytes) else decodeRaster(bytes)
        return Decoded(bmp, null, name, false)
    }

    private fun readLimited(input: java.io.InputStream): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(64 * 1024)
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            out.write(buf, 0, n)
            if (out.size() > MAX_BYTES) throw UnsupportedImageException("File is larger than 40 MB")
        }
        return out.toByteArray()
    }

    private fun sniffSvg(bytes: ByteArray): String? {
        val head = String(bytes, 0, minOf(bytes.size, 2048), Charsets.UTF_8).trimStart('\uFEFF', ' ', '\n', '\r', '\t')
        if (!head.startsWith("<") || !head.contains("<svg")) return null
        return String(bytes, Charsets.UTF_8).trimStart('\uFEFF')
    }

    fun renderSvg(text: String, size: Int = SVG_RENDER): Bitmap {
        val svg = try {
            SVG.getFromString(text)
        } catch (e: Exception) {
            throw UnsupportedImageException("Invalid SVG: ${e.message}")
        }
        var w = svg.documentWidth
        var h = svg.documentHeight
        val vb = svg.documentViewBox
        if (vb != null && vb.width() > 0 && vb.height() > 0 && (w <= 0f || h <= 0f)) {
            w = vb.width(); h = vb.height()
        }
        if (w <= 0f || h <= 0f) { w = size.toFloat(); h = size.toFloat() }
        if (vb == null) svg.setDocumentViewBox(0f, 0f, w, h)
        val scale = size / maxOf(w, h)
        val bw = maxOf(1, (w * scale).toInt())
        val bh = maxOf(1, (h * scale).toInt())
        svg.setDocumentWidth(bw.toFloat())
        svg.setDocumentHeight(bh.toFloat())
        val bmp = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888)
        svg.renderToCanvas(Canvas(bmp))
        return bmp
    }

    private fun decodeRaster(bytes: ByteArray): Bitmap {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth <= 0) throw UnsupportedImageException("Unrecognised image format")
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / sample > MAX_SIDE) sample *= 2
        val opts = BitmapFactory.Options().apply {
            inSampleSize = sample
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts)
            ?: throw UnsupportedImageException("Could not decode image")
    }

    private fun isIco(b: ByteArray) =
        b.size > 6 && b[0].toInt() == 0 && b[1].toInt() == 0 && b[2].toInt() == 1 && b[3].toInt() == 0

    /** Picks the largest image in the .ico; falls back to the platform decoder for BMP-encoded entries. */
    private fun decodeIco(bytes: ByteArray): Bitmap {
        val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        val count = bb.getShort(4).toInt() and 0xFFFF
        var bestArea = -1
        var bestOffset = -1
        var bestSize = 0
        for (i in 0 until count) {
            val e = 6 + i * 16
            if (e + 16 > bytes.size) break
            val w = (bytes[e].toInt() and 0xFF).let { if (it == 0) 256 else it }
            val h = (bytes[e + 1].toInt() and 0xFF).let { if (it == 0) 256 else it }
            val size = bb.getInt(e + 8)
            val off = bb.getInt(e + 12)
            if (off < 0 || size <= 0 || off.toLong() + size > bytes.size) continue
            if (w * h > bestArea) { bestArea = w * h; bestOffset = off; bestSize = size }
        }
        if (bestOffset >= 0) {
            val png = bestSize > 8 && bytes[bestOffset].toInt() == 0x89 &&
                bytes[bestOffset + 1].toInt() == 'P'.code
            if (png) {
                BitmapFactory.decodeByteArray(bytes, bestOffset, bestSize)?.let { return it }
            }
        }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
            ?: throw UnsupportedImageException("Could not decode .ico")
    }
}
