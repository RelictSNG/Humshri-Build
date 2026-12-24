package com.humshri.geckospike

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

data class SavedTab(
    val id: String,
    val url: String,
    val title: String,
    val lastActive: Long,
    val sessionState: String?
)

class BrowserSessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("humshri_browser_session", Context.MODE_PRIVATE)

    fun save(tabs: List<BrowserTab>, activeId: String?) {
        val array = JSONArray()
        tabs.filterNot { it.isIncognito }.forEach { tab ->
            array.put(JSONObject().apply {
                put("id", tab.id)
                put("url", tab.url)
                put("title", tab.title)
                put("lastActive", tab.lastActive)
                tab.serializedSessionState?.let { put("sessionState", it) }
            })
        }
        val normalActive = activeId?.takeIf { id -> tabs.any { it.id == id && !it.isIncognito } }
        prefs.edit().putString("normal_tabs", array.toString()).putString("active_tab_id", normalActive).apply()
    }

    fun restore(): Pair<List<SavedTab>, String?> {
        val raw = prefs.getString("normal_tabs", null) ?: return emptyList<SavedTab>() to null
        return runCatching {
            val array = JSONArray(raw)
            val restored = buildList {
                for (i in 0 until array.length()) {
                    val item = array.getJSONObject(i)
                    add(SavedTab(
                        id = item.optString("id"),
                        url = item.optString("url", BrowserSettingsStore.HOME_URL),
                        title = item.optString("title", "Новая вкладка"),
                        lastActive = item.optLong("lastActive", 0L),
                        sessionState = item.optString("sessionState").takeIf { it.isNotBlank() && it != "null" }
                    ))
                }
            }
            restored to prefs.getString("active_tab_id", null)
        }.getOrDefault(emptyList<SavedTab>() to null)
    }
}
