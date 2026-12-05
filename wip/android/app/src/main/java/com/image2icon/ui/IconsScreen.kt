package com.image2icon.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.image2icon.data.IconEntry
import com.image2icon.domain.ExportFormat

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun IconsScreen(vm: IconViewModel) {
    val icons by vm.icons.collectAsStateWithLifecycle()
    var query by rememberSaveable { mutableStateOf("") }
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var selected by remember { mutableStateOf(setOf<String>()) }
    var detail by remember { mutableStateOf<String?>(null) }
    var showExport by remember { mutableStateOf(false) }
    var showTag by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }

    val categories = icons.groupingBy { it.category }.eachCount().toSortedMap(compareBy<String> { it.lowercase() })
    val activeCategory = category?.takeIf { it in categories }
    val shown = icons.filter { (activeCategory == null || it.category == activeCategory) && it.matches(query) }
        .sortedByDescending { it.createdAt }
    val exportIds = if (selected.isNotEmpty()) selected else shown.map { it.id }.toSet()

    Column(Modifier.fillMaxSize()) {
        if (selected.isEmpty()) {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
                Text("Image2Icon", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                Text(
                    "${icons.size} icons in one pack",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            PillField(
                query, { query = it }, "Search by name, tag or pack",
                Modifier.fillMaxWidth().padding(horizontal = 16.dp),
                leading = { Icon(Icons.Default.Search, null) },
                trailing = {
                    if (query.isNotEmpty()) IconButton({ query = "" }) { Icon(Icons.Default.Close, "Clear") }
                }
            )
            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                item { FilterChip(activeCategory == null, { category = null }, { Text("All") }) }
                items(categories.entries.toList()) { (name, n) ->
                    FilterChip(activeCategory == name, { category = name }, { Text("$name · $n") })
                }
            }
        } else {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton({ selected = emptySet() }) { Icon(Icons.Default.Close, "Cancel selection") }
                Text("${selected.size} selected", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                TextButton({ selected = shown.map { it.id }.toSet() }) { Text("All") }
                IconButton({ showTag = true }) { Icon(Icons.Default.Edit, "Add tags") }
                IconButton({ showExport = true }) { Icon(Icons.Default.Share, "Export") }
                IconButton({ confirmDelete = true }) { Icon(Icons.Default.Delete, "Delete") }
            }
        }

        if (shown.isEmpty()) {
            Box(Modifier.fillMaxSize().padding(32.dp), Alignment.Center) {
                Text(
                    if (icons.isEmpty()) "Your pack is empty.\nOpen Import to add PNG, ICO or SVG files, or sample icons from another icon pack."
                    else "No icons match.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodyLarge
                )
            }
        } else {
            LazyVerticalGrid(
                GridCells.Adaptive(84.dp),
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(shown, key = { it.id }) { icon ->
                    IconTile(
                        icon.name,
                        icon.id in selected,
                        onClick = {
                            if (selected.isNotEmpty()) selected = selected.toggle(icon.id) else detail = icon.id
                        },
                        onLongClick = { selected = selected.toggle(icon.id) }
                    ) { StoreThumb(vm.store, icon.id, Modifier.fillMaxSize()) }
                }
            }
        }
    }

    detail?.let { id ->
        val entry = icons.firstOrNull { it.id == id }
        if (entry != null) {
            DetailDialog(
                vm, entry,
                onDismiss = { detail = null },
                onExport = { selected = setOf(id); detail = null; showExport = true }
            )
        }
    }
    if (showExport) ExportDialog(
        count = exportIds.size,
        onDismiss = { showExport = false },
        onExport = { formats, sizes, uri -> vm.export(exportIds, formats, sizes, uri); showExport = false; selected = emptySet() }
    )
    if (showTag) TagDialog(
        onDismiss = { showTag = false },
        onApply = { vm.addTags(selected, it); showTag = false; selected = emptySet() }
    )
    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text("Delete ${selected.size} icon${if (selected.size == 1) "" else "s"}?") },
        text = { Text("They are removed from the pack permanently.") },
        confirmButton = {
            TextButton({ vm.delete(selected); selected = emptySet(); confirmDelete = false }) { Text("Delete") }
        },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Cancel") } }
    )
}

private fun Set<String>.toggle(id: String) = if (id in this) this - id else this + id

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DetailDialog(vm: IconViewModel, entry: IconEntry, onDismiss: () -> Unit, onExport: () -> Unit) {
    var name by remember(entry.id) { mutableStateOf(entry.name) }
    var tags by remember(entry.id) { mutableStateOf(entry.tags.joinToString(", ")) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Icon details") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.fillMaxWidth(), Alignment.Center) {
                    StoreThumb(vm.store, entry.id, Modifier.size(128.dp))
                }
                PillField(name, { name = it }, "Name", Modifier.fillMaxWidth())
                PillField(tags, { tags = it }, "Tags, comma separated", Modifier.fillMaxWidth(), singleLine = false)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    AssistChip({}, { Text(entry.category) })
                    if (entry.hasSvg) AssistChip({}, { Text("SVG source") })
                }
            }
        },
        confirmButton = {
            Button({ vm.update(entry.id, name, listOf(tags)); onDismiss() }) { Text("Save") }
        },
        dismissButton = {
            Row {
                TextButton(onExport) { Text("Export") }
                TextButton({ vm.delete(setOf(entry.id)); onDismiss() }) { Text("Delete") }
            }
        }
    )
}

@Composable
private fun TagDialog(onDismiss: () -> Unit, onApply: (List<String>) -> Unit) {
    var text by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Add tags") },
        text = { PillField(text, { text = it }, "e.g. camera, photo, social", Modifier.fillMaxWidth()) },
        confirmButton = { Button({ onApply(listOf(text)) }, enabled = text.isNotBlank()) { Text("Add") } },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } }
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ExportDialog(count: Int, onDismiss: () -> Unit, onExport: (Set<ExportFormat>, List<Int>, android.net.Uri) -> Unit) {
    var formats by remember { mutableStateOf(setOf(ExportFormat.PNG)) }
    var sizes by remember { mutableStateOf(setOf(192, 512)) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri != null) onExport(formats, sizes.sorted(), uri)
    }
    val rasterNeeded = formats.any { it == ExportFormat.PNG || it == ExportFormat.WEBP }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Export $count icon${if (count == 1) "" else "s"}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Formats", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ExportFormat.values().forEach { f ->
                        FilterChip(f in formats, { formats = if (f in formats) formats - f else formats + f }, { Text(f.label) })
                    }
                }
                if (rasterNeeded) {
                    Text("Sizes (px)", style = MaterialTheme.typography.labelLarge)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf(48, 96, 144, 192, 256, 512, 1024).forEach { s ->
                            FilterChip(s in sizes, { sizes = if (s in sizes) sizes - s else sizes + s }, { Text("$s") })
                        }
                    }
                    Text(
                        "Sizes above 512 are sharp only for icons imported from SVG.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Text(
                    "Saved as a .zip with one folder per format.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        },
        confirmButton = {
            Button(
                { launcher.launch("image2icon-export.zip") },
                enabled = formats.isNotEmpty() && (!rasterNeeded || sizes.isNotEmpty())
            ) { Text("Export") }
        },
        dismissButton = { TextButton(onDismiss) { Text("Cancel") } }
    )
}
