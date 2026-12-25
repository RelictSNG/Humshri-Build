package com.humshri.geckospike

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PictureInPicturePolicyTest {
    @Test
    fun allowsPiPWhileFullscreen() {
        assertTrue(
            PictureInPicturePolicy.isEligible(
                isFullscreen = true,
                recentFullscreenExit = false,
                requestPending = false
            )
        )
    }

    @Test
    fun allowsPiPImmediatelyAfterFullscreenExit() {
        assertTrue(
            PictureInPicturePolicy.isEligible(
                isFullscreen = false,
                recentFullscreenExit = true,
                requestPending = false
            )
        )
    }

    @Test
    fun allowsAnAlreadyRequestedFullscreenTransition() {
        assertTrue(
            PictureInPicturePolicy.isEligible(
                isFullscreen = false,
                recentFullscreenExit = false,
                requestPending = true
            )
        )
    }

    @Test
    fun rejectsPiPForEmbeddedVideoWithoutFullscreenTransition() {
        assertFalse(
            PictureInPicturePolicy.isEligible(
                isFullscreen = false,
                recentFullscreenExit = false,
                requestPending = false
            )
        )
    }

    @Test
    fun allowsNativePiPOnlyForTheActivePlayingFullscreenTab() {
        assertTrue(
            PictureInPicturePolicy.shouldEnterNativePip(
                hasSystemFeature = true,
                isFullscreen = true,
                recentFullscreenExit = false,
                mediaPlaying = true,
                mediaTabMatches = true,
                pipAlreadyActive = false,
                requestPending = false
            )
        )
    }

    @Test
    fun rejectsNativePiPWithoutSystemFeature() {
        assertFalse(nativePiPEligible(hasSystemFeature = false))
    }

    @Test
    fun rejectsNativePiPForEmbeddedVideo() {
        assertFalse(nativePiPEligible(isFullscreen = false))
    }

    @Test
    fun rejectsNativePiPWhenMediaIsPaused() {
        assertFalse(nativePiPEligible(mediaPlaying = false))
    }

    @Test
    fun rejectsNativePiPWhenPlayingMediaBelongsToAnotherTab() {
        assertFalse(nativePiPEligible(mediaTabMatches = false))
    }

    @Test
    fun rejectsNativePiPWhenAnotherPiPIsActive() {
        assertFalse(nativePiPEligible(pipAlreadyActive = true))
    }

    @Test
    fun rejectsNativePiPWhileAnotherRequestIsPending() {
        assertFalse(nativePiPEligible(requestPending = true))
    }

    @Test
    fun acceptsGeckoTokenCallbackWhileNativeRequestIsPending() {
        assertTrue(
            PictureInPicturePolicy.shouldAcceptNativeGeckoCallback(
                nativeTabMatches = true,
                requestPending = true,
                activityInPictureInPicture = false
            )
        )
    }

    @Test
    fun acceptsGeckoTokenCallbackAfterNativePipTransition() {
        assertTrue(
            PictureInPicturePolicy.shouldAcceptNativeGeckoCallback(
                nativeTabMatches = true,
                requestPending = false,
                activityInPictureInPicture = true
            )
        )
    }

    @Test
    fun rejectsLateGeckoCallbackAfterNativePipHasEnded() {
        assertFalse(
            PictureInPicturePolicy.shouldAcceptNativeGeckoCallback(
                nativeTabMatches = false,
                requestPending = false,
                activityInPictureInPicture = false
            )
        )
    }

    private fun nativePiPEligible(
        hasSystemFeature: Boolean = true,
        isFullscreen: Boolean = true,
        recentFullscreenExit: Boolean = false,
        mediaPlaying: Boolean = true,
        mediaTabMatches: Boolean = true,
        pipAlreadyActive: Boolean = false,
        requestPending: Boolean = false
    ): Boolean = PictureInPicturePolicy.shouldEnterNativePip(
        hasSystemFeature = hasSystemFeature,
        isFullscreen = isFullscreen,
        recentFullscreenExit = recentFullscreenExit,
        mediaPlaying = mediaPlaying,
        mediaTabMatches = mediaTabMatches,
        pipAlreadyActive = pipAlreadyActive,
        requestPending = requestPending
    )

}
