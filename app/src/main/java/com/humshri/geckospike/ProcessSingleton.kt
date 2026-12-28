package com.humshri.geckospike

/**
 * Thread-safe process-lifetime holder for resources that GeckoView permits only once
 * per application process. The factory is invoked at most once.
 */
internal class ProcessSingleton<T : Any> {
    @Volatile
    private var instance: T? = null

    fun getOrCreate(factory: () -> T): T {
        instance?.let { return it }
        return synchronized(this) {
            instance ?: factory().also { instance = it }
        }
    }
}
