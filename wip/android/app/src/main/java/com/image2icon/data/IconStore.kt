package com.image2icon.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/** One icon in the single pack. [category] is "Created" or the name of the pack it was imported from. */
data class IconEntry(
    val id: String,
    val name: String,
    val tags: List<String>,
    val category: String,
    val hasSvg: Boolean,
    val createdAt: Long
) {
    fun matches(query: String): Boolean {
        val q = query.trim().lowercase()
        if (q.isEmpty()) return true
        return q.split(' ', ',').filter { it.isNotEmpty() }.all { term ->
            name.lowercase().contains(term) || category.lowercase().contains(term) ||
                tags.any { it.contains(term) }
        }
    }
}

/**
 * The whole app is one icon pack: every icon lives in this store as a 512px PNG master (plus the original SVG
 * when one was imported) and a JSON index of names, tags and categories.
 */
class IconStore(context: Context) {
    private val root = File(context.filesDir, "pack").apply { mkdirs() }
    private val index = File(root, "index.json")
    private val state = MutableStateFlow<List<IconEntry>>(emptyList())
    val icons: StateFlow<List<IconEntry>> get() = state

    init {
        state.value = load()
    }

    fun pngFile(id: String) = File(root, "$id.png")
    fun svgFile(id: String) = File(root, "$id.svg")

    fun loadBitmap(id: String): Bitmap? = BitmapFactory.decodeFile(pngFile(id).absolutePath)

    @Synchronized
    fun add(
        name: String,
        tags: List<String>,
        category: String,
        master: Bitmap,
        svg: String? = null
    ): IconEntry {
        val id = UUID.randomUUID().toString().replace("-", "").take(16)
        pngFile(id).outputStream().use { master.compress(Bitmap.CompressFormat.PNG, 100, it) }
        if (svg != null) svgFile(id).writeText(svg)
        val entry = IconEntry(id, name, normalizeTags(tags), category, svg != null, System.currentTimeMillis())
        state.value = state.value + entry
        save()
        return entry
    }

    @Synchronized
    fun update(id: String, name: String, tags: List<String>) {
        state.value = state.value.map {
            if (it.id == id) it.copy(name = name.trim().ifEmpty { it.name }, tags = normalizeTags(tags)) else it
        }
        save()
    }

    @Synchronized
    fun addTags(ids: Set<String>, tags: List<String>) {
        val extra = normalizeTags(tags)
        state.value = state.value.map {
            if (it.id in ids) it.copy(tags = normalizeTags(it.tags + extra)) else it
        }
        save()
    }

    @Synchronized
    fun delete(ids: Set<String>) {
        ids.forEach { pngFile(it).delete(); svgFile(it).delete() }
        state.value = state.value.filterNot { it.id in ids }
        save()
    }

    private fun save() {
        val arr = JSONArray()
        state.value.forEach {
            arr.put(
                JSONObject()
                    .put("id", it.id).put("name", it.name).put("category", it.category)
                    .put("svg", it.hasSvg).put("created", it.createdAt)
                    .put("tags", JSONArray(it.tags))
            )
        }
        val tmp = File(root, "index.json.tmp")
        tmp.writeText(arr.toString())
        tmp.renameTo(index)
    }

    private fun load(): List<IconEntry> = runCatching {
        if (!index.exists()) return emptyList()
        val arr = JSONArray(index.readText())
        (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            val t = o.optJSONArray("tags")
            IconEntry(
                o.getString("id"), o.getString("name"),
                (0 until (t?.length() ?: 0)).map { t!!.getString(it) },
                o.optString("category", CREATED), o.optBoolean("svg"), o.optLong("created")
            )
        }.filter { pngFile(it.id).exists() }
    }.getOrDefault(emptyList())

    companion object {
        const val CREATED = "Created"

        fun normalizeTags(raw: List<String>): List<String> =
            raw.flatMap { it.split(',', ';', '\n') }
                .map { it.trim().lowercase().replace(Regex("\\s+"), "-").trim('-', '#') }
                .filter { it.isNotEmpty() }.distinct()
    }
}
