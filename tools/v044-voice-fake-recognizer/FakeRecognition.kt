package android.speech

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle

interface RecognitionListener {
    fun onReadyForSpeech(params: Bundle?)
    fun onBeginningOfSpeech()
    fun onEndOfSpeech()
    fun onRmsChanged(rmsdB: Float)
    fun onBufferReceived(buffer: ByteArray?)
    fun onEvent(eventType: Int, params: Bundle?)
    fun onPartialResults(partialResults: Bundle?)
    fun onResults(results: Bundle?)
    fun onError(error: Int)
}
object RecognizerIntent {
    const val ACTION_RECOGNIZE_SPEECH = "fake"
    const val EXTRA_LANGUAGE_MODEL = "model"
    const val LANGUAGE_MODEL_FREE_FORM = "free"
    const val EXTRA_LANGUAGE = "lang"
    const val EXTRA_PARTIAL_RESULTS = "partial"
    const val EXTRA_MAX_RESULTS = "max"
    const val EXTRA_CALLING_PACKAGE = "caller"
}
class SpeechRecognizer {
    lateinit var listener: RecognitionListener
    var stopped = 0
    var canceled = 0
    var destroyed = 0
    var onStop: (() -> Unit)? = null
    var onCancel: (() -> Unit)? = null
    fun setRecognitionListener(value: RecognitionListener) { listener = value }
    fun startListening(intent: Intent) = Unit
    fun stopListening() { stopped++; onStop?.invoke() }
    fun cancel() { canceled++; onCancel?.invoke() }
    fun destroy() { destroyed++ }
    fun partial(text: String?) { listener.onPartialResults(Bundle(text)) }
    fun result(text: String?) { listener.onResults(Bundle(text)) }
    fun error(code: Int) { listener.onError(code) }

    companion object {
        val created = mutableListOf<SpeechRecognizer>()
        fun reset() { created.clear() }
        fun isRecognitionAvailable(ctx: Context) = true
        fun createSpeechRecognizer(ctx: Context) = SpeechRecognizer().also { created.add(it) }
        fun createSpeechRecognizer(ctx: Context, engine: ComponentName) = createSpeechRecognizer(ctx)
        const val RESULTS_RECOGNITION = "results"
        const val ERROR_NETWORK_TIMEOUT = 1
        const val ERROR_NETWORK = 2
        const val ERROR_AUDIO = 3
        const val ERROR_SERVER = 4
        const val ERROR_CLIENT = 5
        const val ERROR_SPEECH_TIMEOUT = 6
        const val ERROR_NO_MATCH = 7
        const val ERROR_RECOGNIZER_BUSY = 8
        const val ERROR_INSUFFICIENT_PERMISSIONS = 9
    }
}
