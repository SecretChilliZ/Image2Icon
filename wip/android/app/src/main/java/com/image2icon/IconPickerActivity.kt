package com.image2icon

import android.content.ClipData
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.image2icon.data.IconStore
import com.image2icon.data.Settings
import com.image2icon.ui.IconTile
import com.image2icon.ui.Image2IconTheme
import com.image2icon.ui.PillField
import com.image2icon.ui.StoreThumb

class IconPickerActivity : ComponentActivity() {
    private val store by lazy { IconStore(applicationContext) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val icons by store.icons.collectAsStateWithLifecycle()
            var query by rememberSaveable { mutableStateOf("") }
            Image2IconTheme(Settings(this).theme) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(16.dp)) {
                        Text("Choose an icon", style = MaterialTheme.typography.headlineSmall)
                        PillField(query, { query = it }, "Search by name, tag or pack", Modifier.fillMaxWidth().padding(vertical = 12.dp))
                        val shown = icons.filter { it.matches(query) }.sortedByDescending { it.createdAt }
                        if (shown.isEmpty()) {
                            Text(if (icons.isEmpty()) "Import icons in Image2Icon first." else "No icons match.")
                        } else {
                            LazyVerticalGrid(
                                GridCells.Adaptive(84.dp),
                                contentPadding = PaddingValues(vertical = 4.dp),
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                                verticalArrangement = Arrangement.spacedBy(10.dp)
                            ) {
                                items(shown, key = { it.id }) { icon ->
                                    IconTile(icon.name, false, onClick = { selectIcon(icon.id) }) {
                                        StoreThumb(store, icon.id, Modifier.fillMaxSize())
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    private fun selectIcon(id: String) {
        val file = store.pngFile(id)
        if (!file.isFile) {
            android.widget.Toast.makeText(this, "Icon file is unavailable", android.widget.Toast.LENGTH_LONG).show()
            return
        }
        val uri = FileProvider.getUriForFile(this, "$packageName.icons", file)
        val result = Intent().setDataAndType(uri, "image/png").apply {
            clipData = ClipData.newRawUri("icon", uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        setResult(RESULT_OK, result)
        finish()
    }
}
