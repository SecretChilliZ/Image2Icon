package com.image2icon.domain.scanner

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ResolveInfo
import android.graphics.drawable.Drawable
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class InstalledApp(
    val packageName: String,
    val activityName: String,
    val componentInfo: String,
    val label: String,
    val icon: Drawable?
)

data class IconPackInfo(
    val packageName: String,
    val label: String,
    val icon: Drawable?
)

fun componentInfoOf(pkg: String, activity: String) = "ComponentInfo{$pkg/$activity}"

class InstalledAppScanner(private val context: Context) {

    private val pm: PackageManager get() = context.packageManager

    suspend fun scanLaunchableApps(): List<InstalledApp> = withContext(Dispatchers.IO) {
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        query(intent).mapNotNull { ri ->
            val ai = ri.activityInfo ?: return@mapNotNull null
            InstalledApp(
                packageName = ai.packageName,
                activityName = ai.name,
                componentInfo = componentInfoOf(ai.packageName, ai.name),
                label = ri.loadLabel(pm).toString(),
                icon = runCatching { ri.loadIcon(pm) }.getOrNull()
            )
        }.distinctBy { it.componentInfo }.sortedBy { it.label.lowercase() }
    }

    suspend fun scanIconPacks(): List<IconPackInfo> = withContext(Dispatchers.IO) {
        val found = LinkedHashMap<String, IconPackInfo>()
        for (action in THEME_ACTIONS) {
            for (ri in query(Intent(action))) {
                val ai = ri.activityInfo ?: continue
                if (ai.packageName == context.packageName) continue
                found.getOrPut(ai.packageName) {
                    val appInfo = ai.applicationInfo
                    IconPackInfo(
                        packageName = ai.packageName,
                        label = runCatching { appInfo?.loadLabel(pm)?.toString() }.getOrNull()
                            ?: ai.packageName,
                        icon = runCatching { appInfo?.loadIcon(pm) }.getOrNull()
                    )
                }
            }
        }
        found.values.sortedBy { it.label.lowercase() }
    }

    private fun query(intent: Intent): List<ResolveInfo> =
        if (Build.VERSION.SDK_INT >= 33) {
            pm.queryIntentActivities(intent, PackageManager.ResolveInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            pm.queryIntentActivities(intent, 0)
        }

    companion object {
        val THEME_ACTIONS = listOf(
            "org.adw.launcher.THEMES",
            "com.novalauncher.THEME",
            "com.teslacoilsw.launcher.THEME",
            "com.anddoes.launcher.THEME"
        )
    }
}
