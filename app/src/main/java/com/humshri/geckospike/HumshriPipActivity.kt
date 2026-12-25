package com.humshri.geckospike

import android.app.PictureInPictureParams
import android.content.Intent
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.util.Rational
import androidx.activity.ComponentActivity
import org.mozilla.geckoview.GeckoSession
import org.mozilla.geckoview.GeckoView
import kotlin.math.roundToInt

/** Hosts Gecko's token-backed PiP clone on a dedicated Activity and the default SurfaceView backend. */
class HumshriPipActivity : ComponentActivity() {
    private var geckoView: GeckoView? = null
    private var pipSession: GeckoSession? = null
    private var sourceSession: GeckoSession? = null
    private var sourceTabId: String? = null
    private var notifyGeckoOnClose = true
    private var enteredPipOnce = false
    private var returnPending = false
    private var returnStarted = false
    private var waitForFrameReady = false
    private var isResumed = false
    private var cloneFirstCompositeReady = false
    private var sourceVideoFrameReady = false
    private val pipCloneContentDelegate = object : GeckoSession.ContentDelegate {
        override fun onFirstComposite(session: GeckoSession) {
            if (session !== pipSession) return
            cloneFirstCompositeReady = true
            HumshriPipSessionHolder.notifyCloneFirstComposite(session)
            PipDiagnostics.record(this@HumshriPipActivity, "PIP_CLONE_FIRST_COMPOSITE")
            releaseFirstFrameGateIfReady()
        }
    }
    private val returnHandler = Handler(Looper.getMainLooper())
    private var returnWatchdog: Runnable? = null
    private var firstFrameGateTimeout: Runnable? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        waitForFrameReady = intent.getBooleanExtra(EXTRA_WAIT_FOR_FRAME_READY, false)
        val pending = HumshriPipSessionHolder.takePendingSession()
        val previousClone = HumshriPipSessionHolder.pipSession
        val previousSource = HumshriPipSessionHolder.sourceSession
        val clone = pending?.pipSession ?: previousClone
        val source = pending?.sourceSession ?: previousSource
        PipDiagnostics.record(
            this,
            "PIP_ACTIVITY_ON_CREATE clonePresent=${clone != null} sourcePresent=${source != null} " +
                "pending=${pending != null} waitForFrame=$waitForFrameReady taskId=$taskId"
        )

        if ((clone == null) != (source == null)) {
            PipDiagnostics.record(this, "PIP_ACTIVITY_ON_CREATE_ABORT inconsistentSessionPair=true")
            runCatching { clone?.close() }
            finish()
            return
        }

        if (pending != null && clone != null && source != null) {
            HumshriPipSessionHolder.updateCurrentSession(
                pipSession = clone,
                sourceSession = source,
                sourceTabId = pending.sourceTabId,
                videoWidth = pending.videoWidth,
                videoHeight = pending.videoHeight,
            sourceFullscreen = pending.sourceFullscreen
            )
            if (previousSource != null && PipSessionAdoptionPolicy.shouldExitPreviousSource(
                    previousSourcePresent = true,
                    sameSourceSession = previousSource === source
                )
            ) {
                runCatching { previousSource.getSessionPictureInPicture().exit() }
                HumshriPipSessionHolder.releaseSource(previousSource)
            }
            if (previousClone != null && previousClone !== clone) runCatching { previousClone.close() }
        }

