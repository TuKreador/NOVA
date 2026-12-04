"""Preferencias del usuario y memoria transparente.

La memoria solo guarda preferencias que el usuario dijo en voz alta o eligió
en Configuración. Se ven y se borran desde «Privacidad y permisos».
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields

from .storage import Storage
from .text import has_any, normalize

LEVELS = ("sencillo", "normal", "detallado")


@dataclass
class Preferences:
    user_name: str = ""
    explanation_level: str = "normal"
    step_by_step: bool = True
    voice_replies: bool = False
    speech_rate: float = 1.0
    memory_enabled: bool = True
    accent: str = "azul"  # azul | violeta | aurora

    @classmethod
    def load(cls, storage: Storage) -> "Preferences":
        values = {}
        for f in fields(cls):
            value = storage.get(f.name)
            if value is not None:
                values[f.name] = value
        return cls(**values)

    def save(self, storage: Storage) -> None:
        for key, value in asdict(self).items():
            storage.set(key, value)

    def describe(self) -> list[str]:
        """Lo que NOVA recuerda, en palabras sencillas."""
        lines = []
        if self.user_name:
            lines.append(f"Te llamas {self.user_name}.")
        lines.append(f"Prefieres explicaciones con nivel «{self.explanation_level}».")
        lines.append("Te gusta ir paso a paso." if self.step_by_step else "Prefieres todas las instrucciones juntas.")
        lines.append("Te leo las respuestas en voz alta." if self.voice_replies else "Te respondo solo por escrito.")
        if self.speech_rate != 1.0:
            lines.append(f"Hablo a una velocidad de {self.speech_rate:.1f}.")
        return lines


_NAME = re.compile(r"\b(?:me llamo|mi nombre es|llamame)\s+([a-zñ]+)")


def detect_preference(norm: str, original: str, prefs: Preferences) -> tuple[dict, str] | None:
    """Detecta frases como «háblame más despacio». Devuelve (cambios, confirmación)."""
    if has_any(norm, ("mas despacio", "mas lento", "habla lento", "hablas muy rapido")):
        rate = round(max(0.6, prefs.speech_rate - 0.2), 1)
        return {"speech_rate": rate}, "De acuerdo, hablaré más despacio."
    if has_any(norm, ("mas rapido", "habla rapido", "hablas muy lento")):
        rate = round(min(1.6, prefs.speech_rate + 0.2), 1)
        return {"speech_rate": rate}, "De acuerdo, hablaré un poco más rápido."
    if has_any(norm, ("palabras mas sencillas", "palabras sencillas", "explicame mas facil", "mas sencillo siempre",
                      "explicaciones sencillas", "explicaciones mas sencillas")):
        return {"explanation_level": "sencillo"}, "Claro, usaré palabras más sencillas."
    if has_any(norm, ("mas detalle", "mas detallado", "explicaciones detalladas", "explicame con detalle")):
        return {"explanation_level": "detallado"}, "Claro, te daré más detalles."
    if has_any(norm, ("prefiero paso a paso", "siempre paso a paso", "guiame paso a paso")):
        return {"step_by_step": True}, "Perfecto, te guiaré paso a paso."
    if has_any(norm, ("dime todo de una vez", "todo de una vez siempre", "prefiero todo junto")):
        return {"step_by_step": False}, "Perfecto, te daré todas las instrucciones juntas."
    if has_any(norm, ("leeme las respuestas", "respondeme en voz", "respondeme hablando", "hablame en voz alta")):
        return {"voice_replies": True}, "Listo, te leeré mis respuestas en voz alta."
    if has_any(norm, ("no me hables", "sin voz", "ya no hables", "solo por escrito", "no leas")):
        return {"voice_replies": False}, "Listo, te responderé solo por escrito."
    m = _NAME.search(norm)
    if m and m.group(1) not in ("nova",):
        # Toma el nombre tal como lo escribió el usuario (con acentos y mayúscula).
        words = original.split()
        idx = next((i for i, w in enumerate(words) if normalize(w) == m.group(1)), None)
        name = words[idx].strip(",.!¡¿?") if idx is not None else m.group(1)
        name = name[:1].upper() + name[1:]
        return {"user_name": name}, f"¡Mucho gusto, {name}!"
    return None
