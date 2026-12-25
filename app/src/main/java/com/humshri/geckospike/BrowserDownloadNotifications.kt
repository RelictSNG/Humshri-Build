package com.humshri.geckospike

import android.Manifest
import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.widget.Toast
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import java.util.concurrent.ConcurrentHashMap

class BrowserDownloadNotifications(context: Context) {
    private val appContext = context.applicationContext
    private val hostContext = context
    private val manager = NotificationManagerCompat.from(appContext)
    private val lastProgressAt = ConcurrentHashMap<String, Long>()

    init {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Загрузки Humshri",
                NotificationManager.IMPORTANCE_LOW
            ).apply { description = "Состояние загрузок файлов в браузере" }
            appContext.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    fun requestPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT < 33 ||
            ContextCompat.checkSelfPermission(appContext, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
        ) return

        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (prefs.getBoolean(KEY_PERMISSION_REQUESTED, false)) return
        val activity = hostContext as? Activity ?: return
        prefs.edit().putBoolean(KEY_PERMISSION_REQUESTED, true).apply()
        ActivityCompat.requestPermissions(
            activity,
            arrayOf(Manifest.permission.POST_NOTIFICATIONS),
            REQUEST_PERMISSION_CODE
        )
    }

    fun showAwaitingDestination(item: BrowserDownload) {
        Toast.makeText(hostContext, "Выберите место сохранения: ${item.fileName}", Toast.LENGTH_SHORT).show()
    }

    fun showQueued(item: BrowserDownload) {
        Toast.makeText(hostContext, "Загрузка началась: ${item.fileName}", Toast.LENGTH_SHORT).show()
        publish(item, "Подготовка загрузки", ongoing = true, indeterminate = true)
    }

    fun showProgress(item: BrowserDownload) {
        val now = System.currentTimeMillis()
        val previous = lastProgressAt[item.id] ?: 0L
        if (now - previous < PROGRESS_INTERVAL_MS) return
        lastProgressAt[item.id] = now
        val text = if (item.totalBytes > 0L) {
            "${formatDownloadSize(item.downloadedBytes)} из ${formatDownloadSize(item.totalBytes)}"
        } else {
            "Загрузка файла"
        }
        publish(item, text, ongoing = true, indeterminate = item.totalBytes <= 0L)
    }

    fun showCompleted(item: BrowserDownload) {
        lastProgressAt.remove(item.id)
        if (!manager.areNotificationsEnabled()) {
            Toast.makeText(hostContext, "Загрузка завершена: ${item.fileName}", Toast.LENGTH_SHORT).show()
        }
        publish(item, "Загрузка завершена", ongoing = false, completed = true)
    }

    fun showFailed(item: BrowserDownload) {
        lastProgressAt.remove(item.id)
        if (!manager.areNotificationsEnabled()) {
            Toast.makeText(hostContext, "Ошибка загрузки: ${item.fileName}", Toast.LENGTH_SHORT).show()
        }
        publish(item, item.errorMessage ?: "Не удалось загрузить файл", ongoing = false)
    }

    fun cancel(id: String) {
        lastProgressAt.remove(id)
        manager.cancel(notificationId(id))
    }

    private fun publish(
        item: BrowserDownload,
        text: String,
        ongoing: Boolean,
        indeterminate: Boolean = false,
        completed: Boolean = false
    ) {
        if (!manager.areNotificationsEnabled()) return
        val intent = Intent(appContext, HumshriBrowserActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            appContext,
            notificationId(item.id),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val builder = NotificationCompat.Builder(appContext, CHANNEL_ID)
            .setSmallIcon(
                if (completed) android.R.drawable.stat_sys_download_done
                else android.R.drawable.stat_sys_download
            )
            .setContentTitle(item.fileName)
            .setContentText(text)
            .setSubText("Humshri")
            .setContentIntent(pendingIntent)
            .setOnlyAlertOnce(true)
            .setOngoing(ongoing)
            .setAutoCancel(!ongoing)
            .setCategory(NotificationCompat.CATEGORY_PROGRESS)
            .setPriority(NotificationCompat.PRIORITY_LOW)

        if (ongoing) {
            if (indeterminate) {
                builder.setProgress(0, 0, true)
            } else {
                val total = item.totalBytes.coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
                val current = item.downloadedBytes.coerceAtMost(total.toLong()).toInt()
                builder.setProgress(total.coerceAtLeast(1), current, false)
            }
        } else if (completed) {
            builder.setProgress(0, 0, false)
        }
        runCatching { manager.notify(notificationId(item.id), builder.build()) }
    }

    private fun notificationId(id: String): Int = 0x40000000 or (id.hashCode() and 0x3fffffff)

    companion object {
        const val CHANNEL_ID = "humshri_downloads"
        private const val PREFS = "humshri_download_notification_prefs"
        private const val KEY_PERMISSION_REQUESTED = "post_notifications_requested"
        private const val REQUEST_PERMISSION_CODE = 701
        private const val PROGRESS_INTERVAL_MS = 1000L
    }
}

private fun formatDownloadSize(bytes: Long): String {
    if (bytes < 1024L) return "$bytes Б"
    val units = arrayOf("КиБ", "МиБ", "ГиБ")
    var value = bytes.toDouble()
    var unit = -1
    do {
        value /= 1024.0
        unit++
    } while (value >= 1024.0 && unit < units.lastIndex)
    return String.format(java.util.Locale.ROOT, "%.1f %s", value, units[unit])
}
