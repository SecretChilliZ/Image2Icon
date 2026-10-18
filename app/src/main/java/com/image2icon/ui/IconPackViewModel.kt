package com.image2icon.ui

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.image2icon.data.local.IconMappingEntity
import com.image2icon.data.local.IconProjectDatabase
import com.image2icon.data.local.PackProjectEntity
import com.image2icon.domain.imaging.ImageCompositor
import com.image2icon.domain.imaging.MaskShape
import com.image2icon.domain.patcher.ApkSignerHelper
import com.image2icon.domain.patcher.PackageInstallerHelper
import com.image2icon.domain.patcher.InstallStatus
import com.image2icon.domain.patcher.TemplateApkPatcher
import com.image2icon.domain.scanner.ExternalIconPackSampler
import com.image2icon.domain.scanner.IconPackInfo
import com.image2icon.domain.scanner.InstalledApp
import com.image2icon.domain.scanner.InstalledAppScanner
import com.image2icon.domain.shortcut.ShortcutApplier
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

data class ExportState(
    val running: Boolean = false,
    val progress: String = "",
    val message: String? = null,
    val needsInstallPermission: Boolean = false
)

class IconPackViewModel(app: Application) : AndroidViewModel(app) {

    private val db = IconProjectDatabase.get(app)
    private val scanner = InstalledAppScanner(app)
    val sampler = ExternalIconPackSampler(app)
    private val installer = PackageInstallerHelper(app)
    private val shortcuts = ShortcutApplier(app)

    val projects: StateFlow<List<PackProjectEntity>> =
        db.projectDao().observeAll().stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    private val selectedProjectId = MutableStateFlow<Long?>(null)

