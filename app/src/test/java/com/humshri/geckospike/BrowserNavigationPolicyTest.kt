package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BrowserNavigationPolicyTest {
    @Test
    fun rewritesYoutubeDesktopHostsToMobileHost() {
        assertEquals(
            "https://m.youtube.com/watch?v=abc&persist_app=1&app=m",
            BrowserNavigationPolicy.normalizeYoutubeUrl("https://www.youtube.com/watch?v=abc")
        )
        assertEquals(
            "http://m.youtube.com/?persist_app=1&app=m",
            BrowserNavigationPolicy.normalizeYoutubeUrl("http://youtube.com/")
        )
    }

    @Test
    fun preservesVideoPlaylistParametersFragmentAndPort() {
        assertEquals(
            "https://m.youtube.com:8443/watch/a%2Fb?list=PL%2F123&v=x&persist_app=1&app=m#details",
            BrowserNavigationPolicy.normalizeYoutubeUrl(
                "https://www.youtube.com:8443/watch/a%2Fb?list=PL%2F123&v=x#details"
            )
        )
    }

    @Test
    fun replacesPersistedDesktopModeWithMobileMode() {
        assertEquals(
            "https://m.youtube.com/watch?v=abc&persist_app=1&app=m",
            BrowserNavigationPolicy.normalizeYoutubeUrl(
                "https://m.youtube.com/watch?v=abc&persist_app=1&app=desktop"
            )
        )
        assertTrue(
            BrowserNavigationPolicy.isDesktopYoutubeAppRequest(
                "https://www.youtube.com/watch?v=abc&app=desktop"
            )
        )
        assertFalse(
            BrowserNavigationPolicy.isDesktopYoutubeAppRequest(
                "https://m.youtube.com/watch?v=abc&app=m"
            )
        )
    }

    @Test
    fun doesNotRewriteOtherYoutubeSubdomainsOrLookalikeHosts() {
        val unchanged = listOf(
            "https://music.youtube.com/",
            "https://youtube-nocookie.com/embed/abc",
            "https://www.youtube.com.evil.example/watch?v=x",
            "https://example.com/?next=https://www.youtube.com"
        )
        unchanged.forEach { url ->
            assertEquals(url, BrowserNavigationPolicy.normalizeYoutubeUrl(url))
        }
    }

    @Test
    fun googleSearchRedirectToYoutubeCanBeNormalized() {
        assertTrue(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = false,
            isRedirect = true,
            desktopYoutubeAppRequest = false,
            triggerUri = "https://www.google.com/search?q=video",
            targetUri = "https://www.youtube.com/watch?v=abc"
        ))
        assertTrue(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = false,
            isRedirect = true,
            desktopYoutubeAppRequest = false,
            triggerUri = "https://www.google.pl/url?q=https%3A%2F%2Fwww.youtube.com%2Fwatch",
            targetUri = "https://www.youtube.com/watch?v=abc"
        ))
    }

    @Test
    fun googleAccountsAndYoutubeAuthenticationRedirectsAreNotNormalized() {
        val googleSearch = "https://www.google.com/search?q=video"
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            false, true, false, googleSearch,
            "https://accounts.google.com/ServiceLogin?continue=https://youtube.com"
        ))
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            false, true, false, googleSearch,
            "https://www.youtube.com/signin?action=auth"
        ))
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            false, true, false, "https://www.google.com.evil.example/search",
            "https://www.youtube.com/watch?v=abc"
        ))
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            false, true, false, "https://www.google.com/",
            "https://www.youtube.com/watch?v=abc"
        ))
    }

    @Test
    fun directNavigationRulesRemainUnchanged() {
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = false,
            isRedirect = true,
            desktopYoutubeAppRequest = false
        ))
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = true,
            isRedirect = true,
            desktopYoutubeAppRequest = true
        ))
        assertTrue(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = true,
            isRedirect = false,
            desktopYoutubeAppRequest = false,
            targetUri = "https://www.youtube.com/watch?v=abc"
        ))
        assertTrue(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = false,
            isRedirect = false,
            desktopYoutubeAppRequest = true,
            targetUri = "https://www.youtube.com/watch?v=abc"
        ))
        assertFalse(BrowserNavigationPolicy.shouldNormalizeYoutubeNavigation(
            hasUserGesture = true,
            isRedirect = false,
            desktopYoutubeAppRequest = false,
            targetUri = "https://www.youtube.com/signin?action=auth"
        ))
    }

    @Test
    fun doesNotRewriteNonHttpSchemesOrMalformedUrls() {
        assertEquals(
            "file:///data/local/tmp/youtube.html",
            BrowserNavigationPolicy.normalizeYoutubeUrl("file:///data/local/tmp/youtube.html")
        )
        assertEquals("not a url", BrowserNavigationPolicy.normalizeYoutubeUrl("not a url"))
    }
}
