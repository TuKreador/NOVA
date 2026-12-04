"""NOVA — app principal (Kivy, Python 3.14).

En la computadora: `python main.py` muestra la interfaz para diseñarla.
En Android: Buildozer empaqueta esta app y el servicio de la burbuja.
"""

from __future__ import annotations

import threading
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import BooleanProperty, ListProperty
from kivy.uix.screenmanager import FadeTransition, ScreenManager, SlideTransition

from nova import __version__
from nova import android_bridge as android
from nova.core.assistant import Assistant
from nova.core.storage import Storage
from nova.core.tutorial import TutorialProgress, next_tip
from nova.ui import screens, theme
from nova.ui.app_voice import AppVoice
from nova.ui.orb import Orb  # noqa: F401  (usado en nova.kv)
from nova.ui.widgets import DemoBubble, GlassPill, GradientBackground, NovaSwitch, WaveIcon  # noqa: F401

HERE = Path(__file__).resolve().parent
FONTS = HERE / "assets" / "fonts"


def register_fonts() -> tuple[str, str]:
    """Usa Inter si está en assets/fonts (.ttf u .otf); si no, Roboto (incluida en Kivy)."""
    for ext in ("ttf", "otf"):
        regular, medium = FONTS / f"Inter-Regular.{ext}", FONTS / f"Inter-Medium.{ext}"
        if regular.exists() and medium.exists():
            LabelBase.register("NovaRegular", str(regular))
            LabelBase.register("NovaMedium", str(medium))
            return "NovaRegular", "NovaMedium"
    return "Roboto", "data/fonts/Roboto-Bold.ttf"


