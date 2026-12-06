package com.image2icon.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.image2icon.data.Appearance

@Composable
fun SettingsScreen(vm: IconViewModel) {
    val theme by vm.theme.collectAsStateWithLifecycle()
    val icons by vm.icons.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Settings", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
            Column(Modifier.padding(16.dp)) {
                Text("Appearance", style = MaterialTheme.typography.titleMedium)
                ThemeRow("System", "Follow the device light / dark setting", theme.appearance == Appearance.SYSTEM) {
                    vm.setAppearance(Appearance.SYSTEM)
                }
                ThemeRow("Light", "Always use a light background", theme.appearance == Appearance.LIGHT) {
                    vm.setAppearance(Appearance.LIGHT)
                }
                ThemeRow("Dark", "Always use a dark background", theme.appearance == Appearance.DARK) {
                    vm.setAppearance(Appearance.DARK)
                }
                ThemeRow("AMOLED black", "Pure black surfaces", theme.appearance == Appearance.AMOLED) {
                    vm.setAppearance(Appearance.AMOLED)
                }
                Row(
                    Modifier.fillMaxWidth().clickable { vm.setMaterialYou(!theme.materialYou) }.padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(Modifier.weight(1f)) {
                        Text("Material You")
                        Text("Wallpaper colours on Android 12+", style = MaterialTheme.typography.bodySmall)
                    }
                    Switch(theme.materialYou, onCheckedChange = vm::setMaterialYou)
                }
            }
        }
        Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("About", style = MaterialTheme.typography.titleMedium)
                val tagCount = icons.flatMap { it.tags }.distinct().size
                Text("${icons.size} icons · ${icons.map { it.category }.distinct().size} categories · $tagCount tags")
                Text(
                    "Agents can add icons with tags: adb shell am start -n com.image2icon/.MainActivity " +
                        "-a com.image2icon.action.IMPORT -t image/png -d <content-uri> --es com.image2icon.TAGS \"camera,photo\".",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun ThemeRow(title: String, sub: String, selected: Boolean, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick), verticalAlignment = Alignment.CenterVertically) {
        RadioButton(selected, onClick)
        Column {
            Text(title)
            Text(sub, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
