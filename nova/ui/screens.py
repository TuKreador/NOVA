"""Pantallas de la app principal de NOVA (lógica; el diseño está en nova.kv)."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from .. import android_bridge as android
from ..core.conversation import ActionProposal, Reply, ReplyKind
from ..core.preferences import LEVELS, Preferences
from ..core.privacy import redact
from ..core.tutorial import EXAMPLE_QUESTIONS, FAQ, HELP_TOPICS, STEPS, Practice, mark_topic_viewed
from . import theme
from .widgets import DemoBubble, WaveIcon


# =============================================================================
#  Widgets con comportamiento
# =============================================================================


class NovaScreen(Screen):
    dark_background = BooleanProperty(False)

    @property
    def app(self):
        return App.get_running_app()


class ProgressDots(Widget):
    count = NumericProperty(7)
    current = NumericProperty(0)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.bind(pos=self._draw, size=self._draw, current=self._draw, count=self._draw)

    def _draw(self, *_args) -> None:
        self.canvas.clear()
        n = int(self.count)
        gap = dp(6)
        w = (self.width - gap * (n - 1)) / n
        accent = App.get_running_app().accent_button
        with self.canvas:
            for i in range(n):
                Color(*(accent if i <= self.current else (1, 1, 1, 0.15)))
                RoundedRectangle(pos=(self.x + i * (w + gap), self.y), size=(w, self.height),
                                 radius=[self.height / 2])


class WaveButton(ButtonBehavior, WaveIcon):
    """Icono de ondas que se anima con el volumen de la voz al escuchar."""

    listening = BooleanProperty(False)
    level = NumericProperty(0.0)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.bind(listening=self._draw, level=self._draw)

    def _draw(self, *_args) -> None:
        self.canvas.clear()
        bar_w = max(2.0, self.width * 0.08)
        gap = (self.width - bar_w * 5) / 4
        with self.canvas:
            if self.listening:
                Color(0.22, 0.78, 1, 0.22)
                Ellipse(pos=(self.x - dp(6), self.y - dp(6)), size=(self.width + dp(12), self.height + dp(12)))
                Color(0.65, 0.9, 1, 1)
            else:
                Color(1, 1, 1, 0.9)
            for i, h in enumerate(self.HEIGHTS):
                boost = (0.5 + self.level * 1.1) if self.listening else 1.0
                bh = min(self.height, self.height * 0.62 * h * boost)
                x = self.x + i * (bar_w + gap)
                RoundedRectangle(pos=(x, self.center_y - bh / 2), size=(bar_w, bh), radius=[bar_w / 2])


class ChatBar(FloatLayout):
    """Barra de cristal con campo de texto y botón de voz."""

    hint = StringProperty("Pregunta lo que quieras…")
    listening = BooleanProperty(False)
    __events__ = ("on_send", "on_mic")

    def submit(self) -> None:
        value = self.ids.ask.text.strip()
        if value:
            self.ids.ask.text = ""
            self.dispatch("on_send", value)

    def set_listening(self, listening: bool) -> None:
        self.listening = listening
        self.hint = "Te escucho… toca las ondas para terminar" if listening else "Pregunta lo que quieras…"
        if not listening:
            self.ids.wave.level = 0.0

    def on_send(self, *_args) -> None:
        pass

    def on_mic(self, *_args) -> None:
        pass


def message_row(text: str, from_user: bool, max_w: float, kind: ReplyKind | None = None) -> AnchorLayout:
    """Burbuja de mensaje alineada a la derecha (usuario) o izquierda (NOVA)."""
    app = App.get_running_app()
    lbl = Label(text=text, font_name=app.font_regular, font_size=sp(17), color=theme.INK,
                size_hint=(None, None), padding=(dp(16), dp(12)), halign="left", line_height=1.15)
    lbl.texture_update()
    if lbl.texture_size[0] > max_w:
        lbl.text_size = (max_w, None)
        lbl.texture_update()
    lbl.size = lbl.texture_size
    if from_user:
        fill = list(app.accent_button[:3]) + [0.92]
    elif kind is ReplyKind.ERROR:
        fill = list(theme.DANGER[:3]) + [0.25]
    else:
        fill = (1, 1, 1, 0.10)
    with lbl.canvas.before:
        Color(*fill)
        bg = RoundedRectangle(pos=lbl.pos, size=lbl.size, radius=[dp(20)])
    lbl.bind(pos=lambda _w, v: setattr(bg, "pos", v), size=lambda _w, v: setattr(bg, "size", v))
    row = AnchorLayout(anchor_x="right" if from_user else "left", size_hint_y=None, height=lbl.height)
    row.add_widget(lbl)
    row.opacity = 0
    Animation(opacity=1, duration=0.22).start(row)
    return row


def stop_voice_row(on_tap) -> AnchorLayout:
    """Botón pequeño «■ Detener voz» debajo del mensaje que NOVA está leyendo."""
    app = App.get_running_app()
    row = AnchorLayout(anchor_x="left", size_hint_y=None, height=dp(34), padding=(dp(6), dp(2), 0, dp(2)))
    btn = Button(text="■  Detener voz", font_name=app.font_medium, font_size=sp(13), size_hint=(None, None),
                 size=(dp(118), dp(28)), color=(1, 1, 1, 0.82), background_normal="", background_down="",
                 background_color=(0, 0, 0, 0))
    with btn.canvas.before:
        Color(1, 1, 1, 0.10)
        rr = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[dp(14)])
    btn.bind(pos=lambda _w, v: setattr(rr, "pos", v), size=lambda _w, v: setattr(rr, "size", v))
    btn.bind(on_release=lambda _b: on_tap())
    row.add_widget(btn)
    return row


def action_row(proposal: ActionProposal, on_choice) -> BoxLayout:
    """Botones grandes «Sí, abrir…» / «No, gracias»."""
    app = App.get_running_app()
    row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(10))
    for label, accepted, fill in ((proposal.label, True, app.accent_button), ("No, gracias", False, (1, 1, 1, 0.10))):
        btn = Button(text=label, font_name=app.font_medium, font_size=sp(16), background_normal="",
                     background_down="", background_color=(0, 0, 0, 0))
        with btn.canvas.before:
            Color(*fill)
            rr = RoundedRectangle(pos=btn.pos, size=btn.size, radius=[dp(26)])
        btn.bind(pos=lambda _w, v, r=rr: setattr(r, "pos", v), size=lambda _w, v, r=rr: setattr(r, "size", v))
        btn.bind(on_release=lambda _b, a=accepted: on_choice(row, proposal, a))
        row.add_widget(btn)
    return row


class ChatController:
    """Conecta una lista de mensajes con el asistente, la voz y las acciones."""

    def __init__(self, messages: BoxLayout, scroll=None, bar: ChatBar | None = None, assistant=None,
                 on_busy=lambda _b: None) -> None:
        self.app = App.get_running_app()
        self.messages = messages
        self.scroll = scroll
        self.bar = bar
        self.assistant = assistant or self.app.assistant
        self.on_busy = on_busy
        self.waiting = False  # esperando respuesta: no se repinta el historial
        self.shown_revision = None
        self._stop_row = None
        self._stop_check = None

    @property
    def max_width(self) -> float:
        width = self.scroll.width if self.scroll else self.messages.width
        if width < dp(120):  # aún sin medir (primer mensaje): se usa el ancho de la ventana
            from kivy.core.window import Window

            width = Window.width * 0.9
        return max(dp(200), width * 0.84)

    def add(self, text: str, from_user: bool, kind: ReplyKind | None = None) -> None:
        self.messages.add_widget(message_row(text, from_user, self.max_width, kind))
        self._scroll_down()

    def load_history(self) -> bool:
        """Pinta la conversación compartida (lo que se habló aquí o en la burbuja)."""
        items = self.assistant.history()
        self._remove_stop_button()
        self.messages.clear_widgets()
        for role, text, kind in items:
            try:
                rk = ReplyKind(kind) if kind else None
            except ValueError:
                rk = None
            self.messages.add_widget(message_row(text, role == "user", self.max_width, rk))
        self._scroll_down()
        return bool(items)

    def _scroll_down(self) -> None:
        if self.scroll is not None:
            Clock.schedule_once(lambda _dt: setattr(self.scroll, "scroll_y", 0), 0.05)

    def send(self, text: str) -> None:
        self.add(redact(text)[0], from_user=True)  # en pantalla tampoco queda el secreto
        self.on_busy(True)
        self.waiting = True
        self.app.ask_async(self.assistant, text, self.show_reply)

    def show_reply(self, reply: Reply) -> None:
        self.on_busy(False)
        self.waiting = False
        self.shown_revision = self.assistant.revision()
        if reply.execute is not None:
            self._execute(reply.execute)
            return
        self.add(reply.text, from_user=False, kind=reply.kind)
        if reply.action is not None:
            self.messages.add_widget(action_row(reply.action, self._choice))
            self._scroll_down()
        self._remove_stop_button()
        if self.app.speak(reply, self.assistant):
            self._stop_row = stop_voice_row(self.stop_voice)
            self.messages.add_widget(self._stop_row)
            self._scroll_down()
            # Se quita solo cuando NOVA termina de hablar (se da un margen para que empiece).
            self._stop_check = Clock.schedule_interval(self._check_speaking, 0.5)
            self._stop_grace = 4

    def _check_speaking(self, _dt) -> None:
        if self._stop_grace > 0:
            self._stop_grace -= 1
            return
        if not self.app.voice.speaking:
            self._remove_stop_button()

    def stop_voice(self) -> None:
        self.app.voice.stop_speaking()
        self._remove_stop_button()

    def _remove_stop_button(self) -> None:
        if self._stop_check is not None:
            self._stop_check.cancel()
            self._stop_check = None
        if self._stop_row is not None:
            if self._stop_row.parent is not None:
                self._stop_row.parent.remove_widget(self._stop_row)
            self._stop_row = None

    def _choice(self, row, proposal: ActionProposal, accepted: bool) -> None:
        self.messages.remove_widget(row)
        self.assistant.cancel_pending_action()
        label = proposal.label if accepted else "No, gracias"
        self.add(label, from_user=True)
        self.assistant.record("user", label)
        if accepted:
            self._execute(proposal)
        else:
            decline = Reply("Está bien, no lo abro. Seguimos cuando quieras.", ReplyKind.EXPLANATION)
            self.assistant.record("assistant", decline.text, decline.kind.value)
            self.show_reply(decline)
        self.shown_revision = self.assistant.revision()

    def _execute(self, proposal: ActionProposal) -> None:
        ok = android.run_action(proposal.action_id)
        self.show_reply(self.assistant.action_result(proposal.action_id, ok, proposal.label))

    # --- voz -----------------------------------------------------------------
    def mic(self) -> None:
        voice = self.app.voice
        voice.on_result = self._voice_result
        voice.on_error = self._voice_error
        voice.on_partial = lambda t: setattr(self.bar.ids.ask, "text", t) if self.bar else None
        voice.on_level = lambda lvl: setattr(self.bar.ids.wave, "level", lvl) if self.bar else None
        voice.on_state = self._voice_state
        voice.listen()

    def _voice_state(self, state: str) -> None:
        if self.bar:
            self.bar.set_listening(state == "listening")
        self.on_busy(state == "processing")

    def _voice_result(self, value: str) -> None:
        if self.bar:
            self.bar.set_listening(False)
            self.bar.ids.ask.text = ""
        if value:
            self.send(value)
        else:
            self._voice_error("No entendí lo que dijiste. ¿Puedes repetirlo?")

    def _voice_error(self, message: str) -> None:
        if self.bar:
            self.bar.set_listening(False)
        self.on_busy(False)
        self.add(message, from_user=False, kind=ReplyKind.ERROR)


# =============================================================================
#  Bienvenida y tutorial
# =============================================================================


class WelcomeScreen(NovaScreen):
    def on_enter(self, *_args) -> None:
        """Animación introductoria: el orbe se enciende y aparece el nombre."""
        orb, title = self.ids.intro_orb, self.ids.intro_title
        orb.opacity, title.opacity = 0, 0
        orb.energy = 1.0
        (Animation(opacity=1, duration=0.9, t="out_quad") + Animation(energy=0.15, duration=1.2)).start(orb)
        Clock.schedule_once(lambda _dt: Animation(opacity=1, duration=0.6).start(title), 0.6)

    def start_tutorial(self) -> None:
        self.app.start_tutorial(from_start=True)

    def skip(self) -> None:
        self.app.tutorial.skip()
        self.app.go("home", remember=False)
        self.app.home.tip = "Cuando quieras, puedes ver el tutorial en Configuración > Ayuda y aprendizaje."


class TutorialScreen(NovaScreen):
    index = NumericProperty(0)
    step_title = StringProperty("")
    step_body = StringProperty("")

    def open_at(self, index: int) -> None:
        self.app.tutorial.start()
        self.index = index
        self._render()

    def _render(self) -> None:
        step = STEPS[self.index]
        self.step_title = step.title
        self.step_body = step.body
        box = self.ids.practice
        box.clear_widgets()
        builder = {
            Practice.BUBBLE: self._practice_bubble,
            Practice.TYPE: self._practice_type,
            Practice.VOICE: self._practice_voice,
            Practice.EXAMPLES: self._practice_examples,
            Practice.PERMISSIONS: self._practice_permissions,
        }.get(step.practice)
        if builder:
            box.add_widget(self._task_label(step.task))
            builder(box)

    def _task_label(self, text: str) -> Label:
        lbl = Label(text=text, font_name=self.app.font_medium, font_size=sp(17), color=theme.INK,
                    size_hint_y=None, halign="left")
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                 texture_size=lambda w, v: setattr(w, "height", v[1]))
        return lbl

    # --- prácticas -----------------------------------------------------------
    def _practice_bubble(self, box) -> None:
        area = FloatLayout(size_hint_y=None, height=dp(230))
        with area.canvas.before:
            Color(1, 1, 1, 0.05)
            bg = RoundedRectangle(radius=[dp(22)])
            Color(1, 1, 1, 0.12)
            border = Line(width=1)
        area.bind(pos=lambda w, v: (setattr(bg, "pos", v), setattr(border, "rounded_rectangle", (*v, *w.size, dp(22)))),
                  size=lambda w, v: (setattr(bg, "size", v), setattr(border, "rounded_rectangle", (*w.pos, *v, dp(22)))))
        tag = Label(text="Burbuja de demostración", font_size=sp(13), color=theme.INK_SOFT,
                    size_hint=(None, None), size=(dp(200), dp(28)), pos_hint={"x": 0.03, "top": 0.98})
        status = self._task_label("")
        done = set()

        def tapped():
            done.add("tap")
            status.text = "¡Muy bien! Así abres NOVA. Ahora arrástrala con el dedo." if "drag" not in done \
                else "¡Perfecto! Ya sabes tocarla y moverla."
            self._check(done)

        def dragged():
            done.add("drag")
            status.text = "¡Excelente! Así la mueves a donde quieras." if "tap" not in done \
                else "¡Perfecto! Ya sabes tocarla y moverla."
            self._check(done)

        bubble = DemoBubble(on_tap=tapped, on_drag=dragged, size_hint=(None, None), size=(dp(88), dp(88)),
                            pos_hint={"center_x": 0.5, "center_y": 0.5}, colors=self.app.orb_colors)
        bubble.bind(center=lambda *_: setattr(bubble, "pos_hint", {}))
        area.add_widget(tag)
        area.add_widget(bubble)
        box.add_widget(area)
        box.add_widget(status)

    def _check(self, done: set) -> None:
        if {"tap", "drag"} <= done:
            self.app.tutorial.complete_step(STEPS[self.index].number)

    def _mini_chat(self, box) -> tuple[BoxLayout, ChatController]:
        messages = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        messages.bind(minimum_height=messages.setter("height"))
        chat = ChatController(messages, assistant=self.app.practice_assistant())
        box.add_widget(messages)
        return messages, chat

    def _practice_type(self, box) -> None:
        bar = ChatBar(size_hint_y=None, height=dp(64))
        _messages, chat = self._mini_chat(box)
        chat.bar = bar

        def sent(_bar, value):
            chat.send(value)
            self.app.tutorial.complete_step(STEPS[self.index].number)

        bar.bind(on_send=sent)
        box.add_widget(bar, index=1)  # debajo de la instrucción, encima de los mensajes

    def _practice_voice(self, box) -> None:
        bar = ChatBar(size_hint_y=None, height=dp(64))
        _messages, chat = self._mini_chat(box)
        chat.bar = bar
        bar.bind(on_send=lambda _b, v: chat.send(v))

        def mic(_bar):
            chat.mic()
            self.app.tutorial.complete_step(STEPS[self.index].number)

        bar.bind(on_mic=mic)
        box.add_widget(bar, index=1)
        if not android.IS_ANDROID:
            box.add_widget(self._task_label("(En la computadora no hay micrófono de Android: esta práctica funciona en el teléfono.)"))
        voice_row = Factory_switch_row("Respuestas habladas", "Te leo mis respuestas en voz alta",
                                       self.app.assistant.prefs.voice_replies, self.app.set_voice_replies)
        box.add_widget(voice_row)

    def _practice_examples(self, box) -> None:
        _messages, chat = self._mini_chat(box)
        for question in EXAMPLE_QUESTIONS:
            btn = Factory_ghost(question)

            def ask(_b, q=question):
                chat.assistant.reset()
                chat.messages.clear_widgets()
                chat.send(q)
                self.app.tutorial.complete_step(STEPS[self.index].number)

            btn.bind(on_release=ask)
            box.add_widget(btn, index=1)

    def _practice_permissions(self, box) -> None:
        box.add_widget(PermissionList())
        btn = Factory_pill("La burbuja ya está activa" if self.app.bubble_active else "Activar la burbuja")
        btn.bind(on_release=lambda *_: self.app.toggle_bubble(only_enable=True))
        self.app.bind(bubble_active=lambda _a, v: setattr(btn, "text", "La burbuja ya está activa" if v else "Activar la burbuja"))
        box.add_widget(btn)

    # --- navegación ----------------------------------------------------------
    def next(self) -> None:
        number = STEPS[self.index].number
        if STEPS[self.index].practice in (Practice.NONE, Practice.PERMISSIONS):
            self.app.tutorial.complete_step(number)
        if self.index >= len(STEPS) - 1:
            self.app.tutorial.finish()
            self.app.go("home", remember=False)
            self.app.home.tip = "Recuerda: puedes volver a ver este tutorial en Configuración > Ayuda y aprendizaje."
            return
        self.index += 1
        self._render()

    def previous(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._render()

    def exit_tutorial(self) -> None:
        self.app.voice.cancel()
        self.app.go("home", remember=False)


def Factory_pill(text: str):
    from kivy.factory import Factory

    return Factory.PillButton(text=text)


def Factory_ghost(text: str):
    from kivy.factory import Factory

    btn = Factory.GhostButton(text=text, halign="left", font_size=sp(16))
    btn.height = dp(64)
    return btn


def Factory_switch_row(title: str, subtitle: str, active: bool, on_change):
    from kivy.factory import Factory

    # Las propiedades declaradas solo en kv (title, active…) se asignan después de crear el widget.
    row = Factory.SwitchRow()
    row.title, row.subtitle, row.active = title, subtitle, active
    row.switch.bind(active=lambda _s, v: on_change(v))
    return row


class PermissionList(BoxLayout):
    """Estado de cada permiso con un botón claro para concederlo."""

    def _mic_result(self, granted: bool) -> None:
        app = App.get_running_app()
        if not granted:
            android.open_app_settings()  # si lo negó antes, se concede desde Ajustes
            return
        if app.bubble_active:  # pasa a la burbuja con voz
            app.storage.set("bubble_mode", android.start_bubble())
        self.refresh()

    def __init__(self, **kwargs) -> None:
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(8), **kwargs)
        self.bind(minimum_height=self.setter("height"))
        self.refresh()
        App.get_running_app().bind(on_resume_app=lambda *_: self.refresh())

    def refresh(self) -> None:
        app = App.get_running_app()
        self.clear_widgets()
        rows = (
            ("Mostrar sobre otras apps", "Para que la burbuja aparezca en cualquier app",
             android.can_draw_overlays(), android.open_overlay_settings),
            ("Notificaciones", "Android muestra un aviso mientras la burbuja está activa",
             android.notifications_granted(),
             lambda: android.request_notifications(lambda _ok: Clock.schedule_once(lambda _dt: self.refresh()))),
            ("Micrófono", "Solo para escucharte cuando tocas las ondas",
             android.mic_granted(),
             lambda: app.voice.request_mic_permission(lambda ok: self._mic_result(ok))),
        )
        for title, subtitle, granted, action in rows:
            row = BoxLayout(size_hint_y=None, height=dp(72), spacing=dp(10))
            texts = BoxLayout(orientation="vertical")
            for txt, size, color, valign in ((title, 17, theme.INK, "bottom"), (subtitle, 13, theme.INK_SOFT, "top")):
                lbl = Label(text=txt, font_name=app.font_regular, font_size=sp(size), color=color,
                            halign="left", valign=valign)
                lbl.bind(size=lambda w, v: setattr(w, "text_size", v))
                texts.add_widget(lbl)
            row.add_widget(texts)
            if granted:
                row.add_widget(Label(text="Activo", font_name=app.font_medium, font_size=sp(15),
                                     color=theme.OK, size_hint_x=None, width=dp(96)))
            elif not android.IS_ANDROID:
                row.add_widget(Label(text="Solo en Android", font_size=sp(13), color=theme.INK_SOFT,
                                     size_hint_x=None, width=dp(110)))
            else:
                btn = Factory_pill("Permitir")
                btn.size_hint_x = None
                btn.width = dp(110)
                btn.height = dp(46)
                btn.pos_hint = {"center_y": 0.5}
                btn.font_size = sp(15)
                btn.bind(on_release=lambda _b, a=action: a())
                row.add_widget(btn)
            self.add_widget(row)


# =============================================================================
#  Inicio
# =============================================================================


class HomeScreen(NovaScreen):
    greeting = StringProperty("Hola")
    chatting = BooleanProperty(False)
    tip = StringProperty("")

    def on_kv_post(self, _base) -> None:
        self.chat = ChatController(self.ids.messages, self.ids.scroll, self.ids.bar, on_busy=self.ids.orb.pulse)
        self._sync_event = None

    def refresh_history(self, *_args) -> None:
        """Si en la burbuja se habló algo nuevo, aparece también aquí."""
        if self.chat.waiting:
            return
        rev = self.app.assistant.revision()
        if rev == self.chat.shown_revision:
            return
        self.chat.shown_revision = rev
        self.app.assistant.sync()
        has_messages = self.chat.load_history()
        self.chatting = has_messages
        if has_messages:
            self.tip = ""

    def on_enter(self, *_args) -> None:
        if self._sync_event is None:
            self._sync_event = Clock.schedule_interval(self.refresh_history, 2.0)

    def on_leave(self, *_args) -> None:
        if self._sync_event is not None:
            self._sync_event.cancel()
            self._sync_event = None

    def on_pre_enter(self, *_args) -> None:
        self.refresh_history()
        name = self.app.assistant.prefs.user_name
        self.greeting = f"Hola, {name}" if name else "Hola"
        if not self.tip and self.app.tutorial.has_unfinished():
            self.tip = "Tienes el tutorial a medias. Toca aquí para continuarlo."

    def tip_tapped(self) -> None:
        if "tutorial a medias" in self.tip:
            self.app.start_tutorial(from_start=False)
        self.tip = ""

    def send(self, value: str) -> None:
        self.chatting = True
        self.tip = ""
        self.chat.send(value)

    def mic(self) -> None:
        self.chatting = True
        self.tip = ""
        self.chat.mic()


# =============================================================================
#  Configuración
# =============================================================================


class SettingsScreen(NovaScreen):
    pass


class PersonalizeScreen(NovaScreen):
    def on_pre_enter(self, *_args) -> None:
        prefs = self.app.assistant.prefs
        self.ids.name.text = prefs.user_name
        self.ids.rate.value = prefs.speech_rate
        self._bind_switch(self.ids.steps, prefs.step_by_step, "step_by_step")
        self._bind_switch(self.ids.voice, prefs.voice_replies, "voice_replies")
        self._build_levels(prefs.explanation_level)
        self._build_accents(prefs.accent)

    def _bind_switch(self, row, value: bool, key: str) -> None:
        sw = row.switch
        sw.unbind(active=getattr(sw, "_nova_cb", lambda *_: None))
        sw.active = value
        sw._nova_cb = lambda _s, v: self.app.set_pref(key, v)
        sw.bind(active=sw._nova_cb)

    def _build_levels(self, current: str) -> None:
        box = self.ids.levels
        box.clear_widgets()
        for level in LEVELS:
            btn = Factory_pill(level.capitalize())
            btn.height = dp(50)
            btn.font_size = sp(16)
            btn.fill = self.app.accent_button if level == current else (1, 1, 1, 0.08)
            btn.bind(on_release=lambda _b, lv=level: (self.app.set_pref("explanation_level", lv), self._build_levels(lv)))
            box.add_widget(btn)

    def _build_accents(self, current: str) -> None:
        box = self.ids.accents
        box.clear_widgets()
        for key, spec in theme.ACCENTS.items():
            btn = AccentSwatch(colors=spec["orb"], selected=(key == current), label=spec["label"])
            btn.bind(on_release=lambda _b, k=key: (self.app.set_accent(k), self._build_accents(k)))
            box.add_widget(btn)

    def save_name(self, value: str) -> None:
        value = value.strip()
        if value != self.app.assistant.prefs.user_name:
            self.app.set_pref("user_name", value)

    def save_rate(self, value: float) -> None:
        self.app.set_pref("speech_rate", round(float(value), 1))

    def test_voice(self) -> None:
        if not android.IS_ANDROID:
            Popup_info("La voz funciona en el teléfono. En la computadora no hay voz de Android.")
            return
        prefs = self.app.assistant.prefs
        name = f", {prefs.user_name}" if prefs.user_name else ""
        self.app.voice.say(f"Hola{name}. Así sueno a esta velocidad.", prefs.speech_rate)


class AccentSwatch(ButtonBehavior, BoxLayout):
    def __init__(self, colors, selected: bool, label: str, **kwargs) -> None:
        super().__init__(orientation="horizontal", spacing=dp(8), padding=(dp(8), 0), **kwargs)
        app = App.get_running_app()
        dot = Widget(size_hint_x=None, width=dp(30))
        deep, bright, alt = colors

        def draw(*_a):
            dot.canvas.clear()
            with dot.canvas:
                Color(*deep, 1)
                Ellipse(pos=(dot.x, dot.center_y - dp(15)), size=(dp(30), dp(30)))
                Color(*bright, 1)
                Ellipse(pos=(dot.x + dp(6), dot.center_y - dp(9)), size=(dp(18), dp(18)))
                Color(*alt, 0.8)
                Line(circle=(dot.center_x, dot.center_y, dp(15)), width=1.4)

        dot.bind(pos=draw, size=draw)
        self.add_widget(dot)
        self.add_widget(Label(text=label, font_name=app.font_regular, font_size=sp(15), color=theme.INK))
        with self.canvas.before:
            Color(1, 1, 1, 0.16 if selected else 0.05)
            bg = RoundedRectangle(radius=[dp(28)])
        self.bind(pos=lambda _w, v: setattr(bg, "pos", v), size=lambda _w, v: setattr(bg, "size", v))


class HelpScreen(NovaScreen):
    def on_kv_post(self, _base) -> None:
        from kivy.factory import Factory

        for topic_id, title, body in HELP_TOPICS:
            row = Factory.MenuRow()
            row.title, row.subtitle = title, "Toca para leer"
            row.bind(on_release=lambda _r, t=topic_id, ti=title, b=body: self.open_topic(t, ti, b))
            self.ids.list.add_widget(row)
        faq = Factory.MenuRow()
        faq.title, faq.subtitle = "Preguntas frecuentes", "Dudas comunes sobre NOVA"
        faq.bind(on_release=lambda *_: self.open_faq())
        self.ids.list.add_widget(faq)

    def open_topic(self, topic_id: str, title: str, body: str) -> None:
        mark_topic_viewed(self.app.storage, topic_id)
        self.app.show_topic(title, body)

    def open_faq(self) -> None:
        mark_topic_viewed(self.app.storage, "faq")
        self.app.show_topic("Preguntas frecuentes", "", qa=FAQ)


class TopicScreen(NovaScreen):
    title = StringProperty("")
    body = StringProperty("")

    def set_content(self, title: str, body: str, qa=()) -> None:
        from kivy.factory import Factory

        self.title, self.body = title, body
        content = self.ids.content
        for child in list(content.children)[:-1]:  # deja el texto principal
            content.remove_widget(child)
        for question, answer in qa:
            card = Factory.Card()
            card.add_widget(Factory.Body(text=question, color=theme.INK, font_name=App.get_running_app().font_medium))
            card.add_widget(Factory.Body(text=answer))
            content.add_widget(card)


class PrivacyScreen(NovaScreen):
    def on_kv_post(self, _base) -> None:
        self.perms = PermissionList()
        self.ids.perms.add_widget(self.perms)

    def on_pre_enter(self, *_args) -> None:
        self.perms.refresh()
        sw = self.ids.memory.switch
        sw.unbind(active=getattr(sw, "_nova_cb", lambda *_: None))
        sw.active = self.app.assistant.prefs.memory_enabled
        sw._nova_cb = lambda _s, v: self.app.set_pref("memory_enabled", v)
        sw.bind(active=sw._nova_cb)

    def show_memory(self) -> None:
        prefs = self.app.assistant.prefs
        if not prefs.memory_enabled:
            body = "La memoria está apagada. NOVA no guarda tus preferencias entre conversaciones."
        else:
            body = "\n".join(f"• {line}" for line in prefs.describe())
            body += "\n\nSolo guardo esto en tu teléfono. No guardo tus conversaciones."
        self.app.show_topic("Lo que NOVA recuerda", body)

    def clear_memory(self) -> None:
        def do_clear():
            memory = self.app.assistant.prefs.memory_enabled
            Preferences(memory_enabled=memory, accent=self.app.assistant.prefs.accent).save(self.app.storage)
            self.app.reload_prefs()
            Popup_info("Listo. Olvidé tus preferencias.")

        Popup_confirm("¿Borrar lo que NOVA recuerda?", "Se borrarán tu nombre y tus preferencias de explicación y voz.",
                      "Sí, borrar", do_clear)

    def battery(self) -> None:
        if android.IS_ANDROID:
            android.open_battery_settings()
        else:
            Popup_info("Esta opción abre los ajustes de batería de Android.")

    def stop_everything(self) -> None:
        def stop():
            android.stop_bubble()
            self.app.bubble_active = False
            self.app.storage.set("bubble_enabled", False)
            Popup_info("NOVA se detuvo por completo. La burbuja está apagada y no hay nada funcionando en segundo plano.")

        Popup_confirm("¿Detener NOVA?", "Se apagará la burbuja y su notificación. Puedes volver a activarla cuando quieras.",
                      "Sí, detener", stop)


class AboutScreen(NovaScreen):
    status = StringProperty("")

    def on_pre_enter(self, *_args) -> None:
        url = self.app.storage.get("backend_url") or ""
        self.ids.url.text = url
        self.ids.token.text = self.app.storage.get("backend_token") or ""
        self.status = (f"Conectada a {url}" if url else
                       "Sin servidor: NOVA usa sus guías incluidas y te avisa cuando no sabe algo.")

    def save_backend(self, url: str, token: str) -> None:
        url = url.strip()
        if url and not url.startswith(("http://", "https://")):
            self.status = "La dirección debe empezar con https://"
            return
        self.app.storage.set("backend_url", url)
        self.app.storage.set("backend_token", token.strip())
        self.app.reload_prefs()
        if not url:
            self.status = "Servidor quitado. NOVA usa sus guías incluidas."
            return
        self.status = "Probando conexión…"
        import threading
        import urllib.request

        from ..core.engine import _ssl_context

        def probe() -> None:
            try:
                context = _ssl_context() if url.startswith("https") else None
                with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=8, context=context) as resp:
                    ok = resp.status == 200
            except Exception:
                ok = False
            msg = "Conexión correcta." if ok else "No pude conectarme a ese servidor. Revisa la dirección."
            Clock.schedule_once(lambda _dt: setattr(self, "status", msg))

        threading.Thread(target=probe, daemon=True).start()


# =============================================================================
#  Ventanas emergentes sencillas
# =============================================================================


def _sheet(title: str, body: str) -> tuple[ModalView, BoxLayout]:
    view = ModalView(size_hint=(0.9, None), background="", background_color=(0, 0, 0, 0.6))
    box = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14), size_hint_y=None)
    box.bind(minimum_height=box.setter("height"))
    with box.canvas.before:
        Color(0.04, 0.06, 0.13, 0.98)
        bg = RoundedRectangle(radius=[dp(28)])
    box.bind(pos=lambda _w, v: setattr(bg, "pos", v), size=lambda _w, v: setattr(bg, "size", v))
    from kivy.factory import Factory

    if title:
        box.add_widget(Factory.Heading(text=title, font_size=sp(22)))
    box.add_widget(Factory.Body(text=body))
    view.add_widget(box)
    box.bind(height=lambda _w, h: setattr(view, "height", h))
    return view, box


def Popup_info(body: str) -> None:
    view, box = _sheet("", body)
    ok = Factory_pill("Entendido")
    ok.bind(on_release=lambda *_: view.dismiss())
    box.add_widget(ok)
    view.open()


def Popup_confirm(title: str, body: str, confirm: str, on_confirm) -> None:
    view, box = _sheet(title, body)
    yes = Factory_pill(confirm)
    yes.bind(on_release=lambda *_: (view.dismiss(), on_confirm()))
    no = Factory_ghost("Cancelar")
    no.halign = "center"
    no.height = dp(56)
    no.bind(on_release=lambda *_: view.dismiss())
    box.add_widget(yes)
    box.add_widget(no)
    view.open()


def explain_mic_permission(on_allow, on_text_only) -> None:
    view, box = _sheet("¿Quieres hablarme desde la burbuja?",
                       "Para escucharte mientras usas otras apps, Android necesita permiso para el micrófono."
                       "\n\nSolo lo usaré cuando toques las ondas, y nunca más de 20 segundos seguidos. "
                       "No guardo grabaciones. Mientras escucho verás un puntito verde arriba de la pantalla.")
    allow = Factory_pill("Permitir el micrófono")
    allow.bind(on_release=lambda *_: (view.dismiss(), on_allow()))
    text_only = Factory_ghost("Solo quiero escribir")
    text_only.halign = "center"
    text_only.height = dp(56)
    text_only.bind(on_release=lambda *_: (view.dismiss(), on_text_only()))
    box.add_widget(allow)
    box.add_widget(text_only)
    view.open()


def explain_overlay_permission(on_accept) -> None:
    view, box = _sheet("Un permiso para la burbuja",
                       "Para que la burbuja de NOVA aparezca encima de tus otras apps, Android necesita tu permiso."
                       "\n\nTe llevaré a Ajustes: busca NOVA y activa «Mostrar sobre otras apps». Luego vuelve aquí.")
    go = Factory_pill("Ir a Ajustes")
    go.bind(on_release=lambda *_: (view.dismiss(), on_accept()))
    later = Factory_ghost("Ahora no")
    later.halign = "center"
    later.height = dp(56)
    later.bind(on_release=lambda *_: view.dismiss())
    box.add_widget(go)
    box.add_widget(later)
    view.open()
