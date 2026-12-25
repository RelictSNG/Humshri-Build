package com.humshri.geckospike

/** Guards PiP to fullscreen playback while tolerating Gecko's fullscreen-exit callback ordering. */
internal object PictureInPicturePolicy {
    const val FULLSCREEN_EXIT_GRACE_MS = 3_000L

    fun isEligible(
        isFullscreen: Boolean,
        recentFullscreenExit: Boolean,
        requestPending: Boolean
    ): Boolean = isFullscreen || recentFullscreenExit || requestPending

    /** Accept Gecko's asynchronous token callback only for the in-flight native Home handoff. */
    fun shouldAcceptNativeGeckoCallback(
        nativeTabMatches: Boolean,
        requestPending: Boolean,
        activityInPictureInPicture: Boolean
    ): Boolean = nativeTabMatches && (requestPending || activityInPictureInPicture)

    /** Home-triggered PiP must be entered synchronously for the exact playing fullscreen tab. */
    fun shouldEnterNativePip(
        hasSystemFeature: Boolean,
        isFullscreen: Boolean,
        recentFullscreenExit: Boolean,
        mediaPlaying: Boolean,
        mediaTabMatches: Boolean,
        pipAlreadyActive: Boolean,
        requestPending: Boolean
    ): Boolean = hasSystemFeature &&
        (isFullscreen || recentFullscreenExit) &&
        mediaPlaying &&
        mediaTabMatches &&
        !pipAlreadyActive &&
        !requestPending
}
