"""Contenido y progreso del tutorial interactivo, la ayuda y los consejos."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .storage import Storage


class Practice(StrEnum):
    NONE = "none"
    BUBBLE = "bubble"  # tocar y mover una burbuja de demostración
    TYPE = "type"  # escribir una pregunta de prueba
    VOICE = "voice"  # activar el micrófono
    EXAMPLES = "examples"  # tocar ejemplos de preguntas
    PERMISSIONS = "permissions"  # activar la burbuja con sus permisos


@dataclass(frozen=True, slots=True)
class TutorialStep:
    number: int
    title: str
    body: str
    practice: Practice
    task: str = ""  # instrucción de la práctica


STEPS: tuple[TutorialStep, ...] = (
    TutorialStep(1, "Conoce a NOVA",
                 "Soy tu asistente personal. Te ayudo a usar tu teléfono, a resolver dudas y a aprender "
                 "cosas nuevas, con calma y paso a paso.\n\nPuedes preguntarme cómo enviar una foto, "
                 "cómo conectarte al Wi-Fi o qué significa un aviso. Si algo no lo puedo hacer, te lo diré.",
                 Practice.NONE),
    TutorialStep(2, "Conoce la burbuja flotante",
                 "La burbuja es una pequeña esfera de luz que aparece encima de tus apps. "
                 "Tócala para abrir NOVA. Arrástrala con el dedo para moverla; se pega sola al borde. "
                 "En la ventana de NOVA, «–» la minimiza y «✕» cierra la conversación. "
                 "Para apagar la burbuja, arrástrala hasta la «X» que aparece abajo.",
                 Practice.BUBBLE, "Prueba: toca la burbuja y luego arrástrala."),
    TutorialStep(3, "Aprende a escribirme",
                 "Toca la barra de abajo, escribe tu pregunta y toca la flecha para enviarla. "
                 "Mi respuesta aparecerá arriba. Puedes seguir escribiendo: recuerdo lo que hablamos.",
                 Practice.TYPE, "Prueba: escribe «Hola NOVA» y envíalo."),
    TutorialStep(4, "Aprende a hablar conmigo",
                 "Toca el icono de ondas para hablar. La primera vez el teléfono te pedirá permiso para "
                 "usar el micrófono: toca «Permitir». Haz tu pregunta y espera; cuando termines de "
                 "hablar, te respondo. Si activas las respuestas habladas, también te las leeré.",
                 Practice.VOICE, "Prueba: toca el micrófono y di «Hola»."),
    TutorialStep(5, "Pide ayuda con claridad",
                 "Mientras más me cuentes, mejor te ayudo.\n\nEn lugar de: «No funciona mi celular».\n"
                 "Mejor: «Mi celular no se conecta al Wi-Fi. ¿Me ayudas paso a paso?».\n\n"
                 "También puedes decirme: «repite», «más despacio», «con palabras más sencillas», "
                 "«dame un ejemplo» o «guíame paso a paso».",
                 Practice.EXAMPLES, "Toca un ejemplo para ver cómo respondo."),
    TutorialStep(6, "Todo lo que podemos hacer juntos",
                 "Aprender a usar WhatsApp, enviar fotos, hacer videollamadas, configurar tu teléfono, "
                 "resolver problemas, navegar por internet y descubrir funciones nuevas.\n\n"
                 "Algunas cosas necesitan tu permiso o tu confirmación. Yo siempre te preguntaré "
                 "antes de hacer algo en tu teléfono.",
                 Practice.PERMISSIONS, "Activa la burbuja para tenerme siempre a la mano."),
    TutorialStep(7, "¡Ya puedes usar NOVA!",
                 "¡Excelente! Ya conoces mis funciones principales. Recuerda que puedes pedirme ayuda "
                 "cuando quieras. Estoy aquí para acompañarte.\n\n"
                 "Puedes volver a ver este tutorial en cualquier momento desde "
                 "Configuración > Ayuda y aprendizaje.",
                 Practice.NONE),
)

EXAMPLE_QUESTIONS = (
    "Mi celular no se conecta al Wi-Fi. ¿Me ayudas paso a paso?",
    "¿Cómo envío una foto por WhatsApp?",
    "Quiero hacer la letra más grande",
)


class TutorialState(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SKIPPED = "skipped"
    COMPLETED = "completed"


class TutorialProgress:
    """Guarda si es la primera apertura, el estado y los pasos completados."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    @property
    def state(self) -> TutorialState:
        return TutorialState(self.storage.get("tutorial_state") or "pending")

    @property
    def is_first_launch(self) -> bool:
        return bool(self.storage.get("first_launch"))

    def should_show_on_launch(self) -> bool:
        """Solo en la primera apertura. Nunca obliga a repetirlo."""
        return self.is_first_launch

    def has_unfinished(self) -> bool:
        """Quedó a medias: la pantalla de inicio ofrece continuarlo, sin forzarlo."""
        return self.state is TutorialState.IN_PROGRESS

    def resume_index(self) -> int:
        done = self.storage.completed_steps()
        for step in STEPS:
            if step.number not in done:
                return step.number - 1
        return 0

    def start(self) -> None:
        self.storage.set("first_launch", False)
        if self.state is not TutorialState.COMPLETED:
            self.storage.set("tutorial_state", TutorialState.IN_PROGRESS.value)

    def complete_step(self, number: int) -> None:
        self.storage.mark_step(number)

    def skip(self) -> None:
        self.storage.set("first_launch", False)
        if self.state is not TutorialState.COMPLETED:
            self.storage.set("tutorial_state", TutorialState.SKIPPED.value)

    def finish(self) -> None:
        self.complete_step(STEPS[-1].number)
        self.storage.set("tutorial_state", TutorialState.COMPLETED.value)


