"""Orquesta un turno de conversación. Lo usan la app y la burbuja."""

from __future__ import annotations

from dataclasses import asdict

from . import actions, privacy
from .conversation import Conversation, Message, Reply, ReplyKind
from .engine import HybridEngine, build_engine
from .preferences import Preferences
from .storage import Storage


class Assistant:
    def __init__(self, storage: Storage, engine: HybridEngine | None = None, brand: str = "",
                 shared: bool = True, app_resolver: actions.AppResolver | None = None) -> None:
        self.app_resolver = app_resolver
        self.storage = storage
        # shared=True: la app y la burbuja comparten la MISMA conversación (se guarda
        # en la base de datos local). La práctica del tutorial usa shared=False.
        self.shared = shared
        self._seen_revision: tuple[int, int] | None = None
        self.brand = brand  # marca del teléfono (p. ej. «samsung») para usar sus menús
        self.prefs = Preferences.load(storage)
        self._custom_engine = engine is not None
        self._backend = (storage.get("backend_url") or "", storage.get("backend_token") or "")
        self.engine = engine or build_engine(*self._backend, brand=brand, app_resolver=app_resolver)
        self.conversation = Conversation()
        self.session_overrides: dict = {}  # cambios no guardados (memoria apagada)
        self.sync()

    # --- conversación compartida --------------------------------------------
    def history(self, limit: int = 60) -> list[tuple[str, str, str]]:
        """Mensajes para pintar en pantalla: (rol, texto, tipo)."""
        if not self.shared:
            return [(m.role, m.text, "") for m in self.conversation.messages]
        return self.storage.chat_history(limit)

    def revision(self) -> tuple[int, int]:
        return self.storage.chat_revision() if self.shared else (len(self.conversation.messages), 0)

    def sync(self) -> bool:
        """Trae lo que se habló en el otro proceso (app ↔ burbuja). True si cambió algo."""
        if not self.shared:
            return False
        rev = self.storage.chat_revision()
        if rev == self._seen_revision:
            return False
        self._seen_revision = rev
        self.conversation.clear()
        for role, text, _kind in self.storage.chat_history(self.conversation.max_messages):
            if role in ("user", "assistant") and text:
                self.conversation.messages.append(Message(role, text))
        local = getattr(self.engine, "local", None)
        if local is not None and hasattr(local, "import_state"):
            local.import_state(self.storage.get("engine_state", {}))
        return True

    def record(self, role: str, text: str, kind: str = "") -> None:
        """Guarda un mensaje en la conversación (y en la compartida)."""
        text = text.strip()
        if not text:
            return
        if role == "user":
            self.conversation.add_user(text)
        else:
            self.conversation.add_assistant(text)
        if self.shared:
            self.storage.append_chat(role, text, str(kind or ""))
            self._seen_revision = self.storage.chat_revision()

    def _save_state(self) -> None:
        local = getattr(self.engine, "local", None)
        if self.shared and local is not None and hasattr(local, "export_state"):
            self.storage.set("engine_state", local.export_state())

    def reload_preferences(self) -> None:
        """La app y la burbuja corren en procesos distintos: se relee antes de cada turno."""
        self.prefs = Preferences.load(self.storage)
        backend = (self.storage.get("backend_url") or "", self.storage.get("backend_token") or "")
        if backend != self._backend and not self._custom_engine:
            # Se configuró (o cambió) el servidor de IA: se reconstruye el motor.
            self._backend = backend
            self.engine = build_engine(*backend, brand=self.brand, app_resolver=self.app_resolver)
        for key, value in self.session_overrides.items():
            setattr(self.prefs, key, value)

    def ask(self, text: str) -> Reply:
        """Procesa la pregunta. Bloquea: llamar fuera del hilo de la interfaz."""
        text = text.strip()
        if not text:
            return Reply("Escribe o di tu pregunta y te ayudo.", ReplyKind.EXPLANATION)
        self.reload_preferences()
        self.sync()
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
        else:
            self.conversation.messages.pop()
            self.record("user", text)
            if reply.text:
                self.record("assistant", reply.text, reply.kind.value)
        self._save_state()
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
        if self.shared:
            self.storage.clear_chat()
            self.storage.set("engine_state", {})
            self._seen_revision = self.storage.chat_revision()

    def cancel_pending_action(self) -> None:
        local = getattr(self.engine, "local", None)
        if local is not None:
            local.pending = None
        self._save_state()

    def action_result(self, action_id: str, ok: bool, label: str = "") -> Reply:
        """Mensaje honesto después de intentar una acción real."""
        name = actions.display_name(action_id, label)
        if ok:
            text = f"Listo, abrí {name}."
        else:
            text = f"No pude abrir {name} en este teléfono. Si quieres, te explico cómo llegar paso a paso."
        self.record("assistant", text, (ReplyKind.ACTION if ok else ReplyKind.CANNOT).value)
        return Reply(text, ReplyKind.ACTION if ok else ReplyKind.CANNOT)

    def preferences_dict(self) -> dict:
        return asdict(self.prefs)
