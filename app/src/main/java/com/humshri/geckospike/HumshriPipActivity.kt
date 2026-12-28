package com.humshri.geckospike

import android.app.PictureInPictureParams
import android.content.Intent
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.util.Rational
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle
import org.mozilla.geckoview.GeckoSession
import org.mozilla.geckoview.GeckoView
import kotlin.math.roundToInt

/** Hosts Gecko's cloned PiP video in a separate Android task. */
class HumshriPipActivity : ComponentActivity() {
    private var geckoView: GeckoView? = null
    private var pipSession: GeckoSession? = null
    private var sourceSession: GeckoSession? = null
    private var notifyGeckoOnClose = true
    private var returnToBrowserOnResume = false
    private var enteredPipOnce = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val clone = HumshriPipSessionHolder.pipSession
        val source = HumshriPipSessionHolder.sourceSession
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_CREATE clonePresent=${clone != null} sourcePresent=${source != null} taskId=$taskId")
        if (clone == null || source == null) {
            PipDiagnostics.record(this, "PIP_ACTIVITY_ON_CREATE_ABORT missingSession=true")
            Log.w("HumshriGecko", "PiP Activity launched without a session")
            finish()
            return
        }

        pipSession = clone
        sourceSession = source
        HumshriPipSessionHolder.registerActivity(this)
        runCatching { source.getSessionPictureInPicture().setKeepActive(true) }
            .onSuccess { PipDiagnostics.record(this, "PIP_SOURCE_KEEP_ACTIVE true") }
            .onFailure { PipDiagnostics.record(this, "PIP_SOURCE_KEEP_ACTIVE_ERROR ${it.javaClass.simpleName}: ${it.message}") }
        val view = GeckoView(this)
        geckoView = view
        setContentView(view)
        PipDiagnostics.record(this, "PIP_GECKOVIEW_SET_CONTENT")
        view.setSession(clone)
        PipDiagnostics.record(this, "PIP_GECKOVIEW_SET_SESSION")
        // Required by Mozilla's GeckoView example to initialize the token-backed clone context.
        clone.loadUri("about:blank")
        PipDiagnostics.record(this, "PIP_CLONE_LOAD_BLANK_RETURNED")
    }

    fun closeForGecko() {
        notifyGeckoOnClose = false
        finish()
    }

    fun closeForBrowser() {
        notifyGeckoOnClose = true
        finish()
    }

    override fun onResume() {
        super.onResume()
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_RESUME inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()} finishing=$isFinishing enteredOnce=$enteredPipOnce taskId=$taskId")
        if (returnToBrowserOnResume) {
            PipDiagnostics.record(this, "PIP_ACTIVITY_RETURN_TO_BROWSER")
            returnToBrowserOnResume = false
            startActivity(
                Intent(this, HumshriBrowserActivity::class.java)
                    .addFlags(
                        Intent.FLAG_ACTIVITY_NEW_TASK or
                            Intent.FLAG_ACTIVITY_CLEAR_TOP or
                            Intent.FLAG_ACTIVITY_SINGLE_TOP
                    )
            )
            finish()
            return
        }
        if (!enteredPipOnce) {
            enteredPipOnce = true
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
                PipDiagnostics.record(this, "PIP_ENTER_REFUSED sdkBelow26=true")
                finish()
                return
            }
            try {
                val entered = enterPictureInPictureMode(buildPipParams())
                PipDiagnostics.record(this, "PIP_ENTER_RETURNED entered=$entered inPipNow=$isInPictureInPictureMode")
                if (!entered) {
                    Log.w("HumshriGecko", "Android refused dedicated PiP Activity")
                    notifyGeckoOnClose = true
                    finish()
                }
            } catch (error: Throwable) {
                PipDiagnostics.record(this, "PIP_ENTER_EXCEPTION type=${error.javaClass.simpleName} message=${error.message}")
                Log.w("HumshriGecko", "Android refused dedicated PiP Activity", error)
                notifyGeckoOnClose = true
                finish()
            }
        }
    }

    override fun onUserLeaveHint() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_USER_LEAVE_HINT inPip=$isInPictureInPictureMode finishing=$isFinishing")
        super.onUserLeaveHint()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !isInPictureInPictureMode) {
            runCatching { enterPictureInPictureMode(buildPipParams()) }
                .onSuccess { PipDiagnostics.record(this, "PIP_REENTER_RETURNED entered=$it inPipNow=$isInPictureInPictureMode") }
                .onFailure {
                    PipDiagnostics.record(this, "PIP_REENTER_EXCEPTION type=${it.javaClass.simpleName} message=${it.message}")
                    Log.w("HumshriGecko", "Unable to re-enter PiP", it)
                }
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
        if (isInPictureInPictureMode) return
        if (lifecycle.currentState == Lifecycle.State.CREATED) {
            notifyGeckoOnClose = true
            finish()
        } else {
            notifyGeckoOnClose = true
            returnToBrowserOnResume = true
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        (application as HumshriApplication).getGeckoRuntime().configurationChanged(newConfig)
    }

    override fun onPause() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_PAUSE inPip=$isInPictureInPictureMode finishing=$isFinishing changingConfig=$isChangingConfigurations")
        super.onPause()
    }

    override fun onStop() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_STOP inPip=$isInPictureInPictureMode finishing=$isFinishing changingConfig=$isChangingConfigurations")
        super.onStop()
    }

    override fun onDestroy() {
        PipDiagnostics.record(this, "PIP_ACTIVITY_ON_DESTROY inPip=$isInPictureInPictureMode finishing=$isFinishing notifyGecko=$notifyGeckoOnClose")
        geckoView?.let { view -> runCatching { view.releaseSession() } }
        HumshriPipSessionHolder.unregisterActivity(this)
        HumshriPipSessionHolder.finish(sourceSession, pipSession, notifyGeckoOnClose)
        geckoView = null
        pipSession = null
        sourceSession = null
        super.onDestroy()
    }

    private fun buildPipParams(): PictureInPictureParams {
        val ratio = (HumshriPipSessionHolder.videoWidth.toFloat() /
            HumshriPipSessionHolder.videoHeight.toFloat()).coerceIn(1f / 2.39f, 2.39f)
        val builder = PictureInPictureParams.Builder()
            .setAspectRatio(Rational((ratio * 1000f).roundToInt(), 1000))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) builder.setAutoEnterEnabled(true)
        return builder.build()
    }
}