    @OptIn(ExperimentalCoroutinesApi::class)
    val selectedProject: StateFlow<PackProjectEntity?> =
        combine(projects, selectedProjectId) { list, id -> list.firstOrNull { it.id == id } }
            .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    @OptIn(ExperimentalCoroutinesApi::class)
    val mappings: StateFlow<List<IconMappingEntity>> = selectedProjectId.flatMapLatest { id ->
        if (id == null) flowOf(emptyList()) else db.mappingDao().observeForProject(id)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    private val _apps = MutableStateFlow<List<InstalledApp>>(emptyList())
    private val _packs = MutableStateFlow<List<IconPackInfo>>(emptyList())
    val packs: StateFlow<List<IconPackInfo>> = _packs
    val search = MutableStateFlow("")

    val filteredApps: StateFlow<List<InstalledApp>> = combine(_apps, search) { apps, q ->
        val query = q.trim()
        if (query.isEmpty()) apps
        else apps.filter {
            it.label.contains(query, ignoreCase = true) || it.packageName.contains(query, ignoreCase = true)
        }
    }.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    val loadingApps = MutableStateFlow(false)
    val export = MutableStateFlow(ExportState())
    val toast = MutableStateFlow<String?>(null)

    init {
        InstallStatus.listener = { msg ->
            export.value = export.value.copy(running = false, message = msg)
        }
    }

    override fun onCleared() {
        InstallStatus.listener = null
    }

    fun refreshApps() {
        viewModelScope.launch {
            loadingApps.value = true
            _apps.value = scanner.scanLaunchableApps()
            _packs.value = scanner.scanIconPacks()
            loadingApps.value = false
        }
    }

    // ---- Projects ----------------------------------------------------------------------------

    fun createProject(name: String) {
        viewModelScope.launch {
            val id = db.projectDao().upsert(PackProjectEntity(name = name.ifBlank { "My Icon Pack" }))
            selectedProjectId.value = id
        }
    }

    fun selectProject(id: Long?) {
        selectedProjectId.value = id
    }

    fun deleteProject(id: Long) {
        viewModelScope.launch {
            db.mappingDao().deleteForProject(id)
            db.projectDao().delete(id)
            withContext(Dispatchers.IO) { projectDir(id).deleteRecursively() }
            if (selectedProjectId.value == id) selectedProjectId.value = null
        }
    }

    fun updateStyle(shape: MaskShape, backgroundColor: Int) {
        val p = selectedProject.value ?: return
        viewModelScope.launch {
            db.projectDao().upsert(p.copy(maskShape = shape.name, backgroundColor = backgroundColor))
        }
    }

    fun styleOf(project: PackProjectEntity?): ImageCompositor.Style {
        val shape = runCatching { MaskShape.valueOf(project?.maskShape ?: "") }.getOrDefault(MaskShape.SQUIRCLE)
        return ImageCompositor.styleFromShape(shape, project?.backgroundColor ?: 0)
    }

    // ---- Mappings ----------------------------------------------------------------------------

    private fun projectDir(id: Long) = File(getApplication<Application>().filesDir, "projects/$id")

    suspend fun loadUri(uri: Uri): Bitmap? = ImageCompositor.decodeUri(getApplication(), uri)

    /** Composes [source] with the project's global style (unless [applyStyle] is false) and stores the mapping. */
    fun saveMapping(app: InstalledApp, source: Bitmap, applyStyle: Boolean = true) {
        val project = selectedProject.value ?: return
        viewModelScope.launch {
            withContext(Dispatchers.IO) {
                val normalized = ImageCompositor.normalize(source)
                val result = if (applyStyle) ImageCompositor.compose(normalized, styleOf(project)) else normalized
                val dir = projectDir(project.id).apply { mkdirs() }
                val file = File(dir, "${app.packageName}_${app.activityName.hashCode()}.png")
                file.writeBytes(ImageCompositor.toPngBytes(result))
                db.mappingDao().upsert(
                    IconMappingEntity(
                        projectId = project.id,
                        targetPackage = app.packageName,
                        targetActivity = app.activityName,
                        componentInfo = app.componentInfo,
                        processedPngPath = file.absolutePath
                    )
                )
            }
            toast.value = "Saved icon for ${app.label}"
        }
    }

    fun removeMapping(app: InstalledApp) {
        val project = selectedProject.value ?: return
        viewModelScope.launch {
            mappings.value.firstOrNull { it.componentInfo == app.componentInfo }
                ?.let { withContext(Dispatchers.IO) { File(it.processedPngPath).delete() } }
            db.mappingDao().delete(project.id, app.componentInfo)
        }
    }

    // ---- Mode B: shortcuts ---------------------------------------------------------------------

    fun applyShortcut(app: InstalledApp) {
        val mapping = mappings.value.firstOrNull { it.componentInfo == app.componentInfo }
        toast.value = when {
            mapping == null -> "Set an icon for ${app.label} first"
            !shortcuts.isSupported() -> "Your launcher does not support pinned shortcuts"
            shortcuts.apply(mapping, app.label) -> "Confirm the shortcut in your launcher"
            else -> "Could not create shortcut"
        }
    }

    // ---- Mode A: build, sign, install --------------------------------------------------------------

    fun buildAndInstall() {
        val project = selectedProject.value ?: return
        if (export.value.running) return
        viewModelScope.launch {
            if (!installer.canInstall()) {
                export.value = ExportState(
                    message = "Allow Image2Icon to install apps, then tap Build again.",
                    needsInstallPermission = true
                )
                return@launch
            }
            export.value = ExportState(running = true, progress = "Patching template…")
            try {
                val apk = withContext(Dispatchers.IO) {
                    val app = getApplication<Application>()
                    val mappings = db.mappingDao().getForProject(project.id)
                    val dir = File(app.cacheDir, "build").apply { mkdirs() }
                    val unsigned = File(dir, "pack_${project.id}_unsigned.apk")
                    val signed = File(dir, "pack_${project.id}.apk")
                    TemplateApkPatcher(app).patch(mappings, project.id, unsigned) { done, total ->
                        export.value = export.value.copy(progress = "Writing icons $done/$total")
                    }
                    export.value = export.value.copy(progress = "Signing…")
                    ApkSignerHelper(app).sign(unsigned, signed)
                    unsigned.delete()
                    signed
                }
                export.value = ExportState(running = true, progress = "Waiting for system installer…")
                withContext(Dispatchers.IO) { installer.install(apk) }
            } catch (t: Throwable) {
                export.value = ExportState(message = "Build failed: ${t.message ?: t.javaClass.simpleName}")
            }
        }
    }

    fun openInstallSettings() {
        getApplication<Application>().startActivity(installer.unknownSourcesSettingsIntent())
    }
}
