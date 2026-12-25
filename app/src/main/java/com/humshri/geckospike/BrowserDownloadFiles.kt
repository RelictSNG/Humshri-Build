package com.humshri.geckospike

import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.File

object BrowserDownloadFiles {
    fun open(context: Context, item: BrowserDownload) {
        val uri = storedUri(context, item) ?: run {
            val file = verifiedFile(context, item) ?: return
            FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        }
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, item.mimeType)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            clipData = ClipData.newUri(context.contentResolver, item.fileName, uri)
        }
        context.startActivity(Intent.createChooser(intent, "Открыть файл"))
    }

    fun share(context: Context, item: BrowserDownload) {
        val uri = storedUri(context, item) ?: run {
            val file = verifiedFile(context, item) ?: return
            FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        }
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = item.mimeType
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            clipData = ClipData.newUri(context.contentResolver, item.fileName, uri)
        }
        context.startActivity(Intent.createChooser(intent, "Поделиться файлом"))
    }

    fun delete(context: Context, item: BrowserDownload): Boolean {
        val uri = storedUri(context, item)
        if (uri != null) return runCatching { context.contentResolver.delete(uri, null, null) > 0 }.getOrDefault(false)
        val file = verifiedFile(context, item) ?: return false
        return runCatching { file.delete() }.getOrDefault(false)
    }

    fun exists(context: Context, item: BrowserDownload): Boolean {
        val uri = storedUri(context, item)
        if (uri != null) {
            return runCatching {
                context.contentResolver.openFileDescriptor(uri, "r")?.use { true } ?: false
            }.getOrDefault(false)
        }
        return verifiedFile(context, item) != null
    }

    private fun storedUri(context: Context, item: BrowserDownload): Uri? {
        if (item.status != BrowserDownloadStatus.COMPLETED) return null
        val value = item.localPath ?: return null
        return runCatching { Uri.parse(value) }.getOrNull()
            ?.takeIf { it.scheme == "content" }
    }

    private fun verifiedFile(context: Context, item: BrowserDownload): File? {
        if (item.status != BrowserDownloadStatus.COMPLETED) return null
        val path = item.localPath ?: return null
        val file = runCatching { File(path).canonicalFile }.getOrNull() ?: return null
        val roots = listOfNotNull(
            context.getExternalFilesDir(android.os.Environment.DIRECTORY_DOWNLOADS),
            File(context.filesDir, "downloads")
        ).mapNotNull { runCatching { it.canonicalFile }.getOrNull() }
        val allowed = roots.any { root ->
            file.path.startsWith(root.path + File.separator)
        }
        return file.takeIf { allowed && it.isFile && it.canRead() }
    }
}