class NovaApp(App):
    title = "NOVA"
    bubble_active = BooleanProperty(False)
    accent_button = ListProperty(list(theme.ACCENTS["azul"]["button"]))
    orb_colors = ListProperty(list(theme.ACCENTS["azul"]["orb"]))
    version_text = __version__

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.register_event_type("on_resume_app")
        self._history: list[str] = []
        self._waiting_overlay = False

    # --- arranque ------------------------------------------------------------
    def build(self):
        Window.clearcolor = (0, 0, 0, 1)
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_key)
        self.font_regular, self.font_medium = register_fonts()
        self.storage = Storage()
        self.storage.set("launch_count", int(self.storage.get("launch_count") or 0) + 1)
        if not self.storage.get("memory_enabled") and not self.storage.get("bubble_enabled"):
            # Memoria apagada: cada vez que abres NOVA empieza una conversación nueva.
            self.storage.clear_chat()
            self.storage.set("engine_state", {})
        self.assistant = Assistant(self.storage, brand=android.device_brand(),
                                   app_resolver=android.installed_apps if android.IS_ANDROID else None)
        self.tutorial = TutorialProgress(self.storage)
        self.voice = AppVoice()
        self._apply_accent(self.assistant.prefs.accent)
        self.bubble_active = bool(self.storage.get("bubble_enabled"))

        Builder.load_file(str(HERE / "nova" / "ui" / "nova.kv"))
        self.sm = ScreenManager(transition=SlideTransition(duration=0.25))
        for name, cls in (
            ("welcome", screens.WelcomeScreen), ("tutorial", screens.TutorialScreen),
            ("home", screens.HomeScreen), ("settings", screens.SettingsScreen),
            ("personalize", screens.PersonalizeScreen), ("help", screens.HelpScreen),
            ("topic", screens.TopicScreen), ("privacy", screens.PrivacyScreen),
            ("about", screens.AboutScreen),
        ):
            self.sm.add_widget(cls(name=name))
        self.home = self.sm.get_screen("home")

        if self._self_test():
            self.sm.current = "home"
        elif self.tutorial.should_show_on_launch():
            self.sm.current = "welcome"
        else:
            self.sm.current = "home"
            self.home.tip = next_tip(self.storage) or ""

        # Si el usuario dejó la burbuja activa, se asegura de que siga corriendo
        # (y con micrófono si ya lo permitió).
        if self.bubble_active and android.can_draw_overlays():
            self.storage.set("bubble_mode", android.start_bubble())
        return self.sm

    def _self_test(self) -> bool:
        """Autoprueba del emulador de GitHub: enciende la burbuja sin tocar la pantalla.

        Solo se activa si existe el archivo «nova_autoprueba» en la carpeta privada de la
        app, que únicamente se puede crear con `adb run-as` en un APK de prueba (debug).
        """
        flag = self.storage.db_path.parent / "nova_autoprueba"
        if not (android.IS_ANDROID and flag.exists()):
            return False
        self.tutorial.skip()
        if android.can_draw_overlays():
            self._start_bubble_now()
        print("[NOVA] autoprueba: burbuja", self.storage.get("bubble_mode"))
        return True

    # --- navegación ----------------------------------------------------------
    def go(self, name: str, remember: bool = True) -> None:
        if remember:
            self._history.append(self.sm.current)
        else:
            self._history.clear()
        self.sm.transition = SlideTransition(direction="left", duration=0.25)
        self.sm.current = name

    def go_back(self) -> bool:
        if not self._history:
            return False
        self.sm.transition = SlideTransition(direction="right", duration=0.25)
        self.sm.current = self._history.pop()
        return True

    def _on_key(self, _window, key, *_args) -> bool:
        if key == 27:  # botón «Atrás» de Android
            if self.sm.current == "tutorial":
                self.sm.get_screen("tutorial").previous()
                return True
            return self.go_back()
        return False

    def start_tutorial(self, from_start: bool = True) -> None:
        index = 0 if from_start else self.tutorial.resume_index()
        self.sm.get_screen("tutorial").open_at(index)
        self.sm.transition = FadeTransition(duration=0.3)
        self._history.clear()
        self.sm.current = "tutorial"

    def show_topic(self, title: str, body: str, qa=()) -> None:
        self.sm.get_screen("topic").set_content(title, body, qa)
        self.go("topic")

    # --- burbuja -------------------------------------------------------------
    def toggle_bubble(self, only_enable: bool = False) -> None:
        if self.bubble_active:
            if only_enable:
                return
            android.stop_bubble()
            self._set_bubble(False)
            return
        android.request_notifications(lambda _ok: Clock.schedule_once(lambda _dt: self._enable_bubble()))

    def _enable_bubble(self) -> None:
        if not android.can_draw_overlays():
            screens.explain_overlay_permission(self._go_to_overlay_settings)
            return
        if android.IS_ANDROID and not android.mic_granted() and not self.storage.get("mic_asked"):
            # Se pregunta una sola vez, explicando para qué; se puede usar NOVA solo por escrito.
            self.storage.set("mic_asked", True)
            screens.explain_mic_permission(
                on_allow=lambda: self.voice.request_mic_permission(lambda _ok: self._start_bubble_now()),
                on_text_only=self._start_bubble_now,
            )
            return
        self._start_bubble_now()

    def _start_bubble_now(self) -> None:
        mode = android.start_bubble()
        self.storage.set("bubble_mode", mode)
        self._set_bubble(mode is not None)

    def _go_to_overlay_settings(self) -> None:
        self._waiting_overlay = True
        android.open_overlay_settings()

    def _set_bubble(self, active: bool) -> None:
        self.bubble_active = active
        self.storage.set("bubble_enabled", active)

    # --- conversación --------------------------------------------------------
    def ask_async(self, assistant: Assistant, text: str, callback) -> None:
        """Procesa la pregunta fuera del hilo de la interfaz."""

        def work() -> None:
            reply = assistant.ask(text)
            Clock.schedule_once(lambda _dt: callback(reply))

        threading.Thread(target=work, daemon=True).start()

    def speak(self, reply, assistant: Assistant | None = None) -> bool:
        """Lee la respuesta en voz alta si está activado. True si empezó a hablar."""
        prefs = (assistant or self.assistant).prefs
        if prefs.voice_replies and reply.text and self.voice.available:
            self.voice.say(reply.speech, prefs.speech_rate)
            return True
        return False

    def practice_assistant(self) -> Assistant:
        """Asistente aparte para las prácticas del tutorial (no mezcla conversaciones)."""
        return Assistant(self.storage, brand=android.device_brand(), shared=False)

    # --- preferencias --------------------------------------------------------
    def set_pref(self, key: str, value) -> None:
        self.storage.set(key, value)
        self.reload_prefs()

    def set_voice_replies(self, value: bool) -> None:
        self.set_pref("voice_replies", value)

    def reload_prefs(self) -> None:
        self.assistant.reload_preferences()
        self._apply_accent(self.assistant.prefs.accent)

    def set_accent(self, name: str) -> None:
        self.set_pref("accent", name)

    def _apply_accent(self, name: str) -> None:
        spec = theme.accent(name)
        self.accent_button = list(spec["button"])
        self.orb_colors = [list(c) for c in spec["orb"]]

    # --- ciclo de vida -------------------------------------------------------
    def on_resume_app(self, *_args) -> None:
        pass

    def on_resume(self):
        self.bubble_active = bool(self.storage.get("bubble_enabled"))  # pudo apagarse desde la «X»
        if self._waiting_overlay:
            self._waiting_overlay = False
            if android.can_draw_overlays():
                self._enable_bubble()
        elif self.bubble_active and android.mic_granted() and self.storage.get("bubble_mode") == "text":
            # El usuario permitió el micrófono: se cambia a la burbuja con voz (app en pantalla).
            self.storage.set("bubble_mode", android.start_bubble())
        self.dispatch("on_resume_app")
        return True

    def on_pause(self):
        return True


if __name__ == "__main__":
    NovaApp().run()
