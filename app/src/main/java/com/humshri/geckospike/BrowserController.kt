package com.humshri.geckospike

import android.app.Activity
import android.app.PictureInPictureParams
import android.content.Context
import android.net.Uri
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.util.Rational
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import androidx.compose.runtime.getValue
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
import org.mozilla.geckoview.WebExtension
import org.json.JSONObject
import java.util.UUID
import java.lang.ref.WeakReference
import java.net.URI

class BrowserController(
    context: Context,
    private val runtime: GeckoRuntime,
    val settings: BrowserSettingsStore,
    private val pipDiagnosticsExtension: WebExtension? = null
) {
    // Long-lived controller state must not retain a destroyed Activity across configuration changes.
    private val context: Context = context.applicationContext
    private var hostActivity = WeakReference<Activity>(null)

    fun attachActivity(activity: Activity) {
        hostActivity = WeakReference(activity)
        activityHasWindowFocus = activity.hasWindowFocus()
    }

    fun detachActivity(activity: Activity) {
        if (hostActivity.get() === activity) hostActivity.clear()
    }

    private fun currentActivity(): Activity? =
        hostActivity.get()?.takeUnless { it.isFinishing || it.isDestroyed }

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
    var pendingDownloadDestination by mutableStateOf<BrowserDownloadDestinationRequest?>(null)
        private set
    private val queuedDownloadDestinations = java.util.ArrayDeque<BrowserDownloadDestinationRequest>()
    private var attachedGeckoView: GeckoView? = null

    private val sessionStore = BrowserSessionStore(context)
    private val audioFocusController = BrowserAudioFocusController(context)
    private var activeMediaSession: MediaSession? = null
    private val mediaSessionTypes = java.util.WeakHashMap<MediaSession, String>()
    private var activeMediaTabId: String? = null
    private var mediaPlaying = false
    private var mediaTitle = "Video playback"
    private var mediaArtist = "Humshri"
    private var mediaPositionMs = -1L
    private var mediaDurationMs = 0L
    private var mediaPlaybackRate = 1f
    private var lastMediaDurationDiagnosticKey = ""
    private var fullscreenMediaDurationSession: MediaSession? = null
    private var fullscreenMediaDurationMs = 0L
    private var pipRequestPending = false
    private var nativePipTabId: String? = null
    private var nativePipSourceSession: GeckoSession? = null
    private var nativePipCloneSession: GeckoSession? = null
    private var nativePipCloneView: GeckoView? = null
    private var nativePipPendingCloneSession: GeckoSession? = null
    private var nativePipPendingCloneView: GeckoView? = null
    private var nativePipSourceKeepAliveView: GeckoView? = null
    private var nativePipSourceKeepAliveParent: FrameLayout? = null
    private var nativePipSourceViewportWidth = 0
    private var nativePipSourceViewportHeight = 0
    private var nativeClonePipModeNotified = false
    private var nativePipCleanupInProgress = false
    private var nativePipExitRestorePending = false
    private var nativePipExitAcked = false
    var nativePipExitSnapshot by mutableStateOf<Bitmap?>(null)
        private set
    var nativePipExitSnapshotTabId by mutableStateOf<String?>(null)
        private set
    private var nativePipExitSnapshotCapturePending = false
    private var nativePipExitCaptureGeneration = 0L
    private var nativePipExitAwaitingFirstComposite = false
    private var nativePipExitSourceSession: GeckoSession? = null
    private var nativePipExitSourceAttachedView: GeckoView? = null
    private var nativePipExitUseComposeRebind = false
    private var nativePipExitCompositorReady = false
    private var nativePipExitVideoFrameSeen = false
    private var activityHasWindowFocus = currentActivity()?.hasWindowFocus() ?: false
    private val nativePipRecoveryHandler = Handler(Looper.getMainLooper())
    private var nativePipRecoveryPending = false
    private var nativePipRecoveryRequestStarted = false
    private var nativePipRecoveryTabId: String? = null
    private var nativePipRecoveryTimeout: Runnable? = null
    var nativePipDisplaySession by mutableStateOf<GeckoSession?>(null)
        private set
    val displayedSession: GeckoSession
        get() = nativePipDisplaySession ?: activeTab.session
    private var lastFullscreenTabId: String? = null
    private var lastFullscreenExitAtMs = 0L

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
        restoredSessionState: String? = null,
        initialReferrer: String? = null,
        preserveInitialUrl: Boolean = false
    ) {
        val targetUrl = if (preserveInitialUrl) {
            initialUrl
        } else {
            BrowserNavigationPolicy.normalizeYoutubeUrl(initialUrl)
        }
        val youtubeUrlMigrated = targetUrl != initialUrl
        val sessionSettings = GeckoSessionSettings.Builder()
            .usePrivateMode(privateMode)
            .userAgentMode(GeckoSessionSettings.USER_AGENT_MODE_MOBILE)
            .viewportMode(GeckoSessionSettings.VIEWPORT_MODE_MOBILE)
            .suspendMediaWhenInactive(false)
            .build()
        val session = GeckoSession(sessionSettings)
        session.open(runtime)
        val tab = BrowserTab(
            id = restoredId ?: UUID.randomUUID().toString(),
            session = session,
            isIncognito = privateMode,
            initialUrl = targetUrl,
            initialTitle = restoredTitle ?: if (privateMode) "Приватная вкладка" else "Humshri"
        )
        if (restoredLastActive != null) tab.lastActive = restoredLastActive
        configureSession(tab)
        tabs.add(0, tab)
        if (activate || activeTabId.isBlank()) activeTabId = tab.id

        val restored = if (youtubeUrlMigrated) null else restoredSessionState?.let {
            runCatching { GeckoSession.SessionState.fromString(it) }.getOrNull()
        }
        if (restored != null) {
            session.restoreState(restored)
            tab.serializedSessionState = restoredSessionState
        } else if (!tab.isHome && targetUrl.isNotBlank()) {
            val loader = GeckoSession.Loader().uri(targetUrl)
            initialReferrer
                ?.takeIf { it.startsWith("https://", ignoreCase = true) || it.startsWith("http://", ignoreCase = true) }
                ?.let { referrer -> loader.referrer(referrer) }
            session.load(loader)
            tab.isLoading = true
            if (youtubeUrlMigrated) tab.serializedSessionState = null
        }
        persist()
        if (!privateMode && restoredId == null) {
            PostHog.capture("humshri_tab_created")
            if (targetUrl != BrowserSettingsStore.HOME_URL) {
                PostHog.capture("humshri_navigation_started")
            }
        }
    }

    private fun attachPipLifecycleDiagnostics(tab: BrowserTab) {
        if (tab.isIncognito) return
        val extension = pipDiagnosticsExtension ?: return
        tab.session.getWebExtensionController().setMessageDelegate(
            extension,
            object : WebExtension.MessageDelegate {
                override fun onMessage(
                    nativeApp: String,
                    message: Any,
                    sender: WebExtension.MessageSender
                ): GeckoResult<Any>? {
                    if (nativeApp != PIP_DIAGNOSTICS_NATIVE_APP) return null
                    val senderHost = runCatching { URI(sender.url).host?.lowercase() }.getOrNull()
                    if (senderHost != "youtube.com" && senderHost?.endsWith(".youtube.com") != true) {
                        return null
                    }
                    val payload = message as? JSONObject ?: return null
                    val event = payload.optString("event", "unknown").take(80)
                    val href = BrowserNavigationPolicy.describeNavigationUrl(payload.optString("href"))
                    val referrer = BrowserNavigationPolicy.describeNavigationUrl(payload.optString("referrer"))
                    val frame = payload.optString("frame", "unknown").take(16)
                    val visibility = payload.optString("visibility", "unknown").take(16)
                    val videoState = payload.optJSONObject("video")
                    val video = videoState?.toString()?.take(500) ?: "none"
                    val extra = payload.optJSONObject("extra")?.toString()?.take(300) ?: "{}"
                    PipDiagnostics.record(
                        context,
                        "WEB_VIDEO_EVENT tab=${tab.id} top=${sender.isTopLevel()} frame=$frame event=$event url=$href referrer=$referrer visibility=$visibility video=$video extra=$extra"
                    )
                    updateActiveVideoDurationFromMessage(tab, event, videoState, sender.isTopLevel())
                    if (sender.isTopLevel() &&
                        (event.startsWith("native_exit_fullscreen_") ||
                            event in setOf(
                                "video_playing", "video_loadedmetadata", "video_loadeddata",
                                "video_canplay", "video_canplaythrough", "video_durationchange",
                                "video_node_added", "video_node_reparented"
                            )) &&
                        nativePipExitAwaitingFirstComposite && nativePipExitSourceSession === tab.session &&
                        nativePipExitSourceAttachedView != null) {
                        val controlPort = tab.pipControlPort
                        val probeResult = runCatching {
                            controlPort?.postMessage(
                                JSONObject().put("type", "probeVideoFrame")
                                    .put("videoId", tab.activeVideoElementId ?: 0)
                            )
                        }
                        if (probeResult.isFailure || controlPort == null) {
                            PipDiagnostics.record(
                                context,
                                "NATIVE_PIP_EXIT_VIDEO_FRAME_PROBE_UNAVAILABLE tab=${tab.id} event=$event confirmed=false"
                            )
                        } else {
                            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_VIDEO_FRAME_PROBE_REQUESTED tab=${tab.id} event=$event")
                        }
                    }
                    val videoFrameSignal = YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                        event = event,
                        readyState = videoState?.optInt("readyState", 0) ?: 0,
                        videoWidth = videoState?.optInt("width", 0) ?: 0,
                        videoHeight = videoState?.optInt("height", 0) ?: 0,
                        isPaused = videoState?.optBoolean("paused", false) ?: false
                    )
                    if (sender.isTopLevel() && videoFrameSignal &&
                        nativePipExitAwaitingFirstComposite && nativePipExitSourceSession === tab.session &&
                        nativePipExitSourceAttachedView != null) {
                        nativePipExitVideoFrameSeen = true
                        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_VIDEO_FRAME_SIGNAL tab=${tab.id} event=$event")
                        maybeFinishNativePipExitFrameHold(tab)
                    }
                    val recoveryVideo = videoState
                    if (YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                            event = event,
                            isTopLevel = sender.isTopLevel(),
                            isFullscreen = recoveryVideo?.optBoolean("fullscreen", false) == true ||
                                fullscreenTabId == tab.id,
                            isPaused = recoveryVideo?.optBoolean("paused", true) ?: true,
                            isEnded = recoveryVideo?.optBoolean("ended", true) ?: true,
                            readyState = recoveryVideo?.optInt("readyState", 0) ?: 0,
                            videoWidth = recoveryVideo?.optInt("width", 0) ?: 0,
                            videoHeight = recoveryVideo?.optInt("height", 0) ?: 0
                        )
                    ) {
                        requestNativePipRecoveryForPlayingVideo(tab)
                    }
                    return null
                }

                override fun onConnect(port: WebExtension.Port) {
                    tab.pipControlPort = port
                    port.setDelegate(object : WebExtension.PortDelegate {
                        override fun onDisconnect(disconnectedPort: WebExtension.Port) {
                            if (tab.pipControlPort === disconnectedPort) {
                                tab.pipControlPort = null
                                PipDiagnostics.record(context, "WEB_PIP_CONTROL_DISCONNECTED tab=${tab.id}")
                                if (nativePipExitAwaitingFirstComposite && nativePipExitSourceSession === tab.session &&
                                    nativePipExitSourceAttachedView != null) {
                                    PipDiagnostics.record(
                                        context,
                                        "NATIVE_PIP_EXIT_FRAME_WAIT_CONTROL_DISCONNECTED tab=${tab.id} confirmed=false"
                                    )
                                }
                            }
                        }
                    })
                    PipDiagnostics.record(context, "WEB_PIP_CONTROL_CONNECTED tab=${tab.id}")
                    if (nativePipExitAwaitingFirstComposite && nativePipExitSourceSession === tab.session &&
                        nativePipExitSourceAttachedView != null) {
                        runCatching {
                            port.postMessage(
                                JSONObject().put("type", "probeVideoFrame")
                                    .put("videoId", tab.activeVideoElementId ?: 0)
                            )
                        }
                    }
                    if (tab.pendingPipFullscreenExit) {
                        runCatching { port.postMessage(JSONObject().put("type", "exitFullscreen")) }
                            .onSuccess {
                                tab.pendingPipFullscreenExit = false
                                PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_QUEUED_COMMAND_SENT tab=${tab.id}")
                            }
                            .onFailure { error ->
                                PipDiagnostics.record(
                                    context,
                                    "NATIVE_PIP_FULLSCREEN_EXIT_QUEUED_COMMAND_FAILED ${error.javaClass.simpleName}: ${error.message}"
                                )
                            }
                    }
                }
            },
            PIP_DIAGNOSTICS_NATIVE_APP
        )
        PipDiagnostics.record(context, "WEB_VIDEO_DIAGNOSTICS_ATTACHED tab=${tab.id}")
    }

    private fun maybeFinishNativePipExitFrameHold(tab: BrowserTab) {
        if (!nativePipExitAwaitingFirstComposite || nativePipExitSourceSession !== tab.session ||
            nativePipExitSourceAttachedView == null) return
        if (!nativePipExitCompositorReady || !nativePipExitVideoFrameSeen) return
        nativePipExitAwaitingFirstComposite = false
        nativePipExitSourceSession = null
        nativePipExitSourceAttachedView = null
        nativePipExitCaptureGeneration++
        nativePipExitSnapshotCapturePending = false
        nativePipExitSnapshot = null
        nativePipExitSnapshotTabId = null
        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_READY tab=${tab.id}")
    }

    private fun updateActiveVideoDurationFromMessage(
        tab: BrowserTab,
        event: String,
        video: JSONObject?,
        isTopLevel: Boolean
    ) {
        if (!isTopLevel || video == null) return
        val videoId = video.optInt("videoId", 0)
        if (videoId <= 0) return
        val isFullscreenVideo = video.optBoolean("fullscreen", false) || fullscreenTabId == tab.id
        val readyState = video.optInt("readyState", 0)
        val videoWidth = video.optInt("width", 0)
        val videoHeight = video.optInt("height", 0)
        val currentVideoSource = video.optString("currentSrc").takeIf { it.isNotBlank() }
        if (YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                event = event,
                isFullscreen = isFullscreenVideo,
                isPaused = video.optBoolean("paused", true),
                isEnded = video.optBoolean("ended", false),
                readyState = readyState,
                videoWidth = videoWidth,
                videoHeight = videoHeight
            )
        ) {
            val previousVideoId = tab.activeVideoElementId
            val previousVideoSource = tab.activeVideoSource
            val videoElementChanged = previousVideoId != null && previousVideoId != videoId
            val nativePipActiveForTab = nativePipTabId == tab.id &&
                nativePipSourceSession === tab.session &&
                currentActivity()?.isInPictureInPictureMode == true
            val sourceChanged = YouTubeVideoEventPolicy.shouldScheduleRecoveryForVideoSourceChange(
                previousSource = previousVideoSource,
                currentSource = currentVideoSource,
                nativePipActiveForTab = nativePipActiveForTab
            )
            if (YouTubeVideoEventPolicy.shouldScheduleRecoveryForNewVideoElement(
                    previousVideoId = previousVideoId,
                    currentVideoId = videoId,
                    nativePipActiveForTab = nativePipActiveForTab
                ) || sourceChanged
            ) {
                PipDiagnostics.record(
                    context,
                    "NATIVE_PIP_VIDEO_SOURCE_REPLACED tab=${tab.id} oldVideoId=$previousVideoId newVideoId=$videoId sourceChanged=$sourceChanged"
                )
                scheduleNativePipRecovery(tab, tab.session)
            }
            if (previousVideoId != videoId) {
                PipDiagnostics.record(
                    context,
                    "ACTIVE_FULLSCREEN_VIDEO_CHANGED tab=${tab.id} oldVideoId=$previousVideoId newVideoId=$videoId event=$event"
                )
                tab.activeVideoDurationMs = 0L
                if (videoElementChanged && activeMediaTabId == tab.id) {
                    fullscreenMediaDurationSession = null
                    fullscreenMediaDurationMs = 0L
                    mediaDurationMs = 0L
                    PipDiagnostics.record(context, "MEDIA_DURATION_RESET_FOR_VIDEO_CHANGE tab=${tab.id} videoId=$videoId")
                }
            }
            tab.activeVideoElementId = videoId
            if (currentVideoSource != null) tab.activeVideoSource = currentVideoSource
            video.optLong("duration", -1L).takeIf { it > 0L }?.let {
                tab.activeVideoDurationMs = it
            }
        } else if (event == "video_node_removed" && tab.activeVideoElementId == videoId) {
            tab.activeVideoElementId = null
            tab.activeVideoDurationMs = 0L
            tab.activeVideoSource = null
            if (activeMediaTabId == tab.id) {
                fullscreenMediaDurationSession = null
                fullscreenMediaDurationMs = 0L
                mediaDurationMs = 0L
                PipDiagnostics.record(context, "MEDIA_DURATION_RESET_FOR_VIDEO_REMOVAL tab=${tab.id} videoId=$videoId")
            }
        } else {
            return
        }

        val activeDuration = tab.activeVideoDurationMs
        if (activeMediaTabId == tab.id && mediaPlaying) {
            if (activeDuration > 0L) {
                mediaDurationMs = MediaSessionDurationPolicy.resolveDurationMs(
                    positionStateDurationMs = mediaDurationMs,
                    fullscreenElementDurationMs = if (fullscreenMediaDurationSession === activeMediaSession) {
                        fullscreenMediaDurationMs
                    } else 0L,
                    activeVideoElementDurationMs = activeDuration
                )
                PipDiagnostics.record(
                    context,
                    "MEDIA_DURATION_FROM_VIDEO_ELEMENT tab=${tab.id} videoId=${tab.activeVideoElementId} durationMs=$activeDuration event=$event"
                )
                updateSystemMediaPosition()
            } else {
                updateSystemMediaPosition()
            }
        }
    }

    private fun configureSession(tab: BrowserTab) {
        attachPipLifecycleDiagnostics(tab)
        tab.session.setContentDelegate(object : GeckoSession.ContentDelegate {
            override fun onTitleChange(session: GeckoSession, title: String?) {
                if (title.isNullOrBlank()) return
                tab.title = if (tab.isIncognito) "Приватная вкладка" else title
                tab.lastActive = System.currentTimeMillis()
                if (!tab.isIncognito) library.updateLatestHistoryTitle(tab.url, title)
                persist()
            }

            override fun onFullScreen(session: GeckoSession, fullScreen: Boolean) {
                if (session !== tab.session) {
                    PipDiagnostics.record(context, "FULLSCREEN_CALLBACK_IGNORED staleSession=true tab=${tab.id}")
                    return
                }
                if (fullScreen) {
                    fullscreenTabId = tab.id
                    lastFullscreenTabId = tab.id
                    lastFullscreenExitAtMs = 0L
                } else if (fullscreenTabId == tab.id) {
                    fullscreenTabId = null
                    lastFullscreenTabId = tab.id
                    lastFullscreenExitAtMs = SystemClock.elapsedRealtime()
                }
                PipDiagnostics.record(context, "FULLSCREEN_CALLBACK full=$fullScreen tab=${tab.id} active=$activeTabId fullscreenTab=$fullscreenTabId lastFullscreenTab=$lastFullscreenTabId")
            }

            override fun onFirstComposite(session: GeckoSession) {
                if (session !== tab.session) return
                if (!nativePipExitAwaitingFirstComposite || nativePipExitSourceSession !== session ||
                    nativePipExitSourceAttachedView == null) return
                nativePipExitCompositorReady = true
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_SOURCE_FIRST_COMPOSITE tab=${tab.id}")
                maybeFinishNativePipExitFrameHold(tab)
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
                if (tab.isIncognito) {
                    downloadTransfer.accept(response, true, downloads)
                } else if (settings.askDownloadLocation) {
                    val request = downloadTransfer.requestDestination(response, downloads)
                    if (request != null) {
                        if (pendingDownloadDestination == null) {
                            pendingDownloadDestination = request
                        } else {
                            queuedDownloadDestinations.addLast(request)
                        }
                    }
                } else {
                    downloadTransfer.accept(response, false, downloads, settings.downloadDirectoryUri)
                }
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
                    if (tab.url != url) {
                        tab.activeVideoElementId = null
                        tab.activeVideoDurationMs = 0L
                        tab.activeVideoSource = null
                    }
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
                val requestedUri = request.uri
                val mobileYoutubeUri = requestedUri?.let(BrowserNavigationPolicy::normalizeYoutubeUrl)
                val desktopYoutubeRedirect = requestedUri?.let(
                    BrowserNavigationPolicy::isDesktopYoutubeAppRequest
                ) == true
                val normalizeYoutube = BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
                    hasUserGesture = request.hasUserGesture,
                    isRedirect = request.isRedirect,
                    desktopYoutubeAppRequest = desktopYoutubeRedirect,
                    triggerUri = request.triggerUri,
                    targetUri = requestedUri
                )
                val isYoutubeTarget = requestedUri.contains("youtube.com", ignoreCase = true)
                val navigationTarget = if (
                    normalizeYoutube && !mobileYoutubeUri.isNullOrBlank()
                ) mobileYoutubeUri else requestedUri

                if (isYoutubeTarget) {
                    PipDiagnostics.record(
                        context,
                        "NAV_YOUTUBE_REQUEST tab=${tab.id} targetType=${request.target} redirect=${request.isRedirect} gesture=${request.hasUserGesture} trigger=${BrowserNavigationPolicy.describeNavigationUrl(request.triggerUri)} target=${BrowserNavigationPolicy.describeNavigationUrl(requestedUri)} normalized=${BrowserNavigationPolicy.describeNavigationUrl(navigationTarget)} normalize=${normalizeYoutube}"
                    )
                }

                if (request.target == GeckoSession.NavigationDelegate.TARGET_WINDOW_NEW) {
                    if ((!request.hasUserGesture && !(request.isRedirect && normalizeYoutube)) ||
                        requestedUri.isBlank()
                    ) {
                        return GeckoResult.fromValue(AllowOrDeny.DENY)
                    }
                    if (settings.openLinksInNewTab) {
                        createTab(
                            privateMode = tab.isIncognito,
                            initialUrl = navigationTarget,
                            activate = !settings.openNewTabsInBackground,
                            initialReferrer = request.triggerUri,
                            preserveInitialUrl = isYoutubeTarget
                        )
                    } else {
                        navigateTab(
                            tab,
                            navigationTarget,
                            referrer = request.triggerUri,
                            preserveInitialUrl = isYoutubeTarget
                        )
                    }
                    return GeckoResult.fromValue(AllowOrDeny.DENY)
                }

                if (normalizeYoutube &&
                    !mobileYoutubeUri.isNullOrBlank() && mobileYoutubeUri != requestedUri
                ) {
                    Log.i("HumshriGecko", "Routing YouTube navigation to mobile host with original referrer")
                    val loader = GeckoSession.Loader().uri(mobileYoutubeUri)
                    request.triggerUri
                        ?.takeIf { it.startsWith("https://", ignoreCase = true) || it.startsWith("http://", ignoreCase = true) }
                        ?.let { referrer -> loader.referrer(referrer) }
                    session.load(loader)
                    return GeckoResult.fromValue(AllowOrDeny.DENY)
                }
                return null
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
                if (activeMediaSession !== mediaSession) {
                    fullscreenMediaDurationSession = null
                    fullscreenMediaDurationMs = 0L
                    mediaPositionMs = -1L
                    mediaDurationMs = 0L
                }
                activeMediaSession = mediaSession
                activeMediaTabId = tab.id
                tab.mediaSession = mediaSession
            }

            override fun onAudioSessionTypeChanged(
                session: GeckoSession,
                mediaSession: MediaSession,
                type: String
            ) {
                if (session !== tab.session) return
                mediaSessionTypes[mediaSession] = type
                PipDiagnostics.record(context, "AUDIO_SESSION_TYPE_CHANGED tab=${tab.id} type=$type")
                audioFocusController.onSessionTypeChanged(mediaSession, type)
            }

            override fun onDeactivated(session: GeckoSession, mediaSession: MediaSession) {
                PipDiagnostics.record(
                    context,
                    "MEDIA_SESSION_DEACTIVATED_CALLBACK tab=${tab.id} sessionMatches=${session === tab.session} mediaSessionMatches=${activeMediaSession === mediaSession} playing=${mediaPlaying || tab.isMediaPlaying}"
                )
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                // Gecko can deactivate a MediaSession while its owning tab is no longer
                // attached to the visible GeckoView. Deactivation alone is not proof that
                // playback stopped; onPause/onStop are the authoritative state callbacks.
                if (tab.isMediaPlaying || mediaPlaying) {
                    Log.i("HumshriGecko", "MediaSession deactivated while playback remains active; retaining controls for tab=${tab.id}")
                    updateSystemMediaSession(mediaPlaying)
                    return
                }
                audioFocusController.onSessionDeactivated(mediaSession)
                if (fullscreenMediaDurationSession === mediaSession) {
                    fullscreenMediaDurationSession = null
                    fullscreenMediaDurationMs = 0L
                }
                tab.activeVideoElementId = null
                tab.activeVideoDurationMs = 0L
                tab.activeVideoSource = null
                activeMediaSession = null
                activeMediaTabId = null
                tab.mediaSession = null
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

            override fun onFullscreen(
                session: GeckoSession,
                mediaSession: MediaSession,
                enabled: Boolean,
                metadata: MediaSession.ElementMetadata?
            ) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                val duration = metadata?.duration
                    ?.takeIf { it.isFinite() && it > 0.0 }
                    ?.let { (it * 1000.0).toLong() }
                    ?: 0L
                if (enabled && duration > 0L) {
                    tab.activeVideoElementId = null
                    tab.activeVideoDurationMs = 0L
                    fullscreenMediaDurationSession = mediaSession
                    fullscreenMediaDurationMs = duration
                    mediaDurationMs = MediaSessionDurationPolicy.resolveDurationMs(
                        positionStateDurationMs = mediaDurationMs,
                        fullscreenElementDurationMs = duration,
                        activeVideoElementDurationMs = 0L
                    )
                    PipDiagnostics.record(
                        context,
                        "MEDIA_FULLSCREEN_ELEMENT_DURATION tab=${tab.id} durationMs=$duration width=${metadata?.width} height=${metadata?.height} videoTracks=${metadata?.videoTrackCount}"
                    )
                    if (mediaPlaying) updateSystemMediaPosition()
                } else {
                    PipDiagnostics.record(
                        context,
                        "MEDIA_FULLSCREEN_ELEMENT_STATE tab=${tab.id} enabled=$enabled durationMs=$duration"
                    )
                }
            }

            override fun onPlay(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session) return
                activeMediaSession = mediaSession
                activeMediaTabId = tab.id
                mediaPlaying = true
                tab.isMediaPlaying = true
                tab.mediaSession = mediaSession
                Log.i("HumshriGecko", "Media PLAY tab=" + tab.id)
                PipDiagnostics.record(context, "MEDIA_PLAY tab=${tab.id} active=$activeTabId fullscreen=${fullscreenTabId == tab.id}")
                tab.session.setPriorityHint(GeckoSession.PRIORITY_HIGH)
                audioFocusController.onPlaybackStarted(
                    mediaSession,
                    tab.id,
                    mediaSessionTypes[mediaSession] ?: "auto"
                )
                mediaDurationMs = MediaSessionDurationPolicy.resolveDurationMs(
                    positionStateDurationMs = mediaDurationMs,
                    fullscreenElementDurationMs = if (fullscreenMediaDurationSession === mediaSession) {
                        fullscreenMediaDurationMs
                    } else 0L,
                    activeVideoElementDurationMs = tab.activeVideoDurationMs
                )
                updateSystemMediaSession(true)
            }

            override fun onPause(session: GeckoSession, mediaSession: MediaSession) {
                PipDiagnostics.record(
                    context,
                    "MEDIA_PAUSE_CALLBACK_RECEIVED tab=${tab.id} sessionMatches=${session === tab.session} mediaSessionMatches=${activeMediaSession === mediaSession}"
                )
                if (session !== tab.session || activeMediaSession !== mediaSession) {
                    PipDiagnostics.record(context, "MEDIA_PAUSE_CALLBACK_IGNORED tab=${tab.id} reason=stale_session_identity")
                    return
                }
                mediaPlaying = false
                tab.isMediaPlaying = false
                Log.i("HumshriGecko", "Media PAUSE tab=" + tab.id)
                PipDiagnostics.record(context, "MEDIA_PAUSE tab=${tab.id} active=$activeTabId")
                tab.session.setPriorityHint(GeckoSession.PRIORITY_DEFAULT)
                audioFocusController.onPlaybackPaused(mediaSession)
                updateSystemMediaSession(false)
            }

            override fun onPositionState(
                session: GeckoSession,
                mediaSession: MediaSession,
                state: MediaSession.PositionState
            ) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                val positionStateDurationMs = if (state.duration.isFinite() && state.duration > 0.0) {
                    (state.duration * 1000.0).toLong()
                } else 0L
                val fullscreenElementDurationMs = if (fullscreenMediaDurationSession === mediaSession) {
                    fullscreenMediaDurationMs
                } else 0L
                val resolvedDurationMs = MediaSessionDurationPolicy.resolveDurationMs(
                    positionStateDurationMs = positionStateDurationMs,
                    fullscreenElementDurationMs = fullscreenElementDurationMs,
                    activeVideoElementDurationMs = tab.activeVideoDurationMs
                )
                if (resolvedDurationMs > 0L) mediaDurationMs = resolvedDurationMs
                val durationDiagnosticKey = "${tab.id}:$positionStateDurationMs:$fullscreenElementDurationMs:${tab.activeVideoDurationMs}:$resolvedDurationMs"
                if (durationDiagnosticKey != lastMediaDurationDiagnosticKey) {
                    lastMediaDurationDiagnosticKey = durationDiagnosticKey
                    PipDiagnostics.record(
                        context,
                        "MEDIA_DURATION_SOURCES tab=${tab.id} positionStateMs=$positionStateDurationMs fullscreenElementMs=$fullscreenElementDurationMs activeVideoElementMs=${tab.activeVideoDurationMs} resolvedMs=$resolvedDurationMs"
                    )
                }
                if (state.position.isFinite() && state.position >= 0.0) {
                    mediaPositionMs = (state.position * 1000.0).toLong()
                }
                mediaPlaybackRate = state.playbackRate.takeIf { it.isFinite() }?.toFloat() ?: 1f
                updateSystemMediaPosition()
            }

            override fun onStop(session: GeckoSession, mediaSession: MediaSession) {
                if (session !== tab.session || activeMediaSession !== mediaSession) return
                mediaPlaying = false
                tab.isMediaPlaying = false
                tab.mediaSession = null
                audioFocusController.onPlaybackStopped(mediaSession)
                if (fullscreenMediaDurationSession === mediaSession) {
                    fullscreenMediaDurationSession = null
                    fullscreenMediaDurationMs = 0L
                }
                tab.activeVideoElementId = null
                tab.activeVideoDurationMs = 0L
                tab.activeVideoSource = null
                mediaPositionMs = -1L
                mediaDurationMs = 0L
                activeMediaSession = null
                activeMediaTabId = null
                tab.session.setPriorityHint(GeckoSession.PRIORITY_DEFAULT)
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
                    val eligibleFullscreenTransition = isFullscreenPipEligible(tab.id)
                    val nativeHomeHandoff = PictureInPicturePolicy.shouldAcceptNativeGeckoCallback(
                        nativeTabMatches = nativePipTabId == tab.id,
                        requestPending = pipRequestPending,
                        activityInPictureInPicture = currentActivity()?.isInPictureInPictureMode == true
                    )
                    val nativePipRecovery = nativePipRecoveryPending &&
                        nativePipRecoveryRequestStarted &&
                        nativePipRecoveryTabId == tab.id &&
                        nativePipSourceSession === session &&
                        currentActivity()?.isInPictureInPictureMode == true
                    val rejectReason = when {
                        session !== tab.session -> "stale_session"
                        tab.id != activeTabId -> "inactive_tab"
                        !eligibleFullscreenTransition && !nativeHomeHandoff -> "not_fullscreen_eligible"
                        placementToken.isBlank() -> "blank_placement_token"
                        HumshriPipSessionHolder.hasActiveSession ||
                            (nativePipCloneSession != null && !nativePipRecovery) -> "pip_session_already_active"
                        else -> null
                    }
                    PipDiagnostics.record(context, "GECKO_ENTER_CALLBACK tab=${tab.id} active=$activeTabId fullscreen=${fullscreenTabId == tab.id} recentFullscreen=${lastFullscreenTabId == tab.id} pending=$pipRequestPending nativeHomeHandoff=$nativeHomeHandoff recovery=$nativePipRecovery eligible=$eligibleFullscreenTransition tokenPresent=${placementToken.isNotBlank()} video=${videoDetails.videoWidth}x${videoDetails.videoHeight} reject=${rejectReason ?: "none"}")
                    if (rejectReason != null) {
                        Log.w("HumshriGecko", "Rejected PiP callback: reason=$rejectReason tab=${tab.id}")
                        pipRequestPending = false
                        return
                    }
                    Log.i("HumshriGecko", "Accepted Gecko PiP callback for fullscreen tab=${tab.id}")
                    openPictureInPicture(tab, placementToken, videoDetails)
                }

                override fun onExitPictureInPicture(session: GeckoSession) {
                    PipDiagnostics.record(context, "GECKO_EXIT_CALLBACK tab=${tab.id} currentSession=${session === tab.session}")
                    if (session === tab.session) {
                        if (nativePipSourceSession === session) {
                            val activity = currentActivity()
                            val recoveryScheduled = scheduleNativePipRecovery(tab, session)
                            if (!recoveryScheduled) {
                                finishNativePipClone(notifyGecko = false, captureExitFrame = true)
                                if (activity?.isInPictureInPictureMode == true) {
                                    runCatching { activity.moveTaskToBack(true) }
                                    PipDiagnostics.record(context, "NATIVE_PIP_CLOSED_BY_GECKO_VIDEO_EXIT")
                                }
                            }
                        } else {
                            HumshriPipSessionHolder.closeFromGecko(session)
                        }
                    }
                }
            }
        )
    }

    private fun recoverCrashedSession(tab: BrowserTab, crashedSession: GeckoSession) {
        if (HumshriPipSessionHolder.isSourceSession(crashedSession)) {
            HumshriPipSessionHolder.closeFromGecko(crashedSession)
        }
        if (activeMediaTabId == tab.id) {
            activeMediaSession = null
            activeMediaTabId = null
            mediaPlaying = false
            GeckoMediaPlaybackService.stop(context)
        }

        val normalizedTabUrl = BrowserNavigationPolicy.normalizeYoutubeUrl(tab.url)
        val youtubeUrlMigrated = normalizedTabUrl != tab.url
        if (youtubeUrlMigrated) {
            tab.url = normalizedTabUrl
            tab.serializedSessionState = null
        }
        val restoredState = if (youtubeUrlMigrated) null else tab.serializedSessionState?.let {
            runCatching { GeckoSession.SessionState.fromString(it) }.getOrNull()
        }
        val replacement = GeckoSession(
            GeckoSessionSettings.Builder()
                .usePrivateMode(tab.isIncognito)
                .userAgentMode(GeckoSessionSettings.USER_AGENT_MODE_MOBILE)
                .viewportMode(GeckoSessionSettings.VIEWPORT_MODE_MOBILE)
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
                replacement.loadUri(normalizedTabUrl)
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

    private fun clearNativePipRecovery(reason: String) {
        nativePipRecoveryTimeout?.let(nativePipRecoveryHandler::removeCallbacks)
        nativePipRecoveryTimeout = null
        val wasPending = nativePipRecoveryPending
        nativePipRecoveryPending = false
        nativePipRecoveryRequestStarted = false
        nativePipRecoveryTabId = null
        if (wasPending) {
            PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_CLEARED reason=$reason")
        }
    }

    private fun scheduleNativePipRecovery(tab: BrowserTab, source: GeckoSession): Boolean {
        val activity = currentActivity() ?: return false
        if (!activity.isInPictureInPictureMode ||
            nativePipSourceSession !== source ||
            nativePipCloneSession == null ||
            nativePipTabId != tab.id
        ) {
            return false
        }
        if (nativePipRecoveryPending) {
            PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_ALREADY_PENDING tab=${tab.id}")
            return true
        }

        nativePipRecoveryPending = true
        nativePipRecoveryRequestStarted = false
        nativePipRecoveryTabId = tab.id
        PipDiagnostics.record(
            context,
            "NATIVE_PIP_RECOVERY_SCHEDULED tab=${tab.id} graceMs=$NATIVE_PIP_RECOVERY_GRACE_MS cloneRetained=true"
        )
        val timeout = Runnable {
            if (!nativePipRecoveryPending ||
                nativePipRecoveryTabId != tab.id ||
                nativePipSourceSession !== source
            ) return@Runnable

            PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_TIMEOUT tab=${tab.id}")
            clearNativePipRecovery("timeout")
            finishNativePipClone(notifyGecko = false)
            if (activity.isInPictureInPictureMode && !activity.isFinishing) {
                runCatching { activity.moveTaskToBack(true) }
                    .onSuccess { PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_FALLBACK_CLOSED") }
                    .onFailure { PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_FALLBACK_CLOSE_ERROR ${it.javaClass.simpleName}: ${it.message}") }
            }
        }
        nativePipRecoveryTimeout = timeout
        nativePipRecoveryHandler.postDelayed(timeout, NATIVE_PIP_RECOVERY_GRACE_MS)
        return true
    }

    private fun requestNativePipRecoveryForPlayingVideo(tab: BrowserTab) {
        nativePipRecoveryHandler.post {
            if (!nativePipRecoveryPending ||
                nativePipRecoveryRequestStarted ||
                nativePipRecoveryTabId != tab.id
            ) return@post

            val source = nativePipSourceSession
            val activity = currentActivity()
            if (source == null || !source.isOpen || activity?.isInPictureInPictureMode != true) {
                clearNativePipRecovery("source_or_activity_unavailable")
                return@post
            }

            nativePipRecoveryRequestStarted = true
            PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_VIDEO_PLAYING tab=${tab.id} requestFreshToken=true")
            try {
                source.getSessionPictureInPicture().request().accept(
                    { _: Void? ->
                        nativePipRecoveryHandler.post {
                            PipDiagnostics.record(
                                context,
                                "NATIVE_PIP_RECOVERY_REQUEST_COMPLETED tab=${tab.id} pendingClone=${nativePipPendingCloneSession != null} firstFrameGate=true"
                            )
                            completeNativePipCloneReplacement(tab.id)
                        }
                    },
                    { error: Throwable? ->
                        nativePipRecoveryHandler.post {
                            PipDiagnostics.record(
                                context,
                                "NATIVE_PIP_RECOVERY_REQUEST_FAILED tab=${tab.id} type=${error?.javaClass?.simpleName} message=${error?.message}"
                            )
                            rollbackNativePipReplacement("request_failed")
                            nativePipRecoveryRequestStarted = false
                        }
                    }
                )
            } catch (error: Throwable) {
                PipDiagnostics.record(
                    context,
                    "NATIVE_PIP_RECOVERY_REQUEST_THROW tab=${tab.id} type=${error.javaClass.simpleName} message=${error.message}"
                )
                rollbackNativePipReplacement("request_threw")
                nativePipRecoveryRequestStarted = false
            }
        }
    }

    private fun completeNativePipCloneReplacement(tabId: String) {
        val activity = currentActivity()
        val source = nativePipSourceSession
        val previousClone = nativePipCloneSession
        val previousView = nativePipCloneView ?: attachedGeckoView
        val replacementClone = nativePipPendingCloneSession
        val replacementView = nativePipPendingCloneView

        if (!nativePipRecoveryPending ||
            !nativePipRecoveryRequestStarted ||
            nativePipRecoveryTabId != tabId ||
            source == null ||
            previousClone == null ||
            previousView == null ||
            replacementClone == null ||
            replacementView == null ||
            activity?.isInPictureInPictureMode != true ||
            replacementView.getSession() !== replacementClone
        ) {
            PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_READY_REJECTED staleOrIncomplete=true")
            rollbackNativePipReplacement("stale_ready_callback")
            return
        }

        // The Gecko actor resolves request() only after requestVideoFrameCallback
        // has observed the first image in the replacement PiP video container.
        replacementView.alpha = 1f
        PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_FIRST_FRAME_READY overlayRevealed=true")

        // The initial Compose GeckoView remains bound to nativePipDisplaySession.
        // Keep that first clone alive as a last-frame underlay. Later temporary
        // overlays can be retired once their successor is ready.
        if (previousView !== attachedGeckoView) {
            if (previousView.getSession() === previousClone) {
                runCatching { previousView.releaseSession() }
            }
            runCatching { previousClone.compositorController.onPipModeChanged(false) }
            runCatching { previousClone.close() }
            runCatching { (previousView.parent as? ViewGroup)?.removeView(previousView) }
        }

        nativePipCloneSession = replacementClone
        nativePipCloneView = replacementView
        nativePipPendingCloneSession = null
        nativePipPendingCloneView = null
        clearNativePipRecovery("replacement_first_frame_ready")
        if (!nativeClonePipModeNotified) notifyNativeClonePipMode()
        PipDiagnostics.record(
            context,
            "NATIVE_PIP_REPLACEMENT_COMMITTED underlayRetained=${previousView === attachedGeckoView} activeOverlay=true"
        )
    }

    private fun rollbackNativePipReplacement(reason: String, expectedClone: GeckoSession? = null) {
        val pendingClone = nativePipPendingCloneSession?.takeIf {
            expectedClone == null || it === expectedClone
        } ?: expectedClone
        val pendingView = if (pendingClone != null && pendingClone === nativePipPendingCloneSession) {
            nativePipPendingCloneView
        } else {
            null
        }

        pendingView?.let { view ->
            if (view.getSession() === pendingClone) {
                runCatching { view.releaseSession() }
            }
        }
        if (pendingView != null) {
            runCatching { (pendingView.parent as? ViewGroup)?.removeView(pendingView) }
        }
        if (pendingClone != null && pendingClone !== nativePipCloneSession) {
            runCatching { pendingClone.compositorController.onPipModeChanged(false) }
            runCatching { pendingClone.close() }
        }
        if (pendingClone === nativePipPendingCloneSession) {
            nativePipPendingCloneSession = null
            nativePipPendingCloneView = null
        }
        PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_ROLLED_BACK reason=$reason")
    }

    private fun createNativePipReplacementView(activity: Activity, currentView: GeckoView): GeckoView {
        val parent = nativePipSourceKeepAliveParent
            ?: (activity.findViewById<ViewGroup>(android.R.id.content) as? FrameLayout)
            ?: throw IllegalStateException("Native PiP root FrameLayout is unavailable")
        val metrics = activity.resources.displayMetrics
        val width = currentView.width.takeIf { it > 0 }
            ?: nativePipSourceViewportWidth.takeIf { it > 0 }
            ?: metrics.widthPixels
        val height = currentView.height.takeIf { it > 0 }
            ?: nativePipSourceViewportHeight.takeIf { it > 0 }
            ?: metrics.heightPixels
        if (width <= 0 || height <= 0) {
            throw IllegalStateException("Native PiP replacement viewport is invalid: ${width}x${height}")
        }

        val replacementView = GeckoView(activity).apply {
            setViewBackend(GeckoView.BACKEND_TEXTURE_VIEW)
            alpha = 0f
            isClickable = false
            isFocusable = false
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        }
        parent.addView(
            replacementView,
            FrameLayout.LayoutParams(width, height, Gravity.TOP or Gravity.START)
        )
        replacementView.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY)
        )
        replacementView.layout(0, 0, width, height)
        PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_VIEW_CREATED size=${width}x${height} alpha=0")
        return replacementView
    }

    private fun notifyNativeClonePipMode() {
        val clone = nativePipCloneSession ?: return
        val activity = currentActivity()
        if (activity?.isInPictureInPictureMode != true || nativeClonePipModeNotified) return
        runCatching { clone.compositorController.onPipModeChanged(true) }
            .onSuccess {
                nativeClonePipModeNotified = true
                PipDiagnostics.record(context, "NATIVE_CLONE_COMPOSITOR_PIP_MODE true")
            }
            .onFailure { error ->
                PipDiagnostics.record(context, "NATIVE_CLONE_COMPOSITOR_PIP_MODE_ERROR ${error.javaClass.simpleName}: ${error.message}")
                Log.w("HumshriGecko", "Unable to notify Gecko PiP clone compositor", error)
            }
    }

    private fun prepareNativePipSourceView(activity: Activity, source: GeckoSession): Boolean {
        if (nativePipSourceKeepAliveView != null) return true
        val mainView = attachedGeckoView ?: return false
        val parent = activity.findViewById<ViewGroup>(android.R.id.content) as? FrameLayout
            ?: return false
        val metrics = activity.resources.displayMetrics
        val width = mainView.width.takeIf { it > 0 } ?: metrics.widthPixels
        val height = mainView.height.takeIf { it > 0 } ?: metrics.heightPixels
        if (width <= 0 || height <= 0) return false

        nativePipExitCaptureGeneration++
        nativePipExitSnapshotCapturePending = false
        nativePipExitSnapshot = null
        nativePipExitSnapshotTabId = null
        nativePipExitAwaitingFirstComposite = false
        nativePipExitSourceSession = null
        nativePipExitSourceAttachedView = null
        nativePipExitUseComposeRebind = false
        nativePipExitCompositorReady = false
        nativePipExitVideoFrameSeen = false

        val keepAliveView = GeckoView(activity)
        keepAliveView.setViewBackend(GeckoView.BACKEND_TEXTURE_VIEW)
        keepAliveView.alpha = 0f
        keepAliveView.isClickable = false
        keepAliveView.isFocusable = false
        keepAliveView.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        var mainViewReleased = false
        try {
            source.getSessionPictureInPicture().setKeepActive(true)
            parent.addView(
                keepAliveView,
                0,
                FrameLayout.LayoutParams(width, height, Gravity.TOP or Gravity.START)
            )
            keepAliveView.measure(
                View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY)
            )
            keepAliveView.layout(0, 0, width, height)
            mainView.releaseSession()
            mainViewReleased = true
            keepAliveView.setSession(source)
            source.setActive(true)

            nativePipSourceKeepAliveView = keepAliveView
            nativePipSourceKeepAliveParent = parent
            nativePipSourceSession = source
            nativePipSourceViewportWidth = width
            nativePipSourceViewportHeight = height
            PipDiagnostics.record(
                context,
                "NATIVE_SOURCE_VIEWPORT_PRESERVED width=$width height=$height mainView=${mainView.width}x${mainView.height} keepAliveLayout=${width}x${height}"
            )
            return true
        } catch (error: Throwable) {
            PipDiagnostics.record(
                context,
                "NATIVE_SOURCE_VIEWPORT_PREPARE_FAILED type=${error.javaClass.simpleName} message=${error.message}"
            )
            runCatching { keepAliveView.releaseSession() }
            if (mainViewReleased) runCatching { mainView.setSession(source) }
            runCatching { parent.removeView(keepAliveView) }
            runCatching { source.getSessionPictureInPicture().setKeepActive(false) }
            return false
        }
    }

    private fun captureNativePipExitFrame() {
        val candidates = listOfNotNull(nativePipCloneView, attachedGeckoView, nativePipSourceKeepAliveView)
        val view = candidates.firstOrNull { it.width > 0 && it.height > 0 } ?: candidates.firstOrNull()
        if (view == null) {
            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURE_SKIPPED noCloneView=true")
            return
        }
        val generation = ++nativePipExitCaptureGeneration
        nativePipExitSnapshotCapturePending = true
        nativePipExitCompositorReady = false
        nativePipExitVideoFrameSeen = false
        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURE_BEGIN view=${view.width}x${view.height}")
        val capture = runCatching { view.capturePixels() }.getOrNull()
        if (capture == null) {
            nativePipExitSnapshotCapturePending = false
            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURE_UNAVAILABLE")
            if (nativePipExitRestorePending && nativePipExitAcked) {
                completeDeferredNativePipExit("exit_frame_capture_unavailable")
            }
            return
        }
        capture.accept(
            { bitmap ->
                if (generation != nativePipExitCaptureGeneration) {
                    bitmap?.let { runCatching { it.recycle() } }
                } else {
                    nativePipExitSnapshotCapturePending = false
                    if (bitmap != null && bitmap.width > 0 && bitmap.height > 0 &&
                        !(nativePipExitCompositorReady && nativePipExitVideoFrameSeen)) {
                        val maxEdge = 960
                        val maxDimension = maxOf(bitmap.width, bitmap.height).coerceAtLeast(1)
                        val snapshot = if (maxDimension > maxEdge) {
                            val scale = maxEdge.toFloat() / maxDimension.toFloat()
                            val width = (bitmap.width * scale).toInt().coerceAtLeast(1)
                            val height = (bitmap.height * scale).toInt().coerceAtLeast(1)
                            runCatching { Bitmap.createScaledBitmap(bitmap, width, height, true) }.getOrNull()
                                ?: bitmap
                        } else bitmap
                        if (snapshot !== bitmap) runCatching { bitmap.recycle() }
                        nativePipExitSnapshot = snapshot
                        nativePipExitSnapshotTabId = nativePipTabId ?: activeMediaTabId ?: activeTabId
                        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURED tab=$nativePipExitSnapshotTabId size=${snapshot.width}x${snapshot.height}")
                    } else {
                        bitmap?.let { runCatching { it.recycle() } }
                        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURE_EMPTY compositorReady=$nativePipExitCompositorReady videoFrameSeen=$nativePipExitVideoFrameSeen")
                    }
                    if (nativePipExitRestorePending && nativePipExitAcked) {
                        completeDeferredNativePipExit("exit_frame_capture_complete")
                    }
                }
            },
            { error ->
                if (generation == nativePipExitCaptureGeneration) {
                    nativePipExitSnapshotCapturePending = false
                    PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FRAME_CAPTURE_FAILED ${error?.javaClass?.simpleName}: ${error?.message}")
                    if (nativePipExitRestorePending && nativePipExitAcked) {
                        completeDeferredNativePipExit("exit_frame_capture_failed")
                    }
                }
            }
        )
    }

    private fun restorePreparedNativePipSourceView() {
        val source = nativePipSourceSession ?: return
        val keepAliveView = nativePipSourceKeepAliveView ?: return
        val mainView = attachedGeckoView
        if (mainView == null) {
            PipDiagnostics.record(context, "NATIVE_SOURCE_VIEWPORT_RESTORE_DEFERRED noMainView=true")
            return
        }

        var sourceRestoredToMain = mainView.getSession() === source
        try {
            keepAliveView.releaseSession()
            if (!sourceRestoredToMain) {
                if (mainView.getSession() != null) mainView.releaseSession()
                mainView.setSession(source)
                sourceRestoredToMain = mainView.getSession() === source
            }
            if (!sourceRestoredToMain) {
                throw IllegalStateException("Source GeckoSession was not attached to the main GeckoView")
            }
            source.setActive(true)
            source.setFocused(true)
        } catch (error: Throwable) {
            PipDiagnostics.record(
                context,
                "NATIVE_SOURCE_VIEWPORT_RESTORE_FAILED type=${error.javaClass.simpleName} message=${error.message}"
            )
            Log.w("HumshriGecko", "Unable to restore source GeckoView after PiP", error)
            if (!sourceRestoredToMain) {
                runCatching {
                    keepAliveView.setSession(source)
                    source.setActive(true)
                }
                PipDiagnostics.record(context, "NATIVE_SOURCE_VIEWPORT_RETAINED_IN_KEEPALIVE")
                return
            }
        }

        runCatching { nativePipSourceKeepAliveParent?.removeView(keepAliveView) }
        val deferred = runCatching {
            source.getSessionPictureInPicture().setKeepActive(false)
        }.getOrDefault(false)
        nativePipSourceKeepAliveView = null
        nativePipSourceKeepAliveParent = null
        nativePipSourceSession = null
        nativePipSourceViewportWidth = 0
        nativePipSourceViewportHeight = 0
        PipDiagnostics.record(
            context,
            "NATIVE_SOURCE_VIEWPORT_RESTORED mainView=${mainView.width}x${mainView.height} deferred=$deferred"
        )
    }

    private fun isActivityForeground(): Boolean {
        val activity = currentActivity() ?: return activityHasWindowFocus
        return !activity.isFinishing &&
            !activity.isDestroyed &&
            !activity.isInPictureInPictureMode &&
            activity.hasWindowFocus()
    }

    private fun finishNativePipClone(notifyGecko: Boolean, captureExitFrame: Boolean = false) {
        if (nativePipExitRestorePending) {
            if (!notifyGecko && nativePipExitUseComposeRebind) {
                nativePipExitAcked = true
                nativePipCleanupInProgress = false
                completeDeferredNativePipExit("gecko_exit_callback_ack")
            } else if (!notifyGecko) {
                completeDeferredNativePipExit("forced_cleanup", force = true)
            }
            return
        }
        clearNativePipRecovery("normal_cleanup")
        val source = nativePipSourceSession
        val clone = nativePipCloneSession ?: nativePipDisplaySession ?: return
        if (nativePipCleanupInProgress) return
        if (source == null) {
            if (!notifyGecko) {
                nativePipExitRestorePending = true
                nativePipExitAcked = true
                nativePipCleanupInProgress = false
                completeDeferredNativePipExit("source_missing", force = true)
            }
            return
        }
        nativePipCleanupInProgress = true
        if (captureExitFrame) {
            nativePipExitUseComposeRebind = true
            captureNativePipExitFrame()
        }
        PipDiagnostics.record(context, "NATIVE_CLONE_CLEANUP_BEGIN notifyGecko=$notifyGecko captureExitFrame=$captureExitFrame")

        val pendingClone = nativePipPendingCloneSession
        val pendingView = nativePipPendingCloneView
        pendingView?.let { view ->
            if (view.getSession() === pendingClone) {
                runCatching { view.releaseSession() }
            }
        }
        if (pendingView != null) {
            runCatching { (pendingView.parent as? ViewGroup)?.removeView(pendingView) }
        }
        if (pendingClone != null && pendingClone !== clone) {
            runCatching { pendingClone.compositorController.onPipModeChanged(false) }
            runCatching { pendingClone.close() }
        }
        nativePipPendingCloneSession = null
        nativePipPendingCloneView = null

        // Keep the source in its existing full-size keep-alive GeckoView while the
        // Activity is backgrounded. Moving it back to the Compose GeckoView here
        // releases/reacquires its compositor surface and can interrupt playback.
        nativePipTabId = null
        pipRequestPending = false
        nativePipExitRestorePending = true
        nativePipExitAcked = false

        val finishAfterGeckoExit: (String) -> Unit = { outcome ->
            if (nativePipExitRestorePending) {
                nativePipExitAcked = true
                nativePipCleanupInProgress = false
                PipDiagnostics.record(context, "NATIVE_CLONE_GECKO_EXIT_$outcome")
                if (!notifyGecko || isActivityForeground()) {
                    completeDeferredNativePipExit("gecko_exit_$outcome", force = !notifyGecko && !captureExitFrame)
                } else {
                val sourceStillKeptAlive = nativePipSourceKeepAliveView?.getSession() === source
                    PipDiagnostics.record(
                        context,
                        "NATIVE_PIP_EXIT_DEFERRED keepAlive=$sourceStillKeptAlive windowFocused=$activityHasWindowFocus"
                    )
                }
            }
        }

        if (notifyGecko && source.isOpen) {
            runCatching {
                source.getSessionPictureInPicture().exit().accept(
                    { _: Void? -> finishAfterGeckoExit("ACK") },
                    { error: Throwable? ->
                        PipDiagnostics.record(
                            context,
                            "NATIVE_CLONE_GECKO_EXIT_ERROR ${error?.javaClass?.simpleName}: ${error?.message}"
                        )
                        finishAfterGeckoExit("ERROR")
                    }
                )
            }.onFailure { error ->
                PipDiagnostics.record(
                    context,
                    "NATIVE_CLONE_GECKO_EXIT_THROW ${error.javaClass.simpleName}: ${error.message}"
                )
                finishAfterGeckoExit("THREW")
            }
        } else {
            finishAfterGeckoExit(if (notifyGecko) "SOURCE_NOT_OPEN" else "SKIPPED")
        }
    }

    private fun completeDeferredNativePipExit(reason: String, force: Boolean = false) {
        if (!nativePipExitRestorePending) return
        if (force) {
            nativePipExitCaptureGeneration++
            nativePipExitSnapshotCapturePending = false
            nativePipExitSnapshot = null
            nativePipExitSnapshotTabId = null
            nativePipExitAwaitingFirstComposite = false
            nativePipExitSourceSession = null
            nativePipExitSourceAttachedView = null
            nativePipExitUseComposeRebind = false
            nativePipExitCompositorReady = false
            nativePipExitVideoFrameSeen = false
            // dispose() must win over an outstanding asynchronous Gecko exit callback.
            nativePipExitAcked = true
            nativePipCleanupInProgress = false
        } else if (!nativePipExitAcked || nativePipCleanupInProgress) {
            return
        }
        if (!force && !isActivityForeground()) return
        if (!force && nativePipExitUseComposeRebind && currentActivity()?.isInPictureInPictureMode == true) {
            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_WAITING_FOR_ANDROID_PIP_MODE_EXIT reason=$reason")
            return
        }
        if (!force && nativePipExitUseComposeRebind && nativePipExitSnapshotCapturePending) {
            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_WAITING_FOR_FRAME_CAPTURE reason=$reason")
            return
        }

        val source = nativePipSourceSession
        val clone = nativePipCloneSession ?: nativePipDisplaySession
        if (source == null || clone == null) {
            if (force) {
                val keepAliveView = nativePipSourceKeepAliveView
                if (keepAliveView?.getSession() != null) {
                    runCatching { keepAliveView.releaseSession() }
                }
                if (keepAliveView != null) {
                    runCatching { (keepAliveView.parent as? ViewGroup)?.removeView(keepAliveView) }
                }
                nativePipCloneSession?.let { runCatching { it.close() } }
                nativePipDisplaySession?.takeIf { it !== nativePipCloneSession }?.let {
                    runCatching { it.close() }
                }
                nativePipSourceSession = null
                nativePipSourceKeepAliveView = null
                nativePipSourceKeepAliveParent = null
                nativePipSourceViewportWidth = 0
                nativePipSourceViewportHeight = 0
                nativePipDisplaySession = null
                nativePipCloneSession = null
                nativePipCloneView = null
                nativePipPendingCloneSession = null
                nativePipPendingCloneView = null
                nativePipTabId = null
                nativeClonePipModeNotified = false
                pipRequestPending = false
                nativePipExitRestorePending = false
                nativePipExitAcked = false
                nativePipCleanupInProgress = false
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FORCE_CLEANED reason=$reason sourceOrCloneMissing=true")
            } else {
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_RESTORE_ABORT reason=$reason sourceOrCloneMissing=true")
                nativePipExitRestorePending = false
                nativePipExitAcked = false
                nativePipCleanupInProgress = false
            }
            return
        }

        val mainView = attachedGeckoView
        if (mainView == null) {
            if (!force) {
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_RESTORE_WAIT reason=$reason mainViewUnavailable=true")
                return
            }

            val keepAliveView = nativePipSourceKeepAliveView
            if (keepAliveView?.getSession() === source) {
                runCatching { keepAliveView.releaseSession() }
            }
            runCatching { source.getSessionPictureInPicture().setKeepActive(false) }
            runCatching { source.setActive(false) }
            if (keepAliveView != null) {
                runCatching { (keepAliveView.parent as? ViewGroup)?.removeView(keepAliveView) }
            }
            val activeView = nativePipCloneView
            if (activeView?.getSession() === clone) {
                runCatching { activeView.releaseSession() }
            }
            if (activeView != null) {
                runCatching { (activeView.parent as? ViewGroup)?.removeView(activeView) }
            }
            nativePipDisplaySession?.takeIf { it !== clone }?.let { oldClone ->
                runCatching { oldClone.compositorController.onPipModeChanged(false) }
                runCatching { oldClone.close() }
            }
            runCatching { clone.compositorController.onPipModeChanged(false) }
            runCatching { clone.close() }
            nativePipSourceSession = null
            nativePipSourceKeepAliveView = null
            nativePipSourceKeepAliveParent = null
            nativePipSourceViewportWidth = 0
            nativePipSourceViewportHeight = 0
            nativePipDisplaySession = null
            nativePipCloneSession = null
            nativePipCloneView = null
            nativePipPendingCloneSession = null
            nativePipPendingCloneView = null
            nativePipTabId = null
            nativeClonePipModeNotified = false
            pipRequestPending = false
            nativePipExitRestorePending = false
            nativePipExitAcked = false
            nativePipCleanupInProgress = false
            PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FORCE_CLEANED reason=$reason mainViewUnavailable=true")
            return
        }

        val sourceTab = tabs.firstOrNull { it.session === source }

        if (nativePipExitUseComposeRebind) {
            nativePipCleanupInProgress = true
            val activeView = nativePipCloneView ?: mainView
            val underlayClone = nativePipDisplaySession?.takeIf { it !== clone }
            val pendingSession = nativePipPendingCloneSession
            val pendingView = nativePipPendingCloneView
            val keepAliveView = nativePipSourceKeepAliveView
            nativePipExitSourceSession = source
            nativePipExitSourceAttachedView = null
            nativePipExitAwaitingFirstComposite =
                nativePipExitSnapshot != null || nativePipExitSnapshotCapturePending
            nativePipExitCompositorReady = false
            nativePipExitVideoFrameSeen = sourceTab == null ||
                                (sourceTab.pipControlPort == null && !sourceTab.isMediaPlaying)

            if (keepAliveView?.getSession() === source) {
                runCatching { keepAliveView.releaseSession() }
            }
            if (keepAliveView != null) {
                runCatching { (keepAliveView.parent as? ViewGroup)?.removeView(keepAliveView) }
            }
            if (mainView.getSession() != null) {
                runCatching { mainView.releaseSession() }
            }
            if (activeView != null && activeView !== mainView) {
                if (activeView.getSession() != null) runCatching { activeView.releaseSession() }
                runCatching { (activeView.parent as? ViewGroup)?.removeView(activeView) }
            }
            if (pendingView != null && pendingView !== mainView && pendingView !== activeView) {
                if (pendingView.getSession() != null) runCatching { pendingView.releaseSession() }
                runCatching { (pendingView.parent as? ViewGroup)?.removeView(pendingView) }
            }
            runCatching { clone.compositorController.onPipModeChanged(false) }
            runCatching { clone.close() }
            underlayClone?.let {
                runCatching { it.compositorController.onPipModeChanged(false) }
                runCatching { it.close() }
            }
            pendingSession?.takeIf { it !== clone && it !== underlayClone }?.let {
                runCatching { it.close() }
            }

            nativePipSourceSession = null
            nativePipSourceKeepAliveView = null
            nativePipSourceKeepAliveParent = null
            nativePipSourceViewportWidth = 0
            nativePipSourceViewportHeight = 0
            nativePipCloneSession = null
            nativePipCloneView = null
            nativePipPendingCloneSession = null
            nativePipPendingCloneView = null
            nativePipTabId = null
            nativeClonePipModeNotified = false
            pipRequestPending = false
            nativePipExitRestorePending = false
            nativePipExitAcked = false
            nativePipCleanupInProgress = false
            nativePipExitUseComposeRebind = false
            nativePipDisplaySession = null
            PipDiagnostics.record(
                context,
                "NATIVE_PIP_EXIT_COMPOSE_REBIND_PREPARED reason=$reason frameHold=$nativePipExitAwaitingFirstComposite portAvailable=${sourceTab?.pipControlPort != null}"
            )
            return
        }

        nativePipCleanupInProgress = true
        val activeView = nativePipCloneView ?: mainView
        val underlayClone = nativePipDisplaySession?.takeIf { it !== clone }
        val sourceAlreadyOnMain = mainView.getSession() === source
        if ((nativePipExitSnapshot != null || nativePipExitSnapshotCapturePending) && !sourceAlreadyOnMain) {
            nativePipExitSourceSession = source
            nativePipExitAwaitingFirstComposite = true
            nativePipExitCompositorReady = false
            nativePipExitVideoFrameSeen = sourceTab == null ||
                (sourceTab.pipControlPort == null && !sourceTab.isMediaPlaying)
        } else if (sourceAlreadyOnMain) {
            nativePipExitSnapshot = null
            nativePipExitSnapshotTabId = null
            nativePipExitSourceSession = null
            nativePipExitAwaitingFirstComposite = false
            nativePipExitCompositorReady = false
            nativePipExitVideoFrameSeen = false
        }

        if (nativePipSourceKeepAliveView != null) {
            restorePreparedNativePipSourceView()
        } else {
            runCatching {
                if (mainView.getSession() !== source) {
                    mainView.releaseSession()
                    mainView.setSession(source)
                }
                source.setActive(true)
                source.setFocused(true)
            }.onFailure { error ->
                PipDiagnostics.record(
                    context,
                    "NATIVE_PIP_EXIT_SOURCE_RESTORE_ERROR ${error.javaClass.simpleName}: ${error.message}"
                )
            }
        }

        if (mainView.getSession() !== source) {
            if (force) {
                val keepAliveView = nativePipSourceKeepAliveView
                if (keepAliveView?.getSession() === source) {
                    runCatching { keepAliveView.releaseSession() }
                }
                runCatching { source.getSessionPictureInPicture().setKeepActive(false) }
                runCatching { source.setActive(false) }
                if (keepAliveView != null) {
                    runCatching { (keepAliveView.parent as? ViewGroup)?.removeView(keepAliveView) }
                }
                if (mainView.getSession() != null) {
                    runCatching { mainView.releaseSession() }
                }
                if (activeView != null && activeView !== mainView) {
                    if (activeView.getSession() === clone) {
                        runCatching { activeView.releaseSession() }
                    }
                    runCatching { (activeView.parent as? ViewGroup)?.removeView(activeView) }
                }
                underlayClone?.let { runCatching { it.close() } }
                runCatching { clone.close() }
                nativePipSourceSession = null
                nativePipSourceKeepAliveView = null
                nativePipSourceKeepAliveParent = null
                nativePipSourceViewportWidth = 0
                nativePipSourceViewportHeight = 0
                nativePipDisplaySession = null
                nativePipCloneSession = null
                nativePipCloneView = null
                nativePipPendingCloneSession = null
                nativePipPendingCloneView = null
                nativePipTabId = null
                nativeClonePipModeNotified = false
                pipRequestPending = false
                nativePipExitRestorePending = false
                nativePipExitAcked = false
                nativePipCleanupInProgress = false
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_FORCE_CLEANED reason=$reason sourceRestoreFailed=true")
            } else {
                nativePipCleanupInProgress = false
                PipDiagnostics.record(context, "NATIVE_PIP_EXIT_RESTORE_WAIT reason=$reason sourceNotAttached=true")
            }
            return
        }

        // If a replacement clone occupied a temporary overlay, remove it only
        // after the source has been restored to the main view.
        if (activeView != null && activeView !== mainView) {
            if (activeView.getSession() === clone) {
                runCatching { activeView.releaseSession() }
            }
            runCatching { (activeView.parent as? ViewGroup)?.removeView(activeView) }
        }
        underlayClone?.let { oldClone ->
            runCatching { oldClone.compositorController.onPipModeChanged(false) }
            runCatching { oldClone.close() }
        }

        nativePipDisplaySession = null
        nativePipCloneSession = null
        nativePipCloneView = null
        nativePipPendingCloneSession = null
        nativePipPendingCloneView = null
        nativeClonePipModeNotified = false
        nativePipTabId = null
        pipRequestPending = false
        nativePipExitRestorePending = false
        nativePipExitAcked = false

        releaseNativePipClone(source, clone, requestFullscreenExit = true)
        PipDiagnostics.record(context, "NATIVE_PIP_EXIT_RESTORED reason=$reason")
    }

    private fun releaseNativePipClone(
        source: GeckoSession,
        clone: GeckoSession,
        requestFullscreenExit: Boolean
    ) {
        runCatching { clone.compositorController.onPipModeChanged(false) }
        runCatching { clone.close() }
        val wasDeactivationDeferred = runCatching {
            source.getSessionPictureInPicture().setKeepActive(false)
        }.getOrDefault(false)
        if (attachedGeckoView?.getSession() !== source || wasDeactivationDeferred) {
            if (attachedGeckoView?.getSession() !== source) runCatching { source.setActive(false) }
        }
        nativePipCleanupInProgress = false
        val sourceVisible = attachedGeckoView?.getSession() === source
        PipDiagnostics.record(context, "NATIVE_CLONE_CLEANUP_COMPLETE sourceVisible=$sourceVisible deferred=$wasDeactivationDeferred")
        if (requestFullscreenExit && sourceVisible) {
            val sourceTab = tabs.firstOrNull { it.session === source }
            val port = sourceTab?.pipControlPort
            if (sourceTab == null) {
                PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_NOT_SENT reason=source_tab_unavailable")
            } else {
                sourceTab.pendingPipFullscreenExit = true
                if (port == null) {
                    PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_QUEUED reason=control_port_unavailable")
                } else {
                    runCatching {
                        port.postMessage(JSONObject().put("type", "exitFullscreen"))
                    }.onSuccess {
                        sourceTab.pendingPipFullscreenExit = false
                        PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_COMMAND_SENT tab=${sourceTab.id}")
                    }.onFailure { error ->
                        PipDiagnostics.record(
                            context,
                            "NATIVE_PIP_FULLSCREEN_EXIT_COMMAND_FAILED ${error.javaClass.simpleName}: ${error.message}"
                        )
                    }
                }
            }
        }
    }

    private fun openPictureInPicture(
        sourceTab: BrowserTab,
        placementToken: String,
        videoDetails: PictureInPictureController.VideoDetails
    ) {
        val activity = currentActivity()
        val earlyReason = when {
            Build.VERSION.SDK_INT < Build.VERSION_CODES.O -> "sdk_below_26"
            activity == null -> "context_not_activity"
            HumshriPipSessionHolder.hasActiveSession -> "pip_session_already_active"
            else -> null
        }
        PipDiagnostics.record(context, "OPEN_PIP_BEGIN tab=${sourceTab.id} activity=${activity?.javaClass?.simpleName ?: "null"} sdk=${Build.VERSION.SDK_INT} tokenPresent=${placementToken.isNotBlank()} video=${videoDetails.videoWidth}x${videoDetails.videoHeight} reject=${earlyReason ?: "none"}")
        if (earlyReason != null) {
            pipRequestPending = false
            return
        }

        val width = videoDetails.videoWidth.takeIf { it > 0 } ?: 16
        val height = videoDetails.videoHeight.takeIf { it > 0 } ?: 9
        val clone = GeckoSession(
            GeckoSessionSettings.Builder()
                .pictureInPictureToken(placementToken)
                .suspendMediaWhenInactive(false)
                .build()
        )
        try {
            PipDiagnostics.record(context, "PIP_CLONE_OPEN_BEGIN")
            clone.open(runtime)
            PipDiagnostics.record(context, "PIP_CLONE_OPEN_OK")
            if (nativePipTabId == sourceTab.id) {
                val recoveringNativePip = nativePipRecoveryPending &&
                    nativePipRecoveryRequestStarted &&
                    nativePipRecoveryTabId == sourceTab.id &&
                    nativePipSourceSession === sourceTab.session &&
                    activity!!.isInPictureInPictureMode
                val previousClone = nativePipCloneSession
                if (previousClone != null && !recoveringNativePip) {
                    throw IllegalStateException("Native PiP clone already exists outside recovery")
                }
                PipDiagnostics.record(context, "NATIVE_CLONE_ATTACH_BEGIN tab=${sourceTab.id} recovery=$recoveringNativePip")
                sourceTab.session.getSessionPictureInPicture().setKeepActive(true)

                if (recoveringNativePip) {
                    if (previousClone == null) {
                        throw IllegalStateException("Native PiP recovery has no previous clone")
                    }
                    val previousView = nativePipCloneView ?: attachedGeckoView
                        ?: throw IllegalStateException("Previous native PiP clone view is unavailable")
                    if (previousView.getSession() !== previousClone) {
                        throw IllegalStateException("Previous native PiP view no longer owns the active clone")
                    }
                    if (nativePipPendingCloneSession != null) {
                        throw IllegalStateException("A native PiP replacement clone is already pending")
                    }

                    val replacementView = createNativePipReplacementView(activity!!, previousView)
                    try {
                        replacementView.setSession(clone)
                        nativePipPendingCloneSession = clone
                        nativePipPendingCloneView = replacementView
                        clone.loadUri("about:blank")
                        PipDiagnostics.record(context, "PIP_CLONE_TOKEN_SESSION_PRESERVED navigation=about:blank")
                        runCatching { clone.compositorController.onPipModeChanged(true) }
                            .onSuccess {
                                PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_COMPOSITOR_PIP_MODE true")
                            }
                            .onFailure { error ->
                                nativeClonePipModeNotified = false
                                PipDiagnostics.record(context, "NATIVE_PIP_REPLACEMENT_COMPOSITOR_PIP_MODE_ERROR ${error.javaClass.simpleName}: ${error.message}")
                                Log.w("HumshriGecko", "Unable to notify replacement PiP clone compositor", error)
                            }
                        PipDiagnostics.record(
                            context,
                            "NATIVE_PIP_REPLACEMENT_OVERLAY_ATTACHED viewSessionIsClone=${replacementView.getSession() === clone} oldCloneRetained=true activityInPip=${activity.isInPictureInPictureMode}"
                        )
                    } catch (error: Throwable) {
                        runCatching { (replacementView.parent as? ViewGroup)?.removeView(replacementView) }
                        throw error
                    }
                } else {
                    val view = attachedGeckoView
                        ?: throw IllegalStateException("Browser GeckoView is not attached for native PiP clone")
                    when {
                        view.getSession() === sourceTab.session -> view.releaseSession()
                        view.getSession() == null -> Unit // The source session is attached to the full-size keep-alive view.
                        else -> throw IllegalStateException("Browser GeckoView is occupied by an unexpected session")
                    }
                    view.setSession(clone)
                    nativePipSourceSession = sourceTab.session
                    nativePipCloneSession = clone
                    nativePipCloneView = view
                    nativePipDisplaySession = clone
                    clone.loadUri("about:blank")
                    PipDiagnostics.record(context, "PIP_CLONE_TOKEN_SESSION_PRESERVED navigation=about:blank")
                    PipDiagnostics.record(context, "NATIVE_CLONE_ATTACHED viewSessionIsClone=${view.getSession() === clone} activityInPip=${activity!!.isInPictureInPictureMode}")
                    notifyNativeClonePipMode()
                }

                if (width > 0 && height > 0 && activity!!.isInPictureInPictureMode) {
                    val ratio = (width.toFloat() / height.toFloat()).coerceIn(1f / 2.39f, 2.39f)
                    activity.setPictureInPictureParams(
                        PictureInPictureParams.Builder()
                            .setAspectRatio(Rational((ratio * 1000f).toInt().coerceAtLeast(1), 1000))
                            .build()
                    )
                }
            } else {
                HumshriPipSessionHolder.begin(
                    context = context,
                    pipSession = clone,
                    sourceSession = sourceTab.session,
                    sourceTabId = sourceTab.id,
                    videoWidth = width,
                    videoHeight = height
                )
                PipDiagnostics.record(context, "PIP_ACTIVITY_START_BEGIN newTask=true")
                activity!!.startActivity(Intent(activity, HumshriPipActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                PipDiagnostics.record(context, "PIP_ACTIVITY_START_RETURNED")
            }
            Log.i("HumshriGecko", "Opened dedicated PiP Activity for tab=${sourceTab.id}")
        } catch (error: Throwable) {
            PipDiagnostics.record(context, "OPEN_PIP_EXCEPTION type=${error.javaClass.simpleName} message=${error.message}")
            Log.e("HumshriGecko", "Unable to launch dedicated PiP Activity", error)
            val recoveryCanKeepExistingClone = nativePipRecoveryPending &&
                nativePipRecoveryRequestStarted &&
                nativePipRecoveryTabId == sourceTab.id &&
                nativePipSourceSession === sourceTab.session &&
                nativePipCloneSession !== clone
            if (recoveryCanKeepExistingClone) {
                rollbackNativePipReplacement("open_failed", clone)
                PipDiagnostics.record(context, "NATIVE_PIP_RECOVERY_NEW_CLONE_FAILED_OLD_CLONE_RETAINED")
            } else if (nativePipCloneSession === clone && nativePipSourceSession === sourceTab.session) {
                finishNativePipClone(notifyGecko = true)
            } else if (nativePipSourceSession === sourceTab.session) {
                runCatching { clone.close() }
                restorePreparedNativePipSourceView()
                nativePipTabId = null
                pipRequestPending = false
            } else {
                runCatching { clone.close() }
                HumshriPipSessionHolder.closeFromBrowser(sourceTab.session)
            }
        } finally {
            pipRequestPending = false
        }
    }

    private fun isFullscreenPipEligible(tabId: String): Boolean {
        val isCurrentlyFullscreen = fullscreenTabId == tabId
        val isRecentFullscreenExit = lastFullscreenTabId == tabId &&
            lastFullscreenExitAtMs > 0L &&
            (SystemClock.elapsedRealtime() - lastFullscreenExitAtMs) in 0L..PictureInPicturePolicy.FULLSCREEN_EXIT_GRACE_MS
        return PictureInPicturePolicy.isEligible(
            isFullscreen = isCurrentlyFullscreen,
            recentFullscreenExit = isRecentFullscreenExit,
            requestPending = pipRequestPending
        )
    }

    fun requestPictureInPictureForUserLeave(): Boolean {
        val tab = tabs.firstOrNull { it.id == activeTabId }
        val activity = currentActivity()
        val now = SystemClock.elapsedRealtime()
        val recentFullscreenExit = tab != null &&
            lastFullscreenTabId == tab.id &&
            lastFullscreenExitAtMs > 0L &&
            (now - lastFullscreenExitAtMs) in 0L..PictureInPicturePolicy.FULLSCREEN_EXIT_GRACE_MS
        val hasPipFeature = context.packageManager.hasSystemFeature(
            android.content.pm.PackageManager.FEATURE_PICTURE_IN_PICTURE
        )
        val eligible = tab != null && PictureInPicturePolicy.shouldEnterNativePip(
            hasSystemFeature = hasPipFeature,
            isFullscreen = fullscreenTabId == tab.id,
            recentFullscreenExit = recentFullscreenExit,
            mediaPlaying = mediaPlaying,
            mediaTabMatches = activeMediaTabId == tab.id,
            pipAlreadyActive = HumshriPipSessionHolder.hasActiveSession ||
                activity?.isInPictureInPictureMode == true ||
                nativePipTabId != null,
            requestPending = pipRequestPending
        )
        val earlyReason = when {
            Build.VERSION.SDK_INT < Build.VERSION_CODES.O -> "sdk_below_26"
            activity == null -> "context_not_activity"
            tab == null -> "no_active_tab"
            !hasPipFeature -> "device_without_pip_feature"
            nativePipTabId != null || HumshriPipSessionHolder.hasActiveSession -> "pip_already_active"
            pipRequestPending -> "request_already_pending"
            !mediaPlaying || activeMediaTabId != tab.id -> "active_tab_media_not_playing"
            !eligible -> "fullscreen_policy_rejected"
            else -> null
        }
        PipDiagnostics.record(
            context,
            "USER_LEAVE_NATIVE_PIP_REQUEST tab=${tab?.id ?: "null"} active=$activeTabId " +
                "fullscreen=${fullscreenTabId == tab?.id} recentFullscreenExit=$recentFullscreenExit " +
                "mediaPlaying=$mediaPlaying mediaTab=$activeMediaTabId feature=$hasPipFeature " +
                "pipActive=${HumshriPipSessionHolder.hasActiveSession} pending=$pipRequestPending " +
                "nativePipTab=$nativePipTabId eligible=$eligible reject=${earlyReason ?: "none"}"
        )
        if (earlyReason != null) return false

        val activeTab = tab ?: return false
        val hostActivity = activity ?: return false
        val pipParams = PictureInPictureParams.Builder()
            .setAspectRatio(Rational(16, 9))
            .build()

        // Keep the source page on its original full-size GeckoView before Android
        // resizes this Activity to PiP bounds. The visible GeckoView will host the
        // token-backed clone once Gecko returns it.
        nativePipTabId = activeTab.id
        pipRequestPending = true
        val sourceViewportPrepared = prepareNativePipSourceView(hostActivity, activeTab.session)
        PipDiagnostics.record(
            context,
            "GECKO_PIP_REQUEST_BEGIN tab=${activeTab.id} thread=${Thread.currentThread().name} sourceViewportPrepared=$sourceViewportPrepared sourceViewport=${nativePipSourceViewportWidth}x${nativePipSourceViewportHeight}"
        )
        try {
            activeTab.session.getSessionPictureInPicture().request().accept(
                { _: Void? ->
                    hostActivity.runOnUiThread {
                        val cloneAttached = nativePipCloneSession != null
                        PipDiagnostics.record(context, "GECKO_PIP_REQUEST_COMPLETED tab=${activeTab.id} cloneAttached=$cloneAttached")
                        if (!cloneAttached && hostActivity.isInPictureInPictureMode && !hostActivity.isFinishing) {
                            runCatching { hostActivity.moveTaskToBack(true) }
                            PipDiagnostics.record(context, "NATIVE_PIP_ABORTED_NO_VIDEO_CLONE")
                        } else if (!cloneAttached && !hostActivity.isInPictureInPictureMode) {
                            restorePreparedNativePipSourceView()
                            nativePipTabId = null
                            pipRequestPending = false
                        }
                    }
                },
                { error: Throwable? ->
                    hostActivity.runOnUiThread {
                        PipDiagnostics.record(context, "GECKO_PIP_REQUEST_FAILED type=${error?.javaClass?.simpleName} message=${error?.message}")
                        if (nativePipCloneSession == null && hostActivity.isInPictureInPictureMode && !hostActivity.isFinishing) {
                            PipDiagnostics.record(context, "GECKO_PIP_REQUEST_FAILED_WITHOUT_CLONE")
                            runCatching { hostActivity.moveTaskToBack(true) }
                                .onSuccess { PipDiagnostics.record(context, "NATIVE_PIP_ABORTED_WITHOUT_GECKO_CLONE") }
                                .onFailure { PipDiagnostics.record(context, "NATIVE_PIP_ABORT_FAILED ${it.javaClass.simpleName}: ${it.message}") }
                        } else if (nativePipCloneSession == null && !hostActivity.isInPictureInPictureMode) {
                            restorePreparedNativePipSourceView()
                            nativePipTabId = null
                            pipRequestPending = false
                        }
                    }
                }
            )
        } catch (error: Throwable) {
            pipRequestPending = false
            nativePipTabId = null
            restorePreparedNativePipSourceView()
            PipDiagnostics.record(context, "GECKO_PIP_REQUEST_THROW type=${error.javaClass.simpleName} message=${error.message}")
            Log.w("HumshriGecko", "Unable to request Gecko video clone", error)
            return false
        }
        PipDiagnostics.record(context, "NATIVE_PIP_ENTER_BEGIN tab=${activeTab.id} activity=${hostActivity.javaClass.simpleName}")
        val entered = try {
            hostActivity.enterPictureInPictureMode(pipParams)
        } catch (error: IllegalStateException) {
            PipDiagnostics.record(
                context,
                "NATIVE_PIP_ENTER_EXCEPTION type=${error.javaClass.simpleName} message=${error.message}"
            )
            Log.w("HumshriGecko", "Android rejected synchronous PiP entry", error)
            false
        }

        PipDiagnostics.record(context, "NATIVE_PIP_ENTER_RETURNED entered=$entered inPipNow=${hostActivity.isInPictureInPictureMode}")
        if (!entered) {
            nativePipTabId = null
            pipRequestPending = false
            restorePreparedNativePipSourceView()
            return false
        }
        return true
    }

    fun onAndroidPictureInPictureModeChanged(inPip: Boolean) {
        val sourceTabId = nativePipTabId ?: activeMediaTabId ?: activeTabId
        val sourceTab = tabs.firstOrNull { it.id == sourceTabId }
        PipDiagnostics.record(
            context,
            "ANDROID_PIP_MODE_CHANGED inPip=$inPip sourceTab=$sourceTabId active=$activeTabId"
        )
        if (inPip) {
            pipRequestPending = false
            if (sourceTab != null) nativePipTabId = sourceTab.id
            notifyNativeClonePipMode()
        } else {
            clearNativePipRecovery("android_pip_closed")
            pipRequestPending = false
            if (nativePipCloneSession != null || nativePipDisplaySession != null) {
                finishNativePipClone(notifyGecko = true, captureExitFrame = true)
            } else {
                restorePreparedNativePipSourceView()
                nativePipTabId = null
            }
            if (nativePipExitRestorePending && nativePipExitAcked) {
                completeDeferredNativePipExit("android_pip_mode_exited")
            }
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

    private fun updateSystemMediaPosition() {
        if (activeMediaTabId == null) return
        GeckoMediaPlaybackService.updatePosition(
            mediaPositionMs,
            mediaDurationMs,
            mediaPlaybackRate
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
        // Keep the playing media session alive independently from the newly visible tab.
        // This does not issue play/pause commands and does not change the active UI tab.
        tabs.firstOrNull { it.id == activeMediaTabId && it.isMediaPlaying }?.session?.let { session ->
            if (session.isOpen) runCatching { session.setActive(true) }
        }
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

    private fun navigateTab(
        tab: BrowserTab,
        uri: String,
        referrer: String? = null,
        preserveInitialUrl: Boolean = false
    ) {
        if (uri.isBlank()) return
        val targetUri = if (preserveInitialUrl) uri else BrowserNavigationPolicy.normalizeYoutubeUrl(uri)
        if (!tab.isIncognito) PostHog.capture("humshri_navigation_started")
        tab.isHome = false
        tab.url = targetUri
        tab.title = targetUri
        tab.isLoading = true
        tab.lastActive = System.currentTimeMillis()
        val loader = GeckoSession.Loader().uri(targetUri)
        referrer
            ?.takeIf { it.startsWith("https://", ignoreCase = true) || it.startsWith("http://", ignoreCase = true) }
            ?.let { source -> loader.referrer(source) }
        tab.session.load(loader)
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
        if (HumshriPipSessionHolder.sourceTabId == id) {
            HumshriPipSessionHolder.sourceSession?.let(HumshriPipSessionHolder::closeFromBrowser)
        }
        if (activeMediaTabId == id) {
            activeMediaSession?.let(audioFocusController::onPlaybackStopped)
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
            if (HumshriPipSessionHolder.sourceTabId == tab.id) {
                HumshriPipSessionHolder.sourceSession?.let(HumshriPipSessionHolder::closeFromBrowser)
            }
            runCatching { tab.session.close() }
        }
        tabs.clear()
        activeTabId = ""
        audioFocusController.releaseAll()
        activeMediaSession = null
        activeMediaTabId = null
        mediaPlaying = false
        GeckoMediaPlaybackService.stop(context)
        createTab(privateMode = false, activate = true)
    }

    fun persist() {
        if (tabs.isNotEmpty()) sessionStore.save(tabs, activeTabId)
    }

    fun onActivityPaused(isInPictureInPictureMode: Boolean) {
        activityHasWindowFocus = false
        val activeTab = activeTabOrNull()
        val enteringOrInPip = isInPictureInPictureMode || nativePipTabId != null
        activeTab?.session?.setFocused(false)
        PipDiagnostics.record(
            context,
            "BROWSER_ACTIVITY_PAUSED inPip=$isInPictureInPictureMode nativeTransition=$enteringOrInPip"
        )
    }

    fun attachGeckoView(tabId: String, view: GeckoView) {
        if (tabId == activeTabId) {
            attachedGeckoView = view
            if (nativePipDisplaySession != null && nativePipDisplaySession === nativePipCloneSession) {
                nativePipCloneView = view
            }
            val activeSession = nativePipDisplaySession
                ?: tabs.firstOrNull { it.id == tabId }?.session
            view.post {
                if (attachedGeckoView === view && activeSession?.isOpen == true && tabId == activeTabId) {
                    runCatching {
                        val isPipExitSource = activeSession === nativePipExitSourceSession &&
                            nativePipExitSourceAttachedView !== view
                        val sourceTab = if (isPipExitSource) {
                            tabs.firstOrNull { it.session === activeSession }
                        } else null
                        if (view.getSession() !== activeSession) view.setSession(activeSession)
                        if (isPipExitSource) {
                            nativePipExitSourceAttachedView = view
                            nativePipExitCompositorReady = false
                            nativePipExitVideoFrameSeen = sourceTab == null ||
                                (sourceTab.pipControlPort == null && !sourceTab.isMediaPlaying)
                        }
                        activeSession.setActive(true)
                        activeSession.setFocused(true)
                        if (activeSession === nativePipCloneSession) notifyNativeClonePipMode()
                        if (isPipExitSource) {
                            runCatching { activeSession.getSessionPictureInPicture().setKeepActive(false) }
                            if (sourceTab == null) {
                                nativePipExitVideoFrameSeen = true
                            } else {
                                sourceTab.pendingPipFullscreenExit = true
                                val port = sourceTab.pipControlPort
                                if (port == null) {
                                    PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_QUEUED tab=${sourceTab.id} reason=source_rebind")
                                } else {
                                    runCatching {
                                        port.postMessage(JSONObject().put("type", "exitFullscreen"))
                                    }.onSuccess {
                                        sourceTab.pendingPipFullscreenExit = false
                                        PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_COMMAND_SENT tab=${sourceTab.id} reason=source_rebind")
                                    }.onFailure { error ->
                                        PipDiagnostics.record(context, "NATIVE_PIP_FULLSCREEN_EXIT_COMMAND_FAILED ${error.javaClass.simpleName}: ${error.message}")
                                    }
                                }
                            }
                            if (!nativePipExitAwaitingFirstComposite) {
                                nativePipExitSourceSession = null
                                nativePipExitSourceAttachedView = null
                            }
                        }
                    }
                }
                if (nativePipExitRestorePending && nativePipExitAcked) {
                    completeDeferredNativePipExit("gecko_view_attached")
                }
            }
            // Attaching the next tab can change Gecko's active-session focus. Reassert
            // the playing tab's active state after the view has switched sessions.
            val mediaTabId = activeMediaTabId
            if (mediaPlaying && mediaTabId != null && mediaTabId != tabId) {
                view.post {
                    tabs.firstOrNull { it.id == mediaTabId && it.isMediaPlaying }?.session?.let { session ->
                        if (session.isOpen) runCatching { session.setActive(true) }
                    }
                }
            }
        }
    }

    fun releaseGeckoView(tabId: String, view: GeckoView, capturePreview: Boolean = true) {
        if (attachedGeckoView === view) attachedGeckoView = null
        if (nativePipExitSourceAttachedView === view) {
            nativePipExitSourceAttachedView = null
            nativePipExitCompositorReady = false
            nativePipExitVideoFrameSeen = false
        }
        if (nativePipCloneView === view && nativePipDisplaySession === nativePipCloneSession) {
            nativePipCloneView = null
        }
        val shouldCapturePreview = capturePreview &&
            view.getSession() != null &&
            view.getSession() !== nativePipCloneSession &&
            view.getSession() !== nativePipDisplaySession
        val capture = if (shouldCapturePreview) runCatching { view.capturePixels() }.getOrNull() else null
        runCatching { view.releaseSession() }
        if (tabId == activeMediaTabId && mediaPlaying) {
            tabs.firstOrNull { it.id == tabId }?.session?.let { session ->
                if (session.isOpen) {
                    runCatching { session.setActive(true) }
                    Log.i("HumshriGecko", "Kept media session active after GeckoView release for tab=$tabId")
                }
            }
        }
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

    fun completeDownloadDestination(destination: Uri?) {
        val request = pendingDownloadDestination ?: return
        pendingDownloadDestination = null
        downloadTransfer.completeDestination(request.id, destination, downloads)
        if (queuedDownloadDestinations.isNotEmpty()) {
            pendingDownloadDestination = queuedDownloadDestinations.removeFirst()
        }
    }

    fun pauseMediaForTab(tabId: String) {
        tabs.firstOrNull { it.id == tabId }?.mediaSession?.pause()
    }

    fun onActivityResumed() {
        activityHasWindowFocus = currentActivity()?.hasWindowFocus() ?: true
        if (nativePipExitRestorePending && nativePipExitAcked) {
            completeDeferredNativePipExit("activity_resumed")
        }
        val session = activeTabOrNull()?.session ?: return
        // Keep the existing GeckoView attached. GeckoView owns display/surface lifecycle
        // across Activity visibility changes; rebuilding the View here interrupts media.
        runCatching {
            if (session.isOpen) {
                session.setActive(true)
                session.setFocused(true)
            }
        }
        Log.i("HumshriGecko", "Activity resumed; reasserted active/focused GeckoSession")
    }

    fun onActivityWindowFocusChanged(hasFocus: Boolean) {
        activityHasWindowFocus = hasFocus
        if (hasFocus && nativePipExitRestorePending && nativePipExitAcked) {
            completeDeferredNativePipExit("window_focus")
        }
    }

    fun dispose() {
        audioFocusController.releaseAll()
        if (nativePipExitRestorePending) {
            completeDeferredNativePipExit("dispose", force = true)
        } else if (nativePipCloneSession != null || nativePipDisplaySession != null) {
            finishNativePipClone(notifyGecko = false)
        } else {
            restorePreparedNativePipSourceView()
        }
        nativePipExitSourceSession?.let { source ->
            runCatching { source.getSessionPictureInPicture().setKeepActive(false) }
            runCatching { source.setActive(false) }
        }
        nativePipExitCaptureGeneration++
        nativePipExitSnapshotCapturePending = false
        nativePipExitSnapshot = null
        nativePipExitSnapshotTabId = null
        nativePipExitAwaitingFirstComposite = false
        nativePipExitSourceSession = null
        nativePipExitSourceAttachedView = null
        nativePipExitUseComposeRebind = false
        HumshriPipSessionHolder.sourceSession?.let { HumshriPipSessionHolder.closeFromBrowser(it) }
        downloadTransfer.cancelPendingDestinations(downloads)
        pendingDownloadDestination = null
        queuedDownloadDestinations.clear()
        tabs.toList().forEach { runCatching { it.session.close() } }
        tabs.clear()
    }

    private fun activeTabOrNull(): BrowserTab? = tabs.firstOrNull { it.id == activeTabId }

    companion object {
        private const val PIP_DIAGNOSTICS_NATIVE_APP = "humshri.pip"
        private const val NATIVE_PIP_RECOVERY_GRACE_MS = 7_000L
    }
}
