package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Test

class BrowserSettingsStoreTest {
    @Test
    fun plainHomeSearchQueryUsesSelectedSearchEngine() {
        assertEquals(
            "https://www.google.com/search?q=YouTube",
            BrowserSettingsStore.resolveAddress("YouTube", BrowserSettingsStore.SearchEngine.GOOGLE)
        )
        assertEquals(
            "https://duckduckgo.com/?q=YouTube",
            BrowserSettingsStore.resolveAddress("YouTube", BrowserSettingsStore.SearchEngine.DUCKDUCKGO)
        )
    }

    @Test
    fun domainEnteredOnHomePageBecomesHttpsUrl() {
        assertEquals(
            "https://www.youtube.com",
            BrowserSettingsStore.resolveAddress("www.youtube.com", BrowserSettingsStore.SearchEngine.GOOGLE)
        )
    }

    @Test
    fun emptyHomeSearchReturnsHome() {
        assertEquals(
            BrowserSettingsStore.HOME_URL,
            BrowserSettingsStore.resolveAddress("   ", BrowserSettingsStore.SearchEngine.GOOGLE)
        )
    }
}
