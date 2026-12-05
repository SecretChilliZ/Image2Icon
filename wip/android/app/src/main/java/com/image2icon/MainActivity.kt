package com.image2icon

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import com.image2icon.ui.AppMappingListScreen
import com.image2icon.ui.ExportBuildScreen
import com.image2icon.ui.IconPackViewModel
import com.image2icon.ui.ProjectDashboardScreen
import com.image2icon.ui.theme.Image2IconTheme

enum class Screen { DASHBOARD, MAPPING, EXPORT }

class MainActivity : ComponentActivity() {
    private val viewModel: IconPackViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        viewModel.refreshApps()
        setContent {
            Image2IconTheme {
                var screen by rememberSaveable { mutableStateOf(Screen.DASHBOARD) }
                BackHandler(enabled = screen != Screen.DASHBOARD) {
                    screen = if (screen == Screen.EXPORT) Screen.MAPPING else Screen.DASHBOARD
                }
                Content(screen) { screen = it }
            }
        }
    }

    @Composable
    private fun Content(screen: Screen, navigate: (Screen) -> Unit) {
        when (screen) {
            Screen.DASHBOARD -> ProjectDashboardScreen(viewModel, onOpenProject = { navigate(Screen.MAPPING) })
            Screen.MAPPING -> AppMappingListScreen(
                viewModel,
                onBack = { navigate(Screen.DASHBOARD) },
                onExport = { navigate(Screen.EXPORT) }
            )
            Screen.EXPORT -> ExportBuildScreen(viewModel, onBack = { navigate(Screen.MAPPING) })
        }
    }
}
