package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice

/** On-demand installed Android voice. All mutable state is main-thread owned.
 * Do not keep an engine or an answer alive after the user's playback ends. */
internal class AndroidReadAloud(context: Context) {
    private val app = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    private val audio = app.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
    private val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private var active: Ticket? = null
    private var sequence = 0L

    private class Ticket(
        val id: Long,
        val number: Long,
        val chunks: List<String>,
        val language: String,
        val current: () -> Boolean,
        val finished: (String?) -> Unit,
    ) {
        var engine: TextToSpeech? = null
        var voice: Voice? = null
        var index = 0
        var utterance: String? = null
        var timeout: Runnable? = null
        var focusListener: AudioManager.OnAudioFocusChangeListener? = null
        var focusRequest: AudioFocusRequest? = null
        var focusGranted = false
    }

    fun active(id: Long): Boolean = active?.id == id

    /** Returns true only when preparing this explicitly selected message. */
    fun start(id: Long, text: String, current: () -> Boolean, finished: (String?) -> Unit): Boolean {
        if (!current()) return false
        if (active(id)) { stop(); return false }
        val chunks = LocalReadAloudPolicy.split(text)
        if (chunks.isEmpty()) { finished("这条回答为空或过长，暂不能朗读。"); return false }
        stop()
        val ticket = Ticket(id, ++sequence, chunks, LocalReadAloudPolicy.language(text), current, finished)
        active = ticket
        try {
            // Even a synchronously reported init error is processed after the
            // returned engine has been assigned, so it can always be closed.
            ticket.engine = TextToSpeech(app) { status -> main.post { ready(ticket, status) } }
            timeout(ticket, "本机朗读服务暂未就绪。")
        } catch (_: Exception) {
            finish(ticket, "这台设备暂不支持本机朗读。")
        }
        return active === ticket
    }

    fun stop() { active?.let { finish(it, null) } }

    private fun valid(ticket: Ticket): Boolean {
        if (active !== ticket) return false
        if (!ticket.current()) { finish(ticket, null); return false }
        return true
    }

    private fun ready(ticket: Ticket, status: Int) {
        if (!valid(ticket)) return
        val tts = ticket.engine ?: return finish(ticket, "本机朗读服务暂未就绪。")
        if (status != TextToSpeech.SUCCESS) return finish(ticket, "这台设备暂不支持本机朗读。")
        try {
            val candidates = tts.voices.orEmpty().associateBy { it.name }
            val selected = LocalReadAloudPolicy.chooseVoice(candidates.values.map {
                ReadAloudVoice(it.name, it.locale.toLanguageTag(), it.isNetworkConnectionRequired,
                    it.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) == false)
            }, ticket.language)
            val voice = selected?.let { candidates[it.key] }
                ?: return finish(ticket, "当前设备没有已安装的本机朗读语音，不会改用联网语音。")
            if (tts.setVoice(voice) != TextToSpeech.SUCCESS ||
                tts.voice?.name != voice.name || tts.voice?.isNetworkConnectionRequired != false)
                return finish(ticket, "本机语音无法启用，不会改用联网语音。")
            ticket.voice = voice
            if (tts.setAudioAttributes(attributes) != TextToSpeech.SUCCESS || !requestFocus(ticket))
                return finish(ticket, "暂时无法播放本机朗读。")
            if (tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) = Unit
                override fun onDone(utteranceId: String?) {
                    main.post { if (valid(ticket) && ticket.utterance == utteranceId) next(ticket) }
                }
                @Deprecated("Legacy platform callback")
                override fun onError(utteranceId: String?) {
                    main.post {
                        if (valid(ticket) && ticket.utterance == utteranceId)
                            finish(ticket, "本机朗读未能继续，请稍后重试。")
                    }
                }
            }) != TextToSpeech.SUCCESS)
                return finish(ticket, "本机朗读服务暂未就绪。")
            next(ticket)
        } catch (_: Exception) { finish(ticket, "本机朗读未能启动。") }
    }

    private fun next(ticket: Ticket) {
        if (!valid(ticket)) return
        val tts = ticket.engine ?: return finish(ticket, "本机朗读服务暂未就绪。")
        val selected = ticket.voice ?: return finish(ticket, "本机朗读服务暂未就绪。")
        if (ticket.index >= ticket.chunks.size) return finish(ticket, null)
        try {
            // No default voice fallback, including between chunks.
            val fresh = tts.voices.orEmpty().firstOrNull {
                it.name == selected.name && it.locale == selected.locale && !it.isNetworkConnectionRequired &&
                    it.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) == false
            }
            if (fresh == null || tts.setVoice(fresh) != TextToSpeech.SUCCESS ||
                tts.voice?.name != fresh.name || tts.voice?.isNetworkConnectionRequired != false)
                return finish(ticket, "本机语音不可用，已停止朗读。")
            val text = ticket.chunks[ticket.index++]
            val id = "local-read-${ticket.number}-${ticket.index}"
            ticket.utterance = id
            timeout(ticket, "本机朗读超时，已停止。")
            if (tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, id) != TextToSpeech.SUCCESS)
                finish(ticket, "本机朗读未能继续，请稍后重试。")
        } catch (_: Exception) { finish(ticket, "本机朗读未能继续，请稍后重试。") }
    }

    private fun timeout(ticket: Ticket, reason: String) {
        ticket.timeout?.let(main::removeCallbacks)
        val runnable = Runnable { if (valid(ticket)) finish(ticket, reason) }
        ticket.timeout = runnable
        main.postDelayed(runnable, 45_000L)
    }

    @Suppress("DEPRECATION")
    private fun requestFocus(ticket: Ticket): Boolean {
        val manager = audio ?: return false
        val listener = AudioManager.OnAudioFocusChangeListener { change ->
            if (change < 0) main.post { if (active === ticket) finish(ticket, null) }
        }
        ticket.focusListener = listener
        val response = if (Build.VERSION.SDK_INT >= 26) {
            val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(attributes).setOnAudioFocusChangeListener(listener, main).build()
            ticket.focusRequest = request
            manager.requestAudioFocus(request)
        } else manager.requestAudioFocus(listener, AudioManager.STREAM_MUSIC,
            AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
        return (response == AudioManager.AUDIOFOCUS_REQUEST_GRANTED).also { ticket.focusGranted = it }
    }

    @Suppress("DEPRECATION")
    private fun finish(ticket: Ticket, reason: String?) {
        if (active !== ticket) return
        active = null // stale callbacks from stop/shutdown may not continue a new selection
        ticket.timeout?.let(main::removeCallbacks)
        ticket.timeout = null
        runCatching { ticket.engine?.stop() }
        runCatching { ticket.engine?.shutdown() }
        ticket.engine = null
        if (ticket.focusGranted) runCatching {
            val request = ticket.focusRequest
            if (Build.VERSION.SDK_INT >= 26 && request != null) audio?.abandonAudioFocusRequest(request)
            else ticket.focusListener?.let { audio?.abandonAudioFocus(it) }
        }
        ticket.finished(reason)
    }
}
