"""Acciones reales que NOVA puede ejecutar en el teléfono, siempre con confirmación.

Solo se usan APIs públicas de Android (Intents). El núcleo propone la acción;
la capa de Android la ejecuta y NOVA dice si funcionó o no. Nunca se afirma
haber hecho algo que no se hizo.
"""

from __future__ import annotations

from dataclasses import dataclass

from .conversation import ActionProposal
from .text import has_any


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
