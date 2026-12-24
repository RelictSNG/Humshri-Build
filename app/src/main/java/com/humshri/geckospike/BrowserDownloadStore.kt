package com.humshri.geckospike

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import androidx.compose.runtime.mutableStateListOf
import java.net.URI
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.Locale
import java.util.UUID

enum class BrowserDownloadStatus {
    QUEUED, DOWNLOADING, COMPLETED, FAILED
}

data class BrowserDownload(
    val id: String,
    val fileName: String,
    val sourceUrl: String,
    val mimeType: String,
    val totalBytes: Long,
    val downloadedBytes: Long,
    val status: BrowserDownloadStatus,
    val localPath: String?,
    val createdAt: Long,
    val errorMessage: String?
)

interface BrowserDownloadPersistence {
    fun load(): List<BrowserDownload>
    fun save(items: List<BrowserDownload>)
}

class SharedPreferencesBrowserDownloadPersistence(context: Context) : BrowserDownloadPersistence {
    private val prefs = context.getSharedPreferences("humshri_browser_downloads", Context.MODE_PRIVATE)

    override fun load(): List<BrowserDownload> = runCatching {
        val array = JSONArray(prefs.getString(KEY_DOWNLOADS, "[]"))
        buildList {
            for (index in 0 until array.length()) {
                val item = array.getJSONObject(index)
                val status = runCatching {
                    BrowserDownloadStatus.valueOf(item.optString("status"))
                }.getOrDefault(BrowserDownloadStatus.FAILED)
                add(
                    BrowserDownload(
                        id = item.optString("id"),
                        fileName = item.optString("fileName"),
                        sourceUrl = item.optString("sourceUrl"),
                        mimeType = item.optString("mimeType"),
                        totalBytes = item.optLong("totalBytes").coerceAtLeast(0L),
                        downloadedBytes = item.optLong("downloadedBytes").coerceAtLeast(0L),
                        status = status,
                        localPath = item.optString("localPath").takeIf { it.isNotBlank() },
                        createdAt = item.optLong("createdAt").coerceAtLeast(0L),
                        errorMessage = item.optString("errorMessage").takeIf { it.isNotBlank() }
                    )
                )
            }
        }
    }.getOrDefault(emptyList())

    override fun save(items: List<BrowserDownload>) {
        val array = JSONArray()
        items.forEach { item ->
            array.put(JSONObject().apply {
                put("id", item.id)
                put("fileName", item.fileName)
                put("sourceUrl", item.sourceUrl)
                put("mimeType", item.mimeType)
                put("totalBytes", item.totalBytes)
                put("downloadedBytes", item.downloadedBytes)
                put("status", item.status.name)
                put("localPath", item.localPath)
                put("createdAt", item.createdAt)
                put("errorMessage", item.errorMessage)
            })
        }
        prefs.edit().putString(KEY_DOWNLOADS, array.toString()).apply()
    }

    private companion object {
        const val KEY_DOWNLOADS = "downloads"
    }
}

object BrowserDownloadNames {
    private const val MAX_FILENAME_LENGTH = 120
    private const val MAX_EXTENSION_LENGTH = 40
    fun fromHeadersOrUrl(headers: Map<String, String>, url: String): String {
        val disposition = headers.entries.firstOrNull {
            it.key.equals("Content-Disposition", ignoreCase = true)
        }?.value
        val headerName = disposition?.let(::filenameFromContentDisposition)
        val urlName = runCatching {
            val encodedPath = URI(url).rawPath
            val path = encodedPath?.substringAfterLast('/')
            path?.takeIf { it.isNotBlank() }?.let {
                URLDecoder.decode(it.replace("+", "%2B"), StandardCharsets.UTF_8.name())
            }
        }.getOrNull()
        return sanitize(headerName ?: urlName ?: "download")
    }

    fun sanitize(candidate: String): String {
        val leaf = candidate
            .replace('\\', '/')
            .substringAfterLast('/')
            .filterNot {
                it.isISOControl() ||
                    Character.getType(it) == Character.FORMAT.toInt() ||
                    it in charArrayOf('<', '>', ':', '"', '|', '?', '*')
            }
            .trim()
            .trim('.', ' ')
            .take(MAX_FILENAME_LENGTH)
        return leaf.ifBlank { "download" }
    }

    fun unique(candidate: String, reservedNames: Collection<String>): String {
        val safe = sanitize(candidate)
        val reserved = reservedNames.map { it.lowercase(Locale.ROOT) }.toSet()
        if (safe.lowercase(Locale.ROOT) !in reserved) return safe

        val dot = safe.lastIndexOf('.')
        val hasExtension = dot > 0
        val stem = if (hasExtension) safe.substring(0, dot) else safe
        val extension = if (hasExtension) safe.substring(dot).take(MAX_EXTENSION_LENGTH) else ""
        var suffix = 2
        while (true) {
            val marker = " ($suffix)"
            val maxStem = (MAX_FILENAME_LENGTH - marker.length - extension.length).coerceAtLeast(1)
            val candidateName = (stem.take(maxStem) + marker + extension).take(MAX_FILENAME_LENGTH)
            if (candidateName.lowercase(Locale.ROOT) !in reserved) return candidateName
            suffix++
        }
    }

