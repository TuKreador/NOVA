"""Ventana flotante de conversación de NOVA (mini chat sobre otras apps).

Fondo oscuro translúcido, esquinas grandes, mensajes en burbujas y una barra
de entrada «de cristal», con el mismo lenguaje visual de la app principal.
"""

from __future__ import annotations

from collections.abc import Callable

from jnius import autoclass

from ..core.conversation import ActionProposal, ReplyKind
from ..core.privacy import redact
from .jni import add_view, new_view, ClickListener, EditorActionListener, GradientDrawable, hex_color, keep, on_ui, rounded, text, vertical_gradient

LinearLayout = autoclass("android.widget.LinearLayout")
LLParams = autoclass("android.widget.LinearLayout$LayoutParams")
ScrollView = autoclass("android.widget.ScrollView")
TextView = autoclass("android.widget.TextView")
EditText = autoclass("android.widget.EditText")
View = autoclass("android.view.View")
Typeface = autoclass("android.graphics.Typeface")
WMParams = autoclass("android.view.WindowManager$LayoutParams")
PixelFormat = autoclass("android.graphics.PixelFormat")
Gravity = autoclass("android.view.Gravity")
DecelerateInterpolator = autoclass("android.view.animation.DecelerateInterpolator")

MATCH, WRAP = -1, -2


def _ident(obj) -> int:
    return autoclass("java.lang.System").identityHashCode(obj)
SP = 2  # TypedValue.COMPLEX_UNIT_SP
FOCUS_DOWN = 130

INK = hex_color("#F4F6FF")
INK_SOFT = hex_color("#A9B3D6")
PANEL = hex_color("#0A0F1F", 238)
LINE = hex_color("#FFFFFF", 28)

HELP_TEXT = (
    "Así puedes usarme:\n"
    "• Escribe tu pregunta abajo y toca la flecha.\n"
    "• O toca las ondas y háblame.\n"
    "• Pídeme «más despacio», «con palabras sencillas» o «paso a paso».\n"
    "• «–» guarda la ventana y conserva la conversación.\n"
    "• «✕» cierra la conversación. La burbuja sigue disponible."
)


