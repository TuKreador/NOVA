"""Voz dentro de la app principal (Kivy).

Kivy dibuja en su propio hilo; los servicios de voz de Android viven en el
hilo principal de Android. Este puente envía las llamadas a ese hilo
(`on_ui`) y devuelve los resultados a Kivy con `Clock.schedule_once`.
En la computadora la voz no está disponible y se avisa con claridad.
"""

from __future__ import annotations

from collections.abc import Callable

from kivy.clock import Clock

from .. import android_bridge as android

RECORD_AUDIO = "android.permission.RECORD_AUDIO"


def _to_kivy(fn: Callable) -> Callable:
    return lambda *args: Clock.schedule_once(lambda _dt: fn(*args))


class AppVoice:
    def __init__(self) -> None:
        self.available = android.IS_ANDROID
        self._mic = None
        self._speaker = None
        self.listening = False
        self.on_result: Callable[[str], None] = lambda _t: None
        self.on_error: Callable[[str], None] = lambda _m: None
        self.on_partial: Callable[[str], None] = lambda _t: None
        self.on_level: Callable[[float], None] = lambda _l: None
        self.on_state: Callable[[str], None] = lambda _s: None
        if self.available:
            from ..overlay.jni import on_ui

            self._on_ui = on_ui
            on_ui(self._create)

    def _create(self) -> None:
        from jnius import autoclass

        from ..droid.voice import Speaker, SpeechInput

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        self._mic = SpeechInput(
            activity,
            on_result=_to_kivy(self._result),
            on_error=_to_kivy(self._error),
            on_partial=_to_kivy(lambda t: self.on_partial(t)),
            on_level=_to_kivy(lambda lvl: self.on_level(lvl)),
            on_state=_to_kivy(lambda s: self.on_state(s)),
            on_busy=_to_kivy(self._error),
        )
        self._speaker = Speaker(activity)

    def _result(self, value: str) -> None:
        self.listening = False
        self.on_result(value)

    def _error(self, message: str) -> None:
        self.listening = False
        self.on_error(message)

    # --- micrófono -----------------------------------------------------------
    def has_mic_permission(self) -> bool:
        if not self.available:
            return False
        from android.permissions import check_permission

        return bool(check_permission(RECORD_AUDIO))

    def request_mic_permission(self, callback: Callable[[bool], None]) -> None:
        if not self.available:
            callback(False)
            return
        from android.permissions import request_permissions

        request_permissions([RECORD_AUDIO], lambda _p, results: Clock.schedule_once(lambda _dt: callback(all(results))))

    def listen(self) -> None:
        if not self.available:
            self.on_error("En la computadora no hay micrófono de Android. Prueba la voz en el teléfono.")
            return
        if self._mic is None:  # la voz se prepara en segundo plano al abrir la app
            self.on_error("La voz se está preparando. Toca las ondas otra vez en un segundo.")
            return
        if self.listening:
            self._on_ui(lambda: self._mic.stop())
            return

        def go(granted: bool) -> None:
            if not granted:
                self.on_error("Sin permiso no puedo escucharte. Puedes darlo en Configuración > Privacidad y permisos.")
                return
            self.stop_speaking()
            self.listening = True
            self.on_state("listening")
            self._on_ui(lambda: self._mic.start())

        if self.has_mic_permission():
            go(True)
        else:
            self.request_mic_permission(go)

    def cancel(self) -> None:
        if self.available and self.listening and self._mic is not None:
            self.listening = False
            self._on_ui(lambda: self._mic.cancel())

    # --- respuestas habladas -------------------------------------------------
    def say(self, value: str, rate: float = 1.0) -> None:
        if self.available and self._speaker is not None:
            self._on_ui(lambda: (self._speaker.set_rate(rate), self._speaker.say(value)))

    def stop_speaking(self) -> None:
        if self.available and self._speaker is not None:
            self._on_ui(lambda: self._speaker.stop())

    @property
    def speaking(self) -> bool:
        if not self.available or self._speaker is None:
            return False
        try:
            return bool(self._speaker.speaking)
        except Exception:
            return False

    # (say y stop_speaking ya revisan que _speaker exista)
