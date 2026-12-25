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
     * Direct user navigation keeps the established mobile-host behavior.
     *
     * Redirects are normalized only when the redirect was initiated by a known
     * Google Search/outbound URL and the destination is ordinary YouTube content.
     * Google Accounts and YouTube sign-in/OAuth destinations are deliberately
     * excluded so authentication state is never restarted by the embedder.
     */
    fun shouldNormalizeYoutubeNavigation(
        hasUserGesture: Boolean,
        isRedirect: Boolean,
        desktopYoutubeAppRequest: Boolean,
        triggerUri: String? = null,
        targetUri: String? = null
    ): Boolean {
        if (!isRedirect) {
            if (!hasUserGesture && !desktopYoutubeAppRequest) return false
            return targetUri.isNullOrBlank() || isSafeYoutubeContentDestination(targetUri)
        }
        if (triggerUri.isNullOrBlank() || targetUri.isNullOrBlank()) return false
        return isGoogleSearchOrOutbound(triggerUri) &&
            isSafeYoutubeContentDestination(targetUri)
    }

    private fun isGoogleSearchOrOutbound(url: String): Boolean {
        val parsed = runCatching { URI(url) }.getOrNull() ?: return false
        if (parsed.scheme?.lowercase(Locale.ROOT) !in setOf("http", "https")) return false
        val host = parsed.host?.lowercase(Locale.ROOT) ?: return false
        val googleHost = host.matches(
            Regex("^(?:www\\.)?google\\.(?:com|[a-z]{2}|co\\.[a-z]{2}|com\\.[a-z]{2})$")
        )
        if (!googleHost) return false
        val path = parsed.path.orEmpty().lowercase(Locale.ROOT)
        return path == "/search" || path.startsWith("/url") ||
            path.startsWith("/aclk") || path.startsWith("/pagead/aclk")
    }

    fun describeNavigationUrl(url: String?): String {
        if (url.isNullOrBlank()) return "none"
        val parsed = runCatching { URI(url) }.getOrNull() ?: return "invalid"
        val host = parsed.host?.lowercase(Locale.ROOT) ?: return "non-http"
        val path = parsed.path.orEmpty().take(120)
        return "$host$path"
    }

    private fun isSafeYoutubeContentDestination(url: String): Boolean {
        val parsed = runCatching { URI(url) }.getOrNull() ?: return false
        val host = parsed.host?.lowercase(Locale.ROOT) ?: return false
        if (host !in youtubeHosts) return false
        val path = parsed.path.orEmpty().lowercase(Locale.ROOT)
        return !path.startsWith("/signin") && !path.startsWith("/oauth") &&
            !path.startsWith("/login") && !path.startsWith("/servicelogin")
    }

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