class ChatWindow:
    def __init__(
        self,
        context,
        window_manager,
        on_send: Callable[[str], None],
        on_minimize: Callable[[], None],
        on_close: Callable[[], None],
        on_mic: Callable[[], None],
        on_action: Callable[[ActionProposal, bool], None] = lambda _a, _ok: None,
    ) -> None:
        self.ctx = context
        self.wm = window_manager
        self.on_send = on_send
        self.on_action = on_action
        self.wave_bars: list = []
        self.visible = False
        self.expanded = False
        metrics = context.getResources().getDisplayMetrics()
        self.density = metrics.density
        self.screen_w = metrics.widthPixels
        self.screen_h = metrics.heightPixels
        self.medium = Typeface.create("sans-serif-medium", Typeface.NORMAL)

        self.root = new_view("android.widget.LinearLayout", context)
        self.root.setOrientation(LinearLayout.VERTICAL)
        self.root.setBackground(rounded(PANEL, self.dp(30), LINE, self.dp(1)))
        self.root.setPadding(self.dp(18), self.dp(14), self.dp(18), self.dp(16))
        self.root.setElevation(float(self.dp(12)))

        header = self._header(on_minimize, on_close)
        print(f"[NOVA] chat: ventana={_ident(self.root)} encabezado={_ident(header)}")
        add_view(self.root, header, LLParams(MATCH, WRAP))
        self.status = self._label("Lista para ayudarte", 13, INK_SOFT)
        status_lp = LLParams(MATCH, WRAP)
        status_lp.setMargins(0, self.dp(2), 0, self.dp(10))
        add_view(self.root, self.status, status_lp)

        self.scroll = new_view("android.widget.ScrollView", context)
        self.scroll.setVerticalScrollBarEnabled(False)
        self.messages = new_view("android.widget.LinearLayout", context)
        self.messages.setOrientation(LinearLayout.VERTICAL)
        add_view(self.scroll, self.messages, LLParams(MATCH, WRAP))
        add_view(self.root, self.scroll, LLParams(MATCH, 0, 1.0))

        input_lp = LLParams(MATCH, self.dp(58))
        input_lp.setMargins(0, self.dp(12), 0, 0)
        add_view(self.root, self._input_bar(on_mic), input_lp)

        self.params = WMParams(
            self.screen_w - self.dp(24),
            self._height(),
            WMParams.TYPE_APPLICATION_OVERLAY,
            WMParams.FLAG_NOT_TOUCH_MODAL,  # sin FLAG_NOT_FOCUSABLE: el teclado funciona
            PixelFormat.TRANSLUCENT,
        )
        self.params.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
        self.params.y = self.dp(16)
        self.params.softInputMode = WMParams.SOFT_INPUT_ADJUST_RESIZE

        self.add_message("¡Hola! Soy NOVA. ¿En qué te puedo ayudar hoy?", from_user=False)

    # --- construcción --------------------------------------------------------
    def dp(self, value: float) -> int:
        return int(value * self.density + 0.5)

    def _height(self) -> int:
        return int(self.screen_h * (0.82 if self.expanded else 0.56))

    def _label(self, value: str, size_sp: float, color: int, bold: bool = False):
        tv = new_view("android.widget.TextView", self.ctx)
        tv.setText(text(value))
        tv.setTextSize(SP, float(size_sp))
        tv.setTextColor(color)
        if bold:
            tv.setTypeface(self.medium)
        return tv

    def _icon_button(self, glyph: str, action: Callable[[], None], description: str):
        btn = self._label(glyph, 18, INK)
        btn.setGravity(Gravity.CENTER)
        btn.setBackground(rounded(hex_color("#FFFFFF", 18), self.dp(20)))
        btn.setContentDescription(text(description))  # lectores de pantalla
        btn.setOnClickListener(keep(ClickListener(action)))
        return btn

    def _header(self, on_minimize, on_close):
        row = new_view("android.widget.LinearLayout", self.ctx)
        row.setOrientation(LinearLayout.HORIZONTAL)
        row.setGravity(Gravity.CENTER_VERTICAL)

        dot = new_view("android.view.View", self.ctx)
        orb = GradientDrawable()
        orb.setShape(GradientDrawable.OVAL)
        orb.setGradientType(GradientDrawable.RADIAL_GRADIENT)
        orb.setGradientCenter(0.38, 0.32)
        orb.setGradientRadius(float(self.dp(16)))
        orb.setColors([hex_color("#DCE8FF"), hex_color("#4F7CFF"), hex_color("#5B2FD6")])
        dot.setBackground(orb)
        dot_lp = LLParams(self.dp(24), self.dp(24))
        dot_lp.setMargins(0, 0, self.dp(10), 0)
        add_view(row, dot, dot_lp)

        title = self._label("NOVA", 19, INK, bold=True)
        title.setSingleLine(True)
        title.setMaxLines(1)
        add_view(row, title, LLParams(0, WRAP, 1.0))
        size = self.dp(34)
        for glyph, action, desc in (
            ("?", self.show_help, "Ayuda"),
            ("□", self.toggle_expand, "Agrandar o reducir"),
            ("–", on_minimize, "Minimizar"),
            ("✕", on_close, "Cerrar conversación"),
        ):
            lp = LLParams(size, size)
            lp.setMargins(self.dp(6), 0, 0, 0)
            add_view(row, self._icon_button(glyph, action, desc), lp)
        return row

    def _input_bar(self, on_mic):
        bar = new_view("android.widget.LinearLayout", self.ctx)
        bar.setOrientation(LinearLayout.HORIZONTAL)
        bar.setGravity(Gravity.CENTER_VERTICAL)
        glass = vertical_gradient([hex_color("#FFFFFF", 30), hex_color("#5A8CFF", 70)], self.dp(29))
        glass.setStroke(self.dp(1), hex_color("#FFFFFF", 60))
        bar.setBackground(glass)
        bar.setPadding(self.dp(20), 0, self.dp(6), 0)

        self.input = new_view("android.widget.EditText", self.ctx)
        self.input.setBackground(None)
        self.input.setHint(text("Pregúntame algo…"))
        self.input.setHintTextColor(hex_color("#DDE4FF", 170))
        self.input.setTextColor(INK)
        self.input.setTextSize(SP, 17.0)
        self.input.setMaxLines(3)
        # Una línea con botón «Enviar» en el teclado: Enter envía el mensaje.
        self.input.setSingleLine(True)
        self.input.setImeOptions(4)  # EditorInfo.IME_ACTION_SEND
        self.input.setOnEditorActionListener(keep(EditorActionListener(self._submit)))
        add_view(bar, self.input, LLParams(0, WRAP, 1.0))

        self.mic = self._waveform_button(on_mic)
        add_view(bar, self.mic, LLParams(self.dp(44), self.dp(44)))

        send = self._label("↑", 22, INK, bold=True)
        send.setGravity(Gravity.CENTER)
        send.setBackground(rounded(hex_color("#4F7CFF"), self.dp(23)))
        send.setContentDescription(text("Enviar"))
        send.setOnClickListener(keep(ClickListener(self._submit)))
        send_lp = LLParams(self.dp(46), self.dp(46))
        send_lp.setMargins(self.dp(4), 0, 0, 0)
        add_view(bar, send, send_lp)
        return bar

    def _waveform_button(self, on_mic):
        """Icono de ondas de sonido (5 barras), como en la referencia visual."""
        wave = new_view("android.widget.LinearLayout", self.ctx)
        wave.setOrientation(LinearLayout.HORIZONTAL)
        wave.setGravity(Gravity.CENTER)
        for h in (10, 18, 26, 16, 10):
            bar = new_view("android.view.View", self.ctx)
            self.wave_bars.append(bar)
            bar.setBackground(rounded(INK, self.dp(2)))
            lp = LLParams(self.dp(3), self.dp(h))
            lp.setMargins(self.dp(2), 0, self.dp(2), 0)
            add_view(wave, bar, lp)
        wave.setContentDescription(text("Hablar con NOVA"))
        wave.setOnClickListener(keep(ClickListener(on_mic)))
        return wave

    # --- comportamiento ------------------------------------------------------
    def _submit(self) -> None:
        raw = self.input.getText()  # pyjnius ya puede devolverlo como str
        value = (raw if isinstance(raw, str) else str(raw.toString())).strip()
        if not value:
            return
        self.input.setText(text(""))
        self.add_message(redact(value)[0], from_user=True)  # en pantalla tampoco queda el secreto
        self.on_send(value)

    def load_history(self, items: list[tuple[str, str, str]]) -> None:
        """Pinta la conversación compartida con la app."""
        self.stop_voice_btn = None
        self.messages.removeAllViews()
        self.add_message("¡Hola! Soy NOVA. ¿En qué te puedo ayudar hoy?", from_user=False, animate=False)
        for role, value, kind in items:
            try:
                rk = ReplyKind(kind) if kind else None
            except ValueError:
                rk = None
            self.add_message(value, from_user=(role == "user"), kind=rk, animate=False)

    def add_message(self, value: str, from_user: bool, kind: ReplyKind | None = None,
                    animate: bool = True) -> None:
        tv = self._label(value, 16, INK)
        tv.setLineSpacing(0.0, 1.18)
        tv.setPadding(self.dp(16), self.dp(11), self.dp(16), self.dp(11))
        tv.setMaxWidth(int((self.screen_w - self.dp(60)) * 0.82))
        tv.setTextIsSelectable(True)
        if from_user:
            bg = vertical_gradient([hex_color("#5A8CFF"), hex_color("#6B4DF0")], self.dp(20))
        elif kind is ReplyKind.ERROR:
            bg = rounded(hex_color("#FF5C7A", 46), self.dp(20))
        else:
            bg = rounded(hex_color("#FFFFFF", 22), self.dp(20))
        tv.setBackground(bg)
        lp = LLParams(WRAP, WRAP)
        lp.gravity = Gravity.END if from_user else Gravity.START
        lp.setMargins(0, self.dp(5), 0, self.dp(5))
        add_view(self.messages, tv, lp)
        if animate:
            tv.setAlpha(0.0)
            tv.setTranslationY(float(self.dp(10)))
            tv.animate().alpha(1.0).translationY(0.0).setDuration(220).start()
        on_ui(lambda: self.scroll.fullScroll(FOCUS_DOWN), delay_ms=60)

    def add_stop_voice(self, on_tap: Callable[[], None]) -> None:
        """Botón pequeño «■ Detener voz» debajo del mensaje que se está leyendo."""
        self.remove_stop_voice()
        btn = self._label("■  Detener voz", 13, hex_color("#FFFFFF", 210), bold=True)
        btn.setGravity(Gravity.CENTER)
        btn.setPadding(self.dp(12), 0, self.dp(12), 0)
        btn.setBackground(rounded(hex_color("#FFFFFF", 26), self.dp(14)))
        btn.setContentDescription(text("Detener la voz de NOVA"))
        btn.setOnClickListener(keep(ClickListener(on_tap)))
        lp = LLParams(WRAP, self.dp(28))
        lp.gravity = Gravity.START
        lp.setMargins(self.dp(4), 0, 0, self.dp(6))
        add_view(self.messages, btn, lp)
        self.stop_voice_btn = btn
        on_ui(lambda: self.scroll.fullScroll(FOCUS_DOWN), delay_ms=60)

    def remove_stop_voice(self) -> None:
        btn = getattr(self, "stop_voice_btn", None)
        if btn is not None:
            self.messages.removeView(btn)
            self.stop_voice_btn = None

    def add_action_buttons(self, proposal: ActionProposal) -> None:
        """Botones «Sí, abrir…» / «No, gracias» bajo el mensaje de NOVA."""
        row = new_view("android.widget.LinearLayout", self.ctx)
        row.setOrientation(LinearLayout.HORIZONTAL)

        def choose(accepted: bool) -> None:
            self.messages.removeView(row)
            self.add_message(proposal.label if accepted else "No, gracias", from_user=True)
            self.on_action(proposal, accepted)

        for label, accepted, fill in ((proposal.label, True, hex_color("#4F7CFF")),
                                      ("No, gracias", False, hex_color("#FFFFFF", 26))):
            btn = self._label(label, 15, INK, bold=True)
            btn.setGravity(Gravity.CENTER)
            btn.setSingleLine(True)
            btn.setMaxLines(1)
            btn.setPadding(self.dp(10), 0, self.dp(10), 0)
            btn.setBackground(rounded(fill, self.dp(22)))
            btn.setOnClickListener(keep(ClickListener(lambda a=accepted: choose(a))))
            btn.setTextSize(SP, 14.0 if len(label) > 16 else 15.0)
            lp = LLParams(0, self.dp(44), 1.0 if accepted else 0.75)  # se reparten el ancho
            lp.setMargins(0, self.dp(2), self.dp(8), self.dp(6))
            add_view(row, btn, lp)
        add_view(self.messages, row, LLParams(MATCH, WRAP))
        on_ui(lambda: self.scroll.fullScroll(FOCUS_DOWN), delay_ms=60)

    def set_listening(self, listening: bool) -> None:
        """Ondas de colores mientras NOVA escucha."""
        color = hex_color("#38C8FF") if listening else INK
        for bar in self.wave_bars:
            bar.setBackground(rounded(color, self.dp(2)))
            if not listening:
                bar.setScaleY(1.0)
        self.input.setHint(text("Te escucho…" if listening
                                else "Pregúntame algo…"))

    def set_level(self, level: float) -> None:
        for bar, factor in zip(self.wave_bars, (0.6, 0.9, 1.0, 0.85, 0.55)):
            bar.setScaleY(0.5 + level * 1.1 * factor)

    def set_partial(self, value: str) -> None:
        self.input.setText(text(value))
        self.input.setSelection(len(value))

    def set_status(self, value: str) -> None:
        self.status.setText(text(value))

    def show_help(self) -> None:
        self.add_message(HELP_TEXT, from_user=False)

    def toggle_expand(self) -> None:
        self.expanded = not self.expanded
        self.params.height = self._height()
        if self.visible:
            self.wm.updateViewLayout(self.root, self.params)

    def clear(self) -> None:
        self.stop_voice_btn = None
        self.messages.removeAllViews()
        self.add_message("¡Hola! Soy NOVA. ¿En qué te puedo ayudar hoy?", from_user=False)

    def show(self) -> None:
        if self.visible:
            return
        self.wm.addView(self.root, self.params)
        self.visible = True
        self.root.setAlpha(0.0)
        self.root.setTranslationY(float(self.dp(40)))
        anim = self.root.animate().alpha(1.0).translationY(0.0).setDuration(260)
        anim.setInterpolator(DecelerateInterpolator())
        anim.start()

    def hide(self) -> None:
        if self.visible:
            self.wm.removeView(self.root)
            self.visible = False
