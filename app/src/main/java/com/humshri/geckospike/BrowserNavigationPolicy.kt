package com.humshri.geckospike

import java.net.URI
import java.util.Locale

/**
 * YouTube's desktop host may serve markup without a mobile viewport. Force the
 * mobile web host and explicitly select YouTube's mobile web app mode.
 */
internal object BrowserNavigationPolicy {
    private val youtubeHosts = setOf("youtube.com", "www.youtube.com", "m.youtube.com")
    private val desktopYoutubeHosts = setOf("youtube.com", "www.youtube.com")

    fun normalizeYoutubeUrl(url: String): String {
        val parsed = runCatching { URI(url) }.getOrNull() ?: return url
        val scheme = parsed.scheme?.lowercase(Locale.ROOT) ?: return url
        if (scheme != "http" && scheme != "https") return url

        val host = parsed.host?.lowercase(Locale.ROOT) ?: return url
        if (host !in youtubeHosts) return url

        var normalized = url
        if (host in desktopYoutubeHosts) {
            val authority = parsed.rawAuthority ?: return url
            val hostIndex = authority.lowercase(Locale.ROOT).lastIndexOf(host)
            if (hostIndex < 0) return url

            val mobileAuthority = authority.substring(0, hostIndex) +
                "m.youtube.com" +
                authority.substring(hostIndex + host.length)
            val authorityStart = url.indexOf("://") + 3
            if (authorityStart < 3) return url
            val authorityEndRelative = url.substring(authorityStart)
                .indexOfAny(charArrayOf('/', '?', '#'))
            val authorityEnd = if (authorityEndRelative < 0) url.length
                else authorityStart + authorityEndRelative
            normalized = url.substring(0, authorityStart) +
                mobileAuthority + url.substring(authorityEnd)
        }

        // YouTube can persist a previous desktop choice as app=desktop. Replace
        // that choice explicitly; keep all unrelated video/search/playlist params.
        val fragmentIndex = normalized.indexOf('#')
        val queryIndex = normalized.indexOf('?')
        val hasQuery = queryIndex >= 0 && (fragmentIndex < 0 || queryIndex < fragmentIndex)
        val queryEnd = if (fragmentIndex >= 0) fragmentIndex else normalized.length
        val rawQuery = if (hasQuery) normalized.substring(queryIndex + 1, queryEnd) else ""
        val keptParams = rawQuery.split('&')
            .filter { it.isNotEmpty() }
            .filterNot { parameter ->
                val key = parameter.substringBefore('=')
                key.equals("app", ignoreCase = true) ||
                    key.equals("persist_app", ignoreCase = true)
            }
        val mobileQuery = (keptParams + listOf("persist_app=1", "app=m")).joinToString("&")
        val prefix = if (hasQuery) normalized.substring(0, queryIndex)
            else if (fragmentIndex >= 0) normalized.substring(0, fragmentIndex)
            else normalized
        val fragment = if (fragmentIndex >= 0) normalized.substring(fragmentIndex) else ""
        return "$prefix?$mobileQuery$fragment"
    }

    /**
     * Only explicit user navigation or an explicit persisted desktop-app choice may
     * trigger URL normalization. Automatic redirects must be allowed to complete:
     * Google OAuth returns to YouTube through redirects, and reloading that redirect
     * as a fresh navigation can discard the post-auth page state.
     */
    fun shouldNormalizeYoutubeNavigation(
        hasUserGesture: Boolean,
        isRedirect: Boolean,
        desktopYoutubeAppRequest: Boolean
    ): Boolean = !isRedirect && (hasUserGesture || desktopYoutubeAppRequest)

    fun isDesktopYoutubeAppRequest(url: String): Boolean {
        val parsed = runCatching { URI(url) }.getOrNull() ?: return false
        val host = parsed.host?.lowercase(Locale.ROOT) ?: return false
        if (host !in youtubeHosts) return false
        return parsed.rawQuery.orEmpty().split('&').any { parameter ->
            parameter.substringBefore('=').equals("app", ignoreCase = true) &&
                parameter.substringAfter('=', "").equals("desktop", ignoreCase = true)
        }
    }
}
