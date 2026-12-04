"""Contexto de la conversación actual y formato de las respuestas."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

Role = Literal["user", "assistant"]


class ReplyKind(StrEnum):
    """Etiqueta de honestidad: qué hizo realmente NOVA con la petición."""

    EXPLANATION = "explicación"
    GUIDE = "guía paso a paso"
    ACTION = "acción"  # NOVA puede hacerlo, tras tu confirmación
    NEEDS_PERMISSION = "requiere permiso"
    CANNOT = "no puedo hacerlo"
    DEMO = "demostración"
    ERROR = "error"


@dataclass(slots=True, frozen=True)
class ActionProposal:
    """Acción real que NOVA puede ejecutar si el usuario la confirma."""

    action_id: str
    label: str  # texto del botón, p. ej. «Sí, abrir Wi-Fi»


@dataclass(slots=True)
class Message:
    role: Role
    text: str


@dataclass(slots=True)
class Reply:
    text: str
    kind: ReplyKind = ReplyKind.EXPLANATION
    action: ActionProposal | None = None  # botón «Sí, abrir…» que se muestra
    execute: ActionProposal | None = None  # el usuario confirmó: ejecutar ya
    changes: dict | None = None  # preferencias a guardar («háblame más despacio»)

    @property
    def speech(self) -> str:
        """Texto para leer en voz alta (sin viñetas ni símbolos)."""
        return self.text.replace("•", "").replace("«", "").replace("»", "")


@dataclass
class Conversation:
    """Historial de la sesión actual (no se guarda en disco)."""

    max_messages: int = 30
    messages: list[Message] = field(default_factory=list)

    def add_user(self, text: str) -> Message:
        return self._add(Message("user", text.strip()))

    def add_assistant(self, text: str) -> Message:
        return self._add(Message("assistant", text.strip()))

    def _add(self, msg: Message) -> Message:
        if not msg.text:
            raise ValueError("El mensaje está vacío")
        self.messages.append(msg)
        if len(self.messages) > self.max_messages:
            del self.messages[: len(self.messages) - self.max_messages]
        return msg

    @property
    def last_user_text(self) -> str:
        for m in reversed(self.messages):
            if m.role == "user":
                return m.text
        return ""

    def as_payload(self) -> list[dict[str, str]]:
        return [{"role": m.role, "content": m.text} for m in self.messages]

    def clear(self) -> None:
        self.messages.clear()
