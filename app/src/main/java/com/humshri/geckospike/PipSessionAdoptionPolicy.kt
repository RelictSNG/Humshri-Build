package com.humshri.geckospike

/** Pure decisions shared by the dedicated PiP Activity handoff and source-session callbacks. */
internal object PipSessionAdoptionPolicy {
    fun shouldAdoptIntoExistingActivity(
        activityPresent: Boolean,
        activityFinishing: Boolean,
        activityDestroyed: Boolean
    ): Boolean = activityPresent && !activityFinishing && !activityDestroyed

    fun shouldExitPreviousSource(
        previousSourcePresent: Boolean,
        sameSourceSession: Boolean
    ): Boolean = previousSourcePresent && !sameSourceSession

    fun shouldIgnoreSourceExit(
        callbackMatchesCurrentSource: Boolean,
        cleanupStarted: Boolean
    ): Boolean = !callbackMatchesCurrentSource || cleanupStarted
}
