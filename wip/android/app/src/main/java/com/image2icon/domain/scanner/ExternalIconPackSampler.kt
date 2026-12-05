package com.image2icon.domain.scanner

import android.content.Context
import android.content.res.Resources
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.drawable.BitmapDrawable
import android.graphics.drawable.Drawable
import androidx.core.content.res.ResourcesCompat
import com.image2icon.domain.imaging.ImageCompositor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory

/** Parsed contents of an icon pack's appfilter.xml. */
data class AppFilter(
    /** Normalized component ("pkg/activity") -> drawable name. */
    val items: Map<String, String>,
    val iconBacks: List<String>,
    val iconMask: String?,
    val iconUpon: String?,
    val scale: Float
) {
    val drawableNames: List<String> get() = items.values.distinct().sorted()
}

class ExternalIconPackSampler(private val context: Context) {

    private val filterCache = HashMap<String, AppFilter>()

    private fun resourcesOf(pack: String): Resources? =
        runCatching { context.packageManager.getResourcesForApplication(pack) }.getOrNull()

    suspend fun loadFilter(pack: String): AppFilter? = withContext(Dispatchers.IO) {
        synchronized(filterCache) { filterCache[pack] }?.let { return@withContext it }
        val res = resourcesOf(pack) ?: return@withContext null
        val parsed = parseXmlResource(res, pack) ?: parseAsset(res)
        parsed?.also { synchronized(filterCache) { filterCache[pack] = it } }
    }

    private fun parseXmlResource(res: Resources, pack: String): AppFilter? {
        val id = res.getIdentifier("appfilter", "xml", pack)
        if (id == 0) return null
        return runCatching {
            val xml = res.getXml(id)
            try {
                parse(xml)
            } finally {
                xml.close()
            }
        }.getOrNull()
    }

    private fun parseAsset(res: Resources): AppFilter? = runCatching {
        res.assets.open("appfilter.xml").use { stream ->
            val parser = XmlPullParserFactory.newInstance().newPullParser()
            parser.setInput(stream, "UTF-8")
            parse(parser)
        }
    }.getOrNull()

    private fun parse(parser: XmlPullParser): AppFilter {
        val items = LinkedHashMap<String, String>()
        val backs = ArrayList<String>()
        var mask: String? = null
        var upon: String? = null
        var scale = 1f
        var event = parser.eventType
        while (event != XmlPullParser.END_DOCUMENT) {
            if (event == XmlPullParser.START_TAG) {
                when (parser.name) {
                    "item" -> {
                        val component = parser.getAttributeValue(null, "component")
                        val drawable = parser.getAttributeValue(null, "drawable")
                        if (!component.isNullOrBlank() && !drawable.isNullOrBlank()) {
                            normalizeComponent(component)?.let { items.putIfAbsent(it, drawable) }
                        }
                    }
                    "iconback" -> {
                        for (i in 0 until parser.attributeCount) {
                            if (parser.getAttributeName(i).startsWith("img")) {
                                backs += parser.getAttributeValue(i)
                            }
                        }
                    }
                    "iconmask" -> mask = firstImg(parser) ?: mask
                    "iconupon" -> upon = firstImg(parser) ?: upon
                    "scale" -> parser.getAttributeValue(null, "factor")?.toFloatOrNull()?.let { scale = it }
                }
            }
            event = parser.next()
        }
        return AppFilter(items, backs, mask, upon, scale)
    }

    private fun firstImg(parser: XmlPullParser): String? {
        for (i in 0 until parser.attributeCount) {
            if (parser.getAttributeName(i).startsWith("img")) return parser.getAttributeValue(i)
        }
        return null
    }

    /** Finds the drawable name the pack provides for the given component, if any. */
    suspend fun findDrawableFor(pack: String, packageName: String, activity: String): String? =
        loadFilter(pack)?.items?.get("$packageName/$activity")

    suspend fun loadDrawableBitmap(pack: String, drawableName: String?): Bitmap? =
        withContext(Dispatchers.IO) {
            if (drawableName.isNullOrBlank()) return@withContext null
            val res = resourcesOf(pack) ?: return@withContext null
            val id = res.getIdentifier(drawableName, "drawable", pack)
                .takeIf { it != 0 } ?: res.getIdentifier(drawableName, "mipmap", pack)
            if (id == 0) return@withContext null
            runCatching {
                ResourcesCompat.getDrawable(res, id, null)?.toBitmap(ImageCompositor.ICON_SIZE)
            }.getOrNull()
        }

    /** Result of auto-matching an app against every installed pack. */
    data class Match(val pack: IconPackInfo, val drawableName: String, val bitmap: Bitmap)

    suspend fun autoMatch(
        packs: List<IconPackInfo>,
        packageName: String,
        activity: String
    ): List<Match> = withContext(Dispatchers.IO) {
        packs.mapNotNull { pack ->
            val name = findDrawableFor(pack.packageName, packageName, activity) ?: return@mapNotNull null
            val bmp = loadDrawableBitmap(pack.packageName, name) ?: return@mapNotNull null
            Match(pack, name, bmp)
        }
    }

    /** Loads back/mask/upon layers declared by a pack so sampled icons can be re-composited. */
    suspend fun loadStyle(pack: String): ImageCompositor.Style? {
        val f = loadFilter(pack) ?: return null
        return ImageCompositor.Style(
            backs = f.iconBacks.mapNotNull { loadDrawableBitmap(pack, it) },
            mask = loadDrawableBitmap(pack, f.iconMask),
            upon = loadDrawableBitmap(pack, f.iconUpon),
            scale = f.scale
        )
    }

    companion object {
        /** "ComponentInfo{pkg/act}" -> "pkg/act" (activity expanded when given as ".Foo"). */
        fun normalizeComponent(raw: String): String? {
            val inner = raw.trim().removePrefix("ComponentInfo{").removeSuffix("}")
            val slash = inner.indexOf('/')
            if (slash <= 0) return null
            val pkg = inner.substring(0, slash)
            var act = inner.substring(slash + 1)
            if (act.startsWith(".")) act = pkg + act
            return "$pkg/$act"
        }
    }
}

fun Drawable.toBitmap(size: Int): Bitmap {
    if (this is BitmapDrawable && bitmap != null && bitmap.width == size && bitmap.height == size) {
        return bitmap
    }
    val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bmp)
    setBounds(0, 0, size, size)
    draw(canvas)
    return bmp
}
