package com.humshri.geckospike

import android.app.Application
import android.util.Log
import com.posthog.android.PostHogAndroid
import com.posthog.android.PostHogAndroidConfig

/**
 * Privacy-minimal PostHog setup.
 *
 * Captures app lifecycle events and uncaught technical exceptions. Browser navigation,
 * visited URLs, search terms, page contents, UI interactions, deep links and session
 * recordings are intentionally excluded. Exception messages and stack traces can contain
 * technical context. Analytics remains disabled when build-time configuration is absent.
 */
class HumshriApplication : Application() {
    override fun onCreate() {
        super.onCreate()

        val projectToken = BuildConfig.POSTHOG_PROJECT_TOKEN.trim()
        val host = BuildConfig.POSTHOG_HOST.trim()
        if (projectToken.isEmpty() || host.isEmpty()) {
            if (BuildConfig.DEBUG) {
                Log.i(TAG, "PostHog disabled: POSTHOG_PROJECT_TOKEN and POSTHOG_HOST must both be configured.")
            }
            return
        }

        val config = PostHogAndroidConfig(
            projectToken = projectToken,
            host = host
        ).apply {
            debug = BuildConfig.DEBUG
            captureApplicationLifecycleEvents = true
            captureScreenViews = false
            captureDeepLinks = false
            captureElementInteractions = false
            capturePushNotificationOpened = false
            // User-authorized technical crash reporting. The SDK captures uncaught exceptions.
            errorTrackingConfig.autoCapture = true
        }

        PostHogAndroid.setup(this, config)
        Log.i(TAG, "Privacy-minimal PostHog analytics and exception tracking initialized.")
    }

    private companion object {
        const val TAG = "HumshriAnalytics"
    }
}