        pipSession = clone
        sourceSession = source
        sourceTabId = pending?.sourceTabId ?: HumshriPipSessionHolder.sourceTabId
        returnPending = HumshriPipSessionHolder.isReturning
        clone?.setContentDelegate(pipCloneContentDelegate)
        geckoView = GeckoView(this).also { view ->
            setContentView(view)
            if (clone != null) view.setSession(clone)
        }
        HumshriPipSessionHolder.registerActivity(this)
        if (returnPending) scheduleReturnWatchdog()
        if (source != null) {
            runCatching { source.getSessionPictureInPicture().setKeepActive(true) }
                .onSuccess { PipDiagnostics.record(this, "PIP_SOURCE_KEEP_ACTIVE true") }
                .onFailure { PipDiagnostics.record(this, "PIP_SOURCE_KEEP_ACTIVE_ERROR ${it.javaClass.simpleName}: ${it.message}") }
        }
        if (clone != null && source != null) {
            clone.loadUri("about:blank")
            HumshriPipSessionHolder.notifySessionAttached(source, clone)
            scheduleFirstFrameGateTimeout()
            PipDiagnostics.record(this, "PIP_ACTIVITY_SESSION_ATTACHED backend=default_surface_view")
        } else {
            PipDiagnostics.record(this, "PIP_ACTIVITY_WAITING_FOR_GECKO_SESSION")
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val pending = HumshriPipSessionHolder.takePendingSession() ?: return
        if (!enteredPipOnce && !isInPictureInPictureMode) waitForFrameReady = true
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_NEW_INTENT adopt=true tab=${pending.sourceTabId}")
        runCatching { adoptSession(pending) }
            .onFailure { error ->
                PipDiagnostics.record(this, "PIP_NEW_INTENT_ADOPTION_FAILED ${error.javaClass.simpleName}: ${error.message}")
                runCatching { pending.pipSession.close() }
                closeForBrowser()
            }
    }

    /**
     * Adopt a new token-backed clone in the same GeckoView. This mirrors GeckoView's official
     * example: one dedicated PiP Activity owns one stable SurfaceView across video changes.
     */
    internal fun adoptSession(pending: PendingPipSession) {
        val newClone = pending.pipSession
        val newSource = pending.sourceSession
        if (isFinishing || isDestroyed || returnPending || returnStarted) {
            runCatching { newClone.close() }
            return
        }

        val oldSource = sourceSession
        val oldClone = pipSession
        val view = geckoView
        if (view == null) {
            runCatching { newClone.close() }
            closeForBrowser()
            return
        }

        runCatching { newSource.getSessionPictureInPicture().setKeepActive(true) }
            .onFailure { error ->
                PipDiagnostics.record(this, "PIP_NEW_SOURCE_KEEP_ACTIVE_ERROR ${error.javaClass.simpleName}: ${error.message}")
            }

        pipSession = newClone
        sourceSession = newSource
        sourceTabId = pending.sourceTabId
        cloneFirstCompositeReady = false
        sourceVideoFrameReady = false
        newClone.setContentDelegate(pipCloneContentDelegate)
        HumshriPipSessionHolder.updateCurrentSession(
            pipSession = newClone,
            sourceSession = newSource,
            sourceTabId = pending.sourceTabId,
            videoWidth = pending.videoWidth,
            videoHeight = pending.videoHeight,
                sourceFullscreen = pending.sourceFullscreen
        )

        if (view.getSession() != null) {
            runCatching { view.releaseSession() }
                .onFailure { error ->
                    PipDiagnostics.record(this, "PIP_OLD_VIEW_RELEASE_ERROR ${error.javaClass.simpleName}: ${error.message}")
                }
        }
        if (oldClone != null && oldClone !== newClone) runCatching { oldClone.close() }

        if (oldSource != null && PipSessionAdoptionPolicy.shouldExitPreviousSource(
                previousSourcePresent = true,
                sameSourceSession = oldSource === newSource
            )
        ) {
            runCatching { oldSource.getSessionPictureInPicture().exit() }
                .onFailure { error ->
                    PipDiagnostics.record(this, "PIP_OLD_SOURCE_EXIT_ERROR ${error.javaClass.simpleName}: ${error.message}")
                }
            HumshriPipSessionHolder.releaseSource(oldSource)
        }

        view.setSession(newClone)
        newClone.loadUri("about:blank")
        HumshriPipSessionHolder.notifySessionAttached(newSource, newClone)
        scheduleFirstFrameGateTimeout()
        if (isInPictureInPictureMode) {
            runCatching { newClone.compositorController.onPipModeChanged(true) }
        }
        updatePipParams()
        if (isResumed && !waitForFrameReady) enterPipIfReady()
        PipDiagnostics.record(
            this,
            "PIP_ACTIVITY_SESSION_ADOPTED tab=${pending.sourceTabId} sameSource=${oldSource === newSource} oldCloneRetired=${oldClone != null}"
        )
    }

    fun onPipFrameReady() {
        sourceVideoFrameReady = true
        releaseFirstFrameGateIfReady()
    }

