package com.humshri.geckospike

import android.app.ActivityManager
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.ComponentActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.mozilla.geckoview.GeckoRuntime

class HumshriBrowserActivity : ComponentActivity(), GeckoMediaPlaybackService.CommandListener {
    private lateinit var runtime: GeckoRuntime
    private lateinit var browser: BrowserController
    private lateinit var settingsStore: BrowserSettingsStore

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        PipDiagnostics.record(this, "BROWSER_ON_CREATE ${PipDiagnostics.environment(this)}")
        title = "Humshri"
        val taskIcon = getDrawable(R.mipmap.ic_launcher)?.let { drawable ->
            val size = 128
            Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888).also { bitmap ->
                val canvas = Canvas(bitmap)
                drawable.setBounds(0, 0, size, size)
                drawable.draw(canvas)
            }
        }
        setTaskDescription(
            ActivityManager.TaskDescription(
                "Humshri",
                taskIcon,
                Color.rgb(27, 21, 27)
            )
        )
        settingsStore = BrowserSettingsStore(this)
        runtime = GeckoRuntime.create(applicationContext)
        browser = BrowserController(this, runtime, settingsStore)
        GeckoMediaPlaybackService.setCommandListener(this)
        setContent {
            HumshriApp(browser, settingsStore)
        }
    }

    fun applyFullscreenUi(enabled: Boolean) {
        if (enabled && requestedOrientation != ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE) {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        } else if (!enabled && requestedOrientation == ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE) {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
        WindowCompat.setDecorFitsSystemWindows(window, !enabled)
        val controller = WindowInsetsControllerCompat(window, window.decorView)
        if (enabled) {
            controller.systemBarsBehavior =
                WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            controller.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            controller.show(WindowInsetsCompat.Type.systemBars())
        }
    }

    override fun onUserLeaveHint() {
        PipDiagnostics.record(this, "BROWSER_ON_USER_LEAVE_HINT inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()} finishing=$isFinishing")
        super.onUserLeaveHint()
        if (::browser.isInitialized) {
            val handled = browser.requestPictureInPictureForUserLeave()
            PipDiagnostics.record(this, "BROWSER_ON_USER_LEAVE_HINT_NATIVE_PIP handled=$handled")
        } else {
            PipDiagnostics.record(this, "BROWSER_ON_USER_LEAVE_HINT browserNotInitialized=true")
        }
    }

    override fun onPictureInPictureRequested(): Boolean {
        PipDiagnostics.record(this, "BROWSER_ON_PICTURE_IN_PICTURE_REQUESTED inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()}")
        val handled = ::browser.isInitialized && browser.requestPictureInPictureForUserLeave()
        PipDiagnostics.record(this, "BROWSER_ON_PICTURE_IN_PICTURE_REQUESTED handled=$handled")
        return handled || super.onPictureInPictureRequested()
    }

    override fun onPlayFromSystem() {
        if (::browser.isInitialized) browser.playMediaFromSystem()
    }

    override fun onPauseFromSystem() {
        if (::browser.isInitialized) browser.pauseMediaFromSystem()
    }

    override fun onSeekToFromSystem(positionMs: Long) {
        if (::browser.isInitialized) browser.seekMediaFromSystem(positionMs)
    }

    override fun onStart() {
        super.onStart()
        PipDiagnostics.record(this, "BROWSER_ON_START inPip=$isInPictureInPictureMode")
        HumshriPipSessionHolder.setBrowserActivityStarted(true)
    }

    override fun onStop() {
        PipDiagnostics.record(this, "BROWSER_ON_STOP inPip=$isInPictureInPictureMode changingConfig=$isChangingConfigurations")
        HumshriPipSessionHolder.setBrowserActivityStarted(false)
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        PipDiagnostics.record(this, "BROWSER_ON_RESUME inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()}")
        if (::browser.isInitialized) browser.onActivityResumed()
    }

    override fun onPause() {
        PipDiagnostics.record(this, "BROWSER_ON_PAUSE inPip=$isInPictureInPictureMode hasFocus=${hasWindowFocus()} finishing=$isFinishing")
        if (::browser.isInitialized) browser.onActivityPaused(isInPictureInPictureMode)
        super.onPause()
    }

    override fun onPictureInPictureModeChanged(isInPictureInPictureMode: Boolean, newConfig: android.content.res.Configuration) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        PipDiagnostics.record(this, "BROWSER_PIP_MODE_CHANGED inPip=$isInPictureInPictureMode")
        if (::browser.isInitialized) browser.onAndroidPictureInPictureModeChanged(isInPictureInPictureMode)
    }

    override fun onDestroy() {
        GeckoMediaPlaybackService.setCommandListener(null)
        if (::browser.isInitialized && isFinishing) browser.dispose()
        super.onDestroy()
    }
}
