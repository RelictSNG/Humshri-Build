package com.humshri.geckospike

import android.graphics.Bitmap
import org.mozilla.geckoview.MediaSession
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.mozilla.geckoview.GeckoSession
import org.mozilla.geckoview.WebExtension

class BrowserTab(
    val id: String,
    session: GeckoSession,
    val isIncognito: Boolean,
    initialUrl: String = BrowserSettingsStore.HOME_URL,
    initialTitle: String = if (isIncognito) "Приватная вкладка" else "Humshri"
) {
    var session by mutableStateOf(session)
    var url by mutableStateOf(initialUrl)
    var title by mutableStateOf(initialTitle)
    var isHome by mutableStateOf(initialUrl == BrowserSettingsStore.HOME_URL)
    var canGoBack by mutableStateOf(false)
    var canGoForward by mutableStateOf(false)
    var isLoading by mutableStateOf(false)
    var progress by mutableStateOf(0)
    var lastActive by mutableStateOf(System.currentTimeMillis())
    var serializedSessionState by mutableStateOf<String?>(null)
    var previewBitmap by mutableStateOf<Bitmap?>(null)
    var isMediaPlaying by mutableStateOf(false)
    var mediaSession: MediaSession? = null
    var activeVideoElementId: Int? = null
    var activeVideoDurationMs: Long = 0L
    var activeVideoSource: String? = null
    var pipControlPort: WebExtension.Port? = null
    var pendingPipFullscreenExit = false
}
