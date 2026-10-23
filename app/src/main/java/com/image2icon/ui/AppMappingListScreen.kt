package com.image2icon.ui

import android.graphics.Bitmap
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.image2icon.domain.imaging.ImageCompositor
import com.image2icon.domain.scanner.AppFilter
import com.image2icon.domain.scanner.ExternalIconPackSampler
import com.image2icon.domain.scanner.InstalledApp
import com.image2icon.domain.scanner.toBitmap

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppMappingListScreen(vm: IconPackViewModel, onBack: () -> Unit, onExport: () -> Unit) {
    val apps by vm.filteredApps.collectAsState()
    val query by vm.search.collectAsState()
    val mappings by vm.mappings.collectAsState()
    val loading by vm.loadingApps.collectAsState()
    val toast by vm.toast.collectAsState()
    val project by vm.selectedProject.collectAsState()
    val context = LocalContext.current
    var editing by remember { mutableStateOf<InstalledApp?>(null) }

    LaunchedEffect(toast) {
        toast?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            vm.toast.value = null
        }
    }

    Scaffold(topBar = {
        TopAppBar(
            title = { Text(project?.name ?: "Apps") },
            navigationIcon = {
                IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            },
            actions = { TextButton(onClick = onExport, enabled = mappings.isNotEmpty()) { Text("Export (${mappings.size})") } }
        )
    }) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            OutlinedTextField(
                value = query,
                onValueChange = { vm.search.value = it },
                leadingIcon = { Icon(Icons.Default.Search, null) },
                label = { Text("Search apps") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)
            )
            if (loading) Text("Loading apps…", Modifier.padding(16.dp))
            LazyColumn(Modifier.fillMaxSize()) {
                items(apps, key = { it.componentInfo }) { app ->
                    val mapped = mappings.firstOrNull { it.componentInfo == app.componentInfo }
                    Row(
                        Modifier.fillMaxWidth().clickable { editing = app }.padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        val bmp = remember(app.componentInfo) { app.icon?.toBitmap(96) }
                        if (bmp != null) Image(bmp.asImageBitmap(), null, Modifier.size(40.dp)) else Box(Modifier.size(40.dp))
                        Column(Modifier.weight(1f)) {
                            Text(app.label, style = MaterialTheme.typography.bodyLarge)
                            Text(app.packageName, style = MaterialTheme.typography.bodySmall)
                        }
                        if (mapped != null) {
                            val newIcon = remember(mapped.processedPngPath, mapped.id) {
                                android.graphics.BitmapFactory.decodeFile(mapped.processedPngPath)
                            }
                            newIcon?.let { Image(it.asImageBitmap(), "Mapped icon", Modifier.size(40.dp)) }
                        }
                    }
                }
            }
        }
    }

    editing?.let { app ->
        MappingSheet(vm, app, mapped = mappings.any { it.componentInfo == app.componentInfo }, onDismiss = { editing = null })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun MappingSheet(vm: IconPackViewModel, app: InstalledApp, mapped: Boolean, onDismiss: () -> Unit) {
    var tab by remember { mutableStateOf(0) }
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(Modifier.fillMaxWidth().height(560.dp).padding(horizontal = 16.dp)) {
            Text(app.label, style = MaterialTheme.typography.titleLarge)
            Text(app.componentInfo, style = MaterialTheme.typography.bodySmall)
            TabRow(selectedTabIndex = tab) {
                Tab(tab == 0, { tab = 0 }, text = { Text("Upload Image") })
                Tab(tab == 1, { tab = 1 }, text = { Text("Sample from Installed Packs") })
            }
            Box(Modifier.weight(1f).fillMaxWidth().padding(top = 12.dp)) {
                if (tab == 0) UploadTab(vm, app, onDismiss) else SampleTab(vm, app, onDismiss)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(vertical = 8.dp)) {
                OutlinedButton(onClick = { vm.applyShortcut(app) }) { Text("Pin shortcut") }
                if (mapped) TextButton(onClick = { vm.removeMapping(app); onDismiss() }) { Text("Remove mapping") }
            }
        }
    }
}

