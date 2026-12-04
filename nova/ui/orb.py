"""Orbe luminoso animado de NOVA, dibujado con un shader GLSL en Kivy.

Un anillo de luz que ondula lentamente en tonos azul, cian y violeta, con un
halo suave. `energy` (0 a 1) intensifica el brillo y la velocidad: se usa
para los estados «procesando» y «respondiendo».
"""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import RenderContext, Rectangle
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.widget import Widget

# Nota: smoothstep siempre con el borde menor primero (lo exige OpenGL ES; al revés
# algunas GPU de teléfonos dibujan basura).
ORB_SHADER = """
$HEADER$
uniform float time;
uniform float energy;
uniform vec3 c_deep;
uniform vec3 c_bright;
uniform vec3 c_alt;

void main(void) {
    vec2 uv = tex_coord0 * 2.0 - 1.0;
    float r = length(uv);
    float a = atan(uv.y, uv.x);
    float t = time * (0.6 + energy * 1.4);

    // Radio del anillo con ondulaciones suaves.
    float wob = 0.022 * sin(a * 2.0 + t * 1.3) + 0.012 * sin(a * 3.0 - t * 0.9);
    float rr = 0.60 + wob;
    float d = abs(r - rr);

    float ring = 1.0 - smoothstep(0.0, 0.055, d);
    float glow = exp(-7.0 * d) * (0.45 + 0.55 * energy);
    float veil = (1.0 - smoothstep(0.0, 0.75, r)) * 0.18;           // interior velado
    float sheen = (1.0 - smoothstep(0.0, 0.5, length(uv - vec2(-0.25, 0.3)))) * 0.22;

    vec3 col = mix(c_deep, c_bright, 0.5 + 0.5 * sin(a * 2.0 + t));
    col = mix(col, c_alt, 0.35 + 0.35 * sin(a - t * 0.7));

    float intensity = ring * 1.15 + glow * 0.7 + veil + sheen;
    vec3 rgb = col * intensity + vec3(0.85, 0.92, 1.0) * ring * 0.45;
    float alpha = clamp(intensity, 0.0, 1.0) * (1.0 - smoothstep(0.82, 1.0, r));
    gl_FragColor = vec4(rgb, alpha);
}
"""


class Orb(Widget):
    energy = NumericProperty(0.0)
    # (profundo, brillante, secundario); se cambia con el acento elegido.
    colors = ListProperty([(0.07, 0.20, 0.85), (0.40, 0.80, 1.00), (0.56, 0.36, 1.00)])

    def __init__(self, **kwargs) -> None:
        self.canvas = RenderContext(
            use_parent_projection=True,
            use_parent_modelview=True,
            use_parent_frag_modelview=True,
        )
        self.canvas.shader.fs = ORB_SHADER
        super().__init__(**kwargs)
        with self.canvas:
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        self._time = 0.0
        self._reported = False
        self._event = Clock.schedule_interval(self._tick, 1 / 60)

    def _sync(self, *_args) -> None:
        side = min(self.width, self.height)
        self._rect.size = (side, side)
        self._rect.pos = (self.center_x - side / 2, self.center_y - side / 2)

    def _tick(self, dt: float) -> None:
        self._time += dt
        self._sync()  # en cada cuadro: el dibujo nunca queda en una posición vieja
        if not self._reported and self._time > 2:
            self._reported = True
            print(f"[NOVA] orbe: tamaño={tuple(int(v) for v in self._rect.size)} "
                  f"pos={tuple(int(v) for v in self._rect.pos)} widget={tuple(int(v) for v in self.pos)} "
                  f"ventana={tuple(int(v) for v in self.to_window(*self.pos))} padre={type(self.parent).__name__} "
                  f"opacidad={self.opacity} shader_ok={self.canvas.shader.success}")
        self.canvas["time"] = float(self._time)
        self.canvas["energy"] = float(self.energy)
        deep, bright, alt = self.colors
        self.canvas["c_deep"] = [float(c) for c in deep]
        self.canvas["c_bright"] = [float(c) for c in bright]
        self.canvas["c_alt"] = [float(c) for c in alt]

    def pulse(self, busy: bool) -> None:
        Animation.cancel_all(self, "energy")
        Animation(energy=1.0 if busy else 0.0, duration=0.6, t="out_quad").start(self)

    def on_parent(self, _widget, parent) -> None:
        # Detiene la animación si el orbe sale de la pantalla (ahorra batería).
        if parent is None and self._event:
            self._event.cancel()
