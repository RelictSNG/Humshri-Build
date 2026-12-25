package com.humshri.geckospike

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.util.Log
import org.mozilla.geckoview.MediaSession

/**
 * Bridges Gecko's W3C Audio Session type to Android audio focus.
 *
 * Gecko remains the owner of media playback. Focus changes are relayed through
 * MediaSession.notifySystemAudioFocusChange rather than issuing play/pause commands
 * from the Android callback.
 */
internal class BrowserAudioFocusController(context: Context) {
    private val appContext = context.applicationContext
    private val audioManager =
        appContext.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private val mainHandler = Handler(Looper.getMainLooper())

    private var owner: MediaSession? = null
    private var ownerTabId: String? = null
    private var sessionType = "auto"
    private var playing = false
    private var delayed = false
    private var transientLoss = false
    private var focusRequest: AudioFocusRequest? = null
    private var requestedGain: Int? = null

    private val focusListener = AudioManager.OnAudioFocusChangeListener { change ->
        handleFocusChange(change)
    }

    @Synchronized
    fun onPlaybackStarted(session: MediaSession, tabId: String, type: String) {
        if (owner !== session) {
            abandonRequestLocked()
            owner = session
            ownerTabId = tabId
            sessionType = type
            transientLoss = false
            delayed = false
        } else {
            sessionType = type
        }
        playing = true
        requestFocusLocked()
    }

    @Synchronized
    fun onSessionTypeChanged(session: MediaSession, type: String) {
        if (owner !== session) return
        val normalized = type.lowercase()
        if (sessionType == normalized) return
        sessionType = normalized
        if (playing) requestFocusLocked()
    }

    @Synchronized
    fun onPlaybackPaused(session: MediaSession) {
        if (owner !== session) return
        playing = false
        // Keep the request while an interruption is in progress so Android can
        // deliver AUDIOFOCUS_GAIN and Gecko can resume only the interrupted source.
        if (!transientLoss && !delayed) {
            abandonRequestLocked()
            owner = null
            ownerTabId = null
        }
    }

    @Synchronized
    fun onPlaybackStopped(session: MediaSession) {
        if (owner !== session) return
        playing = false
        owner = null
        ownerTabId = null
        transientLoss = false
        delayed = false
        abandonRequestLocked()
    }

    @Synchronized
    fun releaseAll() {
        playing = false
        owner = null
        ownerTabId = null
        transientLoss = false
        delayed = false
        abandonRequestLocked()
    }

    @Synchronized
    fun onSessionDeactivated(session: MediaSession) {
        if (owner !== session || playing) return
        owner = null
        ownerTabId = null
        transientLoss = false
        delayed = false
        abandonRequestLocked()
    }

    @Synchronized
    private fun requestFocusLocked() {
        val current = owner ?: return
        if (!playing) return

        val gain = when (sessionType) {
            "ambient" -> {
                abandonRequestLocked()
                record("AUDIO_FOCUS_NOT_REQUESTED type=ambient tab=$ownerTabId")
                return
            }
            "transient" -> AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK
            "transient-solo" -> AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE
            else -> AudioManager.AUDIOFOCUS_GAIN
        }
        val playAndRecord = sessionType == "play-and-record"
        val usage = if (playAndRecord) {
            AudioAttributes.USAGE_VOICE_COMMUNICATION
        } else {
            AudioAttributes.USAGE_MEDIA
        }
        val contentType = if (playAndRecord) {
            AudioAttributes.CONTENT_TYPE_SPEECH
        } else {
            AudioAttributes.CONTENT_TYPE_MUSIC
        }

        if (requestedGain == gain && focusRequest != null) return
        abandonRequestLocked()

        val request = AudioFocusRequest.Builder(gain)
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(usage)
                    .setContentType(contentType)
                    .build()
            )
            .setWillPauseWhenDucked(false)
            .setAcceptsDelayedFocusGain(true)
            .setOnAudioFocusChangeListener(focusListener, mainHandler)
            .build()

        focusRequest = request
        requestedGain = gain
        val result = runCatching { audioManager.requestAudioFocus(request) }
            .getOrElse {
                record("AUDIO_FOCUS_REQUEST_EXCEPTION type=${it.javaClass.simpleName}")
                AudioManager.AUDIOFOCUS_REQUEST_FAILED
            }

        when (result) {
            AudioManager.AUDIOFOCUS_REQUEST_GRANTED -> {
                delayed = false
                transientLoss = false
                record("AUDIO_FOCUS_GRANTED type=$sessionType gain=$gain usage=$usage contentType=$contentType tab=$ownerTabId")
            }
            AudioManager.AUDIOFOCUS_REQUEST_DELAYED -> {
                delayed = true
                transientLoss = false
                record("AUDIO_FOCUS_DELAYED type=$sessionType gain=$gain usage=$usage tab=$ownerTabId")
                notifyGecko(current, MediaSession.SYSTEM_AUDIO_FOCUS_TRANSIENT_LOSS)
            }
            else -> {
                delayed = false
                transientLoss = false
                record("AUDIO_FOCUS_DENIED type=$sessionType gain=$gain usage=$usage tab=$ownerTabId")
                notifyGecko(current, MediaSession.SYSTEM_AUDIO_FOCUS_PERMANENT_LOSS)
            }
        }
    }

    private fun handleFocusChange(change: Int) {
        synchronized(this) {
            val current = owner
            record("AUDIO_FOCUS_CHANGED change=$change tab=$ownerTabId")
            when (change) {
                AudioManager.AUDIOFOCUS_GAIN -> {
                    if (delayed || transientLoss) {
                        delayed = false
                        transientLoss = false
                        current?.let { notifyGecko(it, MediaSession.SYSTEM_AUDIO_FOCUS_GAIN) }
                    }
                }
                AudioManager.AUDIOFOCUS_LOSS_TRANSIENT -> {
                    transientLoss = true
                    delayed = false
                    current?.let {
                        notifyGecko(it, MediaSession.SYSTEM_AUDIO_FOCUS_TRANSIENT_LOSS)
                    }
                }
                AudioManager.AUDIOFOCUS_LOSS -> {
                    delayed = false
                    transientLoss = false
                    current?.let {
                        notifyGecko(it, MediaSession.SYSTEM_AUDIO_FOCUS_PERMANENT_LOSS)
                    }
                    owner = null
                    ownerTabId = null
                    playing = false
                    abandonRequestLocked()
                }
                AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK -> {
                    // Android handles ducking because setWillPauseWhenDucked(false).
                }
            }
        }
    }

    @Synchronized
    private fun abandonRequestLocked() {
        val request = focusRequest
        if (request != null) {
            runCatching { audioManager.abandonAudioFocusRequest(request) }
            record("AUDIO_FOCUS_ABANDON tab=$ownerTabId")
        }
        focusRequest = null
        requestedGain = null
    }

    private fun notifyGecko(session: MediaSession, change: Int) {
        runCatching { session.notifySystemAudioFocusChange(change) }
            .onFailure {
                Log.w("HumshriGecko", "Unable to relay audio focus change to Gecko", it)
                record("AUDIO_FOCUS_GECKO_RELAY_ERROR type=${it.javaClass.simpleName}")
            }
    }

    private fun record(event: String) {
        PipDiagnostics.record(appContext, event)
        Log.d("HumshriAudioFocus", event)
    }
}
