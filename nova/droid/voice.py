"""Voz de NOVA con los servicios del propio Android.

- SpeechInput: SpeechRecognizer (voz a texto). Solo escucha cuando el usuario
  toca el micrófono; no hay escucha permanente y no se guarda audio.
- Speaker: TextToSpeech (texto a voz), con velocidad configurable.

Ambas clases deben crearse y usarse en el hilo principal (ver overlay.jni.on_ui).
"""

from __future__ import annotations

from collections.abc import Callable

from jnius import PythonJavaClass, autoclass, cast, java_method

from ..overlay.jni import keep, on_ui, text

SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
RecognizerIntent = autoclass("android.speech.RecognizerIntent")
Intent = autoclass("android.content.Intent")
TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
Locale = autoclass("java.util.Locale")
Context = autoclass("android.content.Context")
AudioManager = autoclass("android.media.AudioManager")

LANGUAGE = "es-MX"

ERRORS = {
    1: "Tardé demasiado en conectarme. Revisa tu internet e inténtalo otra vez.",
    2: "Necesito internet para entender tu voz en este teléfono. Revisa tu conexión.",
    3: "No pude usar el micrófono. Puede que otra app lo esté usando.",
    4: "El servicio de voz del teléfono tuvo un problema. Inténtalo de nuevo.",
    5: "No pude escucharte. Inténtalo otra vez.",
    6: "No escuché nada. Toca el micrófono y habla cuando la burbuja brille.",
    7: "No entendí lo que dijiste. ¿Puedes repetirlo un poco más despacio?",
    8: "El reconocimiento de voz está ocupado. Espera un momento.",
    9: "Necesito permiso para usar el micrófono. Ábreme y ve a Privacidad y permisos.",
    10: "Hice muchas consultas de voz seguidas. Espera un momento.",
    12: "Tu teléfono no reconoce voz en español. Puedes escribirme.",
    13: "El paquete de voz en español no está instalado. Puedes escribirme.",
}


MIC_BUSY_OTHER_APP = (
    "El micrófono está bloqueado porque lo está usando otra app (por ejemplo, una llamada de WhatsApp, "
    "una grabadora o una app de video). Cuando esa app termine, vuelve a tocar las ondas. "
    "Mientras tanto, puedes escribirme."
)
MIC_BUSY_CALL = (
    "Estás en una llamada, así que el micrófono está ocupado. Cuando cuelgues, vuelve a tocar las ondas. "
    "Mientras tanto, puedes escribirme."
)
MAX_LISTEN_MS = 20_000  # nunca escucha más de 20 segundos seguidos


def mic_busy_reason(context) -> str | None:
    """¿Otra app o una llamada está usando el micrófono? Devuelve el aviso o None.

    Se consulta antes de escuchar: NOVA todavía no graba, así que cualquier
    grabación activa en el teléfono es de otra app.
    """
    try:
        audio = cast("android.media.AudioManager", context.getSystemService(Context.AUDIO_SERVICE))
        if audio.getMode() in (AudioManager.MODE_IN_CALL, AudioManager.MODE_IN_COMMUNICATION):
            return MIC_BUSY_CALL
        active = audio.getActiveRecordingConfigurations()
        if active is not None and active.size() > 0:
            return MIC_BUSY_OTHER_APP
    except Exception:  # si el sistema no informa, se intenta escuchar normalmente
        return None
    return None


class _RecognitionListener(PythonJavaClass):
    __javainterfaces__ = ["android/speech/RecognitionListener"]

    def __init__(self, owner: "SpeechInput") -> None:
        super().__init__()
        self.owner = owner

    @java_method("(Landroid/os/Bundle;)V")
    def onReadyForSpeech(self, params) -> None:
        self.owner.on_state("listening")

    @java_method("()V")
    def onBeginningOfSpeech(self) -> None:
        pass

    @java_method("(F)V")
    def onRmsChanged(self, rms_db) -> None:
        # rms_db va aprox. de -2 a 10: se normaliza a 0..1 para animar las ondas.
        self.owner.on_level(max(0.0, min(1.0, (rms_db + 2.0) / 12.0)))

    @java_method("([B)V")
    def onBufferReceived(self, buffer) -> None:
        pass

    @java_method("()V")
    def onEndOfSpeech(self) -> None:
        self.owner.on_state("processing")

    @java_method("(I)V")
    def onError(self, error) -> None:
        self.owner.listening = False
        code = int(error)
        if code in (3, 8):  # ERROR_AUDIO / ERROR_RECOGNIZER_BUSY: ¿el micrófono lo tiene otra app?
            busy = mic_busy_reason(self.owner.ctx)
            if busy:
                self.owner.on_busy(busy)
                return
        self.owner.on_error(ERRORS.get(code, "No pude escucharte. Inténtalo otra vez."))

    @java_method("(Landroid/os/Bundle;)V")
    def onResults(self, results) -> None:
        self.owner.listening = False
        self.owner.on_result(_first(results))

    @java_method("(Landroid/os/Bundle;)V")
    def onPartialResults(self, results) -> None:
        partial = _first(results)
        if partial:
            self.owner.on_partial(partial)

    @java_method("(ILandroid/os/Bundle;)V")
    def onEvent(self, event_type, params) -> None:
        pass

    # Métodos agregados en Android 14 (API 34). NOVA no usa sesiones segmentadas ni
    # detección de idioma, pero se definen vacíos por si algún sistema los llama.
    @java_method("(Landroid/os/Bundle;)V")
    def onSegmentResults(self, segment_results) -> None:
        pass

    @java_method("()V")
    def onEndOfSegmentedSession(self) -> None:
        pass

    @java_method("(Landroid/os/Bundle;)V")
    def onLanguageDetection(self, results) -> None:
        pass


