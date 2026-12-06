package com.image2icon.ui

import android.os.Build
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.image2icon.data.Appearance
import com.image2icon.data.ThemeSettings

private val MonoLight = lightColorScheme(
    primary = Color(0xFF111111), onPrimary = Color.White,
    primaryContainer = Color(0xFFE8E8E8), onPrimaryContainer = Color(0xFF111111),
    secondary = Color(0xFF444444), onSecondary = Color.White,
    secondaryContainer = Color(0xFFEDEDED), onSecondaryContainer = Color(0xFF111111),
    tertiary = Color(0xFF444444), onTertiary = Color.White,
    background = Color.White, onBackground = Color(0xFF111111),
    surface = Color.White, onSurface = Color(0xFF111111),
    surfaceVariant = Color(0xFFF1F1F1), onSurfaceVariant = Color(0xFF555555),
    surfaceContainer = Color(0xFFF6F6F6), surfaceContainerHigh = Color(0xFFEFEFEF),
    surfaceContainerHighest = Color(0xFFE8E8E8), surfaceContainerLow = Color(0xFFF9F9F9),
    outline = Color(0xFF8A8A8A), outlineVariant = Color(0xFFD6D6D6),
    error = Color(0xFF111111), onError = Color.White
)

private val MonoDark = darkColorScheme(
    primary = Color(0xFFF2F2F2), onPrimary = Color(0xFF0A0A0A),
    primaryContainer = Color(0xFF2A2A2A), onPrimaryContainer = Color(0xFFF2F2F2),
    secondary = Color(0xFFBBBBBB), onSecondary = Color(0xFF0A0A0A),
    secondaryContainer = Color(0xFF242424), onSecondaryContainer = Color(0xFFF2F2F2),
    tertiary = Color(0xFFBBBBBB), onTertiary = Color(0xFF0A0A0A),
    background = Color(0xFF0A0A0A), onBackground = Color(0xFFF2F2F2),
    surface = Color(0xFF0A0A0A), onSurface = Color(0xFFF2F2F2),
    surfaceVariant = Color(0xFF1C1C1C), onSurfaceVariant = Color(0xFFAAAAAA),
    surfaceContainer = Color(0xFF141414), surfaceContainerHigh = Color(0xFF1C1C1C),
    surfaceContainerHighest = Color(0xFF242424), surfaceContainerLow = Color(0xFF101010),
    outline = Color(0xFF777777), outlineVariant = Color(0xFF333333),
    error = Color(0xFFF2F2F2), onError = Color(0xFF0A0A0A)
)

private val PackShapes = Shapes(
    small = RoundedCornerShape(12.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(24.dp)
)

@Composable
fun Image2IconTheme(settings: ThemeSettings, content: @Composable () -> Unit) {
    val systemDark = isSystemInDarkTheme()
    val dark = when (settings.appearance) {
        Appearance.SYSTEM -> systemDark
        Appearance.LIGHT -> false
        Appearance.DARK, Appearance.AMOLED -> true
    }
    val context = LocalContext.current
    val base: ColorScheme = when {
        settings.materialYou && Build.VERSION.SDK_INT >= 31 ->
            if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        settings.materialYou -> if (dark) darkColorScheme() else lightColorScheme()
        dark -> MonoDark
        else -> MonoLight
    }
    val scheme = if (settings.appearance == Appearance.AMOLED) base.copy(
        background = Color.Black, surface = Color.Black, surfaceDim = Color.Black,
        surfaceContainerLowest = Color.Black, surfaceContainerLow = Color.Black,
        surfaceContainer = Color.Black, surfaceContainerHigh = Color.Black,
        surfaceContainerHighest = Color.Black
    ) else base
    SideEffect {
        (context as? ComponentActivity)?.let { activity ->
            val transparent = android.graphics.Color.TRANSPARENT
            val style = if (dark) SystemBarStyle.dark(transparent) else SystemBarStyle.light(transparent, transparent)
            activity.enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
        }
    }
    MaterialTheme(colorScheme = scheme, shapes = PackShapes, content = content)
}
