"""Utilidades para manejar vistas de Android desde Python (pyjnius).

Reglas importantes:
- Toda vista de Android se crea y modifica en el hilo principal (main looper).
  `on_ui()` envía una función de Python a ese hilo.
- Los objetos PythonJavaClass que Java usa como callbacks deben seguir
  referenciados desde Python; si no, el recolector de basura los elimina y la
  app se cierra. Por eso se guardan en `_keep`.
"""

from __future__ import annotations

from collections.abc import Callable

from jnius import PythonJavaClass, autoclass, cast, java_method

Handler = autoclass("android.os.Handler")
Looper = autoclass("android.os.Looper")
JString = autoclass("java.lang.String")
GradientDrawable = autoclass("android.graphics.drawable.GradientDrawable")
GradientOrientation = autoclass("android.graphics.drawable.GradientDrawable$Orientation")

_JSystem = autoclass("java.lang.System")
_seen: dict[str, set[int]] = {}

_keep: set[object] = set()
_main_handler = None


def keep(obj):
    """Mantiene viva una referencia usada por Java como callback."""
    _keep.add(obj)
    return obj


class _Runnable(PythonJavaClass):
    __javainterfaces__ = ["java/lang/Runnable"]

    def __init__(self, fn: Callable[[], None]) -> None:
        super().__init__()
        self.fn = fn

    @java_method("()V")
    def run(self) -> None:
        try:
            self.fn()
        finally:
            _keep.discard(self)


def on_ui(fn: Callable[[], None], delay_ms: int = 0) -> None:
    """Ejecuta `fn` en el hilo principal de Android."""
    global _main_handler
    if _main_handler is None:
        _main_handler = Handler(Looper.getMainLooper())
    r = keep(_Runnable(fn))
    if delay_ms:
        _main_handler.postDelayed(r, delay_ms)
    else:
        _main_handler.post(r)


class ClickListener(PythonJavaClass):
    __javainterfaces__ = ["android/view/View$OnClickListener"]

    def __init__(self, fn: Callable[[], None]) -> None:
        super().__init__()
        self.fn = fn

    @java_method("(Landroid/view/View;)V")
    def onClick(self, view) -> None:
        self.fn()


class EditorActionListener(PythonJavaClass):
    """Botón «Enviar» del teclado (o tecla Enter) en un campo de texto."""

    __javainterfaces__ = ["android/widget/TextView$OnEditorActionListener"]

    def __init__(self, fn: Callable[[], None]) -> None:
        super().__init__()
        self.fn = fn

    @java_method("(Landroid/widget/TextView;ILandroid/view/KeyEvent;)Z")
    def onEditorAction(self, view, action_id, event) -> bool:
        # IME_ACTION_SEND = 4; con teclado físico llega IME_NULL (0) + KeyEvent ENTER (solo ACTION_DOWN = 0).
        if action_id == 4 or (event is not None and event.getKeyCode() == 66 and event.getAction() == 0):
            self.fn()
            return True
        return event is not None and event.getKeyCode() == 66  # consume el ACTION_UP del Enter


class TouchListener(PythonJavaClass):
    __javainterfaces__ = ["android/view/View$OnTouchListener"]

    def __init__(self, fn: Callable[[object], bool]) -> None:
        super().__init__()
        self.fn = fn

    @java_method("(Landroid/view/View;Landroid/view/MotionEvent;)Z")
    def onTouch(self, view, event) -> bool:
        return bool(self.fn(event))


_all_views: dict[int, str] = {}


def ident(obj) -> int:
    return _JSystem.identityHashCode(obj)


def new_view(class_name: str, context):
    """Crea una vista de Android (`new Clase(context)`) y verifica que sea un objeto nuevo.

    En el emulador, la ventana del chat llegó a quedar dentro de sí misma
    (StackOverflowError). Se registra la identidad de TODAS las vistas creadas;
    si una se repite (aunque sea de otra clase), se reintenta y queda en el registro.
    """
    cls = autoclass(class_name)
    for intento in range(3):
        view = cls(context)
        key = ident(view)
        if key not in _all_views:
            _all_views[key] = class_name
            return view
        print(f"[NOVA] ALERTA: nueva {class_name} es la misma que una {_all_views[key]} anterior "
              f"(id {key}), intento {intento + 1}")
    raise RuntimeError(f"Android devolvió una vista repetida al crear {class_name}")


def add_view(parent, child, params) -> bool:
    """`parent.addView(child, params)` sin permitir ciclos (una vista dentro de sí misma)."""
    target, node, depth = ident(child), parent, 0
    while node is not None and depth < 64:
        if ident(node) == target:
            print(f"[NOVA] ALERTA: se evitó un ciclo: {_all_views.get(target, '?')} {target} "
                  f"es contenedor de {_all_views.get(ident(parent), '?')} {ident(parent)}")
            return False
        node = node.getParent()
        depth += 1
        if node is not None and not hasattr(node, "getParent"):
            break
    parent.addView(child, params)
    return True


def text(value: str):
    """Convierte str de Python en CharSequence de Java (para setText, setHint)."""
    return cast("java.lang.CharSequence", JString(value))


def argb(a: int, r: int, g: int, b: int) -> int:
    """Color ARGB como int con signo de 32 bits, como lo espera Java."""
    value = (a << 24) | (r << 16) | (g << 8) | b
    return value - (1 << 32) if value >= (1 << 31) else value


def hex_color(code: str, alpha: int = 255) -> int:
    code = code.lstrip("#")
    return argb(alpha, int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16))


def rounded(fill: int, radius_px: float, stroke: int | None = None, stroke_px: int = 0):
    """Rectángulo redondeado de color sólido (ventanas, campos, mensajes)."""
    d = GradientDrawable()
    d.setShape(GradientDrawable.RECTANGLE)
    d.setCornerRadius(float(radius_px))
    d.setColor(fill)
    if stroke is not None and stroke_px:
        d.setStroke(stroke_px, stroke)
    return d


def vertical_gradient(colors: list[int], radius_px: float):
    d = GradientDrawable(GradientOrientation.TOP_BOTTOM, colors)
    d.setCornerRadius(float(radius_px))
    return d
