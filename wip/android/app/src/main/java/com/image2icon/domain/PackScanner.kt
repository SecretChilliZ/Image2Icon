package com.image2icon.domain

import android.content.Context
import android.content.Intent
import android.content.res.Resources
import android.graphics.Bitmap
import android.graphics.Canvas
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory

data class PackInfo(val packageName: String, val label: String)

/** Reads other installed icon packs (the Delta / Whicons convention: assets/drawable.xml + appfilter.xml). */
class PackScanner(private val context: Context) {
    private val pm = context.packageManager

    fun findPacks(): List<PackInfo> {
        val found = LinkedHashMap<String, PackInfo>()
        for (action in ACTIONS) {
            val list = runCatching { pm.queryIntentActivities(Intent(action), 0) }.getOrDefault(emptyList())
            for (ri in list) {
                val pkg = ri.activityInfo?.packageName ?: continue
                if (pkg == context.packageName || pkg in found) continue
                val label = runCatching { ri.loadLabel(pm).toString() }.getOrDefault(pkg)
                found[pkg] = PackInfo(pkg, label.ifBlank { pkg })
            }
        }
        return found.values.sortedBy { it.label.lowercase() }
    }

    private fun resources(pkg: String): Resources? =
        runCatching { pm.getResourcesForApplication(pkg) }.getOrNull()

    /** Distinct drawable names the pack advertises, sorted. */
    fun listIcons(pkg: String): List<String> {
        val res = resources(pkg) ?: return emptyList()
        val names = LinkedHashSet<String>()
        for (asset in listOf("drawable.xml", "appfilter.xml")) {
            runCatching {
                res.assets.open(asset).use { s ->
                    val p = XmlPullParserFactory.newInstance().newPullParser()
                    p.setInput(s, "UTF-8")
                    collect(p, names)
                }
            }
        }
        for (xml in listOf("drawable", "appfilter")) {
            val id = res.getIdentifier(xml, "xml", pkg)
            if (id != 0) runCatching {
                val p = res.getXml(id)
                try { collect(p, names) } finally { p.close() }
            }
        }
        return names.filter { it.isNotBlank() && resolve(res, pkg, it) != 0 }.sorted()
    }

    private fun collect(p: XmlPullParser, out: MutableSet<String>) {
        var ev = p.eventType
        while (ev != XmlPullParser.END_DOCUMENT) {
            if (ev == XmlPullParser.START_TAG && p.name == "item") {
                p.getAttributeValue(null, "drawable")?.trim()?.takeIf { it.isNotEmpty() }?.let { out += it }
            }
            ev = p.next()
        }
    }

    private fun resolve(res: Resources, pkg: String, name: String): Int =
        res.getIdentifier("$pkg:drawable/$name", null, null).takeIf { it != 0 }
            ?: res.getIdentifier("$pkg:mipmap/$name", null, null)

    fun render(pkg: String, name: String, size: Int): Bitmap? {
        val res = resources(pkg) ?: return null
        val id = resolve(res, pkg, name)
        if (id == 0) return null
        return runCatching {
            val d = res.getDrawable(id, null) ?: return null
            val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
            d.setBounds(0, 0, size, size)
            d.draw(Canvas(bmp))
            bmp
        }.getOrNull()
    }

    companion object {
        val ACTIONS = listOf(
            "org.adw.launcher.THEMES",
            "com.novalauncher.THEME",
            "com.teslacoilsw.launcher.THEME",
            "com.anddoes.launcher.THEME",
            "org.adw.launcher.icons.ACTION_PICK_ICON",
            "com.fede.launcher.THEME_ICONPACK",
            "com.gau.go.launcherex.theme"
        )
    }
}