    private fun releaseFirstFrameGateIfReady() {
        if (!waitForFrameReady || !sourceVideoFrameReady || !cloneFirstCompositeReady) return
        waitForFrameReady = false
        firstFrameGateTimeout?.let(returnHandler::removeCallbacks)
        firstFrameGateTimeout = null
        PipDiagnostics.record(this, "PIP_ACTIVITY_FIRST_FRAME_GATE_RELEASED sourceFrame=true cloneComposite=true")
        if (isResumed) enterPipIfReady()
    }

    private fun scheduleFirstFrameGateTimeout() {
        firstFrameGateTimeout?.let(returnHandler::removeCallbacks)
        firstFrameGateTimeout = null
        if (!waitForFrameReady) return
        val timeout = Runnable {
            if (!waitForFrameReady || isFinishing) return@Runnable
            PipDiagnostics.record(
                this,
                "PIP_ACTIVITY_FIRST_FRAME_GATE_TIMEOUT sourceFrame=$sourceVideoFrameReady cloneComposite=$cloneFirstCompositeReady"
            )
            closeForBrowser()
        }
        firstFrameGateTimeout = timeout
        returnHandler.postDelayed(timeout, 2_000L)
    }

    private fun enterPipIfReady() {
        if (enteredPipOnce || returnPending || pipSession == null) return
        enteredPipOnce = true
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            PipDiagnostics.record(this, "PIP_ENTER_REFUSED sdkBelow26=true")
            closeForBrowser()
            return
        }
        try {
            val entered = enterPictureInPictureMode(buildPipParams())
            PipDiagnostics.record(this, "PIP_ENTER_RETURNED entered=$entered inPipNow=$isInPictureInPictureMode")
            if (!entered) {
                Log.w("HumshriGecko", "Android refused dedicated PiP Activity")
                closeForBrowser()
            }
        } catch (error: Throwable) {
            PipDiagnostics.record(this, "PIP_ENTER_EXCEPTION type=${error.javaClass.simpleName} message=${error.message}")
            Log.w("HumshriGecko", "Android refused dedicated PiP Activity", error)
            closeForBrowser()
        }
    }

    fun closeForGecko() {
        notifyGeckoOnClose = false
        beginReturnToBrowser()
    }

    fun closeForBrowser() {
        notifyGeckoOnClose = true
        beginReturnToBrowser()
    }

    override fun onResume() {
        super.onResume()
        isResumed = true
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_RESUME inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()} finishing=$isFinishing enteredOnce=$enteredPipOnce waitForFrame=$waitForFrameReady taskId=$taskId")
        if (isInPictureInPictureMode) {
            enteredPipOnce = true
            pipSession?.takeIf { it.isOpen }?.let { session ->
                runCatching { session.compositorController.onPipModeChanged(true) }
            }
        }
        if (returnPending || waitForFrameReady || pipSession == null || isInPictureInPictureMode) return
        enterPipIfReady()
    }

    override fun onUserLeaveHint() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_USER_LEAVE_HINT inPip=$isInPictureInPictureMode finishing=$isFinishing")
        super.onUserLeaveHint()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && pipSession != null &&
            !waitForFrameReady && !isInPictureInPictureMode && !returnPending
        ) {
            enterPipIfReady()
        }
    }

    override fun onPictureInPictureModeChanged(
        isInPictureInPictureMode: Boolean,
        newConfig: Configuration
    ) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        PipDiagnostics.record(this, "PIP_ACTIVITY_MODE_CHANGED inPip=$isInPictureInPictureMode configOrientation=${newConfig.orientation} finishing=$isFinishing")
        pipSession?.takeIf { it.isOpen }?.let { session ->
            runCatching {
                session.compositorController.onPipModeChanged(isInPictureInPictureMode)
            }.onFailure { error ->
                PipDiagnostics.record(
                    this,
                    "PIP_CLONE_COMPOSITOR_NOTIFY_ERROR type=${error.javaClass.simpleName} message=${error.message}"
                )
                Log.w("HumshriGecko", "Unable to notify PiP clone compositor", error)
            }
        }
        if (!isInPictureInPictureMode && !isFinishing) beginReturnToBrowser()
    }

    private fun beginReturnToBrowser() {
        if (returnPending || returnStarted) return
        returnPending = true
        PipDiagnostics.record(this, "PIP_RETURN_BEGIN sourceFullscreen=${HumshriPipSessionHolder.isSourceFullscreen}")
        HumshriPipSessionHolder.beginReturnToBrowser()
        if (returnPending && !returnStarted) scheduleReturnWatchdog()
    }

    private fun scheduleReturnWatchdog() {
        returnWatchdog?.let(returnHandler::removeCallbacks)
        val watchdog = Runnable {
            if (returnPending && !returnStarted) {
                PipDiagnostics.record(this, "PIP_RETURN_FULLSCREEN_ACK_TIMEOUT")
                completeReturnAfterFullscreenExit()
            }
        }
        returnWatchdog = watchdog
        returnHandler.postDelayed(watchdog, 1_500L)
    }

    fun completeReturnAfterFullscreenExit() {
        if (!returnPending || returnStarted) return
        returnStarted = true
        returnPending = false
        returnWatchdog?.let(returnHandler::removeCallbacks)
        returnWatchdog = null
        PipDiagnostics.record(this, "PIP_RETURN_FULLSCREEN_EXIT_CONFIRMED")
        startActivity(
            Intent(this, HumshriBrowserActivity::class.java)
                .addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP
                )
        )
        finish()
    }

    override fun onPause() {
        isResumed = false
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_PAUSE inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()} finishing=$isFinishing changingConfig=$isChangingConfigurations")
        super.onPause()
    }

    override fun onStop() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_STOP inPip=$isInPictureInPictureMode finishing=$isFinishing changingConfig=$isChangingConfigurations")
        super.onStop()
    }

    override fun onDestroy() {
        if (returnPending && !returnStarted && !isChangingConfigurations) {
            PipDiagnostics.record(this, "PIP_RETURN_ON_DESTROY_FALLBACK")
            returnStarted = true
            returnPending = false
            startActivity(
                Intent(this, HumshriBrowserActivity::class.java)
                    .addFlags(
                        Intent.FLAG_ACTIVITY_NEW_TASK or
                            Intent.FLAG_ACTIVITY_CLEAR_TOP or
                            Intent.FLAG_ACTIVITY_SINGLE_TOP
                    )
            )
        }
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_DESTROY inPip=$isInPictureInPictureMode finishing=$isFinishing notifyGecko=$notifyGeckoOnClose")
        returnWatchdog?.let(returnHandler::removeCallbacks)
        returnWatchdog = null
        firstFrameGateTimeout?.let(returnHandler::removeCallbacks)
        firstFrameGateTimeout = null
        geckoView?.let { view ->
            if (view.getSession() != null) runCatching { view.releaseSession() }
        }
        HumshriPipSessionHolder.unregisterActivity(this)
        if (isChangingConfigurations) {
            PipDiagnostics.record(this, "PIP_ACTIVITY_RECREATED_KEEP_SESSION")
            geckoView = null
            pipSession = null
            sourceSession = null
            sourceTabId = null
            super.onDestroy()
            return
        }
        HumshriPipSessionHolder.finish(sourceSession, pipSession, notifyGeckoOnClose)
        geckoView = null
        pipSession = null
        sourceSession = null
        sourceTabId = null
        super.onDestroy()
    }

    private fun updatePipParams() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        runCatching { setPictureInPictureParams(buildPipParams()) }
            .onFailure { error ->
                PipDiagnostics.record(this, "PIP_PARAMS_UPDATE_ERROR ${error.javaClass.simpleName}: ${error.message}")
            }
    }

    companion object {
        const val EXTRA_WAIT_FOR_FRAME_READY = "com.humshri.geckospike.extra.WAIT_FOR_PIP_FRAME"
    }

    private fun buildPipParams(): PictureInPictureParams {
        val ratio = (HumshriPipSessionHolder.videoWidth.toFloat() /
            HumshriPipSessionHolder.videoHeight.toFloat()).coerceIn(1f / 2.39f, 2.39f)
        val builder = PictureInPictureParams.Builder()
            .setAspectRatio(Rational((ratio * 1000f).roundToInt().coerceAtLeast(1), 1000))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) builder.setAutoEnterEnabled(true)
        return builder.build()
    }
}
