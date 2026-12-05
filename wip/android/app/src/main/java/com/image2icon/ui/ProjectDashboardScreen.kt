package com.image2icon.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.unit.dp
import com.image2icon.data.local.PackProjectEntity
import com.image2icon.domain.imaging.ImageCompositor
import com.image2icon.domain.imaging.MaskShape

private val BACKGROUND_CHOICES = listOf(
    0x00000000 to "None",
    0xFFFFFFFF.toInt() to "White",
    0xFF212121.toInt() to "Black",
    0xFF3D5AFE.toInt() to "Indigo",
    0xFFFF4081.toInt() to "Pink",
    0xFF00BFA5.toInt() to "Teal"
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjectDashboardScreen(vm: IconPackViewModel, onOpenProject: () -> Unit) {
    val projects by vm.projects.collectAsState()
    val selected by vm.selectedProject.collectAsState()
    var showCreate by remember { mutableStateOf(false) }

    Scaffold(
        topBar = { TopAppBar(title = { Text("Image2Icon Projects") }) },
        floatingActionButton = {
            FloatingActionButton(onClick = { showCreate = true }) { Text("+") }
        }
    ) { padding ->
        Column(Modifier.padding(padding).fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (projects.isEmpty()) {
                Text("No projects yet. Tap + to create an icon pack project.")
            }
            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(projects, key = { it.id }) { p ->
                    val isSel = p.id == selected?.id
                    Card(
                        Modifier.fillMaxWidth().clickable { vm.selectProject(p.id) },
                        border = if (isSel) BorderStroke(2.dp, MaterialTheme.colorScheme.primary) else null,
                        colors = CardDefaults.cardColors()
                    ) {
                        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(p.name, style = MaterialTheme.typography.titleMedium)
                                Text("Mask: ${MaskShape.valueOf(p.maskShape).label}", style = MaterialTheme.typography.bodySmall)
                            }
                            IconButton(onClick = { vm.deleteProject(p.id) }) {
                                Icon(Icons.Default.Delete, contentDescription = "Delete project")
                            }
                        }
                    }
                }
            }
            selected?.let { StyleEditor(vm, it) }
            Button(
                onClick = onOpenProject,
                enabled = selected != null,
                modifier = Modifier.fillMaxWidth()
            ) { Text("Open project") }
        }
    }

    if (showCreate) {
        var name by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showCreate = false },
            title = { Text("New icon pack") },
            text = {
                OutlinedTextField(name, { name = it }, label = { Text("Name") }, singleLine = true)
            },
            confirmButton = {
                TextButton(onClick = { vm.createProject(name); showCreate = false }) { Text("Create") }
            },
            dismissButton = { TextButton(onClick = { showCreate = false }) { Text("Cancel") } }
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun StyleEditor(vm: IconPackViewModel, project: PackProjectEntity) {
    val shape = MaskShape.valueOf(project.maskShape)
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Global style for ${project.name}", style = MaterialTheme.typography.titleSmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MaskShape.values().forEach { s ->
                FilterChip(
                    selected = s == shape,
                    onClick = { vm.updateStyle(s, project.backgroundColor) },
                    label = { Text(s.label) }
                )
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            BACKGROUND_CHOICES.forEach { (color, _) ->
                val sel = color == project.backgroundColor
                Box(
                    Modifier.size(32.dp).clip(CircleShape)
                        .background(if (color == 0) Color.LightGray else Color(color))
                        .clickable { vm.updateStyle(shape, color) },
                    contentAlignment = Alignment.Center
                ) { if (sel) Text("✓", color = if (color == 0xFFFFFFFF.toInt() || color == 0) Color.Black else Color.White) }
            }
        }
        val preview = remember(project.maskShape, project.backgroundColor) {
            val sample = android.graphics.Bitmap.createBitmap(
                ImageCompositor.ICON_SIZE, ImageCompositor.ICON_SIZE, android.graphics.Bitmap.Config.ARGB_8888
            ).apply { eraseColor(0xFFFF9800.toInt()) }
            ImageCompositor.compose(sample, vm.styleOf(project))
        }
        Image(preview.asImageBitmap(), contentDescription = "Style preview", modifier = Modifier.size(72.dp))
    }
}
