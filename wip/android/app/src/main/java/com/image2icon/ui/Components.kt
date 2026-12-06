package com.image2icon.ui

import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.TextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.image2icon.data.IconStore
import com.image2icon.domain.PackScanner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private val thumbs = object : LruCache<String, ImageBitmap>(600) {}
private val thumbBackground = Color(0xFF757575)

@Composable
fun StoreThumb(store: IconStore, id: String, modifier: Modifier = Modifier) {
    val bmp by produceState(thumbs.get(id), id) {
        if (value == null) {
            value = withContext(Dispatchers.IO) {
                BitmapFactory.decodeFile(store.pngFile(id).absolutePath, BitmapFactory.Options().apply { inSampleSize = 2 })
                    ?.asImageBitmap()?.also { thumbs.put(id, it) }
            }
        }
    }
    bmp?.let {
        Image(it, null, modifier.clip(RoundedCornerShape(8.dp)).background(thumbBackground), contentScale = ContentScale.Fit)
    }
}

@Composable
fun PackThumb(scanner: PackScanner, pkg: String, name: String, modifier: Modifier = Modifier) {
    val key = "$pkg/$name"
    val bmp by produceState(thumbs.get(key), key) {
        if (value == null) {
            value = withContext(Dispatchers.Default) {
                scanner.render(pkg, name, 128)?.asImageBitmap()?.also { thumbs.put(key, it) }
            }
        }
    }
    bmp?.let {
        Image(it, null, modifier.clip(RoundedCornerShape(8.dp)).background(thumbBackground), contentScale = ContentScale.Fit)
    }
}

/** A grid tile: icon, label, and a check badge when selected. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun IconTile(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    onLongClick: (() -> Unit)? = null,
    content: @Composable () -> Unit
) {
    val shape = RoundedCornerShape(16.dp)
    Box(
        Modifier
            .aspectRatio(0.9f)
            .clip(shape)
            .background(if (selected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer)
            .border(
                if (selected) 2.dp else 0.dp,
                if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainer,
                shape
            )
            .combinedClickable(onClick = onClick, onLongClick = onLongClick)
            .padding(8.dp)
    ) {
        Box(Modifier.align(Alignment.TopCenter).fillMaxSize().padding(bottom = 18.dp).padding(4.dp), Alignment.Center) {
            content()
        }
        Text(
            label,
            Modifier.align(Alignment.BottomCenter),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
        if (selected) {
            Icon(
                Icons.Default.Check, null,
                Modifier.align(Alignment.TopEnd).size(18.dp).clip(RoundedCornerShape(9.dp))
                    .background(MaterialTheme.colorScheme.primary).padding(2.dp),
                tint = MaterialTheme.colorScheme.onPrimary
            )
        }
    }
}

@Composable
fun PillField(
    value: String,
    onChange: (String) -> Unit,
    placeholder: String,
    modifier: Modifier = Modifier,
    leading: (@Composable () -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
    singleLine: Boolean = true
) {
    TextField(
        value, onChange,
        modifier,
        placeholder = { Text(placeholder) },
        leadingIcon = leading,
        trailingIcon = trailing,
        singleLine = singleLine,
        shape = RoundedCornerShape(28.dp),
        colors = TextFieldDefaults.colors(
            focusedContainerColor = MaterialTheme.colorScheme.surfaceContainer,
            unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainer,
            focusedIndicatorColor = androidx.compose.ui.graphics.Color.Transparent,
            unfocusedIndicatorColor = androidx.compose.ui.graphics.Color.Transparent
        )
    )
}