    private fun filenameFromContentDisposition(value: String): String? {
        val encoded = Regex("""filename\*\s*=\s*UTF-8'[^']*'([^;]+)""", RegexOption.IGNORE_CASE)
            .find(value)?.groupValues?.getOrNull(1)?.trim()?.trim('"')
        if (!encoded.isNullOrBlank()) {
            runCatching {
                return URLDecoder.decode(encoded.replace("+", "%2B"), StandardCharsets.UTF_8.name())
            }
        }
        val quoted = Regex("""filename\s*=\s*"([^"]*)""", RegexOption.IGNORE_CASE)
            .find(value)?.groupValues?.getOrNull(1)
        if (!quoted.isNullOrBlank()) return quoted
        return Regex("""filename\s*=\s*([^;]+)""", RegexOption.IGNORE_CASE)
            .find(value)?.groupValues?.getOrNull(1)?.trim()?.trim('"')
    }
}

class BrowserDownloadStore(private val persistence: BrowserDownloadPersistence) {
    constructor(context: Context) : this(SharedPreferencesBrowserDownloadPersistence(context))

    val downloads = mutableStateListOf<BrowserDownload>().apply {
        addAll(
            persistence.load().map { item ->
                if (item.status == BrowserDownloadStatus.QUEUED ||
                    item.status == BrowserDownloadStatus.DOWNLOADING
                ) {
                    item.copy(
                        status = BrowserDownloadStatus.FAILED,
                        localPath = null,
                        errorMessage = "Загрузка прервана до завершения"
                    )
                } else item
            }
        )
    }

    init {
        persist()
    }

    fun enqueue(
        url: String,
        headers: Map<String, String>,
        mimeType: String?,
        totalBytes: Long,
        isIncognito: Boolean,
        reservedNames: Collection<String> = emptyList(),
        nowMillis: Long = System.currentTimeMillis()
    ): BrowserDownload? {
        if (isIncognito || downloads.size >= MAX_DOWNLOADS) return null
        val suggested = BrowserDownloadNames.fromHeadersOrUrl(headers, url)
        val fileName = BrowserDownloadNames.unique(suggested, downloads.map { it.fileName } + reservedNames)
        val item = BrowserDownload(
            id = UUID.randomUUID().toString(),
            fileName = fileName,
            sourceUrl = url,
            mimeType = mimeType?.substringBefore(';')?.trim()?.takeIf { it.isNotBlank() }
                ?: "application/octet-stream",
            totalBytes = totalBytes.coerceAtLeast(0L),
            downloadedBytes = 0L,
            status = BrowserDownloadStatus.QUEUED,
            localPath = null,
            createdAt = nowMillis,
            errorMessage = null
        )
        downloads.add(0, item)
        while (downloads.size > MAX_DOWNLOADS) downloads.removeAt(downloads.lastIndex)
        persist()
        return item
    }

    fun rename(id: String, fileName: String) = update(id) {
        it.copy(fileName = BrowserDownloadNames.sanitize(fileName))
    }

    fun markStarted(id: String, temporaryPath: String? = null) = update(id) {
        it.copy(
            status = BrowserDownloadStatus.DOWNLOADING,
            localPath = temporaryPath,
            errorMessage = null
        )
    }

    fun updateProgress(id: String, downloadedBytes: Long) = update(id) {
        it.copy(
            status = BrowserDownloadStatus.DOWNLOADING,
            downloadedBytes = downloadedBytes.coerceAtLeast(0L)
                .let { value -> if (it.totalBytes > 0L) value.coerceAtMost(it.totalBytes) else value }
        )
    }

    fun markCompleted(id: String, localPath: String, downloadedBytes: Long) = update(id) {
        it.copy(
            status = BrowserDownloadStatus.COMPLETED,
            localPath = localPath,
            downloadedBytes = downloadedBytes.coerceAtLeast(0L),
            errorMessage = null
        )
    }

    fun markFailed(id: String, message: String) = update(id) {
        it.copy(
            status = BrowserDownloadStatus.FAILED,
            localPath = null,
            errorMessage = message.take(240)
        )
    }

    fun remove(id: String) {
        val index = downloads.indexOfFirst { it.id == id }
        if (index >= 0) {
            downloads.removeAt(index)
            persist()
        }
    }

    private inline fun update(id: String, transform: (BrowserDownload) -> BrowserDownload) {
        val index = downloads.indexOfFirst { it.id == id }
        if (index >= 0) {
            downloads[index] = transform(downloads[index])
            persist()
        }
    }

    private fun persist() = persistence.save(downloads.toList())

    companion object {
        const val MAX_DOWNLOADS = 100
    }
}
