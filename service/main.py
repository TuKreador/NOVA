"""Servicio de la burbuja de NOVA (proceso propio, en primer plano).

Nota: este archivo NO usa «from __future__ import ...»: python-for-android agrega
líneas al inicio de los servicios y esa importación dejaría de ser la primera.

python-for-android ejecuta este archivo como servicio declarado en
buildozer.spec. p4a crea la notificación persistente que Android exige; este
script agrega la burbuja y la ventana de chat sobre otras apps, escucha por
voz cuando el usuario toca el micrófono y atiende las preguntas.
"""

import queue
import sys
import traceback
from pathlib import Path

# El servicio arranca en la carpeta de la app; se asegura poder importar `nova`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jnius import autoclass, cast  # noqa: E402

from nova.core.assistant import Assistant  # noqa: E402
from nova.core.conversation import ActionProposal, Reply, ReplyKind  # noqa: E402
from nova.core.privacy import redact  # noqa: E402
from nova.core.storage import Storage  # noqa: E402
from nova.droid.device import launcher_apps, run_action  # noqa: E402
from nova.droid.voice import SpeechInput, Speaker  # noqa: E402
from nova.overlay.bubble import Bubble, BubbleState  # noqa: E402
from nova.overlay.chat_window import ChatWindow  # noqa: E402
from nova.overlay.jni import on_ui  # noqa: E402
from nova.ui.theme import accent  # noqa: E402

PythonService = autoclass("org.kivy.android.PythonService")
Context = autoclass("android.content.Context")
Settings = autoclass("android.provider.Settings")
Toast = autoclass("android.widget.Toast")
Build = autoclass("android.os.Build")

NO_VOICE_MODE = (
    "Para hablarme desde la burbuja necesito permiso para el micrófono. Abre NOVA > Configuración > "
    "Privacidad y permisos y toca «Permitir» en Micrófono. Mientras tanto, puedes escribirme."
)


