package com.image2icon.domain

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * Android port of the desktop "subject-aware square" step: transparent art is trimmed and centred on a square
 * canvas; opaque art is cropped square around the centre of its detail rather than blindly around the middle.
 */
object IconProcessor {
    const val MASTER = 512

    fun normalize(src: Bitmap, size: Int = MASTER): Bitmap {
        val square = if (hasTransparency(src)) padToSquare(src) else cropOnSubject(src)
        return resize(square, size)
    }

    fun hasTransparency(b: Bitmap): Boolean {
        if (!b.hasAlpha()) return false
        val step = max(1, max(b.width, b.height) / 64)
        for (y in 0 until b.height step step) for (x in 0 until b.width step step) {
            if ((b.getPixel(x, y) ushr 24) < 250) return true
        }
        return false
    }

    private fun alphaBounds(b: Bitmap): Rect? {
        val w = b.width
        val h = b.height
        val row = IntArray(w)
        var top = h; var bottom = -1; var left = w; var right = -1
        for (y in 0 until h) {
            b.getPixels(row, 0, w, 0, y, w, 1)
            for (x in 0 until w) {
                if ((row[x] ushr 24) > 8) {
                    if (y < top) top = y
                    bottom = y
                    if (x < left) left = x
                    if (x > right) right = x
                }
            }
        }
        return if (bottom < 0) null else Rect(left, top, right + 1, bottom + 1)
    }

    private fun padToSquare(src: Bitmap): Bitmap {
        val r = alphaBounds(src) ?: Rect(0, 0, src.width, src.height)
        val side = max(r.width(), r.height())
        val canvasSide = (side * 1.12f).toInt().coerceAtLeast(1)
        val out = Bitmap.createBitmap(canvasSide, canvasSide, Bitmap.Config.ARGB_8888)
        val dx = (canvasSide - r.width()) / 2
        val dy = (canvasSide - r.height()) / 2
        Canvas(out).drawBitmap(src, r, Rect(dx, dy, dx + r.width(), dy + r.height()), Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }

    private fun cropOnSubject(src: Bitmap): Bitmap {
        val side = min(src.width, src.height)
        if (src.width == src.height) return src
        val gw = 64
        val gh = max(1, (64f * src.height / src.width).toInt())
        val small = Bitmap.createScaledBitmap(src, gw, gh, true)
        val px = IntArray(gw * gh)
        small.getPixels(px, 0, gw, 0, 0, gw, gh)
        val luma = FloatArray(gw * gh) {
            val p = px[it]
            0.299f * ((p shr 16) and 255) + 0.587f * ((p shr 8) and 255) + 0.114f * (p and 255)
        }
        var sum = 0.0; var cx = 0.0; var cy = 0.0
        for (y in 1 until gh - 1) for (x in 1 until gw - 1) {
            val g = abs(luma[y * gw + x + 1] - luma[y * gw + x - 1]) + abs(luma[(y + 1) * gw + x] - luma[(y - 1) * gw + x])
            sum += g; cx += g * x; cy += g * y
        }
        val centreX = if (sum > 0) (cx / sum / gw * src.width).toFloat() else src.width / 2f
        val centreY = if (sum > 0) (cy / sum / gh * src.height).toFloat() else src.height / 2f
        val left = (centreX - side / 2f).toInt().coerceIn(0, src.width - side)
        val top = (centreY - side / 2f).toInt().coerceIn(0, src.height - side)
        return Bitmap.createBitmap(src, left, top, side, side)
    }

    /** Stepwise halving then a final filtered scale, so large downsizes do not alias. */
    fun resize(src: Bitmap, size: Int): Bitmap {
        if (src.width == size && src.height == size) return src
        var cur = src
        while (cur.width / 2 >= size && cur.height / 2 >= size) {
            cur = Bitmap.createScaledBitmap(cur, cur.width / 2, cur.height / 2, true)
        }
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        val scale = min(size.toFloat() / cur.width, size.toFloat() / cur.height)
        val w = (cur.width * scale).toInt().coerceAtLeast(1)
        val h = (cur.height * scale).toInt().coerceAtLeast(1)
        val dx = (size - w) / 2
        val dy = (size - h) / 2
        Canvas(out).drawBitmap(cur, null, Rect(dx, dy, dx + w, dy + h), Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }

    fun suggestTags(name: String): List<String> {
        val stop = setOf("icon", "icons", "ic", "img", "image", "copy", "final", "new", "png", "svg", "ico", "logo")
        return name.replace(Regex("([a-z])([A-Z])"), "$1 $2")
            .split(Regex("[^A-Za-z]+"))
            .map { it.lowercase() }
            .filter { it.length > 2 && it !in stop }
            .distinct()
    }
}
