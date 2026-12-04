"""Motores de respuesta de NOVA.

Principio: la BASE DE CONOCIMIENTO manda en los procedimientos. Si preguntas
«¿cómo hago X?» y X está en la base, NOVA da los pasos exactos de la base,
con o sin IA. La IA (cuando se conecte) solo ayuda a:
  1) entender preguntas que la base no reconoce y señalar el tema correcto
     (responde «[KB:id]» y NOVA usa los pasos de la base), y
  2) conversar con naturalidad cuando no es un procedimiento.

- LocalEngine: base de conocimiento, guías paso a paso, acciones con
  confirmación, preferencias y ayuda. Funciona sin internet.
- BackendEngine: cliente del backend propio de NOVA (la clave de la IA vive allí).
- HybridEngine: combina ambos.
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import asdict
from typing import Protocol

from . import actions
from .conversation import ActionProposal, Conversation, Reply, ReplyKind
from .kb_android import KB
from .knowledge import GENERIC, Entry, concepts
from .preferences import Preferences, detect_preference
from .text import has_any, normalize


class Engine(Protocol):
    def respond(self, conversation: Conversation, prefs: Preferences) -> Reply | None: ...


YES = ("si", "claro", "hazlo", "adelante", "ok", "okey", "abrelo", "abrela", "por favor", "dale", "va", "sale")
NO = ("no", "mejor no", "no gracias", "todavia no", "despues")
CANCEL = ("cancelar", "cancela", "salir", "olvidalo", "ya no", "detente", "basta", "dejalo", "ya para")
ALL = ("todo junto", "todos los pasos", "de una vez", "todo de una vez", "dime todo", "completo")
BACK = ("anterior", "atras", "paso anterior", "regresa", "regresar")
REPEAT = ("repite", "repitelo", "repitemelo", "otra vez", "de nuevo", "no escuche", "que dijiste")
DETAIL = ("cual es", "donde esta", "donde", "no lo veo", "no lo encuentro", "no aparece", "no la encuentro",
          "no la veo", "como es", "no me sale", "no sale", "no tengo esa opcion", "no existe")
SIMPLER = ("mas sencillo", "mas facil", "no entiendo", "no entendi", "palabras sencillas", "mas simple",
           "mas despacio", "no se")
NEXT = ("listo", "ya", "ya esta", "siguiente", "sigue", "hecho", "ok", "okey", "continua", "continuar", "si",
        "ya lo hice", "ya estoy", "que sigue", "despues", "y ahora", "ahora que", "lo hice", "va", "sale")
HELP = ("que puedes hacer", "que sabes hacer", "en que me ayudas", "como te uso", "para que sirves", "ayuda",
        "que haces")
GREET = ("hola", "buenos dias", "buenas tardes", "buenas noches", "buenas", "que tal", "hey")
THANKS = ("gracias", "muchas gracias", "te agradezco", "mil gracias")
MEMORY_SHOW = ("que recuerdas", "que sabes de mi", "que guardaste", "que tienes guardado")
MEMORY_FORGET = ("olvida todo", "borra tu memoria", "olvida lo que sabes", "borra lo que sabes")
ORDINALS = {"1": 0, "uno": 0, "primero": 0, "primera": 0, "el primero": 0, "la primera": 0,
            "2": 1, "dos": 1, "segundo": 1, "segunda": 1, "el segundo": 1, "la segunda": 1,
            "3": 2, "tres": 2, "tercero": 2, "tercera": 2, "el tercero": 2, "la tercera": 2}
VAGUE = {"telefono", "falla", "app", "internet", "pantalla", "cambiar"}
COMMON_PROBLEMS = ("lento", "no_carga", "wifi", "datos", "congelado", "espacio", "bateria_dura")


class LocalEngine:
    def __init__(self, brand: str = "", app_resolver: actions.AppResolver | None = None) -> None:
        self.brand = brand.lower()
        self.app_resolver = app_resolver  # lista de apps instaladas (solo en Android)
        self.reset()

    def reset(self) -> None:
        """Olvida la guía en curso, las opciones y las acciones pendientes."""
        self.guide: Entry | None = None
        self.index = 0
        self.awaiting_result: Entry | None = None  # «¿lo lograste?»
        self.pending: ActionProposal | None = None
        self.choices: list[Entry] = []  # «¿te refieres a 1) … o 2) …?»
        self.last_reply = ""
        self.detail_given_at: int | None = None
        self.app_options: actions.AppList = []  # «encontré varias apps, ¿cuál abro?»

    # --- estado compartido entre la app y la burbuja --------------------------
    def export_state(self) -> dict:
        return {
            "guide": self.guide.entry_id if self.guide else None,
            "index": self.index,
            "awaiting": self.awaiting_result.entry_id if self.awaiting_result else None,
            "pending": [self.pending.action_id, self.pending.label] if self.pending else None,
            "choices": [e.entry_id for e in self.choices],
            "last_reply": self.last_reply,
            "detail_at": self.detail_given_at,
            "app_options": [list(a) for a in self.app_options],
        }

    def import_state(self, state: dict | None) -> None:
        self.reset()
        if not state:
            return
        by_id = KB.by_id
        self.guide = by_id.get(state.get("guide") or "")
        self.index = int(state.get("index") or 0)
        if self.guide is not None and self.index >= len(self.guide.steps):
            self.guide, self.index = None, 0
        self.awaiting_result = by_id.get(state.get("awaiting") or "")
        pending = state.get("pending")
        if pending:
            self.pending = ActionProposal(str(pending[0]), str(pending[1]))
        self.choices = [by_id[i] for i in state.get("choices") or [] if i in by_id]
        self.last_reply = state.get("last_reply") or ""
        self.detail_given_at = state.get("detail_at")
        self.app_options = [(str(a[0]), str(a[1])) for a in state.get("app_options") or []]

    # --- utilidades ----------------------------------------------------------
    def _step(self, i: int, prefs: Preferences) -> str:
        return self.guide.step_text(i, prefs.explanation_level, self.brand)

    def _step_reply(self, prefix: str, prefs: Preferences, hint: bool = False) -> Reply:
        g = self.guide
        body = f"{prefix}Paso {self.index + 1} de {len(g.steps)}: {self._step(self.index, prefs)}"
        if hint:
            body += "\n\nDime «listo» cuando termines, o «no lo encuentro» si necesitas ayuda."
        action = None
        if g.action_id and self.index == g.action_step:
            self.pending = actions.proposal(g.action_id)
            action = self.pending
            body += f"\n\nSi quieres, puedo abrir {actions.ACTIONS_BY_ID[g.action_id].name} por ti."
        return Reply(body, ReplyKind.GUIDE, action=action)

    def start(self, entry: Entry, prefs: Preferences, prefix: str = "") -> Reply:
        self.choices = []
        self.detail_given_at = None
        intro = prefix + (f"{entry.warning}\n\n" if entry.warning else "") + entry.intro
        if prefs.step_by_step and not entry.at_once:
            self.guide, self.index = entry, 0
            return self._step_reply(intro + "\n\n", prefs, hint=True)
        self.guide = entry  # para poder usar _step
        bullet = (lambda i: "•") if entry.at_once else (lambda i: f"{i + 1}.")
        steps = "\n".join(f"{bullet(i)} {self._step(i, prefs)}" for i in range(len(entry.steps)))
        self.guide = None
        action = actions.proposal(entry.action_id) if entry.action_id else None
        self.pending = action
        return Reply(f"{intro}\n\n{steps}\n\n{entry.done}", ReplyKind.GUIDE, action=action)

    def _finish(self) -> Reply:
        guide, self.guide = self.guide, None
        self.awaiting_result = guide
        question = "¿Se solucionó?" if guide.is_problem else "¿Lo lograste?"
        return Reply(f"{guide.done}\n\n{question}", ReplyKind.GUIDE)

    def _ask_choice(self, options: list[Entry], intro: str) -> Reply:
        self.choices = list(options)
        lines = "\n".join(f"{i + 1}. {e.title}" for i, e in enumerate(options))
        return Reply(f"{intro}\n{lines}\n\nDime el número, o cuéntame con otras palabras.", ReplyKind.EXPLANATION)

    def _pick_choice(self, t: str) -> Entry | None:
        if t in ORDINALS and ORDINALS[t] < len(self.choices):
            return self.choices[ORDINALS[t]]
        return KB.pick(t, self.choices)  # «la de la batería»: solo lo que distingue a una opción

    # --- turno ---------------------------------------------------------------
    def respond(self, conversation: Conversation, prefs: Preferences) -> Reply | None:
        reply = self._respond(conversation, prefs)
        if reply is not None and reply.text:
            self.last_reply = reply.text
        return reply

    def _respond(self, conversation: Conversation, prefs: Preferences) -> Reply | None:
        original = conversation.last_user_text
        t = normalize(original)
        # Si la pregunta nombra claramente OTRO tema de la base, ese tema manda:
        # nunca se reinterpreta como respuesta a la guía, opción o acción anterior.
        new_topic = KB.find(original).entry

        # 1. Confirmación de una acción propuesta.
        if self.pending is not None and new_topic is not None:
            self.pending = None
        if self.pending is not None:
            pending, self.pending = self.pending, None
            if has_any(t, YES) and not has_any(t, ("no",)):
                return Reply("", ReplyKind.ACTION, execute=pending)
            if t in NO or has_any(t, ("mejor no", "no gracias")):
                return Reply("Está bien, no lo abro. Seguimos cuando quieras.", ReplyKind.EXPLANATION)

        # 1b. Órdenes de abrir («abre los ajustes de Wi-Fi», «abre Spotify»): van antes
        # que cualquier guía u opción pendiente.
        opened = self._open_request(t, new_topic)
        if opened is not None:
            self.choices, self.app_options = [], []
            return opened

        # 2. Respuesta a «¿te refieres a…?».
        if self.choices:
            chosen = new_topic or self._pick_choice(t)
            if chosen is not None:
                return self.start(chosen, prefs)
            self.choices = []

        # 2b. Respuesta a «encontré varias apps, ¿cuál abro?».
        if self.app_options:
            options, self.app_options = self.app_options, []
            picked = None
            if t in ORDINALS and ORDINALS[t] < len(options):
                picked = options[ORDINALS[t]]
            else:
                found = actions.find_apps(t, options)
                picked = found[0] if len(found) == 1 else None
            if picked is not None:
                return self._offer_app(*picked)

        # 3. Resultado de una guía terminada.
        if self.awaiting_result is not None and new_topic is not None and new_topic is not self.awaiting_result:
            self.awaiting_result = None
        if self.awaiting_result is not None:
            guide, self.awaiting_result = self.awaiting_result, None
            if t in ("si", "si pude", "si lo logre", "listo", "ya", "ya quedo", "si se soluciono") or has_any(
                    t, ("si pude", "lo logre", "ya funciona", "ya quedo", "ya sirve")):
                return Reply("¡Excelente trabajo! ¿Te ayudo con algo más?", ReplyKind.EXPLANATION)
            if has_any(t, ("no", "no pude", "no me salio", "sigue igual", "sigue sin")):
                if guide.is_problem:
                    return Reply("Lo siento. Ya probamos lo más común. " + guide.done +
                                 "\n\nSi quieres, cuéntame exactamente qué pasa y lo revisamos de otra forma.",
                                 ReplyKind.EXPLANATION)
                return self.start(guide, prefs, "No te preocupes, empecemos otra vez con calma. ")

        # 4. Memoria y preferencias.
        if has_any(t, MEMORY_FORGET):
            return Reply("Listo, olvidé tus preferencias y volví a la configuración normal.",
                         ReplyKind.EXPLANATION, changes={"__reset__": True})
        if has_any(t, MEMORY_SHOW):
            if not prefs.memory_enabled:
                return Reply("La memoria está apagada, así que no guardo nada entre conversaciones. "
                             "Puedes encenderla en Configuración > Privacidad.", ReplyKind.EXPLANATION)
            lines = "\n".join(f"• {line}" for line in prefs.describe())
            return Reply(f"Esto es lo que recuerdo:\n{lines}\n\nPuedes cambiarlo o borrarlo en "
                         "Configuración > Privacidad y permisos.", ReplyKind.EXPLANATION)
        guide_command = self.guide is not None and has_any(t, CANCEL + ALL + BACK + REPEAT + DETAIL + SIMPLER)
        pref = None if guide_command else detect_preference(t, original, prefs)
        if pref:
            changes, text = pref
            return Reply(text, ReplyKind.EXPLANATION, changes=changes)

        # 5. Órdenes dentro de una guía activa.
        if self.guide is not None and new_topic is not None and new_topic is not self.guide:
            self.guide = None
            return self.start(new_topic, prefs)
        if self.guide is not None:
            g = self.guide
            if has_any(t, CANCEL) or t == "para":
                self.guide = None
                return Reply("De acuerdo, dejamos esto aquí. ¿Te ayudo con otra cosa?", ReplyKind.EXPLANATION)
            if has_any(t, ALL):
                rest = "\n".join(f"{i + 1}. {self._step(i, prefs)}" for i in range(self.index, len(g.steps)))
                self.guide = None
                return Reply(f"Aquí van los pasos que faltan:\n{rest}\n\n{g.done}", ReplyKind.GUIDE)
            if has_any(t, BACK):
                self.index = max(0, self.index - 1)
                return self._step_reply("Volvamos un paso. ", prefs)
            if has_any(t, REPEAT):
                return self._step_reply("Te lo repito. ", prefs)
            if has_any(t, DETAIL):
                if self.detail_given_at == self.index:
                    return Reply(f"Tómate tu tiempo, no hay prisa. {g.step_simple(self.index, self.brand)} "
                                 "Si prefieres, dime «cancelar» y lo vemos en otro momento.", ReplyKind.GUIDE)
                self.detail_given_at = self.index
                return Reply(f"Te explico. {g.step_detail(self.index)}", ReplyKind.GUIDE)
            if has_any(t, SIMPLER):
                return Reply(f"Más sencillo: {g.step_simple(self.index, self.brand)}", ReplyKind.GUIDE)
            if has_any(t, NEXT) and not KB.find(original).entry:
                self.index += 1
                self.detail_given_at = None
                if self.index >= len(g.steps):
                    return self._finish()
                return self._step_reply("¡Perfecto! ", prefs)
            if t in ("no",):
                return Reply(f"Tómate tu tiempo. {g.step_simple(self.index, self.brand)}", ReplyKind.GUIDE)


        # 7. Base de conocimiento.
        match = KB.find(original)
        if actions.detect_cannot(t):
            if match.entry:
                return self.start(match.entry, prefs, "Eso no puedo hacerlo por ti, pero sí puedo guiarte. ")
            return Reply("Eso no puedo hacerlo por ti. Lo que sí puedo es explicarte cómo hacerlo, "
                         "paso a paso. ¿Quieres que lo intentemos?", ReplyKind.CANNOT)
        if match.entry is not None:
            return self.start(match.entry, prefs)
        if match.options:
            return self._ask_choice(match.options, "Quiero darte la respuesta correcta. ¿Cuál de estas necesitas?")

        # 8. Ayuda, saludos, cortesía.
        if has_any(t, ABOUT_NOVA):
            return Reply("Soy NOVA, tu asistente para el teléfono. Te ayudo a usarlo, a resolver problemas "
                         "y a abrir tus apps, por escrito o por voz. ¿En qué te ayudo?", ReplyKind.EXPLANATION)
        if has_any(t, HELP):
            return Reply(capabilities_text(), ReplyKind.EXPLANATION)
        if has_any(t, REPEAT) and self.last_reply:
            return Reply(f"Te lo repito: {self.last_reply}", ReplyKind.EXPLANATION)
        if has_any(t, THANKS):
            return Reply("¡Con mucho gusto! Aquí estoy cuando me necesites.", ReplyKind.EXPLANATION)
        if has_any(t, GREET) and len(t.split()) <= 4:
            name = f", {prefs.user_name}" if prefs.user_name else ""
            return Reply(f"¡Hola{name}! ¿En qué te puedo ayudar hoy?", ReplyKind.EXPLANATION)

        return None

    # --- abrir apps instaladas -----------------------------------------------
    def _open_request(self, t: str, new_topic: Entry | None) -> Reply | None:
        action = actions.detect_open_request(t)
        if action is not None:
            self.pending = actions.proposal(action.action_id)
            return Reply(f"Puedo abrir {action.name} por ti. ¿Quieres que lo haga?",
                         ReplyKind.ACTION, action=self.pending)
        app_name = actions.extract_app_name(t)
        if app_name and (new_topic is None or has_any(t, ("abre", "abreme", "abrir", "abrirme", "abrela", "abrelo"))):
            return self._open_app_request(app_name, allow_store=new_topic is None)
        return None

    def _offer_app(self, label: str, package: str) -> Reply:
        self.pending = actions.app_proposal(label, package)
        return Reply(f"Puedo abrir {label} por ti. ¿Quieres que lo haga?", ReplyKind.ACTION, action=self.pending)

    def _open_app_request(self, name: str, allow_store: bool = True) -> Reply | None:
        if self.app_resolver is None:
            return Reply("Para abrir apps necesito estar funcionando en tu teléfono.", ReplyKind.CANNOT)
        try:
            installed = self.app_resolver()
        except Exception as exc:  # se registra para poder diagnosticarlo en el teléfono
            print(f"[NOVA] no pude leer las apps instaladas: {exc!r}")
            installed = []
        found = actions.find_apps(name, installed)
        if len(found) == 1:
            return self._offer_app(*found[0])
        if found:
            self.app_options = found
            lines = "\n".join(f"{i + 1}. {label}" for i, (label, _p) in enumerate(found))
            return Reply(f"Encontré varias apps parecidas:\n{lines}\n\n¿Cuál abro? Dime el número.",
                         ReplyKind.ACTION)
        if not allow_store:  # «abre la linterna»: no es una app, se guía con la base
            return None
        self.pending = actions.store_proposal(name)
        return Reply(f"No encontré una app llamada «{name}» instalada en tu teléfono. "
                     "¿Quieres que la busque en la Play Store?", ReplyKind.ACTION, action=self.pending)

    def clarify(self, conversation: Conversation) -> Reply | None:
        """Pregunta vaga sobre el teléfono («tengo un problema»): se piden detalles con opciones."""
        found = concepts(conversation.last_user_text)
        if found and found <= VAGUE:
            return self._ask_choice([KB.by_id[i] for i in COMMON_PROBLEMS],
                                    "Cuéntame un poco más para ayudarte bien. ¿Es alguno de estos?")
        return None

    def route_to(self, entry_id: str, prefs: Preferences) -> Reply | None:
        """La IA señaló un tema de la base: se responde con los pasos exactos de la base."""
        entry = KB.by_id.get(entry_id)
        return self.start(entry, prefs) if entry else None

    def reminder(self, prefs: Preferences) -> Reply | None:
        if self.guide is None:
            return None
        return self._step_reply(f"Seguimos con «{self.guide.title_lower}». ", prefs, hint=True)


def capabilities_text() -> str:
    return (
        f"Conozco {len(KB.entries)} temas de Android y te guío paso a paso, a tu ritmo. Por ejemplo:\n"
        "• WhatsApp: enviar fotos, audios, ubicación, videollamadas.\n"
        "• Conexión: Wi-Fi, datos, Bluetooth, compartir internet.\n"
        "• Pantalla y sonido: letra grande, brillo, volumen, silencio.\n"
        "• Problemas: teléfono lento, no carga, se calienta, se congela, sin espacio.\n"
        "• Seguridad: estafas, PIN, teléfono perdido, copia de seguridad.\n\n"
        "También puedo abrir tus apps o ajustes si me lo pides: «abre Spotify», «abre los ajustes de Wi-Fi».\n"
        "Durante una guía dime «repite», «más sencillo», «no lo encuentro» o «dime todo de una vez»."
    )


def _ssl_context() -> ssl.SSLContext:
    """En Android, Python no encuentra los certificados del sistema: se usa certifi."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