def _first(bundle) -> str:
    if bundle is None:
        return ""
    matches = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
    if matches is None or matches.size() == 0:
        return ""
    return str(matches.get(0))


class SpeechInput:
    def __init__(
        self,
        context,
        on_result: Callable[[str], None],
        on_error: Callable[[str], None],
        on_partial: Callable[[str], None] = lambda _t: None,
        on_level: Callable[[float], None] = lambda _l: None,
        on_state: Callable[[str], None] = lambda _s: None,
        on_busy: Callable[[str], None] | None = None,
    ) -> None:
        self.ctx = context
        self.on_result, self.on_error = on_result, on_error
        self.on_busy = on_busy or on_error  # micrófono ocupado por otra app
        self.on_partial, self.on_level, self.on_state = on_partial, on_level, on_state
        self.listening = False
        self._session = 0
        self._recognizer = None
        self._listener = keep(_RecognitionListener(self))

    @property
    def available(self) -> bool:
        return bool(SpeechRecognizer.isRecognitionAvailable(self.ctx))

    def has_permission(self) -> bool:
        return self.ctx.checkSelfPermission("android.permission.RECORD_AUDIO") == 0

    def start(self) -> None:
        if not self.available:
            self.on_error("Este teléfono no tiene reconocimiento de voz. Puedes escribirme.")
            return
        if not self.has_permission():
            self.on_error(ERRORS[9])
            return
        busy = mic_busy_reason(self.ctx)
        if busy:
            self.on_busy(busy)
            return
        if self._recognizer is None:
            self._recognizer = SpeechRecognizer.createSpeechRecognizer(self.ctx)
            self._recognizer.setRecognitionListener(self._listener)
        intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, LANGUAGE)
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, True)
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1800)
        self.listening = True
        self._session += 1
        session = self._session
        self._recognizer.startListening(intent)
        # Límite de seguridad: el micrófono nunca queda abierto por accidente.
        on_ui(lambda: self._timeout(session), delay_ms=MAX_LISTEN_MS)

    def _timeout(self, session: int) -> None:
        if self.listening and session == self._session:
            self.stop()

    def stop(self) -> None:
        """Termina de escuchar y procesa lo dicho hasta ahora."""
        if self._recognizer is not None and self.listening:
            self._recognizer.stopListening()

    def cancel(self) -> None:
        """Cancela sin procesar nada."""
        if self._recognizer is not None:
            self._recognizer.cancel()
        self.listening = False

    def destroy(self) -> None:
        if self._recognizer is not None:
            self._recognizer.destroy()
            self._recognizer = None


class _InitListener(PythonJavaClass):
    __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]

    def __init__(self, owner: "Speaker") -> None:
        super().__init__()
        self.owner = owner

    @java_method("(I)V")
    def onInit(self, status) -> None:
        self.owner._on_init(int(status) == TextToSpeech.SUCCESS)


class Speaker:
    def __init__(self, context) -> None:
        self.ready = False
        self._pending: str | None = None
        self._rate = 1.0
        self._listener = keep(_InitListener(self))
        self._tts = TextToSpeech(context, self._listener)

    def _on_init(self, ok: bool) -> None:
        if not ok:
            return
        result = self._tts.setLanguage(Locale.forLanguageTag(LANGUAGE))
        if result < 0:  # LANG_MISSING_DATA o LANG_NOT_SUPPORTED
            self._tts.setLanguage(Locale.forLanguageTag("es"))
        self._tts.setSpeechRate(float(self._rate))
        self.ready = True
        if self._pending:
            self.say(self._pending)
            self._pending = None

    def set_rate(self, rate: float) -> None:
        self._rate = rate
        if self.ready:
            self._tts.setSpeechRate(float(rate))

    def say(self, value: str) -> None:
        if not self.ready:
            self._pending = value
            return
        self._tts.speak(text(value), TextToSpeech.QUEUE_FLUSH, None, "nova")

    @property
    def speaking(self) -> bool:
        if self._pending:
            return True  # todavía preparando la voz: cuenta como «hablando»
        return self.ready and bool(self._tts.isSpeaking())

    def stop(self) -> None:
        self._pending = None
        if self.ready:
            self._tts.stop()

    def shutdown(self) -> None:
        self._tts.shutdown()
