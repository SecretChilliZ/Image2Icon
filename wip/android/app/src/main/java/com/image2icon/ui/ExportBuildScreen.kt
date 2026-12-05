package com.image2icon.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ExportBuildScreen(vm: IconPackViewModel, onBack: () -> Unit) {
    val project by vm.selectedProject.collectAsState()
    val mappings by vm.mappings.collectAsState()
    val state by vm.export.collectAsState()

    Scaffold(topBar = {
        TopAppBar(
            title = { Text("Export icon pack") },
            navigationIcon = {
                IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            }
        )
    }) { padding ->
        Column(
            Modifier.padding(padding).fillMaxSize().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Text(project?.name ?: "No project selected", style = MaterialTheme.typography.titleLarge)
            Text("${mappings.size} icon(s) mapped. The pack is built from a template APK, signed on this device, and handed to the system installer.")
            Button(
                onClick = vm::buildAndInstall,
                enabled = project != null && mappings.isNotEmpty() && !state.running,
                modifier = Modifier.fillMaxWidth()
            ) { Text("Build, sign & install") }
            if (state.running) {
                CircularProgressIndicator()
                Text(state.progress)
            }
            state.message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
            if (state.needsInstallPermission) {
                OutlinedButton(onClick = vm::openInstallSettings) { Text("Open install permission settings") }
            }
        }
    }
}
