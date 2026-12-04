"""Acciones reales que NOVA puede ejecutar en el teléfono, siempre con confirmación.

Solo se usan APIs públicas de Android (Intents). El núcleo propone la acción;
la capa de Android la ejecuta y NOVA dice si funcionó o no. Nunca se afirma
haber hecho algo que no se hizo.
"""

from __future__ import annotations

import difflib
from collections.abc import Callable
from dataclasses import dataclass

from .conversation import ActionProposal
from .text import has_any, normalize


@dataclass(frozen=True, slots=True)
class Action:
    action_id: str
    name: str  # «los ajustes de Wi-Fi»
    keywords: tuple[str, ...]
    intent_action: str = ""  # acción de Intent de Android
    package: str = ""  # abrir una app por su paquete


ACTIONS: tuple[Action, ...] = (
    Action("wifi_settings", "los ajustes de Wi-Fi", ("wifi", "wi fi", "internet"), "android.settings.WIFI_SETTINGS"),
    Action("bluetooth_settings", "los ajustes de Bluetooth", ("bluetooth",), "android.settings.BLUETOOTH_SETTINGS"),
    Action("display_settings", "los ajustes de pantalla", ("pantalla", "brillo", "letra", "fuente"), "android.settings.DISPLAY_SETTINGS"),
    Action("sound_settings", "los ajustes de sonido", ("sonido", "volumen", "tono", "timbre"), "android.settings.SOUND_SETTINGS"),
    Action("storage_settings", "los ajustes de almacenamiento", ("almacenamiento", "espacio", "memoria"), "android.settings.INTERNAL_STORAGE_SETTINGS"),
    Action("accessibility_settings", "los ajustes de accesibilidad", ("accesibilidad",), "android.settings.ACCESSIBILITY_SETTINGS"),
    Action("alarms", "las alarmas", ("alarma", "alarmas", "despertador"), "android.intent.action.SHOW_ALARMS"),
    Action("camera", "la cámara", ("camara",), "android.media.action.STILL_IMAGE_CAMERA"),
    Action("whatsapp", "WhatsApp", ("whatsapp", "whats", "wasap", "guasap"), package="com.whatsapp"),
    Action("settings", "los Ajustes del teléfono", ("ajustes", "configuracion"), "android.settings.SETTINGS"),
)
ACTIONS_BY_ID = {a.action_id: a for a in ACTIONS}

OPEN_VERBS = ("abre", "abrir", "abreme", "abrirme", "llevame", "ir a", "entra a", "entrar a", "muestrame",
              "pon", "activa", "quiero ver", "puedes abrir")
# Cosas que NOVA no puede hacer por su cuenta: lo dice con honestidad.
CANNOT_VERBS = ("llama a", "marca a", "manda un mensaje", "envia un mensaje", "envia la foto", "manda la foto",
                "borra", "elimina", "paga", "compra", "transfiere", "deposita", "contesta")


def detect_open_request(norm: str) -> Action | None:
    """«Abre los ajustes de wifi» → acción wifi_settings."""
    if not has_any(norm, OPEN_VERBS):
        return None
    for action in ACTIONS:
        if has_any(norm, action.keywords):
            return action
    return None


def detect_cannot(norm: str) -> bool:
    return has_any(norm, CANNOT_VERBS)


def proposal(action_id: str) -> ActionProposal:
    action = ACTIONS_BY_ID[action_id]
    short = action.name.removeprefix("los ").removeprefix("las ").removeprefix("la ")
    return ActionProposal(action_id, f"Sí, abrir {short}")


# --- Abrir cualquier app instalada ------------------------------------------
# Verbos que piden abrir algo (más estrictos que OPEN_VERBS para no confundir
# «pon una alarma» con «abre la app Pon»).
APP_VERBS = ("abre", "abrir", "abreme", "abrirme", "abrela", "abrelo", "puedes abrir", "podrias abrir",
             "inicia", "ejecuta", "lanza", "entra a", "metete a", "llevame a",
             "quiero abrir", "me abres", "me abre")
# «No puedo entrar a Gmail» o «WhatsApp no abre» son problemas, no órdenes.
NOT_A_COMMAND = ("no puedo", "no me deja", "no abre", "no sirve", "no funciona", "no jala", "no entra",
                 "como abro", "como entro", "como se abre", "por que", "porque")