# --- Ayuda y aprendizaje -----------------------------------------------------
HELP_TOPICS: tuple[tuple[str, str, str], ...] = (
    ("usar_nova", "Cómo utilizar NOVA",
     "NOVA es tu asistente. Puedes abrirla desde esta app o tocando la burbuja flotante.\n\n"
     "1. Escribe o di tu pregunta.\n2. Espera mi respuesta.\n3. Sigue conversando: recuerdo lo que hablamos.\n\n"
     "Si no entiendes algo, pídeme que lo repita o que lo explique más sencillo."),
    ("burbuja", "Cómo utilizar la burbuja flotante",
     "• Tócala para abrir la ventana de NOVA.\n• Arrástrala para moverla; se pega al borde más cercano.\n"
     "• En la ventana: «?» ayuda, «⤢» agranda, «–» minimiza, «✕» cierra la conversación.\n"
     "• Para apagarla, arrástrala hasta la «X» que aparece abajo, o toca «Burbuja activa» en la app.\n\n"
     "Mientras la burbuja está encendida verás una notificación de NOVA: Android la pide para "
     "que sepas que NOVA está disponible."),
    ("mensajes", "Cómo enviarme mensajes",
     "Toca la barra que dice «Pregunta lo que quieras…», escribe y toca la flecha (o «Enviar» en el teclado). "
     "Puedes escribir como hablas, sin preocuparte por la ortografía."),
    ("voz", "Cómo hablar con NOVA",
     "Toca el icono de ondas. Cuando la burbuja brille en azul claro, habla. Al terminar, espera un momento.\n\n"
     "Para que te lea las respuestas: Configuración > Personalización > Respuestas habladas. "
     "Puedes tocar la burbuja o el icono de ondas para interrumpir mi voz."),
    ("consejos", "Consejos para preguntar",
     "• Di qué quieres lograr: «quiero enviar una foto a mi hija por WhatsApp».\n"
     "• Di qué pasa: «el Wi-Fi dice conectado pero no abre nada».\n"
     "• Pide el ritmo: «paso a paso» o «todo de una vez».\n"
     "• Si te pierdes: «repite», «no lo encuentro», «más sencillo»."),
)

FAQ: tuple[tuple[str, str], ...] = (
    ("¿NOVA me escucha todo el tiempo?",
     "No. Solo escucho cuando tocas las ondas, nunca más de 20 segundos seguidos, y no guardo grabaciones. "
     "Mientras escucho, Android muestra un puntito verde arriba de la pantalla."),
    ("Dice que el micrófono está bloqueado, ¿por qué?",
     "Porque otra app lo está usando (una llamada, una grabadora, una videollamada). Android no deja que "
     "dos apps usen el micrófono a la vez. Cuando esa app termine, vuelve a tocar las ondas."),
    ("¿NOVA puede ver mi pantalla?",
     "No. No veo lo que hay en tu pantalla ni leo tus mensajes. Tú me cuentas qué ves."),
    ("¿Por qué hay una notificación de NOVA?",
     "Android exige esa notificación mientras la burbuja está encendida. Desaparece al apagar la burbuja."),
    ("¿NOVA puede hacer cosas en mi teléfono?",
     "Solo abrir ajustes y apps cuando tú lo confirmas. No envío mensajes, no hago llamadas ni pagos."),
    ("¿Qué recuerda NOVA de mí?",
     "Solo tus preferencias, como tu nombre o si prefieres explicaciones sencillas. Puedes verlas y "
     "borrarlas en Privacidad y permisos, o apagar la memoria."),
    ("La burbuja desapareció, ¿qué hago?",
     "Abre NOVA y toca «Activar burbuja». Algunos teléfonos cierran apps para ahorrar batería: en "
     "Privacidad y permisos te explico cómo evitarlo."),
)

TIPS: tuple[tuple[str, str], ...] = (
    ("tip_bubble", "Activa la burbuja para tenerme a la mano en cualquier app."),
    ("tip_voice", "¿Sabías que puedes hablarme? Toca el icono de ondas."),
    ("tip_repeat", "Si una explicación va muy rápido, dime «más despacio» o «repite»."),
    ("tip_actions", "Puedo abrir ajustes por ti. Prueba: «abre los ajustes de Wi-Fi»."),
    ("tip_tutorial", "Puedes repetir el tutorial en Configuración > Ayuda y aprendizaje."),
)


def next_tip(storage: Storage, max_launches: int = 8) -> str | None:
    """Un consejo discreto por apertura, solo durante los primeros usos."""
    launches = int(storage.get("launch_count", 0) or 0)
    if launches > max_launches:
        return None
    seen = set(storage.get("tips_seen", []) or [])
    for tip_id, text in TIPS:
        if tip_id == "tip_bubble" and storage.get("bubble_enabled"):
            continue
        if tip_id not in seen:
            storage.set("tips_seen", sorted(seen | {tip_id}))
            return text
    return None


def mark_topic_viewed(storage: Storage, topic_id: str) -> None:
    viewed = set(storage.get("topics_viewed", []) or [])
    storage.set("topics_viewed", sorted(viewed | {topic_id}))
