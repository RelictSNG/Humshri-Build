package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BrowserLibraryStoreTest {
    private class MemoryPersistence : BrowserLibraryPersistence {
        var savedBookmarks = emptyList<BookmarkEntry>()
        var savedHistory = emptyList<HistoryEntry>()
        override fun loadBookmarks() = savedBookmarks
        override fun saveBookmarks(items: List<BookmarkEntry>) { savedBookmarks = items.toList() }
        override fun loadHistory() = savedHistory
        override fun saveHistory(items: List<HistoryEntry>) { savedHistory = items.toList() }
    }

    @Test
    fun privateModeCannotMutateExistingLibraryData() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)
        assertTrue(store.toggleBookmark("https://saved.example", "Saved", false, 1_000L))
        store.recordVisit("https://visited.example", "Visited", false, 2_000L)
        val bookmarkId = store.bookmarks.first().id
        val historyId = store.history.first().id

        store.removeBookmark(bookmarkId, isIncognito = true)
        store.deleteHistory(historyId, isIncognito = true)
        store.clearHistory(isIncognito = true)

        assertTrue(store.isBookmarked("https://saved.example"))
        assertEquals(1, store.history.size)
        assertEquals(1, persistence.savedBookmarks.size)
        assertEquals(1, persistence.savedHistory.size)
    }

    @Test
    fun stateReloadsFromPersistence() {
        val persistence = MemoryPersistence()
        val firstStore = BrowserLibraryStore(persistence)
        firstStore.toggleBookmark("https://saved.example", "Saved", false, 1_000L)
        firstStore.recordVisit("https://visited.example", "Visited", false, 2_000L)

        val restoredStore = BrowserLibraryStore(persistence)
        assertTrue(restoredStore.isBookmarked("https://saved.example"))
        assertEquals("Visited", restoredStore.history.first().title)
    }

    @Test
    fun bookmarkToggleAddsAndRemoves() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)

        assertTrue(store.toggleBookmark("https://example.com", "Example", false, 100L))
        assertTrue(store.isBookmarked("https://example.com"))
        assertEquals(1, persistence.savedBookmarks.size)

        assertFalse(store.toggleBookmark("https://example.com", "Example", false, 200L))
        assertFalse(store.isBookmarked("https://example.com"))
        assertTrue(persistence.savedBookmarks.isEmpty())
    }

    @Test
    fun incognitoCannotWriteBookmarksOrHistory() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)

        assertFalse(store.toggleBookmark("https://private.example", "Private", true, 100L))
        store.recordVisit("https://private.example", "Private", true, 100L)

        assertTrue(store.bookmarks.isEmpty())
        assertTrue(store.history.isEmpty())
        assertTrue(persistence.savedBookmarks.isEmpty())
        assertTrue(persistence.savedHistory.isEmpty())
    }

    @Test
    fun historyRecordsWebVisitsAndUpdatesTitleWithoutDuplicateReload() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)

        store.recordVisit("https://example.com", "https://example.com", false, 1_000L)
        store.updateLatestHistoryTitle("https://example.com", "Example")
        store.recordVisit("https://example.com", "Example", false, 2_000L)

        assertEquals(1, store.history.size)
        assertEquals("Example", store.history.first().title)
        assertEquals(2_000L, store.history.first().visitedAt)
    }

    @Test
    fun historyIgnoresNonWebUrlsAndRecordsNewVisits() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)

        store.recordVisit("about:blank", "Blank", false, 1_000L)
        store.recordVisit("https://one.example", "One", false, 2_000L)
        store.recordVisit("https://two.example", "Two", false, 3_000L)
        store.recordVisit("https://one.example", "One", false, 20_000L)

        assertEquals(3, store.history.size)
        assertEquals("https://one.example", store.history.first().url)
    }

    @Test
    fun historySupportsDeleteAndClear() {
        val persistence = MemoryPersistence()
        val store = BrowserLibraryStore(persistence)
        store.recordVisit("https://one.example", "One", false, 1_000L)
        store.recordVisit("https://two.example", "Two", false, 20_000L)

        store.deleteHistory(store.history.first().id)
        assertEquals(1, store.history.size)
        assertEquals(1, persistence.savedHistory.size)

        store.clearHistory()
        assertTrue(store.history.isEmpty())
        assertTrue(persistence.savedHistory.isEmpty())
    }
}
