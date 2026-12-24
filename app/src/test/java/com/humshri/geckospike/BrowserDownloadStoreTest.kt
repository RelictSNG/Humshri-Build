package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrowserDownloadStoreTest {
    private class MemoryPersistence : BrowserDownloadPersistence {
        var saved = emptyList<BrowserDownload>()
        override fun load() = saved
        override fun save(items: List<BrowserDownload>) { saved = items.toList() }
    }

    @Test
    fun filenamePrefersUtf8ContentDispositionAndSanitizesPath() {
        val name = BrowserDownloadNames.fromHeadersOrUrl(
            mapOf("content-disposition" to "attachment; filename*=UTF-8''..%2Freport%20final.pdf"),
            "https://example.test/ignored"
        )
        assertEquals("report final.pdf", name)
    }

    @Test
    fun filenameFallsBackToUrlAndRemovesUnsafeCharacters() {
        assertEquals(
            "report.pdf",
            BrowserDownloadNames.fromHeadersOrUrl(emptyMap(), "https://example.test/path/report%3A.pdf")
        )
    }

    @Test
    fun duplicateNamesReceiveNumberedSuffixBeforeExtension() {
        assertEquals(
            "report (3).pdf",
            BrowserDownloadNames.unique("report.pdf", listOf("report.pdf", "REPORT (2).PDF"))
        )
    }

    @Test
    fun filenameSanitizationRemovesUnicodeBidirectionalFormattingControls() {
        assertEquals("invoicefdp.exe", BrowserDownloadNames.sanitize("invoice\u202Efdp.exe"))
    }

    @Test
    fun duplicateFilenameWithLongExtensionStaysWithinLengthLimit() {
        val original = "a".repeat(90) + "." + "x".repeat(29)
        val duplicate = BrowserDownloadNames.unique(original, listOf(original))
        assertTrue(duplicate.length <= 120)
        assertTrue(duplicate.startsWith("a"))
        assertTrue(duplicate.contains(" (2)."))
    }

    @Test
    fun enqueuePersistsAndProgressTransitionsToCompleted() {
        val persistence = MemoryPersistence()
        val store = BrowserDownloadStore(persistence)
        val item = store.enqueue(
            "https://example.test/report.pdf",
            mapOf("Content-Disposition" to "attachment; filename=\"report.pdf\""),
            "application/pdf",
            100L,
            isIncognito = false,
            nowMillis = 123L
        )!!

        store.markStarted(item.id)
        store.updateProgress(item.id, 40L)
        store.markCompleted(item.id, "/private/app/downloads/report.pdf", 100L)

        assertEquals(BrowserDownloadStatus.COMPLETED, store.downloads.first().status)
        assertEquals(100L, store.downloads.first().downloadedBytes)
        assertEquals(1, persistence.saved.size)
        assertEquals(item.id, persistence.saved.first().id)
    }

    @Test
    fun incognitoDownloadIsNotCreatedOrPersisted() {
        val persistence = MemoryPersistence()
        val store = BrowserDownloadStore(persistence)

        val item = store.enqueue(
            "https://private.example/secret.pdf",
            emptyMap(),
            "application/pdf",
            10L,
            isIncognito = true
        )

        assertNull(item)
        assertTrue(store.downloads.isEmpty())
        assertTrue(persistence.saved.isEmpty())
    }

    @Test
    fun interruptedDownloadRestoresAsFailedWithoutTemporaryPath() {
        val persistence = MemoryPersistence()
        val firstStore = BrowserDownloadStore(persistence)
        val item = firstStore.enqueue("https://example.test/large.bin", emptyMap(), null, 500L, false)!!
        firstStore.markStarted(item.id, "/tmp/partial.part")
        firstStore.updateProgress(item.id, 100L)

        val restored = BrowserDownloadStore(persistence)

        assertEquals(BrowserDownloadStatus.FAILED, restored.downloads.first().status)
        assertNull(restored.downloads.first().localPath)
        assertTrue(restored.downloads.first().errorMessage!!.contains("прервана"))
    }

    @Test
    fun failedDownloadsCanBeRemoved() {
        val persistence = MemoryPersistence()
        val store = BrowserDownloadStore(persistence)
        val item = store.enqueue("https://example.test/a.bin", emptyMap(), null, -1L, false)!!
        store.markFailed(item.id, "network error")
        assertEquals(BrowserDownloadStatus.FAILED, store.downloads.first().status)

        store.remove(item.id)

        assertTrue(store.downloads.isEmpty())
        assertFalse(persistence.saved.any { it.id == item.id })
    }
}
