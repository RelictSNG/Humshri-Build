package com.humshri.geckospike

import android.app.ActivityManager
import android.content.pm.ActivityInfo
import android.content.res.Configuration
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
        super.onUserLeaveHint()
        if (::browser.isInitialized) browser.requestPictureInPictureForUserLeave()
    }

    override fun onPictureInPictureModeChanged(
        isInPictureInPictureMode: Boolean,
        newConfig: Configuration
    ) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        if (::browser.isInitialized) {
            browser.onAndroidPictureInPictureModeChanged(isInPictureInPictureMode)
        }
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

    override fun onResume() {
        super.onResume()
        if (::browser.isInitialized) browser.onActivityResumed()
    }

    override fun onPause() {
        if (::browser.isInitialized) browser.setActiveFocused(false)
        super.onPause()
    }

    override fun onDestroy() {
        GeckoMediaPlaybackService.setCommandListener(null)
        if (::browser.isInitialized && isFinishing) browser.dispose()
        super.onDestroy()
    }
}
