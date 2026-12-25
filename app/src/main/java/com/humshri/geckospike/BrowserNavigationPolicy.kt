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
     * Direct user navigation keeps the established normalization behavior.
     *
     * Redirects are handled more narrowly: Google Search/outbound-click redirects
     * to YouTube are normalized before the desktop host can render, while OAuth,
     * sign-in and unrelated redirects are allowed to complete untouched.
     */
    fun shouldNormalizeYoutubeNavigation(
        hasUserGesture: Boolean,
        isRedirect: Boolean,
        desktopYoutubeAppRequest: Boolean,
        triggerUri: String? = null,
        targetUri: String? = null
    ): Boolean {
        if (!isRedirect) return hasUserGesture || desktopYoutubeAppRequest
        if (targetUri.isNullOrBlank() || isYoutubeAuthenticationUrl(targetUri)) return false
        return isGoogleSearchOrOutboundTrigger(triggerUri)
    }

    private fun isGoogleSearchOrOutboundTrigger(triggerUri: String?): Boolean {
        val sourceUri = triggerUri ?: return false
        val parsed = runCatching { URI(sourceUri) }.getOrNull() ?: return false
        val scheme = parsed.scheme?.lowercase(Locale.ROOT) ?: return false
        if (scheme != "http" && scheme != "https") return false

        val host = parsed.host?.lowercase(Locale.ROOT)?.removePrefix("www.") ?: return false
        val googleHost = Regex("""google\.(?:[a-z]{2,3}|(?:co|com|net|org|gov|edu)\.[a-z]{2})""")
        if (!googleHost.matches(host)) return false

        val path = parsed.rawPath.orEmpty().ifBlank { "/" }.lowercase(Locale.ROOT)
        if (path == "/search" || path.startsWith("/search/") ||
            path == "/url" || path.startsWith("/url/") ||
            path == "/aclk" || path.startsWith("/aclk/")
        ) return true

        if (path != "/") return false
        return parsed.rawQuery.orEmpty().split('&').any { parameter ->
            parameter.substringBefore('=').lowercase(Locale.ROOT) in setOf("q", "url", "adurl")
        }
    }

    private fun isYoutubeAuthenticationUrl(url: String): Boolean {
        val parsed = runCatching { URI(url) }.getOrNull() ?: return true
        val host = parsed.host?.lowercase(Locale.ROOT) ?: return true
        if (host !in youtubeHosts) return false
        val path = parsed.rawPath.orEmpty().lowercase(Locale.ROOT)
        val authSegments = setOf("signin", "servicelogin", "oauth", "authorize", "authentication")
        return path.split('/').any { it in authSegments } ||
            path.contains("/o/oauth2/") ||
            path.contains("/service_login")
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
