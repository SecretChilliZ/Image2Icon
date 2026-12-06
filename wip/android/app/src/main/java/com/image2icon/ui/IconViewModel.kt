package com.image2icon.ui

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.image2icon.data.IconEntry
import com.image2icon.data.IconStore
import com.image2icon.data.Settings
import com.image2icon.data.Appearance
import com.image2icon.data.ThemeSettings
import com.image2icon.domain.ExportFormat
import com.image2icon.domain.Exporter
import com.image2icon.domain.IconProcessor
import com.image2icon.domain.ImageLoader
import com.image2icon.domain.PackInfo
import com.image2icon.domain.PackScanner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Progress / result banner shown at the bottom of the app. */
data class Status(val text: String, val progress: Float? = null, val error: Boolean = false)

class IconViewModel(app: Application) : AndroidViewModel(app) {
    val store = IconStore(app)
    private val settings = Settings(app)
    val scanner = PackScanner(app)
    private val exporter = Exporter(store)

    val icons: StateFlow<List<IconEntry>> = store.icons

    private val _theme = MutableStateFlow(settings.theme)
    val theme: StateFlow<ThemeSettings> = _theme

    private val _status = MutableStateFlow<Status?>(null)
    val status: StateFlow<Status?> = _status

    private val _packs = MutableStateFlow<List<PackInfo>>(emptyList())
    val packs: StateFlow<List<PackInfo>> = _packs

    private val _packsLoading = MutableStateFlow(false)
    val packsLoading: StateFlow<Boolean> = _packsLoading

    private var job: Job? = null

    fun setAppearance(appearance: Appearance) {
        updateTheme(_theme.value.copy(appearance = appearance))
    }

    fun setMaterialYou(enabled: Boolean) {
        updateTheme(_theme.value.copy(materialYou = enabled))
    }

    private fun updateTheme(theme: ThemeSettings) {
        settings.theme = theme
        _theme.value = theme
    }

    fun dismissStatus() { _status.value = null }

    fun refreshPacks() {
        viewModelScope.launch {
            _packsLoading.value = true
            _packs.value = withContext(Dispatchers.IO) { scanner.findPacks() }
            _packsLoading.value = false
        }
    }

    suspend fun packIcons(pkg: String): List<String> = withContext(Dispatchers.IO) { scanner.listIcons(pkg) }

    /**
     * Imports uploaded png / ico / svg files. [suggest] derives tags from file names (used when an agent or the
     * user has not supplied any) so created icons are searchable by subject.
     */
    fun importUris(uris: List<Uri>, tags: List<String>, suggest: Boolean) {
        if (uris.isEmpty()) return
        launchWork {
            val ctx = getApplication<Application>()
            var ok = 0
            val errors = ArrayList<String>()
            uris.forEachIndexed { i, uri ->
                _status.value = Status("Importing ${i + 1} of ${uris.size}", i / uris.size.toFloat())
                try {
                    val d = ImageLoader.decode(ctx, uri)
                    val master = IconProcessor.normalize(d.bitmap)
                    val all = tags + if (suggest) IconProcessor.suggestTags(d.name) else emptyList()
                    store.add(d.name, all, IconStore.CREATED, master, d.svg)
                    ok++
                } catch (e: Throwable) {
                    errors += "${uri.lastPathSegment}: ${e.message ?: e.javaClass.simpleName}"
                }
            }
            _status.value = if (errors.isEmpty()) Status("Imported $ok icon${if (ok == 1) "" else "s"}")
            else Status("Imported $ok, ${errors.size} failed: ${errors.first()}", error = true)
        }
    }

    /** Copies icons from another installed pack; the pack's label becomes their category. */
    fun importFromPack(pack: PackInfo, names: List<String>, tags: List<String>) {
        if (names.isEmpty()) return
        launchWork {
            var ok = 0
            names.forEachIndexed { i, n ->
                if (i % 5 == 0) _status.value = Status("Importing from ${pack.label}: ${i + 1}/${names.size}", i / names.size.toFloat())
                val bmp = scanner.render(pack.packageName, n, IconProcessor.MASTER) ?: return@forEachIndexed
                store.add(n, tags, pack.label, bmp)
                ok++
            }
            _status.value = Status("Imported $ok of ${names.size} icons from ${pack.label}", error = ok == 0)
        }
    }

    fun delete(ids: Set<String>) {
        viewModelScope.launch(Dispatchers.IO) { store.delete(ids) }
    }

    fun update(id: String, name: String, tags: List<String>) {
        viewModelScope.launch(Dispatchers.IO) { store.update(id, name, tags) }
    }

    fun addTags(ids: Set<String>, tags: List<String>) {
        viewModelScope.launch(Dispatchers.IO) { store.addTags(ids, tags) }
    }

    fun export(ids: Set<String>, formats: Set<ExportFormat>, sizes: List<Int>, target: Uri) {
        val entries = icons.value.filter { it.id in ids }
        launchWork {
            val resolver = getApplication<Application>().contentResolver
            val out = resolver.openOutputStream(target, "w") ?: error("Cannot write to destination")
            exporter.zip(entries, formats, sizes, out) {
                _status.value = Status("Exporting $it of ${entries.size}", it / entries.size.toFloat())
            }
            _status.value = Status("Exported ${entries.size} icon${if (entries.size == 1) "" else "s"}")
        }
    }

    private fun launchWork(block: suspend () -> Unit) {
        val previous = job
        job = viewModelScope.launch(Dispatchers.Default) {
            previous?.join()
            try {
                block()
            } catch (e: Throwable) {
                _status.value = Status("Failed: ${e.message ?: e.javaClass.simpleName}", error = true)
            }
        }
    }
}
