package com.image2icon.domain

import android.content.Context
import androidx.test.platform.app.InstrumentationRegistry
import com.image2icon.data.Appearance
import com.image2icon.data.Settings
import com.image2icon.data.ThemeSettings
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test

class SettingsTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    @Before
    @After
    fun clearPreferences() {
        prefs.edit().clear().commit()
    }

    @Test
    fun migratesLegacyMaterialSettingUntilNewPreferenceIsSaved() {
        prefs.edit().putString("theme", "MATERIAL").commit()
        val settings = Settings(context)
        assertEquals(ThemeSettings(Appearance.SYSTEM, true), settings.theme)
        settings.theme = ThemeSettings(Appearance.AMOLED, false)
        assertEquals(ThemeSettings(Appearance.AMOLED, false), Settings(context).theme)
    }

    @Test
    fun savesAppearanceAndMaterialYouIndependently() {
        val settings = Settings(context)
        for (appearance in Appearance.entries) {
            for (materialYou in listOf(false, true)) {
                val expected = ThemeSettings(appearance, materialYou)
                settings.theme = expected
                assertEquals(expected, Settings(context).theme)
            }
        }
    }
}
