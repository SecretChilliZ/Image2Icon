package com.image2icon.domain.patcher

import android.content.Context
import com.image2icon.data.local.IconMappingEntity
import java.io.File
import java.io.FilterOutputStream
import java.io.OutputStream
import java.util.zip.CRC32
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

class TemplateApkPatcher(private val context: Context) {

    data class Result(val apk: File, val packageName: String, val slotted: List<IconMappingEntity>)

    /**
     * Clones assets/template_iconpack.apk into [output], mapping each entry to icon_slot_XXXX,
     * injecting appfilter.xml / drawable.xml and replacing slot PNGs.
     */
    fun patch(
        mappings: List<IconMappingEntity>,
        projectId: Long,
        output: File,
        onProgress: (Int, Int) -> Unit = { _, _ -> }
    ): Result {
        require(mappings.isNotEmpty()) { "Add at least one icon mapping before exporting" }
        require(mappings.size <= MAX_SLOTS) { "A pack supports at most $MAX_SLOTS icons (got ${mappings.size})" }

        val slotted = mappings.mapIndexed { i, m -> m.copy(slotName = slotName(i + 1)) }
        val pngBySlotPath = HashMap<String, ByteArray>() // slot file name -> PNG
        slotted.forEach { m ->
            val bytes = File(m.processedPngPath).readBytes()
            pngBySlotPath["${m.slotName}.png"] = bytes
        }
        val packageName = AxmlPackageNamePatcher.packageNameForSlotId(projectId)
        val appFilter = buildAppFilter(slotted).toByteArray(Charsets.UTF_8)
        val drawableXml = buildDrawableXml(slotted).toByteArray(Charsets.UTF_8)

        output.parentFile?.mkdirs()
        output.delete()
        val total = pngBySlotPath.size
        var done = 0
        val written = HashSet<String>()

        output.outputStream().buffered(1 shl 16).use { fileOut ->
            val counting = CountingOutputStream(fileOut)
            ZipOutputStream(counting).use { zip ->
                context.assets.open(TEMPLATE_ASSET).use { raw ->
                    ZipInputStream(raw).use { zin ->
                        var entry = zin.nextEntry
                        while (entry != null) {
                            val name = entry.name
                            if (!entry.isDirectory && !name.startsWith("META-INF/") &&
                                name != "assets/appfilter.xml" && name != "assets/drawable.xml"
                            ) {
                                val data = zin.readBytes()
                                when {
                                    name == "AndroidManifest.xml" -> writeDeflated(
                                        zip, name,
                                        AxmlPackageNamePatcher.patch(data, newName = packageName)
                                    )
                                    name == "resources.arsc" -> writeStored(zip, counting, name, data)
                                    name.endsWith(".png") -> {
                                        // aapt2 stores nodpi drawables as res/drawable-nodpi-v4/, so match by slot file name.
                                        val replacement = if (name.startsWith("res/drawable-nodpi")) {
                                            pngBySlotPath[name.substringAfterLast('/')]?.also {
                                                written += name.substringAfterLast('/')
                                            }
                                        } else null
                                        writeStored(zip, counting, name, replacement ?: data)
                                        if (replacement != null) onProgress(++done, total)
                                    }
                                    else -> writeDeflated(zip, name, data)
                                }
                                written += name
                            }
                            zin.closeEntry()
                            entry = zin.nextEntry
                        }
                    }
                }
                // Safety: every mapped slot must exist in the template.
                val missing = pngBySlotPath.keys - written
                check(missing.isEmpty()) { "Template is missing slots: ${missing.take(3)}" }
                writeDeflated(zip, "assets/appfilter.xml", appFilter)
                writeDeflated(zip, "assets/drawable.xml", drawableXml)
            }
        }
        return Result(output, packageName, slotted)
    }

    private fun writeDeflated(zip: ZipOutputStream, name: String, data: ByteArray) {
        val e = ZipEntry(name).apply { method = ZipEntry.DEFLATED }
        zip.putNextEntry(e)
        zip.write(data)
        zip.closeEntry()
    }

    /** STORED entry with exact size/CRC and extra padding so the data starts on a 4-byte boundary. */
    private fun writeStored(zip: ZipOutputStream, counting: CountingOutputStream, name: String, data: ByteArray) {
        val checksum = CRC32().apply { update(data) }
        val nameLen = name.toByteArray(Charsets.UTF_8).size
        val headerEnd = counting.count + LOCAL_HEADER_SIZE + nameLen
        val pad = ((4 - (headerEnd % 4)) % 4).toInt()
        val e = ZipEntry(name).apply {
            method = ZipEntry.STORED
            size = data.size.toLong()
            compressedSize = data.size.toLong()
            crc = checksum.value
            if (pad > 0) extra = ByteArray(pad)
        }
        zip.putNextEntry(e)
        zip.write(data)
        zip.closeEntry()
    }

    private class CountingOutputStream(out: OutputStream) : FilterOutputStream(out) {
        var count = 0L
            private set

        override fun write(b: Int) {
            out.write(b); count++
        }

        override fun write(b: ByteArray, off: Int, len: Int) {
            out.write(b, off, len); count += len
        }
    }

    companion object {
        const val TEMPLATE_ASSET = "template_iconpack.apk"
        const val MAX_SLOTS = 500
        private const val LOCAL_HEADER_SIZE = 30

        fun slotName(i: Int) = "icon_slot_%04d".format(i)

        private fun esc(s: String) = s.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("\"", "&quot;")

        fun buildAppFilter(mappings: List<IconMappingEntity>): String = buildString {
            append("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<resources>\n")
            append("    <scale factor=\"1.0\" />\n")
            mappings.forEach {
                append("    <item component=\"${esc(it.componentInfo)}\" drawable=\"${it.slotName}\" />\n")
            }
            append("</resources>\n")
        }

        fun buildDrawableXml(mappings: List<IconMappingEntity>): String = buildString {
            append("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<resources>\n")
            append("    <version>1</version>\n    <category title=\"All\" />\n")
            mappings.forEach { append("    <item drawable=\"${it.slotName}\" />\n") }
            append("</resources>\n")
        }
    }
}