KB_TAG = re.compile(r"^\s*\[KB:([a-z0-9_]+)\]")


class BackendEngine:
    """Cliente del backend de NOVA (POST /chat)."""

    def __init__(self, base_url: str, token: str = "", timeout: float = 25.0) -> None:
        self.url = base_url.rstrip("/") + "/chat"
        self.token = token
        self.timeout = timeout

    def respond(self, conversation: Conversation, prefs: Preferences) -> Reply:
        # Se envía el índice de la base para que la IA pueda señalar el tema correcto.
        topics = [{"id": e.entry_id, "titulo": e.title} for e in KB.entries]
        payload = {"messages": conversation.as_payload(), "preferences": asdict(prefs), "topics": topics}
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        try:
            context = _ssl_context() if self.url.startswith("https") else None
            with urllib.request.urlopen(req, timeout=self.timeout, context=context) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                return Reply("Recibí muchas preguntas seguidas. Espera un momento y vuelve a intentarlo.",
                             ReplyKind.ERROR)
            return Reply("El servidor de NOVA tuvo un problema. Inténtalo en un momento.", ReplyKind.ERROR)
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError):
            return Reply("No pude conectarme. Revisa tu conexión a internet y vuelve a intentarlo.", ReplyKind.ERROR)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return Reply("Recibí una respuesta que no entiendo. Inténtalo de nuevo.", ReplyKind.ERROR)
        try:
            kind = ReplyKind(data.get("kind", ReplyKind.EXPLANATION))
        except ValueError:
            kind = ReplyKind.EXPLANATION
        return Reply(str(data.get("text", "")).strip() or "…", kind)


