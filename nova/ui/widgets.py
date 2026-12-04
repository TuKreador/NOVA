"""Fondo degradado, barra de entrada de cristal e icono de ondas."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget

from .orb import Orb


def _lerp(c1, c2, t):
    return tuple(a + (b - a) * t for a, b in zip(c1, c2))


def gradient_texture(stops: list[tuple[float, tuple[int, int, int]]], height: int = 256) -> Texture:
    """Textura vertical de 1 px de ancho. `stops` va de abajo (0) a arriba (1)."""
    buf = bytearray()
    for i in range(height):
        y = i / (height - 1)
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if p0 <= y <= p1:
                t = 0 if p1 == p0 else (y - p0) / (p1 - p0)
                t = t * t * (3 - 2 * t)  # suavizado
                r, g, b = _lerp(c0, c1, t)
                break
        buf += bytes((int(r), int(g), int(b), 255))
    # RGBA (4 bytes por píxel): con RGB y 1 px de ancho las filas quedan desalineadas en OpenGL.
    tex = Texture.create(size=(1, height), colorfmt="rgba")
    tex.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    tex.mag_filter = "linear"
    return tex


# Negro arriba, azul profundo en medio, azul luminoso detrás de la barra.
SKY = [
    (0.00, (92, 140, 230)),
    (0.10, (40, 92, 200)),
    (0.30, (10, 36, 110)),
    (0.55, (3, 10, 32)),
    (1.00, (0, 0, 0)),
]


class GradientBackground(Widget):
    dark = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._rect = Rectangle(texture=gradient_texture(SKY_DARK if self.dark else SKY),
                                   pos=self.pos, size=self.size)
        self.bind(dark=lambda *_: setattr(self._rect, "texture", gradient_texture(SKY_DARK if self.dark else SKY)))
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_args) -> None:
        self._rect.pos = self.pos
        self._rect.size = self.size


class GlassPill(Widget):
    """Fondo «de cristal»: relleno translúcido con borde de luz."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0.78, 0.86, 1.0, 0.16)
            self._fill = RoundedRectangle(pos=self.pos, size=self.size)
            Color(1, 1, 1, 0.07)
            self._shine = RoundedRectangle(pos=self.pos, size=self.size)
            Color(1, 1, 1, 0.28)
            self._border = Line(width=1.1)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_args) -> None:
        radius = self.height / 2
        self._fill.pos, self._fill.size = self.pos, self.size
        self._fill.radius = [radius]
        half = (self.width, self.height / 2)
        self._shine.pos = (self.x, self.y + self.height / 2)
        self._shine.size = half
        self._shine.radius = [radius, radius, 0, 0]
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, radius)


class WaveIcon(Widget):
    """Cinco barras verticales redondeadas, como un icono de voz."""

    HEIGHTS = (0.35, 0.65, 1.0, 0.6, 0.35)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_args) -> None:
        self.canvas.clear()
        bar_w = max(2.0, self.width * 0.08)
        gap = (self.width - bar_w * 5) / 4
        with self.canvas:
            Color(1, 1, 1, 0.9)
            for i, h in enumerate(self.HEIGHTS):
                bh = self.height * 0.7 * h
                x = self.x + i * (bar_w + gap)
                y = self.center_y - bh / 2
                RoundedRectangle(pos=(x, y), size=(bar_w, bh), radius=[bar_w / 2])


# Fondo más sobrio para las pantallas de configuración.
SKY_DARK = [
    (0.00, (14, 30, 78)),
    (0.35, (6, 12, 34)),
    (1.00, (0, 0, 0)),
]


class NovaSwitch(ButtonBehavior, Widget):
    """Interruptor grande y claro (el de Kivy es pequeño para personas mayores)."""

    active = BooleanProperty(False)
    knob = NumericProperty(0.0)  # 0 = apagado, 1 = encendido
    color_on = ListProperty([0.31, 0.49, 1.0, 1])

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(60), dp(34))
        self.knob = 1.0 if self.active else 0.0
        self.bind(pos=self._draw, size=self._draw, knob=self._draw, color_on=self._draw)
        self._draw()

    def on_release(self) -> None:
        self.active = not self.active

    def on_active(self, _w, value) -> None:
        Animation.cancel_all(self, "knob")
        Animation(knob=1.0 if value else 0.0, duration=0.18, t="out_quad").start(self)

    def _draw(self, *_args) -> None:
        self.canvas.clear()
        r = self.height / 2
        on = self.color_on
        with self.canvas:
            Color(*[0.25 + (on[i] - 0.25) * self.knob for i in range(3)], 0.35 + 0.65 * self.knob)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[r])
            Color(1, 1, 1, 1)
            k = self.height - dp(6)
            x = self.x + dp(3) + (self.width - k - dp(6)) * self.knob
            Ellipse(pos=(x, self.y + dp(3)), size=(k, k))


class DemoBubble(Orb):
    """Burbuja de demostración del tutorial: se toca y se arrastra (no es la real)."""

    def __init__(self, on_tap=None, on_drag=None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.on_tap, self.on_drag = on_tap, on_drag
        self._touch_start = None
        self._dragged = False

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._touch_start = touch.pos
            self._dragged = False
            self.pulse(True)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            sx, sy = self._touch_start
            if abs(touch.x - sx) > dp(10) or abs(touch.y - sy) > dp(10):
                self._dragged = True
            if self.parent is not None:
                px, py = self.parent.pos
                pw, ph = self.parent.size
                self.center = (min(max(touch.x, px + self.width / 2), px + pw - self.width / 2),
                               min(max(touch.y, py + self.height / 2), py + ph - self.height / 2))
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self.pulse(False)
            if self._dragged and self.on_drag:
                self.on_drag()
            elif not self._dragged and self.on_tap:
                self.on_tap()
            return True
        return super().on_touch_up(touch)