class BubbleController:
    def __init__(self) -> None:
        self.service = PythonService.mService
        # ¿Esta burbuja se inició con el tipo «microphone»? (ver android_bridge.start_bubble)
        self.voice_mode = str(self.service.getClass().getName()).endswith("Bubblevoice")
        self.storage = Storage()
        self.assistant = Assistant(self.storage, brand=str(Build.MANUFACTURER or "").lower(),
                                   app_resolver=lambda: launcher_apps(self.service))
        self.jobs: queue.Queue[str | None] = queue.Queue()
        self.bubble: Bubble | None = None
        self.chat: ChatWindow | None = None
        self.mic: SpeechInput | None = None
        self.speaker: Speaker | None = None

    # --- ciclo de vida -------------------------------------------------------
    def start(self) -> bool:
        if not Settings.canDrawOverlays(self.service):
            self.service.stopSelf()  # sin permiso no se puede mostrar la burbuja
            return False
        on_ui(self._build_ui)
        return True

    def _build_ui(self) -> None:
        wm = cast("android.view.WindowManager", self.service.getSystemService(Context.WINDOW_SERVICE))
        self.chat = ChatWindow(
            self.service, wm,
            on_send=self.jobs.put,
            on_minimize=self._minimize,
            on_close=self._close_conversation,
            on_mic=self._toggle_mic,
            on_action=self._on_action_choice,
        )
        self.bubble = Bubble(
            self.service, wm,
            on_tap=self._on_bubble_tap,
            on_moved=self._save_position,
            start_xy=(self.storage.get("bubble_x"), self.storage.get("bubble_y")),
            accent_hex=accent(self.assistant.prefs.accent)["hex"],
            on_close=self._close_bubble,
        )
        self.accent = self.assistant.prefs.accent
        self.mic = SpeechInput(
            self.service,
            on_result=self._on_voice_result,
            on_error=self._on_voice_error,
            on_partial=self.chat.set_partial,
            on_level=self.chat.set_level,
            on_state=self._on_voice_state,
            on_busy=self._on_mic_busy,
        )
        self.speaker = Speaker(self.service)
        self.bubble.show()
        print(f"[NOVA] burbuja visible (modo {'voz' if self.voice_mode else 'texto'})")

    def run_forever(self) -> None:
        """Hilo de Python del servicio: procesa preguntas fuera del hilo de UI."""
        while True:
            try:
                question = self.jobs.get(timeout=5)
            except queue.Empty:
                self._sync_accent()  # el usuario pudo cambiar el color en la app
                continue
            if question is None:
                break
            on_ui(self._set_busy)
            reply = self.assistant.ask(question)
            self._shown_revision = self.assistant.revision()  # ya está en pantalla
            on_ui(lambda r=reply: self._show_reply(r))

    def _sync_accent(self) -> None:
        current = self.storage.get("accent")
        if self.bubble is not None and current != getattr(self, "accent", current):
            self.accent = current
            on_ui(lambda: self.bubble.set_accent(accent(current)["hex"]))

    # --- burbuja y ventana (hilo principal) ----------------------------------
    def _on_bubble_tap(self) -> None:
        if self.speaker and self.speaker.speaking:
            self._stop_speaking()  # tocar la burbuja interrumpe la voz
            self.bubble.set_state(BubbleState.IDLE)
            return
        if self.chat.visible:
            self.chat.hide()
        else:
            self._refresh_history()
            self.chat.show()

    def _refresh_history(self) -> None:
        """Lo que se habló en la app aparece también en la burbuja (y al revés)."""
        rev = self.assistant.revision()
        if rev != getattr(self, "_shown_revision", None):
            self._shown_revision = rev
            self.assistant.sync()
            self.chat.load_history(self.assistant.history())

    def _minimize(self) -> None:
        self._stop_voice()
        self.chat.hide()

    def _close_conversation(self) -> None:
        self._stop_voice()
        self.chat.hide()
        self.assistant.reset()
        self._shown_revision = self.assistant.revision()
        self.chat.clear()
        self.bubble.set_state(BubbleState.IDLE)

    def _close_bubble(self) -> None:
        """Arrastrada a la «X»: se apaga la burbuja y su notificación."""
        self._stop_voice()
        self.chat.hide()
        self.bubble.hide()
        if self.speaker:
            self.speaker.shutdown()
        if self.mic:
            self.mic.destroy()
        self.storage.set("bubble_enabled", False)
        Toast.makeText(self.service, cast("java.lang.CharSequence", autoclass("java.lang.String")(
            "Burbuja de NOVA apagada. Puedes activarla desde la app.")), Toast.LENGTH_LONG).show()
        self.jobs.put(None)  # termina el hilo de Python del servicio
        self.service.stopSelf()

    def _save_position(self, x: int, y: int) -> None:
        self.storage.set("bubble_x", x)
        self.storage.set("bubble_y", y)

    def _set_busy(self) -> None:
        self.bubble.set_state(BubbleState.PROCESSING)
        self.chat.set_status("Pensando…")

    def _show_reply(self, reply: Reply) -> None:
        self.chat.set_status("Lista para ayudarte")
        if reply.execute is not None:  # el usuario dijo «sí» a una acción
            self._execute(reply.execute)
            return
        self.chat.add_message(reply.text, from_user=False, kind=reply.kind)
        if reply.action is not None:
            self.chat.add_action_buttons(reply.action)
        self._speak(reply)
        state = BubbleState.ERROR if reply.kind is ReplyKind.ERROR else BubbleState.RESPONDING
        self.bubble.set_state(state)
        on_ui(lambda: self._back_to_idle(state), delay_ms=3000 if state is BubbleState.ERROR else 1800)

    def _back_to_idle(self, expected: BubbleState) -> None:
        if self.bubble.state is expected and not (self.speaker and self.speaker.speaking):
            self.bubble.set_state(BubbleState.IDLE)

    # --- acciones confirmadas ------------------------------------------------
    def _on_action_choice(self, proposal: ActionProposal, accepted: bool) -> None:
        self.assistant.cancel_pending_action()
        self.assistant.record("user", proposal.label if accepted else "No, gracias")
        if accepted:
            self._execute(proposal)
        else:
            decline = Reply("Está bien, no lo abro. Seguimos cuando quieras.", ReplyKind.EXPLANATION)
            self.assistant.record("assistant", decline.text, decline.kind.value)
            self._show_reply(decline)

    def _execute(self, proposal: ActionProposal) -> None:
        ok = run_action(self.service, proposal.action_id)
        result = self.assistant.action_result(proposal.action_id, ok, proposal.label)
        if ok:
            self.chat.hide()  # deja ver la pantalla que se abrió; la burbuja sigue ahí
        self._show_reply(result)

    # --- voz -----------------------------------------------------------------
    def _speak(self, reply: Reply) -> None:
        prefs = self.assistant.prefs
        self.chat.remove_stop_voice()
        if prefs.voice_replies and self.speaker and reply.text:
            self.speaker.set_rate(prefs.speech_rate)
            self.speaker.say(reply.speech)
            self.chat.add_stop_voice(self._stop_speaking)
            self._voice_token = getattr(self, "_voice_token", 0) + 1
            token = self._voice_token
            on_ui(lambda: self._check_speaking(token), delay_ms=2000)

    def _check_speaking(self, token: int) -> None:
        """Quita el botón «Detener voz» cuando NOVA termina de hablar."""
        if token != getattr(self, "_voice_token", 0):
            return
        if self.speaker and self.speaker.speaking:
            on_ui(lambda: self._check_speaking(token), delay_ms=500)
        else:
            self.chat.remove_stop_voice()

    def _stop_speaking(self) -> None:
        if self.speaker:
            self.speaker.stop()
        self.chat.remove_stop_voice()
        if self.bubble.state is BubbleState.RESPONDING:
            self.bubble.set_state(BubbleState.IDLE)

    def _toggle_mic(self) -> None:
        if self.mic.listening:
            self.mic.stop()
            return
        if not self.voice_mode:
            self._show_reply(Reply(NO_VOICE_MODE, ReplyKind.NEEDS_PERMISSION))
            return
        if self.speaker:
            self.speaker.stop()
        self.chat.set_listening(True)
        self.bubble.set_state(BubbleState.LISTENING)
        self.mic.start()

    def _stop_voice(self) -> None:
        if self.mic and self.mic.listening:
            self.mic.cancel()
        if self.speaker:
            self.speaker.stop()
        if self.chat:
            self.chat.remove_stop_voice()
        if self.chat:
            self.chat.set_listening(False)

    def _on_voice_state(self, state: str) -> None:
        if state == "processing":
            self.chat.set_listening(False)
            self.bubble.set_state(BubbleState.PROCESSING)

    def _on_voice_result(self, value: str) -> None:
        self.chat.set_listening(False)
        self.chat.set_partial("")
        if not value:
            self._on_voice_error("No entendí lo que dijiste. ¿Puedes repetirlo?")
            return
        self.chat.add_message(redact(value)[0], from_user=True)
        self.jobs.put(value)

    def _on_mic_busy(self, message: str) -> None:
        """Otra app tiene el micrófono: se avisa en el chat y con un aviso del sistema."""
        self.chat.set_listening(False)
        Toast.makeText(self.service, cast("java.lang.CharSequence", autoclass("java.lang.String")(
            "NOVA: el micrófono está en uso por otra app")), Toast.LENGTH_LONG).show()
        self._show_reply(Reply(message, ReplyKind.ERROR))

    def _on_voice_error(self, message: str) -> None:
        self.chat.set_listening(False)
        self._show_reply(Reply(message, ReplyKind.ERROR))


def main() -> None:
    controller = BubbleController()
    if controller.start():
        controller.run_forever()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()  # visible en `adb logcat` con la etiqueta python
        raise
