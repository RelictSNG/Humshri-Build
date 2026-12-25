package com.humshri.geckospike

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.lang.ref.WeakReference
import java.util.concurrent.atomic.AtomicBoolean
import org.mozilla.geckoview.GeckoSession

internal data class PendingPipSession(
    val pipSession: GeckoSession,
    val sourceSession: GeckoSession,
    val sourceTabId: String,
    val videoWidth: Int,
    val videoHeight: Int,
    val sourceFullscreen: Boolean = false
)

/**
 * Owns the token-backed PiP clone and its source session across the browser and PiP Activities.
 *
 * The dedicated PiP Activity is the only renderer for the cloned video. A new token is adopted
 * into that Activity instead of creating another long-lived GeckoView/TextureView.
 */
internal object HumshriPipSessionHolder {
    var pipSession: GeckoSession? = null
        private set
    var sourceSession: GeckoSession? = null
        private set
    var sourceTabId: String? = null
        private set
    var videoWidth: Int = 16
        private set
    var videoHeight: Int = 9
        private set

    private var pendingSession: PendingPipSession? = null
    private var activeActivity: WeakReference<HumshriPipActivity>? = null
    private var browserActivityStarted = false
    private var cleanupStarted = false
    private var sourceFullscreen = false
    private var returnPending = false
    private var firstFrameReady = false
    private var prestartCancelled = false
    private var appContext: Context? = null
    private var onSessionFinished: ((GeckoSession, GeckoSession) -> Unit)? = null
    private var onSessionAttached: ((GeckoSession, GeckoSession) -> Unit)? = null
    private var onCloneFirstComposite: ((GeckoSession, GeckoSession) -> Unit)? = null

    val hasActiveSession: Boolean
        get() = pipSession != null

    val isClosing: Boolean
        get() = cleanupStarted

    val isSourceFullscreen: Boolean
        get() = sourceFullscreen

    val isReturning: Boolean
        get() = returnPending

    fun setSessionFinishedListener(listener: ((GeckoSession, GeckoSession) -> Unit)?) {
        onSessionFinished = listener
    }

    fun setSessionAttachedListener(listener: ((GeckoSession, GeckoSession) -> Unit)?) {
        onSessionAttached = listener
    }

    fun notifySessionAttached(source: GeckoSession, clone: GeckoSession) {
        if (sourceSession === source && pipSession === clone) {
            runCatching { onSessionAttached?.invoke(source, clone) }
        }
    }

    fun setCloneFirstCompositeListener(listener: ((GeckoSession, GeckoSession) -> Unit)?) {
        onCloneFirstComposite = listener
    }

    fun notifyCloneFirstComposite(clone: GeckoSession) {
        val source = sourceSession ?: return
        if (pipSession === clone) {
            runCatching { onCloneFirstComposite?.invoke(source, clone) }
        }
    }

    fun begin(
        context: Context,
        pipSession: GeckoSession,
        sourceSession: GeckoSession,
        sourceTabId: String,
        videoWidth: Int,
        videoHeight: Int,
        sourceFullscreen: Boolean = false
    ) {
        check(this.pipSession == null) { "A PiP session is already active" }
        appContext = context.applicationContext
        this.pipSession = pipSession
        this.sourceSession = sourceSession
        this.sourceTabId = sourceTabId
        this.videoWidth = videoWidth.coerceAtLeast(1)
        this.videoHeight = videoHeight.coerceAtLeast(1)
        this.sourceFullscreen = sourceFullscreen
        returnPending = false
        firstFrameReady = false
        prestartCancelled = false
        cleanupStarted = false
        PipDiagnostics.record(context, "PIP_HOLDER_BEGIN tab=$sourceTabId video=${this.videoWidth}x${this.videoHeight}")
    }

    fun stagePending(
        pipSession: GeckoSession,
        sourceSession: GeckoSession,
        sourceTabId: String,
        videoWidth: Int,
        videoHeight: Int,
        sourceFullscreen: Boolean = false
    ) {
        pendingSession?.pipSession?.let { previous ->
            if (previous !== pipSession) runCatching { previous.close() }
        }
        pendingSession = PendingPipSession(
            pipSession = pipSession,
            sourceSession = sourceSession,
            sourceTabId = sourceTabId,
            videoWidth = videoWidth.coerceAtLeast(1),
            videoHeight = videoHeight.coerceAtLeast(1),
            sourceFullscreen = sourceFullscreen
        )
    }

