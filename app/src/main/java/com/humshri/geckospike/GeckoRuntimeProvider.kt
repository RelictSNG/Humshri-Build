package com.humshri.geckospike

import android.content.Context
import android.os.Looper
import org.mozilla.geckoview.GeckoRuntime

/**
 * GeckoView permits one active runtime per app process. This provider is independent
 * of the analytics Application class so the public, analytics-stripped build uses it too.
 */
internal object GeckoRuntimeProvider {
    private val holder = ProcessSingleton<GeckoRuntime>()

    @JvmStatic
    fun get(context: Context): GeckoRuntime {
        check(Looper.myLooper() == Looper.getMainLooper()) {
            "GeckoRuntime must be accessed from the main thread"
        }
        return holder.getOrCreate {
            GeckoRuntime.create(context.applicationContext)
        }
    }
}
