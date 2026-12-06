package com.image2icon.domain

import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

class PackScannerTest {
    @Test
    fun listsAndRendersRealDrawablesButExcludesNumericInvalidEntries() {
        val context = InstrumentationRegistry.getInstrumentation().context
        val scanner = PackScanner(context)
        assertEquals(listOf("test_pack_icon"), scanner.listIcons(context.packageName))
        assertNotNull(scanner.render(context.packageName, "test_pack_icon", 64))
    }
}