    fun takePendingSession(): PendingPipSession? {
        val pending = pendingSession
        pendingSession = null
        return pending
    }

    fun adoptSession(pending: PendingPipSession): Boolean {
        if (cleanupStarted || returnPending) {
            runCatching { pending.pipSession.close() }
            appContext?.let { PipDiagnostics.record(it, "PIP_ADOPTION_REJECTED cleanupOrReturnPending=true") }
            return false
        }
        val activity = activeActivity?.get()
        if (prestartCancelled && activity != null) {
            runCatching { pending.pipSession.close() }
            appContext?.let { PipDiagnostics.record(it, "PIP_ADOPTION_REJECTED cancelledPrestartStillActive=true") }
            return false
        }
        if (prestartCancelled) prestartCancelled = false
        if (!PipSessionAdoptionPolicy.shouldAdoptIntoExistingActivity(
                activityPresent = activity != null,
                activityFinishing = activity?.isFinishing == true,
                activityDestroyed = activity?.isDestroyed == true
            )
        ) {
            stagePending(
                pending.pipSession,
                pending.sourceSession,
                pending.sourceTabId,
                pending.videoWidth,
                pending.videoHeight,
                pending.sourceFullscreen
            )
            return false
        }
        activity?.adoptSession(pending) ?: return false
        return true
    }

    fun updateCurrentSession(
        pipSession: GeckoSession,
        sourceSession: GeckoSession,
        sourceTabId: String,
        videoWidth: Int,
        videoHeight: Int,
        sourceFullscreen: Boolean = false
    ) {
        val previousSource = this.sourceSession
        this.pipSession = pipSession
        this.sourceSession = sourceSession
        this.sourceTabId = sourceTabId
        this.videoWidth = videoWidth.coerceAtLeast(1)
        this.videoHeight = videoHeight.coerceAtLeast(1)
        if (previousSource !== sourceSession) this.sourceFullscreen = sourceFullscreen
        returnPending = false
        firstFrameReady = false
        prestartCancelled = false
        appContext?.let {
            PipDiagnostics.record(it, "PIP_HOLDER_ADOPT tab=$sourceTabId video=${this.videoWidth}x${this.videoHeight}")
        }
    }

    fun registerActivity(activity: HumshriPipActivity) {
        appContext = activity.applicationContext
        activeActivity = WeakReference(activity)
        PipDiagnostics.record(activity, "PIP_HOLDER_ACTIVITY_REGISTERED")
        if (prestartCancelled) activity.closeForBrowser()
        else if (firstFrameReady) activity.onPipFrameReady()
    }

    fun unregisterActivity(activity: HumshriPipActivity) {
        if (activeActivity?.get() === activity) activeActivity = null
        if (pipSession == null) {
            prestartCancelled = false
            returnPending = false
        }
    }

    fun getActiveActivity(): HumshriPipActivity? = activeActivity?.get()

    fun cancelPrestartedActivity() {
        prestartCancelled = true
        appContext?.let { PipDiagnostics.record(it, "PIP_PRESTART_CANCELLED") }
        activeActivity?.get()?.closeForBrowser()
    }

    fun isShowingSource(session: GeckoSession): Boolean = sourceSession === session

    fun markFirstFrameReady(source: GeckoSession, clone: GeckoSession) {
        if (sourceSession !== source || pipSession !== clone || cleanupStarted) return
        firstFrameReady = true
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_FIRST_FRAME_READY tab=$sourceTabId") }
        activeActivity?.get()?.onPipFrameReady()
    }

    fun setBrowserActivityStarted(started: Boolean) {
        browserActivityStarted = started
    }

    fun updateSourceFullscreen(session: GeckoSession, fullscreen: Boolean) {
        if (sourceSession !== session) return
        sourceFullscreen = fullscreen
        appContext?.let {
            PipDiagnostics.record(it, "PIP_SOURCE_FULLSCREEN changed=$fullscreen tab=$sourceTabId returnPending=$returnPending")
        }
        if (!fullscreen && returnPending) {
            activeActivity?.get()?.completeReturnAfterFullscreenExit()
        }
    }

    fun beginReturnToBrowser() {
        returnPending = true
        val activity = activeActivity?.get() ?: return
        val source = sourceSession
        if (source == null || !sourceFullscreen) {
            activity.completeReturnAfterFullscreenExit()
            return
        }
        appContext?.let { PipDiagnostics.record(it, "PIP_RETURN_WAIT_FULLSCREEN_EXIT tab=$sourceTabId") }
        runCatching { source.exitFullScreen() }
            .onFailure { error ->
                appContext?.let {
                    PipDiagnostics.record(it, "PIP_RETURN_EXIT_FULLSCREEN_ERROR ${error.javaClass.simpleName}: ${error.message}")
                }
                activity.completeReturnAfterFullscreenExit()
            }
    }