_FILLER = set(("a al el la los las de del mi mis tu la app aplicacion aplicaciones programa juego "
               "por favor porfa porfavor plis please ahora ya rapido nova oye hey que me puedes podrias "
               "quiero necesito entrar abrir abre abreme abrirme abrela abrelo inicia iniciar ejecuta lanza "
               "entra metete llevame abres en un una").split())
# Cómo le dice la gente a algunas apps → nombre que aparece en el teléfono.
APP_ALIASES = {
    "face": "facebook", "feis": "facebook", "fb": "facebook", "insta": "instagram", "ig": "instagram",
    "yt": "youtube", "you tube": "youtube", "whats": "whatsapp", "wasap": "whatsapp", "guasap": "whatsapp",
    "wsp": "whatsapp", "tik tok": "tiktok", "tiktok": "tiktok", "mensajes": "mensajes", "sms": "mensajes",
    "maps": "maps", "mapas": "maps", "google maps": "maps", "correo": "gmail", "mail": "gmail",
    "play store": "play store", "tienda": "play store", "playstore": "play store", "calculadora": "calculadora",
    "calendario": "calendario", "reloj": "reloj", "galeria": "galeria", "fotos": "fotos", "spoti": "spotify",
    "netflis": "netflix", "telegram": "telegram", "uber": "uber", "didi": "didi", "mercado libre": "mercado libre",
    "x": "x", "twitter": "x", "chrome": "chrome", "navegador": "chrome", "contactos": "contactos",
    "telefono": "telefono", "marcador": "telefono", "notas": "notas",
}

AppList = list[tuple[str, str]]  # [(nombre visible, paquete)]
AppResolver = Callable[[], AppList]


def extract_app_name(norm: str) -> str:
    """«oye abre spotify por favor» → «spotify». Vacío si no pide abrir una app."""
    if not has_any(norm, APP_VERBS) or has_any(norm, NOT_A_COMMAND):
        return ""
    words = norm.split()
    # Lo que viene después del último verbo de abrir.
    cut = 0
    for i, w in enumerate(words):
        if w in ("abre", "abrir", "abreme", "abrirme", "abrela", "abrelo", "inicia", "iniciar", "ejecuta",
                 "lanza", "entra", "entrar", "metete", "llevame", "abres", "abre"):
            cut = i + 1
    rest = [w for w in words[cut:] if w not in _FILLER]
    name = " ".join(rest).strip()
    return APP_ALIASES.get(name, name)


def find_apps(name: str, apps: AppList) -> AppList:
    """Busca la app por su nombre visible. Devuelve las mejores coincidencias (máx. 3)."""
    target = normalize(name)
    if not target:
        return []
    scored: list[tuple[float, str, str]] = []
    for label, package in apps:
        lab = normalize(label)
        if not lab:
            continue
        if lab == target:
            score = 1.0
        elif lab.startswith(target + " ") or target in lab.split():
            score = 0.9
        elif target in lab or lab in target and len(lab) >= 4:
            score = 0.8
        elif target.replace(" ", "") in package.lower():
            score = 0.75
        else:
            score = difflib.SequenceMatcher(None, target, lab).ratio()
            if score < 0.72:
                continue
            score *= 0.9
        scored.append((score, label, package))
    scored.sort(key=lambda x: (-x[0], len(x[1])))
    if not scored:
        return []
    best = scored[0][0]
    return [(lab, pkg) for sc, lab, pkg in scored if best - sc < 0.05][:3]


def app_proposal(label: str, package: str) -> ActionProposal:
    return ActionProposal(f"app:{package}", f"Sí, abrir {label}")


def store_proposal(name: str) -> ActionProposal:
    return ActionProposal(f"store:{name}", "Sí, buscar en Play Store")


def display_name(action_id: str, label: str = "") -> str:
    """Nombre para decir «Listo, abrí …» con honestidad."""
    if action_id in ACTIONS_BY_ID:
        return ACTIONS_BY_ID[action_id].name
    if action_id.startswith("store:"):
        return f"la Play Store con la búsqueda «{action_id[6:]}»"
    return label.removeprefix("Sí, abrir ").strip() or "la app"
