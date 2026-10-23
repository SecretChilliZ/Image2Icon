package com.image2icon.domain.shortcut

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.BitmapFactory
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import com.image2icon.data.local.IconMappingEntity

/** Mode B: pins a launcher shortcut for the app using the mapped icon. */
class ShortcutApplier(private val context: Context) {

    fun isSupported(): Boolean = ShortcutManagerCompat.isRequestPinShortcutSupported(context)

    fun apply(mapping: IconMappingEntity, label: String): Boolean {
        if (!isSupported()) return false
        val bitmap = BitmapFactory.decodeFile(mapping.processedPngPath) ?: return false
        val launch = Intent(Intent.ACTION_MAIN)
            .addCategory(Intent.CATEGORY_LAUNCHER)
            .setComponent(ComponentName(mapping.targetPackage, mapping.targetActivity))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val info = ShortcutInfoCompat.Builder(context, "i2i_${mapping.projectId}_${mapping.componentInfo.hashCode()}")
            .setShortLabel(label)
            .setIcon(IconCompat.createWithBitmap(bitmap))
            .setIntent(launch)
            .build()
        return ShortcutManagerCompat.requestPinShortcut(context, info, null)
    }
}
