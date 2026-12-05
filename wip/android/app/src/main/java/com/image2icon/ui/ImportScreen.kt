package com.image2icon.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.image2icon.domain.PackInfo

private val UPLOAD_TYPES = arrayOf(
    "image/png", "image/svg+xml", "image/x-icon", "image/vnd.microsoft.icon",
    "image/jpeg", "image/webp", "application/octet-stream"
)

@Composable
fun ImportScreen(vm: IconViewModel) {
    val packs by vm.packs.collectAsStateWithLifecycle()
    val loading by vm.packsLoading.collectAsStateWithLifecycle()
    var tags by rememberSaveable { mutableStateOf("") }
    var suggest by rememberSaveable { mutableStateOf(true) }
    var openPack by remember { mutableStateOf<PackInfo?>(null) }
    LaunchedEffect(Unit) { vm.refreshPacks() }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        vm.importUris(uris, listOf(tags), suggest)
    }

    openPack?.let { pack ->
        PackPickerScreen(vm, pack, onClose = { openPack = null })
        return
    }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Text("Import", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("Upload files", style = MaterialTheme.typography.titleMedium)
                    Text(
                        "PNG, ICO and SVG are kept as-is and squared on their subject. New icons join the pack as \"Created\".",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    PillField(tags, { tags = it }, "Tags for these files (optional)", Modifier.fillMaxWidth())
                    Row(Modifier.clickable { suggest = !suggest }, verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(suggest, { suggest = it })
                        Text("Also suggest tags from file names")
                    }
                    Button({ picker.launch(UPLOAD_TYPES) }, Modifier.fillMaxWidth()) {
                        Icon(Icons.Default.Add, null)
                        Text("  Choose files")
                    }
                }
            }
        }
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("From installed icon packs", style = MaterialTheme.typography.titleMedium)
                    Text(
                        "Icons are filed under the pack's name.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                IconButton({ vm.refreshPacks() }) { Icon(Icons.Default.Refresh, "Rescan") }
            }
        }
        if (loading) item { CircularProgressIndicator(Modifier.padding(8.dp).size(28.dp)) }
        if (!loading && packs.isEmpty()) item {
            Text(
                "No other icon packs found. Install one (Delta, Whicons, Flight…) and rescan.",
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        items(packs, key = { it.packageName }) { pack ->
            Card(
                Modifier.fillMaxWidth().clickable { openPack = pack },
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)
            ) {
                Column(Modifier.padding(16.dp)) {
                    Text(pack.label, style = MaterialTheme.typography.titleSmall)
                    Text(
                        pack.packageName,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
    }
}

@Composable
private fun PackPickerScreen(vm: IconViewModel, pack: PackInfo, onClose: () -> Unit) {
    val names by produceState<List<String>?>(null, pack.packageName) { value = vm.packIcons(pack.packageName) }
    var query by rememberSaveable { mutableStateOf("") }
    var tags by rememberSaveable { mutableStateOf("") }
    var selected by remember { mutableStateOf(setOf<String>()) }
    val shown = names?.filter { query.isBlank() || it.contains(query.trim(), ignoreCase = true) }.orEmpty()

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClose) { Icon(Icons.Default.Close, "Back") }
            Column(Modifier.weight(1f)) {
                Text(pack.label, style = MaterialTheme.typography.titleMedium)
                Text(
                    names?.let { "${it.size} icons · ${selected.size} selected" } ?: "Reading pack…",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            TextButton({ selected = if (selected.containsAll(shown)) selected - shown.toSet() else selected + shown }) {
                Text(if (shown.isNotEmpty() && selected.containsAll(shown)) "None" else "All shown")
            }
        }
        PillField(
            query, { query = it }, "Filter icons",
            Modifier.fillMaxWidth().padding(horizontal = 16.dp),
            leading = { Icon(Icons.Default.Search, null) }
        )
        if (names == null) {
            Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }
        } else if (names!!.isEmpty()) {
            Box(Modifier.fillMaxSize().padding(32.dp), Alignment.Center) {
                Text("This pack does not list its icons in a readable drawable.xml / appfilter.xml.")
            }
        } else {
            LazyVerticalGrid(
                GridCells.Adaptive(76.dp),
                Modifier.weight(1f),
                contentPadding = PaddingValues(16.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(shown, key = { it }) { n ->
                    IconTile(n, n in selected, onClick = { selected = if (n in selected) selected - n else selected + n }) {
                        PackThumb(vm.scanner, pack.packageName, n, Modifier.fillMaxSize())
                    }
                }
            }
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                PillField(tags, { tags = it }, "Optional tags for these icons", Modifier.fillMaxWidth())
                Button(
                    { vm.importFromPack(pack, names!!.filter { it in selected }, listOf(tags)); onClose() },
                    Modifier.fillMaxWidth(),
                    enabled = selected.isNotEmpty(),
                    shape = RoundedCornerShape(28.dp)
                ) { Text("Import ${selected.size} icon${if (selected.size == 1) "" else "s"}") }
            }
        }
    }
}
