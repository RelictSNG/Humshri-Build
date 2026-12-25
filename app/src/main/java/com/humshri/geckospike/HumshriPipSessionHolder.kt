package com.humshri.geckospike

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.lang.ref.WeakReference
import org.mozilla.geckoview.GeckoSession

/** Process-local handoff for Gecko's cloned video session and its source tab. */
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

    private var activeActivity: WeakReference<HumshriPipActivity>? = null
    private var browserActivityStarted = false
    private var cleanupStarted = false
    private var appContext: Context? = null

    val hasActiveSession: Boolean
        get() = pipSession != null

    fun begin(
        context: Context,
        pipSession: GeckoSession,
        sourceSession: GeckoSession,
        sourceTabId: String,
        videoWidth: Int,
        videoHeight: Int
    ) {
        check(this.pipSession == null) { "A PiP session is already active" }
        appContext = context.applicationContext
        this.pipSession = pipSession
        this.sourceSession = sourceSession
        this.sourceTabId = sourceTabId
        this.videoWidth = videoWidth.coerceAtLeast(1)
        this.videoHeight = videoHeight.coerceAtLeast(1)
        cleanupStarted = false
        PipDiagnostics.record(context, "PIP_HOLDER_BEGIN tab=$sourceTabId video=${this.videoWidth}x${this.videoHeight}")
    }

    fun registerActivity(activity: HumshriPipActivity) {
        activeActivity = WeakReference(activity)
        PipDiagnostics.record(activity, "PIP_HOLDER_ACTIVITY_REGISTERED")
    }

    fun unregisterActivity(activity: HumshriPipActivity) {
        if (activeActivity?.get() === activity) activeActivity = null
    }

    fun setBrowserActivityStarted(started: Boolean) {
        browserActivityStarted = started
    }

    fun isSourceSession(session: GeckoSession): Boolean = sourceSession === session

    fun closeFromGecko(source: GeckoSession) {
        if (sourceSession !== source) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_GECKO_IGNORED wrongSource=true") }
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
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLOSE_FROM_BROWSER") }
        val activity = activeActivity?.get()
        if (activity != null) activity.closeForBrowser()
        else finish(source, pipSession, notifyGecko = true)
    }

    fun finish(source: GeckoSession?, clone: GeckoSession?, notifyGecko: Boolean) {
        val currentClone = pipSession ?: return
        if (clone != null && currentClone !== clone) return
        val currentSource = sourceSession ?: source ?: return
        if (source != null && currentSource !== source) return
        if (cleanupStarted) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_FINISH_IGNORED cleanupAlreadyStarted=true") }
            return
        }
        cleanupStarted = true
        appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_FINISH_BEGIN notifyGecko=$notifyGecko") }

        var cleanupDone = false
        val cleanup: () -> Unit = cleanup@{
            if (cleanupDone) return@cleanup
            cleanupDone = true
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
            if (!browserActivityStarted) runCatching { currentSource.setActive(false) }
            if (pipSession === currentClone) {
                appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_CLEANUP_COMPLETE") }
                pipSession = null
                sourceSession = null
                sourceTabId = null
                activeActivity = null
                cleanupStarted = false
                appContext = null
                Log.i("HumshriGecko", "Dedicated PiP session released")
            }
        }

        if (notifyGecko && currentSource.isOpen) {
            appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_BEGIN") }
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
            Handler(Looper.getMainLooper()).postDelayed({
                appContext?.let { PipDiagnostics.record(it, "PIP_HOLDER_GECKO_EXIT_TIMEOUT") }
                cleanup()
            }, 2_000L)
        } else cleanup()
    }
}
