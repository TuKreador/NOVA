"""Burbuja flotante de NOVA: una esfera luminosa sobre otras apps.

Se dibuja con vistas nativas (FrameLayout + GradientDrawable) agregadas al
WindowManager con TYPE_APPLICATION_OVERLAY, todo controlado desde Python.
Debe crearse dentro del hilo principal (ver `jni.on_ui`).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum

from jnius import autoclass

from .jni import add_view, new_view, GradientDrawable, TouchListener, hex_color, keep, text

FrameLayout = autoclass("android.widget.FrameLayout")
FrameParams = autoclass("android.widget.FrameLayout$LayoutParams")
View = autoclass("android.view.View")
TextView = autoclass("android.widget.TextView")
WMParams = autoclass("android.view.WindowManager$LayoutParams")
PixelFormat = autoclass("android.graphics.PixelFormat")
Gravity = autoclass("android.view.Gravity")
ObjectAnimator = autoclass("android.animation.ObjectAnimator")
ValueAnimator = autoclass("android.animation.ValueAnimator")
LinearInterpolator = autoclass("android.view.animation.LinearInterpolator")
DecelerateInterpolator = autoclass("android.view.animation.DecelerateInterpolator")


class BubbleState(StrEnum):
    IDLE = "inactivo"
    LISTENING = "escuchando"
    PROCESSING = "procesando"
    RESPONDING = "respondiendo"
    ERROR = "error"


# Paleta por estado: (centro, medio, borde, halo) y duración del pulso en ms.
_STATES: dict[BubbleState, tuple[tuple[str, str, str, str], int]] = {
    BubbleState.IDLE: (("#DCE8FF", "#4F7CFF", "#5B2FD6", "#3D6BFF"), 2600),
    BubbleState.LISTENING: (("#E6FBFF", "#38C8FF", "#2E5BFF", "#38C8FF"), 700),
    BubbleState.PROCESSING: (("#F0E6FF", "#8A5CFF", "#2B3FD8", "#8A5CFF"), 1100),
    BubbleState.RESPONDING: (("#E8F0FF", "#5A8CFF", "#7A45F0", "#5A8CFF"), 900),
    BubbleState.ERROR: (("#FFE6EA", "#FF5C7A", "#8A2BD6", "#FF5C7A"), 1400),
}

ORB_DP = 54
HALO_DP = 84


class Bubble:
    def __init__(
        self,
        context,
        window_manager,
        on_tap: Callable[[], None],
        on_moved: Callable[[int, int], None],
        start_xy: tuple[int, int],
        accent_hex: tuple[str, str, str, str] | None = None,
        on_close: Callable[[], None] = lambda: None,
    ) -> None:
        self.on_close = on_close
        self.ctx = context
        self.wm = window_manager
        self.on_tap = on_tap
        self.on_moved = on_moved
        metrics = context.getResources().getDisplayMetrics()
        self.density = metrics.density
        self.screen_w = metrics.widthPixels
        self.screen_h = metrics.heightPixels
        self.halo_px = self.dp(HALO_DP)
        self.orb_px = self.dp(ORB_DP)
        self.state = BubbleState.IDLE
        self.accent_hex = accent_hex
        self._animators: list = []

        self.root = new_view("android.widget.FrameLayout", context)
        self.halo = new_view("android.view.View", context)
        self.orb = new_view("android.view.View", context)
        add_view(self.root, self.halo, FrameParams(self.halo_px, self.halo_px, Gravity.CENTER))
        add_view(self.root, self.orb, FrameParams(self.orb_px, self.orb_px, Gravity.CENTER))

        self.params = WMParams(
            self.halo_px,
            self.halo_px,
            WMParams.TYPE_APPLICATION_OVERLAY,
            WMParams.FLAG_NOT_FOCUSABLE | WMParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        )
        self.params.gravity = Gravity.TOP | Gravity.LEFT
        x, y = start_xy
        self.params.x = x if x >= 0 else self.screen_w - self.halo_px
        self.params.y = max(0, min(y, self.screen_h - self.halo_px))

        self._build_close_target(context)
        self._touch = keep(TouchListener(self._on_touch))
        self.root.setOnTouchListener(self._touch)
        self._drag = None
        self.set_state(BubbleState.IDLE)

    # --- utilidades ----------------------------------------------------------
    def dp(self, value: float) -> int:
        return int(value * self.density + 0.5)

    # --- zona para cerrar («arrastra aquí para cerrar») ------------------------
    def _build_close_target(self, context) -> None:
        size = self.dp(64)
        self.close_view = new_view("android.widget.TextView", context)
        self.close_view.setText(text("✕"))
        self.close_view.setTextSize(2, 24.0)
        self.close_view.setTextColor(hex_color("#FFFFFF"))
        self.close_view.setGravity(Gravity.CENTER)
        bg = GradientDrawable()
        bg.setShape(GradientDrawable.OVAL)
        bg.setColor(hex_color("#0A0F1F", 200))
        bg.setStroke(self.dp(2), hex_color("#FFFFFF", 120))
        self.close_view.setBackground(bg)
        self.close_view.setContentDescription(text("Arrastra la burbuja aquí para cerrarla"))
        self.close_params = WMParams(
            size, size, WMParams.TYPE_APPLICATION_OVERLAY,
            WMParams.FLAG_NOT_FOCUSABLE | WMParams.FLAG_NOT_TOUCHABLE, PixelFormat.TRANSLUCENT,
        )
        self.close_params.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
        self.close_params.y = self.dp(56)
        self.close_shown = False
        self._close_center = (self.screen_w / 2, self.screen_h - self.dp(56) - size / 2)

    def _show_close(self, show: bool) -> None:
        if show and not self.close_shown:
            self.wm.addView(self.close_view, self.close_params)
            self.close_view.setAlpha(0.0)
            self.close_view.animate().alpha(1.0).setDuration(150).start()
            self.close_shown = True
        elif not show and self.close_shown:
            self.wm.removeView(self.close_view)
            self.close_shown = False

    def _over_close(self) -> bool:
        cx = self.params.x + self.halo_px / 2
        cy = self.params.y + self.halo_px / 2
        tx, ty = self._close_center
        return (cx - tx) ** 2 + (cy - ty) ** 2 < self.dp(90) ** 2

    def show(self) -> None:
        self.wm.addView(self.root, self.params)
        # Animación de entrada: aparece creciendo suavemente.
        self.root.setScaleX(0.4)
        self.root.setScaleY(0.4)
        self.root.setAlpha(0.0)
        anim = self.root.animate().scaleX(1.0).scaleY(1.0).alpha(1.0).setDuration(380)
        anim.setInterpolator(DecelerateInterpolator())
        anim.start()

    def hide(self) -> None:
        self._stop_animations()
        self._show_close(False)
        self.wm.removeView(self.root)

    # --- estados -------------------------------------------------------------
    def set_state(self, state: BubbleState) -> None:
        self.state = state
        (center, mid, edge, halo), pulse_ms = _STATES[state]
        if state is BubbleState.IDLE and self.accent_hex:
            center, mid, edge, halo = self.accent_hex  # color elegido en Personalización

        orb = GradientDrawable()
        orb.setShape(GradientDrawable.OVAL)
        if state is BubbleState.PROCESSING:
            # Degradado de barrido que gira: indica que NOVA está pensando.
            orb.setGradientType(GradientDrawable.SWEEP_GRADIENT)
            orb.setColors([hex_color(mid), hex_color(edge), hex_color(center), hex_color(mid)])
        else:
            orb.setGradientType(GradientDrawable.RADIAL_GRADIENT)
            orb.setGradientCenter(0.38, 0.32)
            orb.setGradientRadius(float(self.orb_px * 0.75))
            orb.setColors([hex_color(center), hex_color(mid), hex_color(edge)])
        orb.setStroke(self.dp(1), hex_color("#FFFFFF", 90))
        self.orb.setBackground(orb)

        glow = GradientDrawable()
        glow.setShape(GradientDrawable.OVAL)
        glow.setGradientType(GradientDrawable.RADIAL_GRADIENT)
        glow.setGradientRadius(float(self.halo_px / 2))
        glow.setColors([hex_color(halo, 150), hex_color(halo, 40), hex_color(halo, 0)])
        self.halo.setBackground(glow)

        self._start_animations(state, pulse_ms)

    def set_accent(self, accent_hex: tuple[str, str, str, str]) -> None:
        self.accent_hex = accent_hex
        self.set_state(self.state)

    def _start_animations(self, state: BubbleState, pulse_ms: int) -> None:
        self._stop_animations()
        grow = 1.18 if state is BubbleState.LISTENING else 1.08
        for prop, values in (("scaleX", [0.92, grow]), ("scaleY", [0.92, grow]), ("alpha", [0.55, 1.0])):
            a = ObjectAnimator.ofFloat(self.halo, prop, *values)  # varargs: valores separados
            a.setDuration(pulse_ms)
            a.setRepeatCount(ValueAnimator.INFINITE)
            a.setRepeatMode(ValueAnimator.REVERSE)
            a.start()
            self._animators.append(a)
        if state is BubbleState.PROCESSING:
            spin = ObjectAnimator.ofFloat(self.orb, "rotation", 0.0, 360.0)
            spin.setDuration(pulse_ms)
            spin.setRepeatCount(ValueAnimator.INFINITE)
            spin.setInterpolator(LinearInterpolator())
            spin.start()
            self._animators.append(spin)
        else:
            self.orb.setRotation(0.0)

    def _stop_animations(self) -> None:
        for a in self._animators:
            a.cancel()
        self._animators.clear()

    # --- gestos --------------------------------------------------------------
    def _on_touch(self, event) -> bool:
        action = event.getActionMasked()
        if action == 0:  # ACTION_DOWN
            self._drag = (event.getRawX(), event.getRawY(), self.params.x, self.params.y, time.monotonic())
            self.orb.animate().scaleX(0.9).scaleY(0.9).setDuration(90).start()
            return True
        if self._drag is None:
            return False
        start_x, start_y, px, py, t0 = self._drag
        dx = event.getRawX() - start_x
        dy = event.getRawY() - start_y
        if action == 2:  # ACTION_MOVE
            self.params.x = int(px + dx)
            self.params.y = int(max(0, min(py + dy, self.screen_h - self.halo_px)))
            self.wm.updateViewLayout(self.root, self.params)
            if abs(dx) > self.dp(8) or abs(dy) > self.dp(8):
                self._show_close(True)
                over = self._over_close()
                self.close_view.setScaleX(1.25 if over else 1.0)
                self.close_view.setScaleY(1.25 if over else 1.0)
            return True
        if action in (1, 3):  # ACTION_UP / ACTION_CANCEL
            self.orb.animate().scaleX(1.0).scaleY(1.0).setDuration(140).start()
            self._drag = None
            moved = abs(dx) > self.dp(8) or abs(dy) > self.dp(8)
            over_close = moved and self.close_shown and self._over_close()
            self._show_close(False)
            if action == 1 and not moved and time.monotonic() - t0 < 0.5:
                self.on_tap()
            elif over_close:
                self.on_close()  # el usuario la soltó sobre la «X»
            elif moved:
                self._snap_to_edge()
            return True
        return False

    def _snap_to_edge(self) -> None:
        """Se pega al borde más cercano y recuerda la posición."""
        center = self.params.x + self.halo_px / 2
        self.params.x = 0 if center < self.screen_w / 2 else self.screen_w - self.halo_px
        self.wm.updateViewLayout(self.root, self.params)
        self.on_moved(self.params.x, self.params.y)
