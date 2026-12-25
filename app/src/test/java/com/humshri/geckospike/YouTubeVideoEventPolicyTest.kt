package com.humshri.geckospike

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class YouTubeVideoEventPolicyTest {
    @Test
    fun initialPipRequiresPresentedFrameFromPlayingVideo() {
        assertTrue(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false,
                isEnded = false,
                isConnected = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_probe_unavailable",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = true,
                isEnded = false,
                isConnected = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = true,
                isEnded = false,
                isConnected = true
            )
        )
    }

    @Test
    fun initialPipRejectsUnreadyUnsupportedAndFailedFrameProbes() {
        for (event in listOf(
            "native_video_frame_probe_waiting",
            "native_video_frame_probe_unsupported",
            "native_video_frame_probe_failed",
            "native_video_frame_probe_unavailable"
        )) {
            assertFalse(
                YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                    event = event,
                    readyState = 2,
                    videoWidth = 1920,
                    videoHeight = 1080,
                    isPaused = false,
                    isEnded = false,
                    isConnected = true
                )
            )
        }
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false,
                isEnded = false,
                isConnected = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 0,
                videoHeight = 1080,
                isPaused = false,
                isEnded = false,
                isConnected = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false,
                isEnded = true,
                isConnected = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedInitialPipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false,
                isEnded = false,
                isConnected = false
            )
        )
    }

    @Test
    fun newFullscreenVideoElementSchedulesRecoveryWhenNativePipIsActive() {
        assertTrue(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForNewVideoElement(
                previousVideoId = 1,
                currentVideoId = 2,
                nativePipActiveForTab = true
            )
        )
    }

    @Test
    fun firstVideoDoesNotScheduleReplacementAndInactivePipDoesNotRecover() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForNewVideoElement(
                previousVideoId = null,
                currentVideoId = 2,
                nativePipActiveForTab = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForNewVideoElement(
                previousVideoId = 1,
                currentVideoId = 2,
                nativePipActiveForTab = false
            )
        )
    }

    @Test
    fun sameVideoElementSourceChangeSchedulesNativePipRecovery() {
        assertTrue(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForVideoSourceChange(
                previousSource = "https://www.youtube.com/blob/ad-stream",
                currentSource = "https://www.youtube.com/blob/content-stream",
                nativePipActiveForTab = true
            )
        )
    }

    @Test
    fun emptyIntermediateSourceDoesNotScheduleRecovery() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForVideoSourceChange(
                previousSource = "https://www.youtube.com/blob/ad-stream",
                currentSource = "",
                nativePipActiveForTab = true
            )
        )
    }

    @Test
    fun unchangedSourceOrInactivePipDoesNotScheduleRecovery() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForVideoSourceChange(
                previousSource = "https://www.youtube.com/blob/ad-stream",
                currentSource = "https://www.youtube.com/blob/ad-stream",
                nativePipActiveForTab = true
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.shouldScheduleRecoveryForVideoSourceChange(
                previousSource = "https://www.youtube.com/blob/ad-stream",
                currentSource = "https://www.youtube.com/blob/content-stream",
                nativePipActiveForTab = false
            )
        )
    }

    @Test
    fun metadataFromNewFullscreenVideoCanReplacePreviousElementWithoutPlayingEvent() {
        assertTrue(
            YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                event = "video_loadedmetadata",
                isFullscreen = true,
                isPaused = false,
                isEnded = false,
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }

    @Test
    fun fullscreenVideoNodeInsertionAndReparentCanIdentifyActiveVideo() {
        for (event in listOf("video_node_added", "video_node_reparented")) {
            assertTrue(
                YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                    event = event,
                    isFullscreen = true,
                    isPaused = false,
                    isEnded = false,
                    readyState = 2,
                    videoWidth = 1920,
                    videoHeight = 1080
                )
            )
        }
    }

    @Test
    fun loadedDataAndCanPlayCanIdentifyNewFullscreenVideo() {
        for (event in listOf("video_loadeddata", "video_canplay", "video_canplaythrough")) {
            assertTrue(
                YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                    event = event,
                    isFullscreen = true,
                    isPaused = false,
                    isEnded = false,
                    readyState = 2,
                    videoWidth = 1920,
                    videoHeight = 1080
                )
            )
        }
    }


    @Test
    fun pausedFullscreenElementDoesNotReplaceActiveVideoIdentity() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                event = "video_loadedmetadata",
                isFullscreen = true,
                isPaused = true,
                isEnded = false,
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }

    @Test
    fun metadataFromNonFullscreenVideoCannotReplaceFullscreenVideo() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldAdoptFullscreenVideo(
                event = "video_loadedmetadata",
                isFullscreen = false,
                isPaused = false,
                isEnded = false,
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }

    @Test
    fun pipRecoveryCanStartWhenNewVideoHasAFrameButNoNewPlayingEvent() {
        assertTrue(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_canplay",
                isTopLevel = true,
                isFullscreen = true,
                isPaused = false,
                isEnded = false,
                readyState = 3,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }


    @Test
    fun recoveryRejectsNonFullscreenVideoEvenWhenItIsPlaying() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_canplay",
                isTopLevel = true,
                isFullscreen = false,
                isPaused = false,
                isEnded = false,
                readyState = 3,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }

    @Test
    fun pipRecoveryRejectsPausedOrNotYetDecodedVideo() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_canplay",
                isTopLevel = true,
                isFullscreen = true,
                isPaused = true,
                isEnded = false,
                readyState = 3,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_loadedmetadata",
                isTopLevel = true,
                isFullscreen = true,
                isPaused = false,
                isEnded = false,
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
    }

    @Test
    fun pipRecoveryRejectsSubframesAndAudioOnlyMedia() {
        assertFalse(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_canplay",
                isTopLevel = false,
                isFullscreen = true,
                isPaused = false,
                isEnded = false,
                readyState = 3,
                videoWidth = 1920,
                videoHeight = 1080
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.shouldRequestPipRecovery(
                event = "video_canplay",
                isTopLevel = true,
                isFullscreen = true,
                isPaused = false,
                isEnded = false,
                readyState = 3,
                videoWidth = 0,
                videoHeight = 0
            )
        )
    }

    @Test
    fun nativePipExitAcceptsOnlyPresentedOrReadyPausedVideoFrames() {
        assertTrue(
            YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false
            )
        )
        assertTrue(
            YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                event = "native_video_frame_probe_unavailable",
                readyState = 2,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = true
            )
        )
    }

    @Test
    fun nativePipExitRejectsFailedUnsupportedWaitingAndUnreadyFrameProbes() {
        for (event in listOf(
            "native_video_frame_probe_unsupported",
            "native_video_frame_probe_failed",
            "native_video_frame_probe_waiting",
            "native_video_frame_probe_unavailable"
        )) {
            assertFalse(
                YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                    event = event,
                    readyState = 2,
                    videoWidth = 1920,
                    videoHeight = 1080,
                    isPaused = false
                )
            )
        }
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                event = "native_video_frame_presented",
                readyState = 1,
                videoWidth = 1920,
                videoHeight = 1080,
                isPaused = false
            )
        )
        assertFalse(
            YouTubeVideoEventPolicy.isConfirmedNativePipFrame(
                event = "native_video_frame_presented",
                readyState = 2,
                videoWidth = 0,
                videoHeight = 1080,
                isPaused = false
            )
        )
    }
}
