package com.humshri.geckospike

import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

class ProcessSingletonTest {
    @Test
    fun getOrCreateInvokesFactoryOnlyOnce() {
        val holder = ProcessSingleton<Any>()
        var creations = 0

        val first = holder.getOrCreate {
            creations += 1
            Any()
        }
        val second = holder.getOrCreate {
            creations += 1
            Any()
        }

        assertSame(first, second)
        assertEquals(1, creations)
    }

    @Test
    fun concurrentCallersShareOneInstance() {
        val holder = ProcessSingleton<Any>()
        val creations = AtomicInteger()
        val ready = CountDownLatch(12)
        val start = CountDownLatch(1)
        val executor = Executors.newFixedThreadPool(12)
        try {
            val results = (0 until 12).map {
                executor.submit<Any> {
                    ready.countDown()
                    check(start.await(5, TimeUnit.SECONDS))
                    holder.getOrCreate {
                        creations.incrementAndGet()
                        Any()
                    }
                }
            }
            check(ready.await(5, TimeUnit.SECONDS))
            start.countDown()
            val instances = results.map { it.get(5, TimeUnit.SECONDS) }

            assertEquals(1, creations.get())
            instances.forEach { assertSame(instances.first(), it) }
        } finally {
            executor.shutdownNow()
        }
    }
}
