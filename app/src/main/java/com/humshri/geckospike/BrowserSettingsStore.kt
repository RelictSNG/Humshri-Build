package com.humshri.geckospike

import android.content.Context
import java.net.URLEncoder

class BrowserSettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("humshri_browser_settings", Context.MODE_PRIVATE)

    enum class SearchEngine(
        val label: String,
        val description: String,
        private val template: String
    ) {
        GOOGLE("Google", "Большой индекс и сильный поиск по изображениям, картам и местным организациям.", "https://www.google.com/search?q=%s"),
        DUCKDUCKGO("DuckDuckGo", "Акцент на приватности и меньшая персонализация; часть результатов поступает от партнёров.", "https://duckduckgo.com/?q=%s"),
        BRAVE("Brave Search", "Собственный независимый поисковый индекс.", "https://search.brave.com/search?q=%s"),
        STARTPAGE("Startpage", "Результаты Google с дополнительной защитой приватности.", "https://www.startpage.com/sp/search?query=%s"),
        YANDEX("Яндекс", "Хорошо работает с русскоязычными запросами и региональной информацией.", "https://yandex.com/search/?text=%s"),
        SEARXNG("SearXNG", "Метапоиск по разным поисковым системам; доступность зависит от публичного узла.", "https://searx.be/search?q=%s"),
        MOJEEK("Mojeek", "Независимый поисковый индекс с акцентом на приватность.", "https://www.mojeek.com/search?q=%s"),
        SWISSCOWS("Swisscows", "Приватность и семейная фильтрация контента.", "https://swisscows.com/web?query=%s"),
        QWANT("Qwant", "Европейский поисковик с акцентом на приватность.", "https://www.qwant.com/?q=%s"),
        ECOSIA("Ecosia", "Доход от поиска поддерживает экологические проекты.", "https://www.ecosia.org/search?q=%s"),
        MARGINALIA("Marginalia Search", "Ищет независимые, небольшие и некоммерческие сайты.", "https://marginalia-search.com/search?query=%s"),
        YACY("YaCy", "Децентрализованный P2P-поиск; доступность зависит от публичного узла.", "https://yacy.searchlab.eu/yacysearch.html?query=%s");

        fun search(query: String): String = template.replace("%s", URLEncoder.encode(query, "UTF-8"))
    }

    var searchEngine: SearchEngine
        get() = runCatching { SearchEngine.valueOf(prefs.getString("search_engine", SearchEngine.GOOGLE.name)!!) }
            .getOrDefault(SearchEngine.GOOGLE)
        set(value) { prefs.edit().putString("search_engine", value.name).apply() }

    var openLinksInNewTab: Boolean
        get() = prefs.getBoolean("open_links_new_tab", true)
        set(value) { prefs.edit().putBoolean("open_links_new_tab", value).apply() }

    var openNewTabsInBackground: Boolean
        get() = prefs.getBoolean("open_new_tabs_background", false)
        set(value) { prefs.edit().putBoolean("open_new_tabs_background", value).apply() }

    var askDownloadLocation: Boolean
        get() = prefs.getBoolean("ask_download_location", false)
        set(value) { prefs.edit().putBoolean("ask_download_location", value).apply() }

    var downloadDirectoryUri: String?
        get() = prefs.getString("download_directory_uri", null)
        set(value) {
            prefs.edit().apply {
                if (value.isNullOrBlank()) remove("download_directory_uri")
                else putString("download_directory_uri", value)
            }.apply()
        }

    var floatingButtonSize: Int
        get() = prefs.getInt("floating_button_size", 42).coerceIn(32, 64)
        set(value) { prefs.edit().putInt("floating_button_size", value.coerceIn(32, 64)).apply() }

    var floatingButtonOpacity: Float
        get() = prefs.getFloat("floating_button_opacity", 1f).coerceIn(0.25f, 1f)
        set(value) { prefs.edit().putFloat("floating_button_opacity", value.coerceIn(0.25f, 1f)).apply() }

    var floatingButtonX: Float
        get() = prefs.getFloat("floating_button_x", 14f)
        set(value) { prefs.edit().putFloat("floating_button_x", value).apply() }

    var floatingButtonY: Float
        get() = prefs.getFloat("floating_button_y", 205f)
        set(value) { prefs.edit().putFloat("floating_button_y", value).apply() }

    fun resetInterface() {
        prefs.edit().remove("floating_button_size").remove("floating_button_opacity")
            .remove("floating_button_x").remove("floating_button_y").apply()
    }

    fun resetTabs() {
        prefs.edit().remove("open_links_new_tab").remove("open_new_tabs_background").apply()
    }

    fun resetSearch() {
        prefs.edit().remove("search_engine").apply()
    }

    companion object {
        const val HOME_URL = "humshri://home"
        fun resolveAddress(raw: String, engine: SearchEngine): String {
            val value = raw.trim()
            if (value.isEmpty()) return HOME_URL
            if (value.startsWith("http://", true) || value.startsWith("https://", true)) return value
            val urlLike = value.contains(".") && !value.contains(" ")
            return if (urlLike) "https://$value" else engine.search(value)
        }
    }
}
