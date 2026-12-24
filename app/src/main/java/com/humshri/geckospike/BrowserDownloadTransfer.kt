package com.humshri.geckospike

import android.content.Context
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.util.Log
import org.mozilla.geckoview.WebResponse
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

class BrowserDownloadTransfer(context: Context) {
    private val appContext = context.applicationContext
    private val mainHandler = Handler(Looper.getMainLooper())
    private val executor = ThreadPoolExecutor(
        1,
        1,
        0L,
        TimeUnit.MILLISECONDS,
        ArrayBlockingQueue(8),
        { task -> Thread(task, "HumshriDownload").apply { isDaemon = true } },
        ThreadPoolExecutor.AbortPolicy()
    )

    init {
        val cutoff = System.currentTimeMillis() - STALE_PARTIAL_AGE_MS
        downloadDirectory().listFiles()
            ?.filter { it.name.startsWith(".humshri_") && it.name.endsWith(".part") && it.lastModified() < cutoff }
            ?.forEach { runCatching { it.delete() } }
    }

    fun accept(response: WebResponse, isIncognito: Boolean, store: BrowserDownloadStore) {
        val body = response.body
        if (body == null) {
            if (!isIncognito) {
                val item = enqueueRecord(response, store)
                if (item != null) {
                    val message = if (item.totalBytes > MAX_DOWNLOAD_BYTES) {
                        "Файл превышает лимит 512 МиБ"
                    } else {
                        "Сервер не предоставил данные файла"
                    }
                    store.markFailed(item.id, message)
                }
            }
            return
        }

        if (isIncognito || response.statusCode !in 200..299) {
            runCatching { body.close() }
            if (!isIncognito) {
                val item = enqueueRecord(response, store)
                if (item != null) store.markFailed(item.id, "Сервер вернул HTTP ${response.statusCode}")
            }
            return
        }

        val item = enqueueRecord(response, store) ?: run {
            runCatching { body.close() }
            return
        }
        if (item.totalBytes > MAX_DOWNLOAD_BYTES) {
            runCatching { body.close() }
            store.markFailed(item.id, "Файл превышает лимит 512 МиБ")
            return
        }

        try {
            executor.execute {
                transfer(body, item, store)
            }
        } catch (_: RejectedExecutionException) {
            runCatching { body.close() }
            store.markFailed(item.id, "Очередь загрузок переполнена")
        }
    }

    private fun enqueueRecord(
        response: WebResponse,
        store: BrowserDownloadStore
    ): BrowserDownload? {
        val directory = downloadDirectory()
        val reserved = directory.listFiles()?.map { it.name }.orEmpty()
        val total = response.headers.entries.firstOrNull {
            it.key.equals("Content-Length", ignoreCase = true)
        }?.value?.toLongOrNull()?.coerceAtLeast(0L) ?: 0L
        return store.enqueue(
            url = response.uri,
            headers = response.headers,
            mimeType = response.headers.entries.firstOrNull {
                it.key.equals("Content-Type", ignoreCase = true)
            }?.value,
            totalBytes = total,
            isIncognito = false,
            reservedNames = reserved
        )
    }

    private fun transfer(
        body: java.io.InputStream,
        item: BrowserDownload,
        store: BrowserDownloadStore
    ) {
        var outputFile: File? = null
        try {
            val directory = downloadDirectory()
            if (!directory.exists() && !directory.mkdirs()) {
                throw IllegalStateException("Не удалось создать каталог загрузок")
            }
            val temporary = File(directory, ".humshri_${item.id}.part")
            if (!temporary.createNewFile()) throw IllegalStateException("Не удалось создать временный файл загрузки")
            outputFile = temporary
            mainHandler.post { store.markStarted(item.id, temporary.absolutePath) }

            var copied = 0L
            var lastProgressUpdate = 0L
            body.use { input ->
                FileOutputStream(temporary).use { output ->
                    val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        copied += count
                        if (copied > MAX_DOWNLOAD_BYTES) {
                            throw IllegalStateException("Файл превышает лимит 512 МиБ")
                        }
                        output.write(buffer, 0, count)
                        val now = System.currentTimeMillis()
                        if (now - lastProgressUpdate >= PROGRESS_INTERVAL_MS) {
                            val current = copied
                            mainHandler.post { store.updateProgress(item.id, current) }
                            lastProgressUpdate = now
                        }
                    }
                    output.fd.sync()
                }
            }
            val existing = directory.listFiles()?.map { it.name }.orEmpty()
                .filterNot { it == temporary.name }
            val finalName = BrowserDownloadNames.unique(item.fileName, existing)
            val file = File(directory, finalName)
            if (!temporary.renameTo(file)) throw IllegalStateException("Не удалось сохранить загруженный файл")
            outputFile = null
            mainHandler.post {
                if (finalName != item.fileName) store.rename(item.id, finalName)
                store.markCompleted(item.id, file.absolutePath, copied)
            }
        } catch (error: Exception) {
            runCatching { body.close() }
            outputFile?.let { runCatching { it.delete() } }
            Log.w(TAG, "Download failed: ${item.id}", error)
            val message = error.message?.takeIf { it.isNotBlank() } ?: "Ошибка загрузки"
            mainHandler.post { store.markFailed(item.id, message) }
        }
    }

    private fun downloadDirectory(): File =
        appContext.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
            ?: File(appContext.filesDir, "downloads")

    companion object {
        const val MAX_DOWNLOAD_BYTES = 512L * 1024L * 1024L
        private const val PROGRESS_INTERVAL_MS = 250L
        private const val STALE_PARTIAL_AGE_MS = 24L * 60L * 60L * 1000L
        private const val TAG = "HumshriDownload"
    }
}
