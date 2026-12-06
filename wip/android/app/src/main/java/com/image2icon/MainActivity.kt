package com.image2icon

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.IntentCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.image2icon.ui.IconViewModel
import com.image2icon.ui.IconsScreen
import com.image2icon.ui.Image2IconTheme
import com.image2icon.ui.ImportScreen
import com.image2icon.ui.SettingsScreen

class MainActivity : ComponentActivity() {
    private val vm: IconViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) handleIntent(intent)
        setContent {
            val theme by vm.theme.collectAsStateWithLifecycle()
            val status by vm.status.collectAsStateWithLifecycle()
            var tab by rememberSaveable { mutableIntStateOf(0) }
            Image2IconTheme(theme) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding()) {
                        Box(Modifier.weight(1f)) {
                            when (tab) {
                                0 -> IconsScreen(vm)
                                1 -> ImportScreen(vm)
                                else -> SettingsScreen(vm)
                            }
                        }
                        status?.let { s ->
                            Surface(color = MaterialTheme.colorScheme.surfaceContainerHigh) {
                                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(s.text, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                                        if (s.progress == null) TextButton({ vm.dismissStatus() }) { Text("OK") }
                                    }
                                    s.progress?.let { LinearProgressIndicator(progress = { it }, Modifier.fillMaxWidth()) }
                                }
                            }
                        }
                        NavigationBar {
                            NavigationBarItem(tab == 0, { tab = 0 }, { Icon(Icons.Default.Home, null) }, label = { Text("Icons") })
                            NavigationBarItem(tab == 1, { tab = 1 }, { Icon(Icons.Default.Add, null) }, label = { Text("Import") })
                            NavigationBarItem(tab == 2, { tab = 2 }, { Icon(Icons.Default.Settings, null) }, label = { Text("Settings") })
                        }
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    /** Share-sheet / adb / agent imports: image URIs plus optional tags in com.image2icon.TAGS or EXTRA_TEXT. */
    private fun handleIntent(intent: Intent?) {
        intent ?: return
        if (intent.action != Intent.ACTION_SEND && intent.action != Intent.ACTION_SEND_MULTIPLE &&
            intent.action != ACTION_IMPORT
        ) return
        val uris = LinkedHashSet<Uri>()
        IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)?.let { uris += it }
        IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)?.let { uris += it }
        intent.data?.let { uris += it }
        intent.clipData?.let { c -> for (i in 0 until c.itemCount) c.getItemAt(i).uri?.let { uris += it } }
        if (uris.isEmpty()) return
        val tags = buildList {
            intent.getStringExtra(EXTRA_TAGS)?.let { add(it) }
            intent.getStringArrayExtra(EXTRA_TAGS)?.let { addAll(it) }
            intent.getStringExtra(Intent.EXTRA_TEXT)?.let { add(it) }
        }
        vm.importUris(uris.toList(), tags, suggest = tags.isEmpty())
    }

    companion object {
        const val ACTION_IMPORT = "com.image2icon.action.IMPORT"
        const val EXTRA_TAGS = "com.image2icon.TAGS"
    }
}
