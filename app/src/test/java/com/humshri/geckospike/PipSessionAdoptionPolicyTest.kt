package com.humshri.geckospike

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PipSessionAdoptionPolicyTest {
    @Test
    fun adoptsIntoLiveDedicatedActivity() {
        assertTrue(
            PipSessionAdoptionPolicy.shouldAdoptIntoExistingActivity(
                activityPresent = true,
                activityFinishing = false,
                activityDestroyed = false
            )
        )
    }

    @Test
    fun queuesWhenActivityIsMissingFinishingOrDestroyed() {
        assertFalse(
            PipSessionAdoptionPolicy.shouldAdoptIntoExistingActivity(
                activityPresent = false,
                activityFinishing = false,
                activityDestroyed = false
            )
        )
        assertFalse(
            PipSessionAdoptionPolicy.shouldAdoptIntoExistingActivity(
                activityPresent = true,
                activityFinishing = true,
                activityDestroyed = false
            )
        )
        assertFalse(
            PipSessionAdoptionPolicy.shouldAdoptIntoExistingActivity(
                activityPresent = true,
                activityFinishing = false,
                activityDestroyed = true
            )
        )
    }

    @Test
    fun sameSourceVideoReplacementDoesNotExitSourceSession() {
        assertFalse(
            PipSessionAdoptionPolicy.shouldExitPreviousSource(
                previousSourcePresent = true,
                sameSourceSession = true
            )
        )
    }

    @Test
    fun differentSourceSessionIsReleasedDuringAdoption() {
        assertTrue(
            PipSessionAdoptionPolicy.shouldExitPreviousSource(
                previousSourcePresent = true,
                sameSourceSession = false
            )
        )
    }

    @Test
    fun sourceExitFromOldSessionOrDuringCleanupIsIgnored() {
        assertTrue(
            PipSessionAdoptionPolicy.shouldIgnoreSourceExit(
                callbackMatchesCurrentSource = false,
                cleanupStarted = false
            )
        )
        assertTrue(
            PipSessionAdoptionPolicy.shouldIgnoreSourceExit(
                callbackMatchesCurrentSource = true,
                cleanupStarted = true
            )
        )
    }

    @Test
    fun currentSourceExitIsNotIgnoredWhenWindowIsOpen() {
        assertFalse(
            PipSessionAdoptionPolicy.shouldIgnoreSourceExit(
                callbackMatchesCurrentSource = true,
                cleanupStarted = false
            )
        )
    }
}
