package com.image2icon.data

import android.content.Context

enum class ThemeMode { MONOCHROME, MATERIAL }

class Settings(context: Context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var theme: ThemeMode
        get() = runCatching { ThemeMode.valueOf(prefs.getString("theme", null) ?: "") }
            .getOrDefault(ThemeMode.MONOCHROME)
        set(v) = prefs.edit().putString("theme", v.name).apply()
}
