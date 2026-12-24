package com.humshri.geckospike

import android.app.Activity
import android.app.PictureInPictureParams
import android.content.Context
import android.os.Build
import android.util.Log
import android.util.Rational
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.posthog.PostHog
import org.mozilla.geckoview.AllowOrDeny
import org.mozilla.geckoview.GeckoResult
import org.mozilla.geckoview.GeckoRuntime
import org.mozilla.geckoview.GeckoSession
import org.mozilla.geckoview.GeckoView
import android.graphics.Bitmap
import org.mozilla.geckoview.GeckoSessionSettings
import org.mozilla.geckoview.MediaSession
import org.mozilla.geckoview.PictureInPictureController
import java.util.UUID

class BrowserController(
    private val context: Context,
    private val runtime: GeckoRuntime,
    val settings: BrowserSettingsStore
) {
    val tabs = mutableStateListOf<BrowserTab>()
    val library = BrowserLibraryStore(context)
    val downloads = BrowserDownloadStore(context)
    private val downloadTransfer = BrowserDownloadTransfer(context)
    var activeTabId by mutableStateOf("")
        private set
    var fullscreenTabId by mutableStateOf<String?>(null)
        private set
    var lastContextLink by mutableStateOf<String?>(null)
        private set
    var pipSession by mutableStateOf<GeckoSession?>(null)
        private set
    var viewGeneration by mutableIntStateOf(0)
        private set
    private var attachedGeckoView: GeckoView? = null

    private val sessionStore = BrowserSessionStore(context)
    private var activeMediaSession: MediaSession? = null
    private var activeMediaTabId: String? = null
    private var mediaPlaying = false
    private var mediaTitle = "Video playback"
    private var mediaArtist = "Humshri"
    private var mediaPositionMs = -1L
    private var mediaDurationMs = 0L
    private var mediaPlaybackRate = 1f
    private var pipSourceTabId: String? = null
    private var pipRequestPending = false

    val activeTab: BrowserTab
        get() = tabs.firstOrNull { it.id == activeTabId } ?: tabs.first()

    init {
        val (saved, savedActive) = sessionStore.restore()
        if (saved.isEmpty()) {
            createTab(privateMode = false, activate = true)
        } else {
            saved.forEach { item ->
                createTab(
                    privateMode = false,
                    initialUrl = item.url,
                    activate = false,
                    restoredId = item.id,
                    restoredTitle = item.title,
                    restoredLastActive = item.lastActive,
                    restoredSessionState = item.sessionState
                )
            }
            activeTabId = savedActive?.takeIf { id -> tabs.any { it.id == id } } ?: tabs.first().id
            persist()
        }
    }

    fun createTab(
        privateMode: Boolean = activeTabOrNull()?.isIncognito ?: false,
        initialUrl: String = BrowserSettingsStore.HOME_URL,
        activate: Boolean = true,
        restoredId: String? = null,
        restoredTitle: String? = null,
        restoredLastActive: Long? = null,
        restoredSessionState: String? = null
    ) {
        val sessionSettings = GeckoSessionSettings.Builder()
            .usePrivateMode(privateMode)
            .suspendMediaWhenInactive(false)
            .build()
        val session = GeckoSession(sessionSettings)
        session.open(runtime)
        val tab = BrowserTab(
            id = restoredId ?: UUID.randomUUID().toString(),
            session = session,
            isIncognito = privateMode,
            initialUrl = initialUrl,
            initialTitle = restoredTitle ?: if (privateMode) "Приватная вкладка" else "Humshri"
        )
        if (restoredLastActive != null) tab.lastActive = restoredLastActive
        configureSession(tab)
        tabs.add(0, tab)
        if (activate || activeTabId.isBlank()) activeTabId = tab.id

        val restored = restoredSessionState?.let {
            runCatching { GeckoSession.SessionState.fromString(it) }.getOrNull()
        }
        if (restored != null) {
            session.restoreState(restored)
            tab.serializedSessionState = restoredSessionState
        } else if (!tab.isHome && initialUrl.isNotBlank()) {
            session.loadUri(initialUrl)
            tab.isLoading = true
        }
        persist()
        if (!privateMode && restoredId == null) {
            PostHog.capture("humshri_tab_created")
            if (initialUrl != BrowserSettingsStore.HOME_URL) {
                PostHog.capture("humshri_navigation_started")
            }
        }
    }

    private fun configureSession(tab: BrowserTab) {
        tab.session.setContentDelegate(object : GeckoSession.ContentDelegate {
            override fun onTitleChange(session: GeckoSession, title: String?) {
                if (title.isNullOrBlank()) return
                tab.title = if (tab.isIncognito) "Приватная вкладка" else title
                tab.lastActive = System.currentTimeMillis()
                if (!tab.isIncognito) library.updateLatestHistoryTitle(tab.url, title)
                persist()
            }

            override fun onFullScreen(session: GeckoSession, fullScreen: Boolean) {
                if (session !== tab.session) return
                fullscreenTabId = if (fullScreen) tab.id else null
            }

            override fun onContextMenu(
                session: GeckoSession,
                screenX: Int,
                screenY: Int,
                element: GeckoSession.ContentDelegate.ContextElement
            ) {
                val uri = element.linkUri
                if (!uri.isNullOrBlank()) lastContextLink = uri
            }

            override fun onExternalResponse(session: GeckoSession, response: org.mozilla.geckoview.WebResponse) {
                if (session !== tab.session) {
                    runCatching { response.body?.close() }
                    return
                }
                downloadTransfer.accept(response, tab.isIncognito, downloads)
            }

            override fun onCrash(session: GeckoSession) {
                if (session !== tab.session) return
                Log.e("HumshriGecko", "Gecko content process crashed for tab ${tab.id}; recreating session")
                if (!tab.isIncognito) PostHog.capture("humshri_gecko_content_process_crashed")
                recoverCrashedSession(tab, session)
            }
        })

        tab.session.setNavigationDelegate(object : GeckoSession.NavigationDelegate {
            override fun onLocationChange(
                session: GeckoSession,
                url: String?,
                perms: List<GeckoSession.PermissionDelegate.ContentPermission>,
                hasUserGesture: Boolean
            ) {
                if (!url.isNullOrBlank() && url != "about:blank") {
                    tab.url = url
                    tab.isHome = false
                    tab.lastActive = System.currentTimeMillis()
                    library.recordVisit(url, tab.title, tab.isIncognito)
                    persist()
                }
            }

            override fun onLoadRequest(
                session: GeckoSession,
                request: GeckoSession.NavigationDelegate.LoadRequest
            ): GeckoResult<AllowOrDeny>? {
                if (request.target != GeckoSession.NavigationDelegate.TARGET_WINDOW_NEW) return null
                if (!request.hasUserGesture || request.uri.isNullOrBlank()) {
                    return GeckoResult.fromValue(AllowOrDeny.DENY)
                }
                if (settings.openLinksInNewTab) {
                    createTab(
                        privateMode = tab.isIncognito,
                        initialUrl = request.uri,
                        activate = !settings.openNewTabsInBackground
                    )
                } else {
                    navigateTab(tab, request.uri)
                }
                return GeckoResult.fromValue(AllowOrDeny.DENY)
            }

            override fun onCanGoBack(session: GeckoSession, canGoBack: Boolean) {
                tab.canGoBack = canGoBack
            }

            override fun onCanGoForward(session: GeckoSession, canGoForward: Boolean) {
                tab.canGoForward = canGoForward
            }
        })

        tab.session.setProgressDelegate(object : GeckoSession.ProgressDelegate {
            override fun onSessionStateChange(
                session: GeckoSession,
                sessionState: GeckoSession.SessionState
            ) {
                if (session !== tab.session || tab.isIncognito) return
                tab.serializedSessionState = sessionState.toString()
                persist()
            }

            override fun onPageStop(session: GeckoSession, success: Boolean) {
                tab.isLoading = false
                tab.progress = if (success) 100 else tab.progress
            }

            override fun onProgressChange(session: GeckoSession, progress: Int) {
                tab.progress = progress
                tab.isLoading = progress < 100
            }
        })

        tab.session.setMediaSessionDelegate(object : MediaSession.Delegate {
            override fun onActivated(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session) return
                activeMediaSession = mediaSession
                activeMediaTabId = tab.id
                tab.mediaSession = mediaSession
            }

            override fun onDeactivated(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                activeMediaSession = null
                activeMediaTabId = null
                tab.mediaSession = null
                tab.isMediaPlaying = false
                mediaPlaying = false
                GeckoMediaPlaybackService.stop(context)
            }

            override fun onMetadata(
                session: GeckoSession,
                mediaSession: MediaSession,
                metadata: MediaSession.Metadata
            ) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                if (tab.isIncognito) {
                    mediaTitle = "Private playback"
                    mediaArtist = "Humshri"
                    GeckoMediaPlaybackService.updateArtwork(context, null)
                } else {
                    metadata.title?.takeIf { it.isNotBlank() }?.let { mediaTitle = it }
                    metadata.artist?.takeIf { it.isNotBlank() }?.let { mediaArtist = it }
                    val artwork = metadata.artwork
                    if (artwork != null) {
                        artwork.getBitmap(256).accept(
                            { bitmap ->
                                if (session === tab.session && activeMediaSession === mediaSession && !tab.isIncognito) {
                                    GeckoMediaPlaybackService.updateArtwork(context, bitmap)
                                }
                            },
                            { error ->
                                Log.w("HumshriGecko", "Unable to load media artwork", error)
                            }
                        )
                    } else {
                        GeckoMediaPlaybackService.updateArtwork(context, null)
                    }
                }
                if (mediaPlaying) updateSystemMediaSession(true)
            }

            override fun onPlay(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session) return
                activeMediaSession = mediaSession
                activeMediaTabId = tab.id
                mediaPlaying = true
                tab.isMediaPlaying = true
                tab.mediaSession = mediaSession
                Log.i("HumshriGecko", "Media PLAY tab=" + tab.id + " pip=" + (pipSession != null))
                tab.session.setPriorityHint(GeckoSession.PRIORITY_HIGH)
                updateSystemMediaSession(true)
            }

            override fun onPause(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                mediaPlaying = false
                tab.isMediaPlaying = false
                Log.i("HumshriGecko", "Media PAUSE tab=" + tab.id + " pip=" + (pipSession != null))
                tab.session.setPriorityHint(GeckoSession.PRIORITY_DEFAULT)
                updateSystemMediaSession(false)
            }

            override fun onPositionState(
                session: GeckoSession,
                mediaSession: MediaSession,
                state: MediaSession.PositionState
            ) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                if (state.duration.isFinite() && state.duration > 0.0) {
                    mediaDurationMs = (state.duration * 1000.0).toLong()
                }
                if (state.position.isFinite() && state.position >= 0.0) {
                    mediaPositionMs = (state.position * 1000.0).toLong()
                }
                mediaPlaybackRate = state.playbackRate.takeIf { it.isFinite() }?.toFloat() ?: 1f
                updateSystemMediaSession(mediaPlaying)
            }

            override fun onStop(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                mediaPlaying = false
                tab.isMediaPlaying = false
                tab.mediaSession = null
                GeckoMediaPlaybackService.stop(context)
            }
        })

        tab.session.setPictureInPictureDelegate(
            object : PictureInPictureController.SessionPictureInPicture.Delegate {
                override fun onEnterPictureInPicture(
                    session: GeckoSession,
                    placementToken: String,
                    videoDetails: PictureInPictureController.VideoDetails
                ) {
                    if (session !== tab.session || tab.id != activeTabId ||
                        fullscreenTabId != tab.id || !mediaPlaying ||
                        activeMediaTabId != tab.id || !pipRequestPending ||
                        placementToken.isBlank()
                    ) {
                        pipRequestPending = false
                        Log.w("HumshriGecko", "Rejected PiP request outside active fullscreen playback")
                        return
                    }
                    openPictureInPicture(tab, placementToken, videoDetails)
                }

                override fun onExitPictureInPicture(session: GeckoSession) {
                    if (session === tab.session && pipSourceTabId == tab.id) {
                        finishPictureInPicture(notifyGecko = true)
                    }
                }
            }
        )
    }

    private fun recoverCrashedSession(tab: BrowserTab, crashedSession: GeckoSession) {
        if (pipSourceTabId == tab.id) finishPictureInPicture(notifyGecko = false)
        if (activeMediaTabId == tab.id) {
            activeMediaSession = null
            activeMediaTabId = null
            mediaPlaying = false
            GeckoMediaPlaybackService.stop(context)
        }

        val restoredState = tab.serializedSessionState?.let {
            runCatching { GeckoSession.SessionState.fromString(it) }.getOrNull()
        }
        val replacement = GeckoSession(
            GeckoSessionSettings.Builder()
                .usePrivateMode(tab.isIncognito)
                .suspendMediaWhenInactive(false)
                .build()
        )
        try {
            replacement.open(runtime)
            tab.session = replacement
            configureSession(tab)
            tab.isLoading = !tab.isHome
            val restored = restoredState != null &&
                runCatching { replacement.restoreState(restoredState) }.isSuccess
            if (!restored && !tab.isHome && tab.url.isNotBlank()) {
                replacement.loadUri(tab.url)
            }
            Log.i("HumshriGecko", "Recovered crashed tab ${tab.id} at ${tab.url}")
            persist()
        } catch (error: Throwable) {
            tab.isLoading = false
            Log.e("HumshriGecko", "Unable to recover crashed tab ${tab.id}", error)
            runCatching { replacement.close() }
        } finally {
            runCatching { crashedSession.close() }
        }
    }

    private fun openPictureInPicture(
        sourceTab: BrowserTab,
        placementToken: String,
        videoDetails: PictureInPictureController.VideoDetails
    ) {
        val activity = context as? Activity
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O || activity == null || pipSession != null) {
            pipRequestPending = false
            return
        }

        sourceTab.session.getSessionPictureInPicture().setKeepActive(true)
        val pipSettings = GeckoSessionSettings.Builder()
            .pictureInPictureToken(placementToken)
            .suspendMediaWhenInactive(false)
            .build()
        val clone = GeckoSession(pipSettings)
        clone.open(runtime)
        pipSourceTabId = sourceTab.id
        pipSession = clone

        val width = videoDetails.videoWidth.takeIf { it > 0 } ?: 16
        val height = videoDetails.videoHeight.takeIf { it > 0 } ?: 9
        val ratio = (width.toFloat() / height.toFloat()).coerceIn(1f / 2.39f, 2.39f)
        val params = PictureInPictureParams.Builder()
            .setAspectRatio(Rational((ratio * 1000).toInt(), 1000))
            .build()

        val entered = runCatching { activity.enterPictureInPictureMode(params) }.getOrDefault(false)
        pipRequestPending = false
        if (!entered) {
            Log.w("HumshriGecko", "Android rejected PiP entry")
            finishPictureInPicture(notifyGecko = true)
        }
    }

    fun requestPictureInPictureForUserLeave() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O || pipSession != null || pipRequestPending) return
        val tab = tabs.firstOrNull { it.id == activeTabId } ?: return
        if (fullscreenTabId != tab.id || !mediaPlaying || activeMediaTabId != tab.id) return

        pipRequestPending = true
        tab.session.getSessionPictureInPicture().request().accept(
            { _: Void? ->
                if (pipSession == null) {
                    pipRequestPending = false
                    Log.i("HumshriGecko", "PiP request completed without an Android PiP window")
                }
            },
            { error: Throwable? ->
                pipRequestPending = false
                if (error != null) Log.w("HumshriGecko", "Gecko PiP request failed", error)
            }
        )
    }

    fun onAndroidPictureInPictureModeChanged(inPip: Boolean) {
        if (!inPip && pipSession != null) finishPictureInPicture(notifyGecko = true)
    }

    private fun finishPictureInPicture(notifyGecko: Boolean) {
        val clone = pipSession ?: return
        val sourceId = pipSourceTabId
        val sourceTab = tabs.firstOrNull { it.id == sourceId }
        pipSession = null
        pipSourceTabId = null
        pipRequestPending = false

        val releaseClone = {
            runCatching { clone.close() }
            if (sourceTab != null) {
                val viewSkippedDeactivation = runCatching {
                    sourceTab.session.getSessionPictureInPicture().setKeepActive(false)
                }.getOrDefault(false)
                if (viewSkippedDeactivation && sourceTab.id != activeTabId) {
                    sourceTab.session.setActive(false)
                }
            }
        }

        if (notifyGecko && sourceTab != null && sourceTab.session.isOpen) {
            Log.i("HumshriGecko", "PiP EXIT requested source=" + sourceTab.id + " mediaPlaying=" + sourceTab.isMediaPlaying)
            sourceTab.session.getSessionPictureInPicture().exit().accept(
                { _: Void? -> releaseClone() },
                { error: Throwable? ->
                    if (error != null) Log.w("HumshriGecko", "PiP close acknowledgement failed", error)
                    releaseClone()
                }
            )
        } else {
            releaseClone()
        }
    }

    private fun updateSystemMediaSession(playing: Boolean) {
        val tabId = activeMediaTabId ?: return
        val tab = tabs.firstOrNull { it.id == tabId } ?: return
        val title = if (tab.isIncognito) "Private playback" else mediaTitle
        val artist = "Humshri"
        GeckoMediaPlaybackService.update(
            context, playing, title, artist,
            mediaPositionMs, mediaDurationMs, mediaPlaybackRate
        )
    }

    fun seekMediaFromSystem(positionMs: Long) {
        val duration = mediaDurationMs
        val media = activeMediaSession ?: return
        if (duration <= 0L) return
        media.seekTo(positionMs.coerceIn(0L, duration).toDouble() / 1000.0, false)
    }

    fun playMediaFromSystem() {
        val media = activeMediaSession ?: return
        if (activeMediaTabId != null) media.play()
    }

    fun pauseMediaFromSystem() {
        val media = activeMediaSession ?: return
        if (activeMediaTabId != null) media.pause()
    }

    fun switchTab(id: String) {
        if (tabs.none { it.id == id }) return
        activeTabId = id
        tabs.first { it.id == id }.lastActive = System.currentTimeMillis()
        persist()
    }

    fun toggleCurrentBookmark(): Boolean {
        val tab = activeTab
        val bookmarked = library.toggleBookmark(tab.url, tab.title, tab.isIncognito)
        if (!tab.isIncognito) {
            PostHog.capture("humshri_bookmark_toggled", properties = mapOf("bookmarked" to bookmarked))
        }
        return bookmarked
    }

    fun navigateAddress(raw: String) {
        val target = BrowserSettingsStore.resolveAddress(raw, settings.searchEngine)
        if (target == BrowserSettingsStore.HOME_URL) {
            goHome()
            return
        }
        navigateTab(activeTab, target)
    }

    fun navigateLinkInCurrentTab(uri: String) {
        navigateTab(activeTab, uri)
    }

    fun openLinkInNewTab(uri: String, activate: Boolean) {
        createTab(privateMode = activeTab.isIncognito, initialUrl = uri, activate = activate)
    }

    fun clearContextLink() {
        lastContextLink = null
    }

    private fun navigateTab(tab: BrowserTab, uri: String) {
        if (uri.isBlank()) return
        if (!tab.isIncognito) PostHog.capture("humshri_navigation_started")
        tab.isHome = false
        tab.url = uri
        tab.title = uri
        tab.isLoading = true
        tab.lastActive = System.currentTimeMillis()
        tab.session.loadUri(uri)
        persist()
    }

    fun navigateUrl(url: String, privateMode: Boolean? = null, activate: Boolean = true) {
        if (privateMode != null && privateMode != activeTab.isIncognito) {
            createTab(privateMode, url, activate)
        } else if (settings.openLinksInNewTab) {
            createTab(activeTab.isIncognito, url, activate = !settings.openNewTabsInBackground && activate)
        } else {
            navigateAddress(url)
        }
    }

    fun goHome() {
        val tab = activeTab
        tab.session.stop()
        tab.session.loadUri("about:blank")
        tab.url = BrowserSettingsStore.HOME_URL
        tab.title = if (tab.isIncognito) "Приватная вкладка" else "Humshri"
        tab.isHome = true
        tab.isLoading = false
        tab.canGoBack = false
        tab.canGoForward = false
        persist()
    }

    fun goBack() {
        val tab = activeTab
        if (tab.canGoBack) tab.session.goBack() else if (!tab.isHome) goHome()
    }

    fun goForward() {
        if (activeTab.canGoForward) activeTab.session.goForward()
    }

    fun reload() {
        if (!activeTab.isHome) {
            activeTab.isLoading = true
            activeTab.session.reload()
        }
    }

    fun stop() {
        activeTab.session.stop()
        activeTab.isLoading = false
    }

    fun closeTab(id: String) {
        val index = tabs.indexOfFirst { it.id == id }
        if (index < 0) return
        val tab = tabs[index]
        if (!tab.isIncognito) PostHog.capture("humshri_tab_closed")
        if (pipSourceTabId == id) finishPictureInPicture(notifyGecko = true)
        if (activeMediaTabId == id) {
            activeMediaSession = null
            activeMediaTabId = null
            mediaPlaying = false
            GeckoMediaPlaybackService.stop(context)
        }
        tab.session.close()
        tabs.removeAt(index)
        fullscreenTabId = fullscreenTabId?.takeUnless { it == id }
        if (tabs.isEmpty()) {
            createTab(privateMode = false, activate = true)
        } else if (activeTabId == id) {
            val sameMode = tabs.filter { it.isIncognito == tab.isIncognito }
            activeTabId = sameMode.firstOrNull()?.id ?: tabs.first().id
        }
        persist()
    }

    fun closeAllTabs() {
        tabs.toList().forEach { tab ->
            if (pipSourceTabId == tab.id) finishPictureInPicture(notifyGecko = true)
            runCatching { tab.session.close() }
        }
        tabs.clear()
        activeTabId = ""
        activeMediaSession = null
        activeMediaTabId = null
        mediaPlaying = false
        GeckoMediaPlaybackService.stop(context)
        createTab(privateMode = false, activate = true)
    }

    fun persist() {
        if (tabs.isNotEmpty()) sessionStore.save(tabs, activeTabId)
    }

    fun setActiveFocused(focused: Boolean) {
        tabs.firstOrNull { it.id == activeTabId }?.session?.setFocused(focused)
    }

    fun attachGeckoView(tabId: String, view: GeckoView) {
        if (tabId == activeTabId) attachedGeckoView = view
    }

    fun releaseGeckoView(tabId: String, view: GeckoView, capturePreview: Boolean = true) {
        if (attachedGeckoView === view) attachedGeckoView = null
        val capture = if (capturePreview) runCatching { view.capturePixels() }.getOrNull() else null
        runCatching { view.releaseSession() }
        capture?.accept(
            { bitmap -> bitmap?.let { updateTabPreview(tabId, it) } },
            { Log.d("HumshriGecko", "Tab preview unavailable for " + tabId) }
        )
    }

    private fun updateTabPreview(tabId: String, bitmap: Bitmap) {
        val tab = tabs.firstOrNull { it.id == tabId } ?: return
        val maxWidth = 180
        val scale = minOf(1f, maxWidth.toFloat() / bitmap.width.coerceAtLeast(1))
        val width = (bitmap.width * scale).toInt().coerceAtLeast(1)
        val height = (bitmap.height * scale).toInt().coerceAtLeast(1)
        val preview = runCatching { Bitmap.createScaledBitmap(bitmap, width, height, true) }.getOrNull()
        if (preview != null) {
            tab.previewBitmap = preview
            if (preview !== bitmap) runCatching { bitmap.recycle() }
        }
        tabs.filter { it.previewBitmap != null }
            .sortedByDescending { it.lastActive }
            .drop(12)
            .forEach { it.previewBitmap = null }
    }

    fun captureActiveTabPreview() {
        val tabId = activeTabId
        val view = attachedGeckoView ?: return
        runCatching { view.capturePixels() }.getOrNull()?.accept(
            { bitmap -> bitmap?.let { updateTabPreview(tabId, it) } },
            { Log.d("HumshriGecko", "Unable to capture active tab preview for " + tabId) }
        )
    }

    fun pauseMediaForTab(tabId: String) {
        tabs.firstOrNull { it.id == tabId }?.mediaSession?.pause()
    }

    fun onActivityResumed() {
        // GeckoView owns compositor/session attachment across Activity lifecycle.
        // Releasing and recreating the view here detached the live compositor on resume
        // and could leave a black surface while the underlying session kept running.
        setActiveFocused(true)
        Log.i("HumshriGecko", "Activity resumed; retained GeckoView session attachment")
    }

    fun dispose() {
        if (pipSession != null) finishPictureInPicture(notifyGecko = true)
        tabs.toList().forEach { runCatching { it.session.close() } }
        tabs.clear()
    }

    private fun activeTabOrNull(): BrowserTab? = tabs.firstOrNull { it.id == activeTabId }
}
