package com.image2icon.data

import android.content.Context

enum class Appearance { SYSTEM, LIGHT, DARK, AMOLED }

data class ThemeSettings(val appearance: Appearance = Appearance.SYSTEM, val materialYou: Boolean = false)

class Settings(context: Context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var theme: ThemeSettings
        get() = ThemeSettings(
            appearance = Appearance.entries.firstOrNull { it.name == prefs.getString("appearance", null) }
                ?: Appearance.SYSTEM,
            materialYou = if (prefs.contains("material_you")) prefs.getBoolean("material_you", false)
                else prefs.getString("theme", null) == "MATERIAL"
        )
        set(value) {
            prefs.edit().putString("appearance", value.appearance.name)
                .putBoolean("material_you", value.materialYou).apply()
        }
}
