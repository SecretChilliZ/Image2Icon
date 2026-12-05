package com.image2icon.domain.imaging

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.Rect
import android.graphics.RectF
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

enum class MaskShape(val label: String) {
    NONE("None"),
    CIRCLE("Circle"),
    ROUNDED_SQUARE("Rounded square"),
    SQUIRCLE("Squircle")
}

object ImageCompositor {
    const val ICON_SIZE = 192

    /**
     * Layers applied around the icon.
     * [mask] follows the appfilter `<iconmask>` convention: opaque pixels are cut out of the icon
     * (PorterDuff DST_OUT) unless [maskKeepsOpaque] is set, in which case opaque pixels are kept (DST_IN).
     */
    data class Style(
        val backs: List<Bitmap> = emptyList(),
        val mask: Bitmap? = null,
        val upon: Bitmap? = null,
        val scale: Float = 1f,
        val maskKeepsOpaque: Boolean = false,
        val backgroundColor: Int = 0
    )

    /** Builds a [Style] from the project-level global shape + background color. */
    fun styleFromShape(shape: MaskShape, backgroundColor: Int): Style = Style(
        mask = if (shape == MaskShape.NONE) null else shapeMask(shape),
        maskKeepsOpaque = true,
        backgroundColor = backgroundColor
    )

    fun shapeMask(shape: MaskShape, size: Int = ICON_SIZE): Bitmap {
        val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF000000.toInt() }
        val s = size.toFloat()
        when (shape) {
            MaskShape.NONE -> canvas.drawRect(0f, 0f, s, s, paint)
            MaskShape.CIRCLE -> canvas.drawCircle(s / 2, s / 2, s / 2, paint)
            MaskShape.ROUNDED_SQUARE -> canvas.drawRoundRect(RectF(0f, 0f, s, s), s * 0.22f, s * 0.22f, paint)
            MaskShape.SQUIRCLE -> canvas.drawPath(squirclePath(s), paint)
        }
        return bmp
    }

    private fun squirclePath(size: Float): Path {
        val path = Path()
        val r = size / 2f
        val n = 4.0
        val steps = 180
        for (i in 0..steps) {
            val t = 2 * Math.PI * i / steps
            val c = Math.cos(t)
            val sn = Math.sin(t)
            val x = r + r * Math.signum(c) * Math.pow(Math.abs(c), 2.0 / n)
            val y = r + r * Math.signum(sn) * Math.pow(Math.abs(sn), 2.0 / n)
            if (i == 0) path.moveTo(x.toFloat(), y.toFloat()) else path.lineTo(x.toFloat(), y.toFloat())
        }
        path.close()
        return path
    }

    /** Decodes an image Uri (e.g. from PickVisualMedia), downsampled to a sane size. */
    suspend fun decodeUri(context: Context, uri: Uri): Bitmap? = withContext(Dispatchers.IO) {
        runCatching {
            val resolver = context.contentResolver
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
            var sample = 1
            val maxDim = maxOf(bounds.outWidth, bounds.outHeight)
            while (maxDim / sample > ICON_SIZE * 8) sample *= 2
            val opts = BitmapFactory.Options().apply {
                inSampleSize = sample
                inPreferredConfig = Bitmap.Config.ARGB_8888
            }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
        }.getOrNull()
    }

    /** Center-crops [src] into a 192x192 ARGB_8888 bitmap. */
    fun normalize(src: Bitmap): Bitmap {
        val out = Bitmap.createBitmap(ICON_SIZE, ICON_SIZE, Bitmap.Config.ARGB_8888)
        drawCenterCrop(Canvas(out), src, ICON_SIZE, 1f, Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG))
        return out
    }

    private fun drawCenterCrop(canvas: Canvas, src: Bitmap, size: Int, scale: Float, paint: Paint) {
        val side = minOf(src.width, src.height)
        val srcRect = Rect((src.width - side) / 2, (src.height - side) / 2, (src.width + side) / 2, (src.height + side) / 2)
        val target = size * scale
        val off = (size - target) / 2f
        canvas.drawBitmap(src, srcRect, RectF(off, off, off + target, off + target), paint)
    }

    /**
     * Pipeline: background -> (icon * scale, masked on its own layer) -> upon.
     * Returns a new 192x192 ARGB_8888 bitmap.
     */
    fun compose(source: Bitmap, style: Style): Bitmap {
        val size = ICON_SIZE
        val out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
        val full = Rect(0, 0, size, size)

        // Layer holding the background + icon so the mask clips both.
        val layerPaint = Paint()
        val sc = canvas.saveLayer(0f, 0f, size.toFloat(), size.toFloat(), layerPaint)

        if (Color.alpha(style.backgroundColor) > 0) canvas.drawColor(style.backgroundColor)
        style.backs.firstOrNull()?.let { canvas.drawBitmap(it, null, full, paint) }

        val iconLayer = canvas.saveLayer(0f, 0f, size.toFloat(), size.toFloat(), null)
        drawCenterCrop(canvas, source, size, style.scale, paint)
        style.mask?.let {
            val maskPaint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG).apply {
                xfermode = PorterDuffXfermode(
                    if (style.maskKeepsOpaque) PorterDuff.Mode.DST_IN else PorterDuff.Mode.DST_OUT
                )
            }
            canvas.drawBitmap(it, null, full, maskPaint)
        }
        canvas.restoreToCount(iconLayer)

        if (style.maskKeepsOpaque) {
            // Also clip the background/backing layers to the mask shape.
            style.mask?.let {
                val clip = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                    xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN)
                }
                // Re-applying DST_IN over the whole layer keeps only mask-shaped pixels.
                canvas.drawBitmap(it, null, full, clip)
            }
        }
        canvas.restoreToCount(sc)

        style.upon?.let { canvas.drawBitmap(it, null, full, paint) }
        return out
    }

    fun toPngBytes(bitmap: Bitmap): ByteArray {
        val bos = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.PNG, 100, bos)
        return bos.toByteArray()
    }
}