NO_AI_TEXT = (
    "Esa todavía no la tengo en mis guías y no quiero inventarte una respuesta.\n\n" + capabilities_text()
)

OFF_TOPIC_TEXT = (
    "Eso no me corresponde. Soy NOVA y solo te ayudo con tu teléfono: usarlo, configurarlo, "
    "resolver problemas y abrir tus apps.\n\n¿Hay algo de tu celular en lo que te pueda ayudar?"
)

# Palabras que indican que la pregunta sí es sobre el teléfono aunque no esté en la base.
TECH_WORDS = (
    "telefono", "celular", "cel", "movil", "android", "samsung", "motorola", "xiaomi", "huawei", "oppo",
    "app", "apps", "aplicacion", "aplicaciones", "ajustes", "configuracion", "boton", "botones", "icono",
    "iconos", "tecla", "teclado", "pantalla", "menu", "widget", "chip", "sim", "nova", "burbuja",
    "spotify", "instagram", "facebook", "tiktok", "youtube", "netflix", "telegram", "gmail", "chrome",
    "google", "play store", "uber", "didi", "zoom", "messenger", "correo", "contrasena", "cuenta",
    "descargar", "instalar", "notificacion", "notificaciones", "archivo", "archivos", "pdf", "usb",
    "cargador", "bateria", "camara", "galeria", "foto", "fotos", "video", "videos", "mensaje", "mensajes",
    "llamada", "llamadas", "contacto", "contactos", "whatsapp", "wifi", "internet", "datos", "red",
    "bluetooth", "audifonos", "bocina", "reloj", "tablet", "computadora", "laptop", "tele", "smart",
)
ABOUT_NOVA = ("quien eres", "que eres", "como te llamas", "cual es tu nombre", "eres un robot", "eres una ia",
              "eres humano", "eres persona")


