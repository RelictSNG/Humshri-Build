package com.humshri.geckospike

import android.content.Context
import android.os.Environment
import android.net.Uri
import android.provider.DocumentsContract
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
import java.util.concurrent.ConcurrentHashMap

data class BrowserDownloadDestinationRequest(val id: String, val fileName: String, val mimeType: String)

class BrowserDownloadTransfer(context: Context) {
    private val appContext = context.applicationContext
    private val notifications = BrowserDownloadNotifications(context)
    private val pendingDestinations = ConcurrentHashMap<String, PendingDestination>()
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

    fun accept(
        response: WebResponse,
        isIncognito: Boolean,
        store: BrowserDownloadStore,
        defaultDirectoryUri: String? = null
    ) {
        if (isIncognito) {
            runCatching { response.body?.close() }
            return
        }
        notifications.requestPermissionIfNeeded()
        val body = response.body
        if (body == null) {
            val item = enqueueRecord(response, store)
            if (item != null) {
                val message = if (item.totalBytes > MAX_DOWNLOAD_BYTES) {
                    "Файл превышает лимит 512 МиБ"
                } else {
                    "Сервер не предоставил данные файла"
                }
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
            return
        }
        if (response.statusCode !in 200..299) {
            runCatching { body.close() }
            val item = enqueueRecord(response, store)
            if (item != null) {
                val message = "Сервер вернул HTTP ${response.statusCode}"
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
            return
        }

        val item = enqueueRecord(response, store) ?: run {
            runCatching { body.close() }
            return
        }
        notifications.showQueued(item)
        if (item.totalBytes > MAX_DOWNLOAD_BYTES) {
            runCatching { body.close() }
            val message = "Файл превышает лимит 512 МиБ"
            store.markFailed(item.id, message)
            notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            return
        }

        try {
            executor.execute {
                if (defaultDirectoryUri.isNullOrBlank()) {
                    transfer(body, item, store)
                } else {
                    transferToTree(body, item, store, Uri.parse(defaultDirectoryUri))
                }
            }
        } catch (_: RejectedExecutionException) {
            runCatching { body.close() }
            val message = "Очередь загрузок переполнена"
            store.markFailed(item.id, message)
            notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
        }
    }

    fun requestDestination(
        response: WebResponse,
        store: BrowserDownloadStore
    ): BrowserDownloadDestinationRequest? {
        notifications.requestPermissionIfNeeded()
        val body = response.body
        val item = enqueueRecord(response, store)
        if (body == null) {
            if (item != null) {
                val message = "Сервер не предоставил данные файла"
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
            return null
        }
        if (response.statusCode !in 200..299) {
            runCatching { body.close() }
            if (item != null) {
                val message = "Сервер вернул HTTP ${response.statusCode}"
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
            return null
        }
        if (item == null) {
            runCatching { body.close() }
            return null
        }
        if (item.totalBytes > MAX_DOWNLOAD_BYTES) {
            runCatching { body.close() }
            val message = "Файл превышает лимит 512 МиБ"
            store.markFailed(item.id, message)
            notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            return null
        }
        pendingDestinations[item.id] = PendingDestination(body, item)
        notifications.showAwaitingDestination(item)
        return BrowserDownloadDestinationRequest(item.id, item.fileName, item.mimeType)
    }

    fun completeDestination(id: String, destination: Uri?, store: BrowserDownloadStore) {
        val pending = pendingDestinations.remove(id) ?: return
        if (destination == null) {
            runCatching { pending.body.close() }
            store.remove(id)
            notifications.cancel(id)
            return
        }
        notifications.showQueued(pending.item)
        try {
            executor.execute { transferToUri(pending.body, pending.item, store, destination) }
        } catch (_: RejectedExecutionException) {
            runCatching { pending.body.close() }
            runCatching { appContext.contentResolver.delete(destination, null, null) }
            val message = "Очередь загрузок переполнена"
            store.markFailed(id, message)
            notifications.showFailed(pending.item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
        }
    }

    fun cancelPendingDestinations(store: BrowserDownloadStore) {
        pendingDestinations.values.forEach { pending ->
            runCatching { pending.body.close() }
            store.remove(pending.item.id)
            notifications.cancel(pending.item.id)
        }
        pendingDestinations.clear()
    }

    private data class PendingDestination(
        val body: java.io.InputStream,
        val item: BrowserDownload
    )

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
                            mainHandler.post {
                                store.updateProgress(item.id, current)
                                notifications.showProgress(item.copy(status = BrowserDownloadStatus.DOWNLOADING, downloadedBytes = current))
                            }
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
                notifications.showCompleted(item.copy(fileName = finalName, status = BrowserDownloadStatus.COMPLETED, downloadedBytes = copied, localPath = file.absolutePath))
            }
        } catch (error: Exception) {
            runCatching { body.close() }
            outputFile?.let { runCatching { it.delete() } }
            Log.w(TAG, "Download failed: ${item.id}", error)
            val message = error.message?.takeIf { it.isNotBlank() } ?: "Ошибка загрузки"
            mainHandler.post {
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
        }
    }

    private fun transferToTree(
        body: java.io.InputStream,
        item: BrowserDownload,
        store: BrowserDownloadStore,
        treeUri: Uri
    ) {
        var documentUri: Uri? = null
        try {
            val documentId = DocumentsContract.getTreeDocumentId(treeUri)
            val parentUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, documentId)
            documentUri = DocumentsContract.createDocument(
                appContext.contentResolver,
                parentUri,
                item.mimeType,
                item.fileName
            ) ?: throw IllegalStateException("Не удалось создать файл в выбранной папке")
            transferToUri(body, item, store, documentUri)
        } catch (error: Exception) {
            documentUri?.let { runCatching { appContext.contentResolver.delete(it, null, null) } }
            runCatching { body.close() }
            val message = error.message?.takeIf { it.isNotBlank() } ?: "Не удалось сохранить файл в выбранную папку"
            mainHandler.post {
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
        }
    }

    private fun transferToUri(
        body: java.io.InputStream,
        item: BrowserDownload,
        store: BrowserDownloadStore,
        destination: Uri
    ) {
        var copied = 0L
        try {
            mainHandler.post { store.markStarted(item.id, destination.toString()) }
            body.use { input ->
                val output = appContext.contentResolver.openOutputStream(destination, "wt")
                    ?: throw IllegalStateException("Не удалось открыть выбранное место для записи")
                output.use { stream ->
                    val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                    var lastProgressUpdate = 0L
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        copied += count
                        if (copied > MAX_DOWNLOAD_BYTES) {
                            throw IllegalStateException("Файл превышает лимит 512 МиБ")
                        }
                        stream.write(buffer, 0, count)
                        val now = System.currentTimeMillis()
                        if (now - lastProgressUpdate >= PROGRESS_INTERVAL_MS) {
                            val current = copied
                            mainHandler.post {
                                store.updateProgress(item.id, current)
                                notifications.showProgress(item.copy(status = BrowserDownloadStatus.DOWNLOADING, downloadedBytes = current))
                            }
                            lastProgressUpdate = now
                        }
                    }
                    stream.flush()
                }
            }
            mainHandler.post {
                store.markCompleted(item.id, destination.toString(), copied)
                notifications.showCompleted(item.copy(status = BrowserDownloadStatus.COMPLETED, downloadedBytes = copied, localPath = destination.toString()))
            }
        } catch (error: Exception) {
            runCatching { body.close() }
            runCatching { appContext.contentResolver.delete(destination, null, null) }
            Log.w(TAG, "SAF download failed: ${item.id}", error)
            val message = error.message?.takeIf { it.isNotBlank() } ?: "Ошибка сохранения файла"
            mainHandler.post {
                store.markFailed(item.id, message)
                notifications.showFailed(item.copy(status = BrowserDownloadStatus.FAILED, errorMessage = message))
            }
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
