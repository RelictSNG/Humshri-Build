package com.humshri.geckospike

/**
 * Selects the best duration source for Android MediaSession.
 *
 * YouTube can leave an explicit MediaSession PositionState from a preroll ad.
 * Prefer the active fullscreen HTMLVideoElement, then Gecko's fullscreen
 * ElementMetadata, and use PositionState only as a fallback.
 */
internal object MediaSessionDurationPolicy {
    fun resolveDurationMs(
        positionStateDurationMs: Long,
        fullscreenElementDurationMs: Long,
        activeVideoElementDurationMs: Long
    ): Long {
        return when {
            activeVideoElementDurationMs > 0L -> activeVideoElementDurationMs
            fullscreenElementDurationMs > 0L -> fullscreenElementDurationMs
            positionStateDurationMs > 0L -> positionStateDurationMs
            else -> 0L
        }
    }
}
