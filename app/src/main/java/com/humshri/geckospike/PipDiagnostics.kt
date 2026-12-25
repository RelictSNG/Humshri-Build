package com.humshri.geckospike

import android.app.AppOpsManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Process
import android.os.SystemClock
import android.util.Log
import java.io.File

/** Small app-private event journal for diagnosing PiP without collecting page content. */
internal object PipDiagnostics {
    private const val TAG = "HumshriGecko"
    private const val FILE_NAME = "pip-diagnostics.log"
    private const val MAX_BYTES = 192 * 1024
    private val lock = Any()

    fun record(context: Context, event: String) {
        val safeEvent = event.replace('\n', ' ').replace('\r', ' ')
        val line = "${System.currentTimeMillis()}|${SystemClock.elapsedRealtime()}|$safeEvent\n"
        runCatching {
            synchronized(lock) {
                val file = File(context.applicationContext.filesDir, FILE_NAME)
                if (file.exists() && file.length() + line.toByteArray(Charsets.UTF_8).size > MAX_BYTES) {
                    val tail = file.readLines().takeLast(700).joinToString(separator = "\n", postfix = "\n")
                    file.writeText(tail, Charsets.UTF_8)
                }
                file.appendText(line, Charsets.UTF_8)
            }
        }.onFailure { Log.w(TAG, "Unable to persist diagnostic event", it) }
        Log.i(TAG, safeEvent)
    }

    fun read(context: Context): String = synchronized(lock) {
        val file = File(context.applicationContext.filesDir, FILE_NAME)
        val body = runCatching { if (file.exists()) file.readText(Charsets.UTF_8) else "" }.getOrDefault("")
        "Humshri PiP diagnostics\n${environment(context)}\n--- events ---\n$body"
    }

    fun clear(context: Context) {
        synchronized(lock) {
            runCatching { File(context.applicationContext.filesDir, FILE_NAME).delete() }
        }
        record(context, "DIAGNOSTIC_LOG_CLEARED")
    }

    fun environment(context: Context): String {
        val packageManager = context.packageManager
        val pipFeature = packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)
        val appOp = runCatching {
            (context.getSystemService(AppOpsManager::class.java)
                ?: error("AppOpsManager unavailable"))
                .checkOpNoThrow("android:picture_in_picture", Process.myUid(), context.packageName)
        }.getOrElse { -1 }
        val appOpName = when (appOp) {
            AppOpsManager.MODE_ALLOWED -> "allowed"
            AppOpsManager.MODE_IGNORED -> "ignored"
            AppOpsManager.MODE_ERRORED -> "errored"
            AppOpsManager.MODE_DEFAULT -> "default"
            else -> "unknown($appOp)"
        }
        val targetSdk = runCatching {
            if (Build.VERSION.SDK_INT >= 33) {
                packageManager.getApplicationInfo(context.packageName, PackageManager.ApplicationInfoFlags.of(0)).targetSdkVersion
            } else {
                @Suppress("DEPRECATION")
                packageManager.getApplicationInfo(context.packageName, 0).targetSdkVersion
            }
        }.getOrDefault(-1)
        return "device=${Build.MANUFACTURER}/${Build.MODEL}; sdk=${Build.VERSION.SDK_INT}; targetSdk=$targetSdk; pipFeature=$pipFeature; pipAppOp=$appOpName"
    }
}
