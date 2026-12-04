"""Orquesta un turno de conversación. Lo usan la app y la burbuja."""

from __future__ import annotations

from dataclasses import asdict

from . import actions, privacy
from .conversation import Conversation, Reply, ReplyKind
from .engine import HybridEngine, build_engine
from .preferences import Preferences
from .storage import Storage


class Assistant:
    def __init__(self, storage: Storage, engine: HybridEngine | None = None, brand: str = "") -> None:
        self.storage = storage
        self.brand = brand  # marca del teléfono (p. ej. «samsung») para usar sus menús
        self.prefs = Preferences.load(storage)
        self._custom_engine = engine is not None
        self._backend = (storage.get("backend_url") or "", storage.get("backend_token") or "")
        self.engine = engine or build_engine(*self._backend, brand=brand)
        self.conversation = Conversation()
        self.session_overrides: dict = {}  # cambios no guardados (memoria apagada)

    def reload_preferences(self) -> None:
        """La app y la burbuja corren en procesos distintos: se relee antes de cada turno."""
        self.prefs = Preferences.load(self.storage)
        backend = (self.storage.get("backend_url") or "", self.storage.get("backend_token") or "")
        if backend != self._backend and not self._custom_engine:
            # Se configuró (o cambió) el servidor de IA: se reconstruye el motor.
            self._backend = backend
            self.engine = build_engine(*backend, brand=self.brand)
        for key, value in self.session_overrides.items():
            setattr(self.prefs, key, value)

    def ask(self, text: str) -> Reply:
        """Procesa la pregunta. Bloquea: llamar fuera del hilo de la interfaz."""
        text = text.strip()
        if not text:
            return Reply("Escribe o di tu pregunta y te ayudo.", ReplyKind.EXPLANATION)
        self.reload_preferences()
        # Contraseñas, NIP, códigos o tarjetas nunca se guardan ni se envían a la IA.
        text, had_secret = privacy.redact(text)
        self.conversation.add_user(text)
        try:
            reply = self.engine.respond(self.conversation, self.prefs)
        except Exception:  # Nunca dejar caer la burbuja por un error del motor.
            reply = Reply("Algo salió mal de mi lado. ¿Lo intentamos otra vez?", ReplyKind.ERROR)
        if reply.changes:
            self._apply_changes(reply)
        if had_secret:
            reply.text = privacy.WARNING + ("\n\n" + reply.text if reply.text else "")
        if reply.kind is ReplyKind.ERROR:
            # Se retira la pregunta fallida para que el usuario pueda repetirla.
            self.conversation.messages.pop()
        elif reply.text:
            self.conversation.add_assistant(reply.text)
        return reply

    def _apply_changes(self, reply: Reply) -> None:
        if reply.changes.get("__reset__"):
            keep_memory = self.prefs.memory_enabled
            self.prefs = Preferences(memory_enabled=keep_memory)
            self.prefs.save(self.storage)
            self.session_overrides.clear()
            return
        for key, value in reply.changes.items():
            setattr(self.prefs, key, value)
        if self.prefs.memory_enabled:
            for key in reply.changes:
                self.storage.set(key, getattr(self.prefs, key))
            reply.text += "\nLo recordaré. Puedes cambiarlo en Configuración."
        else:
            self.session_overrides.update(reply.changes)
            reply.text += "\nLo haré durante esta conversación (la memoria está apagada)."

    def reset(self) -> None:
        """Termina la conversación actual («✕»)."""
        self.conversation.clear()
        local = getattr(self.engine, "local", None)
        if local is not None:
            local.reset()

    def cancel_pending_action(self) -> None:
        local = getattr(self.engine, "local", None)
        if local is not None:
            local.pending = None

    def action_result(self, action_id: str, ok: bool) -> Reply:
        """Mensaje honesto después de intentar una acción real."""
        name = actions.ACTIONS_BY_ID[action_id].name
        if ok:
            text = f"Listo, abrí {name}."
        else:
            text = f"No pude abrir {name} en este teléfono. Si quieres, te explico cómo llegar paso a paso."
        self.conversation.add_assistant(text)
        return Reply(text, ReplyKind.ACTION if ok else ReplyKind.CANNOT)

    def preferences_dict(self) -> dict:
        return asdict(self.prefs)
