package com.image2icon.domain.patcher

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Replaces a fixed-length string inside the string pool of a binary AndroidManifest.xml (AXML).
 * Only same-length replacements are supported, so no offsets/chunk sizes ever change.
 */
object AxmlPackageNamePatcher {
    const val PLACEHOLDER_PACKAGE = "com.image2icon.pack.slot0000"
    private const val RES_XML_TYPE = 0x0003
    private const val RES_STRING_POOL_TYPE = 0x0001
    private const val UTF8_FLAG = 0x100

    fun packageNameForSlotId(id: Long): String =
        "com.image2icon.pack.slot%04d".format((id % 10000).toInt())

    fun patch(
        manifest: ByteArray,
        oldName: String = PLACEHOLDER_PACKAGE,
        newName: String
    ): ByteArray {
        require(oldName.length == newName.length) { "Package names must have equal length" }
        require(newName.all { it.code in 0x21..0x7e }) { "Package name must be printable ASCII" }
        val out = manifest.copyOf()
        val buf = ByteBuffer.wrap(out).order(ByteOrder.LITTLE_ENDIAN)
        require(buf.limit() >= 8 && (buf.getShort(0).toInt() and 0xffff) == RES_XML_TYPE) { "Not a binary XML file" }
        val headerSize = buf.getShort(2).toInt() and 0xffff
        val poolStart = headerSize
        require((buf.getShort(poolStart).toInt() and 0xffff) == RES_STRING_POOL_TYPE) { "String pool missing" }

        val poolHeaderSize = buf.getShort(poolStart + 2).toInt() and 0xffff
        val stringCount = buf.getInt(poolStart + 8)
        val flags = buf.getInt(poolStart + 16)
        val stringsStart = buf.getInt(poolStart + 20)
        val isUtf8 = flags and UTF8_FLAG != 0
        val offsetsBase = poolStart + poolHeaderSize
        val dataBase = poolStart + stringsStart

        var replaced = 0
        for (i in 0 until stringCount) {
            val strOff = buf.getInt(offsetsBase + i * 4)
            var pos = dataBase + strOff
            if (isUtf8) {
                pos += if (readU8(out, pos) and 0x80 != 0) 2 else 1 // UTF-16 length
                var bytePos = pos
                val byteLen = if (readU8(out, bytePos) and 0x80 != 0) {
                    val l = ((readU8(out, bytePos) and 0x7f) shl 8) or readU8(out, bytePos + 1)
                    bytePos += 2
                    l
                } else {
                    val l = readU8(out, bytePos)
                    bytePos += 1
                    l
                }
                if (byteLen == oldName.length &&
                    oldName.indices.all { out[bytePos + it] == oldName[it].code.toByte() }
                ) {
                    newName.forEachIndexed { k, c -> out[bytePos + k] = c.code.toByte() }
                    replaced++
                }
            } else {
                var len = buf.getShort(pos).toInt() and 0xffff
                pos += 2
                if (len and 0x8000 != 0) {
                    len = ((len and 0x7fff) shl 16) or (buf.getShort(pos).toInt() and 0xffff)
                    pos += 2
                }
                if (len == oldName.length &&
                    oldName.indices.all { (buf.getShort(pos + it * 2).toInt() and 0xffff) == oldName[it].code }
                ) {
                    newName.forEachIndexed { k, c -> buf.putShort(pos + k * 2, c.code.toShort()) }
                    replaced++
                }
            }
        }
        check(replaced > 0) { "Placeholder package '$oldName' not found in manifest string pool" }
        return out
    }

    private fun readU8(a: ByteArray, i: Int) = a[i].toInt() and 0xff
}
