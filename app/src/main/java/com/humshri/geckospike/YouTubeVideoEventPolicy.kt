package com.humshri.geckospike

/**
 * Handles YouTube's ad-to-content transitions, where the active HTMLVideoElement
 * may change or receive new metadata without another "playing" event.
 */
internal object YouTubeVideoEventPolicy {
    /**
     * Only a frame callback (or a ready paused frame when no playing target exists)
     * can satisfy the HTML-video half of the native PiP exit frame gate.
     */
    fun isConfirmedNativePipFrame(
        event: String,
        readyState: Int,
        videoWidth: Int,
        videoHeight: Int,
        isPaused: Boolean
    ): Boolean {
        if (readyState < 2 || videoWidth <= 0 || videoHeight <= 0) return false
        return event == "native_video_frame_presented" ||
            (event == "native_video_frame_probe_unavailable" && isPaused)
    }

    /**
     * Initial PiP entry requires a newly presented frame from an actively playing video.
     * A paused-frame fallback is useful for retaining an exit snapshot, but must never start PiP.
     */
    fun isConfirmedInitialPipFrame(
        event: String,
        readyState: Int,
        videoWidth: Int,
        videoHeight: Int,
        isPaused: Boolean,
        isEnded: Boolean,
        isConnected: Boolean
    ): Boolean = event == "native_video_frame_presented" &&
        !isPaused &&
        !isEnded &&
        isConnected &&
        readyState >= 2 &&
        videoWidth > 0 &&
        videoHeight > 0

    fun shouldScheduleRecoveryForNewVideoElement(
        previousVideoId: Int?,
        currentVideoId: Int,
        nativePipActiveForTab: Boolean
    ): Boolean = nativePipActiveForTab &&
        previousVideoId != null &&
        currentVideoId > 0 &&
        previousVideoId != currentVideoId

    fun shouldScheduleRecoveryForVideoSourceChange(
        previousSource: String?,
        currentSource: String?,
        nativePipActiveForTab: Boolean
    ): Boolean = nativePipActiveForTab &&
        !previousSource.isNullOrBlank() &&
        !currentSource.isNullOrBlank() &&
        previousSource != currentSource

    fun shouldAdoptFullscreenVideo(
        event: String,
        isFullscreen: Boolean,
        isPaused: Boolean,
        isEnded: Boolean,
        readyState: Int,
        videoWidth: Int,
        videoHeight: Int
    ): Boolean {
        if (!isFullscreen || isPaused || isEnded || videoWidth <= 0 || videoHeight <= 0) return false
        return when (event) {
            "video_playing",
            "video_loadedmetadata",
            "video_durationchange" -> readyState >= 1
            "video_loadeddata",
            "video_canplay",
            "video_canplaythrough",
            "video_node_added",
            "video_node_reparented" -> readyState >= 2
            else -> false
        }
    }

    fun shouldRequestPipRecovery(
        event: String,
        isTopLevel: Boolean,
        isFullscreen: Boolean,
        isPaused: Boolean,
        isEnded: Boolean,
        readyState: Int,
        videoWidth: Int,
        videoHeight: Int
    ): Boolean {
        if (!isTopLevel || !isFullscreen || isPaused || isEnded || readyState < 2 ||
            videoWidth <= 0 || videoHeight <= 0
        ) return false
        return event in setOf(
            "video_playing",
            "video_loadeddata",
            "video_canplay",
            "video_canplaythrough",
            "video_durationchange",
            "video_node_added",
            "video_node_reparented"
        )
    }
}