@Composable
private fun UploadTab(vm: IconPackViewModel, app: InstalledApp, onDone: () -> Unit) {
    val context = LocalContext.current
    val project by vm.selectedProject.collectAsState()
    var source by remember { mutableStateOf<Bitmap?>(null) }
    var pendingUri by remember { mutableStateOf<android.net.Uri?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) {
            // Decoded off the main thread below.
            pendingUri = uri
        }
    }
    LaunchedEffect(pendingUri) {
        pendingUri?.let { source = vm.loadUri(it) ?: run {
            Toast.makeText(context, "Could not read image", Toast.LENGTH_SHORT).show(); null
        } }
    }
    val preview = remember(source, project?.maskShape, project?.backgroundColor) {
        source?.let { ImageCompositor.compose(ImageCompositor.normalize(it), vm.styleOf(project)) }
    }
    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Button(onClick = {
            picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }) { Text("Choose image") }
        if (preview != null) {
            Image(preview.asImageBitmap(), "Mask preview", Modifier.size(128.dp))
            Button(onClick = { source?.let { vm.saveMapping(app, it, applyStyle = true); onDone() } }) {
                Text("Use this icon")
            }
        } else {
            Text("Pick a photo to preview it with the project's mask and background.")
        }
    }
}

@Composable
private fun SampleTab(vm: IconPackViewModel, app: InstalledApp, onDone: () -> Unit) {
    val packs by vm.packs.collectAsState()
    val sampler = vm.sampler
    var applyStyle by remember { mutableStateOf(false) }
    var selectedPack by remember { mutableStateOf<String?>(null) }
    var query by remember { mutableStateOf("") }

    val matches by produceState(emptyList<ExternalIconPackSampler.Match>(), packs, app.componentInfo) {
        value = sampler.autoMatch(packs, app.packageName, app.activityName)
    }
    val filter by produceState<AppFilter?>(null, selectedPack) {
        value = selectedPack?.let { sampler.loadFilter(it) }
    }

    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (packs.isEmpty()) {
            Text("No installed icon packs were found.")
            return@Column
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Switch(applyStyle, { applyStyle = it })
            Text("  Apply project mask/background", style = MaterialTheme.typography.bodySmall)
        }
        Text("Auto-matched (${matches.size})", style = MaterialTheme.typography.titleSmall)
        if (matches.isEmpty()) Text("No installed pack themes this app.", style = MaterialTheme.typography.bodySmall)
        LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            items(matches) { m ->
                Column(
                    Modifier.clickable { vm.saveMapping(app, m.bitmap, applyStyle); onDone() },
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Image(m.bitmap.asImageBitmap(), m.pack.label, Modifier.size(56.dp))
                    Text(m.pack.label, style = MaterialTheme.typography.labelSmall, maxLines = 1, modifier = Modifier.width(72.dp))
                }
            }
        }
        Text("Browse a pack", style = MaterialTheme.typography.titleSmall)
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(packs) { p ->
                FilterChip(
                    selected = selectedPack == p.packageName,
                    onClick = { selectedPack = p.packageName },
                    label = { Text(p.label) }
                )
            }
        }
        if (selectedPack != null) {
            OutlinedTextField(
                query, { query = it }, singleLine = true, label = { Text("Search icons") },
                modifier = Modifier.fillMaxWidth()
            )
            val names = remember(filter, query) {
                filter?.drawableNames.orEmpty().filter { it.contains(query.trim(), ignoreCase = true) }
            }
            LazyVerticalGrid(columns = GridCells.Adaptive(64.dp), modifier = Modifier.weight(1f)) {
                items(names, key = { it }) { name ->
                    val pack = selectedPack!!
                    val bmp by produceState<Bitmap?>(null, pack, name) { value = sampler.loadDrawableBitmap(pack, name) }
                    Box(
                        Modifier.padding(4.dp).size(56.dp).clickable(enabled = bmp != null) {
                            bmp?.let { vm.saveMapping(app, it, applyStyle); onDone() }
                        },
                        contentAlignment = Alignment.Center
                    ) {
                        bmp?.let { Image(it.asImageBitmap(), name, Modifier.fillMaxSize()) }
                    }
                }
            }
        }
    }
}