    fun closeFromGecko(source: GeckoSession) {
        if (sourceSession !== source) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_GECKO_IGNORED wrongSource=true") }
            return
        }
        if (cleanupStarted) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_GECKO_IGNORED cleanupStarted=true") }
            return
        }
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_GECKO") }
        val activity = activeActivity?.get()
        if (activity != null) activity.closeForGecko()
        else finish(source, pipSession, notifyGecko = false)
    }

    fun closeFromBrowser(source: GeckoSession) {
        if (sourceSession !== source) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_BROWSER_IGNORED wrongSource=true") }
            return
        }
        if (cleanupStarted) return
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_BROWSER") }
        val activity = activeActivity?.get()
        if (activity != null) activity.closeForBrowser()
        else finish(source, pipSession, notifyGecko = true)
    }

    fun releaseSource(session: GeckoSession) {
        runCatching { session.getSessionPictureInPicture().setKeepActive(false) }
            .onFailure { error ->
                Log.w("HumshriGecko", "Unable to clear PiP source keep-active state", error)
            }
        if (!browserActivityStarted) runCatching { session.setActive(false) }
    }

    fun finish(source: GeckoSession?, clone: GeckoSession?, notifyGecko: Boolean) {
        val currentClone = pipSession ?: return
        val currentSource = sourceSession ?: source ?: return
        if (clone != null && currentClone !== clone) return
        if (source != null && currentSource !== source) return
        if (cleanupStarted) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_FINISH_IGNORED cleanupAlreadyStarted=true") }
            return
        }
        cleanupStarted = true
        pendingSession?.pipSession?.let { pending ->
            if (pending !== currentClone) runCatching { pending.close() }
        }
        pendingSession = null
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_FINISH_BEGIN notifyGecko=$notifyGecko") }

        val cleanupDone = AtomicBoolean(false)
        val cleanup: () -> Unit = cleanup@{
            if (!cleanupDone.compareAndSet(false, true)) return@cleanup
            Handler(Looper.getMainLooper()).post {
                runCatching { currentClone.close() }
                runCatching { currentSource.getSessionPictureInPicture().setKeepActive(false) }
                    .onSuccess {
                        appContext?.let { PipDiagnostics.record(it, "PIP_SOURCE_KEEP_ACTIVE false") }
                    }
                    .onFailure { error ->
                        appContext?.let { app ->
                            PipDiagnostics.record(
                                app,
                                "PIP_SOURCE_KEEP_ACTIVE_FALSE_ERROR ${error.javaClass.simpleName}: ${error.message}"
                            )
                        }
                        Log.w("HumshriGecko", "Unable to clear PiP source keep-active state", error)
                    }
                if (!browserActivityStarted && !returnPending) runCatching { currentSource.setActive(false) }
                if (pipSession === currentClone) {
                    appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLEANUP_COMPLETE") }
                    pipSession = null
                    sourceSession = null
                    sourceTabId = null
                    activeActivity = null
                    sourceFullscreen = false
                    returnPending = false
                    firstFrameReady = false
                    prestartCancelled = false
                    cleanupStarted = false
                    appContext = null
                    runCatching { onSessionFinished?.invoke(currentSource, currentClone) }
                }
            }
        }

        if (notifyGecko && currentSource.isOpen) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_BEGIN") }
            runCatching {
                currentSource.getSessionPictureInPicture().exit().accept(
                    { _: Void? ->
                        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_ACK") }
                        cleanup()
                    },
                    { error: Throwable? ->
                        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_ERROR ${error?.javaClass?.simpleName}: ${error?.message}") }
                        if (error != null) Log.w("HumshriGecko", "PiP exit acknowledgement failed", error)
                        cleanup()
                    }
                )
            }.onFailure { error ->
                appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_THROW ${error.javaClass.simpleName}: ${error.message}") }
                Log.w("HumshriGecko", "PiP exit notification threw", error)
                cleanup()
            }
            Handler(Looper.getMainLooper()).postDelayed({
                appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_TIMEOUT") }
                cleanup()
            }, 2_000L)
        } else cleanup()
    }
}
