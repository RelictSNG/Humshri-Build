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
import org.mozilla.geckoview.GeckoPreferenceController
import org.mozilla.geckoview.WebExtension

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
        settingsStore = BrowserSettingsStore(applicationContext)
        runtime = (application as HumshriApplication).getGeckoRuntime()
        runtime.configurationChanged(resources.configuration)
        GeckoMediaPlaybackService.setCommandListener(this)
        setContent { }
        prepareGeckoRuntime()
    }

    private fun prepareGeckoRuntime() {
        val runtimePreferences = listOf(
            GeckoPreferenceController.SetGeckoPreference.setBoolPref(
                "media.geckoview.audio_session_type.enabled",
                true,
                GeckoPreferenceController.PREF_BRANCH_USER
            ),
            GeckoPreferenceController.SetGeckoPreference.setBoolPref(
                "dom.audio_session.enabled",
                true,
                GeckoPreferenceController.PREF_BRANCH_USER
            ),
            // YouTube temporarily clears the active video's src during ad end cards.
            // Gecko's default 1s emptied timeout closes PiP before the source is restored.
            // Keep normal auto-close behavior, but allow a 10s recovery window.
            GeckoPreferenceController.SetGeckoPreference.setIntPref(
                "media.videocontrols.picture-in-picture.auto-close.timeoutMs",
                10_000,
                GeckoPreferenceController.PREF_BRANCH_USER
            )
        )
        GeckoPreferenceController.setGeckoPrefs(runtimePreferences).accept(
            { results ->
                val allApplied = results?.values?.all { it } == true
                PipDiagnostics.record(this, "GECKO_RUNTIME_PREFS allApplied=$allApplied values=${results ?: "null"}")
                installPipDiagnosticsExtension()
            },
            { error ->
                PipDiagnostics.record(
                    this,
                    "GECKO_RUNTIME_PREFS_FAILED ${error?.javaClass?.simpleName ?: "unknown"}: ${error?.message.orEmpty()}"
                )
                installPipDiagnosticsExtension()
            }
        )
    }

    private fun installPipDiagnosticsExtension() {
        runtime.getWebExtensionController().ensureBuiltIn(
            "resource://android/assets/pip_diagnostics/",
            "humshri-pip-diagnostics@humshri.local"
        ).accept(
            { extension ->
                PipDiagnostics.record(this, "PIP_DIAGNOSTICS_EXTENSION_READY")
                startBrowser(extension)
            },
            { error ->
                PipDiagnostics.record(
                    this,
                    "PIP_DIAGNOSTICS_EXTENSION_FAILED ${error?.javaClass?.simpleName ?: "unknown"}: ${error?.message.orEmpty()}"
                )
                startBrowser(null)
            }
        )
    }

    private fun startBrowser(extension: WebExtension?) {
        runOnUiThread {
            if (isFinishing || isDestroyed || ::browser.isInitialized) return@runOnUiThread
            val retainedBrowser = lastCustomNonConfigurationInstance as? BrowserController
            browser = retainedBrowser ?: BrowserController(applicationContext, runtime, settingsStore, extension)
            browser.attachActivity(this)
            setContent {
                HumshriApp(browser, settingsStore)
            }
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

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (::browser.isInitialized) browser.onActivityWindowFocusChanged(hasFocus)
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

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        runtime.configurationChanged(newConfig)
    }

    override fun onRetainCustomNonConfigurationInstance(): Any? {
        return if (::browser.isInitialized) browser else super.onRetainCustomNonConfigurationInstance()
    }

    override fun onDestroy() {
        GeckoMediaPlaybackService.clearCommandListener(this)
        if (::browser.isInitialized) {
            browser.detachActivity(this)
            if (isFinishing) browser.dispose()
        }
        super.onDestroy()
    }
}