def is_phone_related(text: str) -> bool:
    t = normalize(text)
    return bool(concepts(text) - GENERIC) or has_any(t, TECH_WORDS)


class HybridEngine:
    def __init__(self, remote: BackendEngine | None = None, brand: str = "",
                 app_resolver: actions.AppResolver | None = None) -> None:
        self.local = LocalEngine(brand, app_resolver)
        self.remote = remote

    def respond(self, conversation: Conversation, prefs: Preferences) -> Reply:
        reply = self.local.respond(conversation, prefs)
        if reply is not None:
            return reply
        if self.remote is not None:
            reply = self.remote.respond(conversation, prefs)
            tag = KB_TAG.match(reply.text)
            if tag:  # la IA entendió la pregunta y señaló un tema de la base
                routed = self.local.route_to(tag.group(1), prefs)
                if routed is not None:
                    return routed
                reply.text = KB_TAG.sub("", reply.text).strip() or NO_AI_TEXT
            return reply
        clarify = self.local.clarify(conversation)
        if clarify is not None:
            return clarify
        if not is_phone_related(conversation.last_user_text):
            # Sin IA no se adivina: lo que no es del teléfono no le corresponde a NOVA.
            return Reply(OFF_TOPIC_TEXT, ReplyKind.CANNOT)
        reminder = self.local.reminder(prefs)
        if reminder is not None:
            return reminder
        return Reply(NO_AI_TEXT, ReplyKind.CANNOT)


def build_engine(backend_url: str = "", token: str = "", brand: str = "",
                 app_resolver: actions.AppResolver | None = None) -> HybridEngine:
    return HybridEngine(BackendEngine(backend_url, token) if backend_url else None, brand, app_resolver)
