package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Test

class MediaSessionDurationPolicyTest {
    @Test
    fun activeVideoElementOverridesStalePrerollPositionState() {
        assertEquals(
            3_000_000L,
            MediaSessionDurationPolicy.resolveDurationMs(
                positionStateDurationMs = 6_000L,
                fullscreenElementDurationMs = 6_000L,
                activeVideoElementDurationMs = 3_000_000L
            )
        )
    }

    @Test
    fun fullscreenElementMetadataOverridesPositionStateWhenVideoEventIsUnavailable() {
        assertEquals(
            3_000_000L,
            MediaSessionDurationPolicy.resolveDurationMs(
                positionStateDurationMs = 6_000L,
                fullscreenElementDurationMs = 3_000_000L,
                activeVideoElementDurationMs = 0L
            )
        )
    }

    @Test
    fun positionStateRemainsFallbackForOrdinaryMedia() {
        assertEquals(
            3_000_000L,
            MediaSessionDurationPolicy.resolveDurationMs(
                positionStateDurationMs = 3_000_000L,
                fullscreenElementDurationMs = 0L,
                activeVideoElementDurationMs = 0L
            )
        )
    }

    @Test
    fun unknownDurationsStayUnknown() {
        assertEquals(
            0L,
            MediaSessionDurationPolicy.resolveDurationMs(
                positionStateDurationMs = 0L,
                fullscreenElementDurationMs = 0L,
                activeVideoElementDurationMs = 0L
            )
        )
    }

    @Test
    fun invalidNegativeDurationsAreIgnored() {
        assertEquals(
            6_000L,
            MediaSessionDurationPolicy.resolveDurationMs(
                positionStateDurationMs = 6_000L,
                fullscreenElementDurationMs = -1L,
                activeVideoElementDurationMs = -1L
            )
        )
    }
}
