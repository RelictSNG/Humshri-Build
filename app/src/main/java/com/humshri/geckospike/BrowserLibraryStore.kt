package com.humshri.geckospike

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import androidx.compose.runtime.mutableStateListOf
import java.util.UUID

data class BookmarkEntry(
    val id: String,
    val url: String,
    val title: String,
    val createdAt: Long
)

data class HistoryEntry(
    val id: String,
    val url: String,
    val title: String,
    val visitedAt: Long
)

interface BrowserLibraryPersistence {
    fun loadBookmarks(): List<BookmarkEntry>
    fun saveBookmarks(items: List<BookmarkEntry>)
    fun loadHistory(): List<HistoryEntry>
    fun saveHistory(items: List<HistoryEntry>)
}

class SharedPreferencesBrowserLibraryPersistence(context: Context) : BrowserLibraryPersistence {
    private val prefs = context.getSharedPreferences("humshri_browser_library", Context.MODE_PRIVATE)

    override fun loadBookmarks(): List<BookmarkEntry> = runCatching {
        val array = JSONArray(prefs.getString("bookmarks", "[]"))
        buildList {
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                add(
                    BookmarkEntry(
                        id = item.optString("id"),
                        url = item.optString("url"),
                        title = item.optString("title"),
                        createdAt = item.optLong("createdAt")
                    )
                )
            }
        }
    }.getOrDefault(emptyList())

    override fun saveBookmarks(items: List<BookmarkEntry>) {
        val array = JSONArray()
        items.forEach { item ->
            array.put(JSONObject().apply {
                put("id", item.id)
                put("url", item.url)
                put("title", item.title)
                put("createdAt", item.createdAt)
            })
        }
        prefs.edit().putString("bookmarks", array.toString()).apply()
    }

    override fun loadHistory(): List<HistoryEntry> = runCatching {
        val array = JSONArray(prefs.getString("history", "[]"))
        buildList {
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                add(
                    HistoryEntry(
                        id = item.optString("id"),
                        url = item.optString("url"),
                        title = item.optString("title"),
                        visitedAt = item.optLong("visitedAt")
                    )
                )
            }
        }
    }.getOrDefault(emptyList())

    override fun saveHistory(items: List<HistoryEntry>) {
        val array = JSONArray()
        items.forEach { item ->
            array.put(JSONObject().apply {
                put("id", item.id)
                put("url", item.url)
                put("title", item.title)
                put("visitedAt", item.visitedAt)
            })
        }
        prefs.edit().putString("history", array.toString()).apply()
    }
}

class BrowserLibraryStore(private val persistence: BrowserLibraryPersistence) {
    constructor(context: Context) : this(SharedPreferencesBrowserLibraryPersistence(context))

    val bookmarks = mutableStateListOf<BookmarkEntry>().apply { addAll(persistence.loadBookmarks()) }
    val history = mutableStateListOf<HistoryEntry>().apply { addAll(persistence.loadHistory()) }

    fun isBookmarked(url: String): Boolean =
        url.startsWithWebUrl() && bookmarks.any { it.url == url }

    fun toggleBookmark(
        url: String,
        title: String,
        isIncognito: Boolean,
        nowMillis: Long = System.currentTimeMillis()
    ): Boolean {
        if (isIncognito || !url.startsWithWebUrl()) return false
        val existing = bookmarks.indexOfFirst { it.url == url }
        if (existing >= 0) {
            bookmarks.removeAt(existing)
            persistence.saveBookmarks(bookmarks.toList())
            return false
        }
        bookmarks.add(
            0,
            BookmarkEntry(
                id = UUID.randomUUID().toString(),
                url = url,
                title = title.ifBlank { url },
                createdAt = nowMillis
            )
        )
        if (bookmarks.size > MAX_BOOKMARKS) bookmarks.removeAt(bookmarks.lastIndex)
        persistence.saveBookmarks(bookmarks.toList())
        return true
    }

    fun removeBookmark(id: String, isIncognito: Boolean = false) {
        if (isIncognito) return
        val index = bookmarks.indexOfFirst { it.id == id }
        if (index >= 0) {
            bookmarks.removeAt(index)
            persistence.saveBookmarks(bookmarks.toList())
        }
    }

    fun recordVisit(
        url: String,
        title: String,
        isIncognito: Boolean,
        nowMillis: Long = System.currentTimeMillis()
    ) {
        if (isIncognito || !url.startsWithWebUrl()) return
        val latest = history.firstOrNull()
        if (latest != null && latest.url == url && nowMillis >= latest.visitedAt &&
            nowMillis - latest.visitedAt <= DEDUPE_WINDOW_MS
        ) {
            history[0] = latest.copy(
                title = title.ifBlank { latest.title.ifBlank { url } },
                visitedAt = nowMillis
            )
        } else {
            history.add(
                0,
                HistoryEntry(
                    id = UUID.randomUUID().toString(),
                    url = url,
                    title = title.ifBlank { url },
                    visitedAt = nowMillis
                )
            )
            while (history.size > MAX_HISTORY) history.removeAt(history.lastIndex)
        }
        persistence.saveHistory(history.toList())
    }

    fun updateLatestHistoryTitle(url: String, title: String) {
        if (!url.startsWithWebUrl() || title.isBlank()) return
        val index = history.indexOfFirst { it.url == url }
        if (index >= 0 && history[index].title != title) {
            history[index] = history[index].copy(title = title)
            persistence.saveHistory(history.toList())
        }
    }

    fun deleteHistory(id: String, isIncognito: Boolean = false) {
        if (isIncognito) return
        val index = history.indexOfFirst { it.id == id }
        if (index >= 0) {
            history.removeAt(index)
            persistence.saveHistory(history.toList())
        }
    }

    fun clearHistory(isIncognito: Boolean = false) {
        if (isIncognito) return
        history.clear()
        persistence.saveHistory(emptyList())
    }

    private fun String.startsWithWebUrl(): Boolean =
        startsWith("https://", ignoreCase = true) || startsWith("http://", ignoreCase = true)

    companion object {
        const val MAX_BOOKMARKS = 500
        const val MAX_HISTORY = 500
        const val DEDUPE_WINDOW_MS = 10_000L
    }
}
