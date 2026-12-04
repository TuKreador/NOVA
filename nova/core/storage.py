"""Almacenamiento local de NOVA con SQLite (biblioteca estándar).

La app principal y el servicio de la burbuja corren en procesos distintos,
pero comparten este archivo de base de datos dentro del directorio privado
de la app. SQLite admite ese acceso concurrente con el modo WAL.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_log (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '',
    at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS tutorial_progress (
    step       INTEGER PRIMARY KEY,
    completed  INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

DEFAULTS: dict[str, Any] = {
    "first_launch": True,
    "tutorial_state": "pending",  # pending | in_progress | skipped | completed
    "launch_count": 0,
    "tips_seen": [],
    "topics_viewed": [],
    "bubble_enabled": False,
    "bubble_mode": "text",  # "voice" si la burbuja puede usar el micrófono
    "mic_asked": False,
    "bubble_x": -1,  # -1 = posición inicial automática
    "bubble_y": 320,
    "backend_url": "",  # vacío = sin IA (solo guías locales)
    "backend_token": "",
    # Preferencias (ver preferences.py)
    "user_name": "",
    "explanation_level": "normal",
    "step_by_step": True,
    "voice_replies": False,
    "speech_rate": 1.0,
    "memory_enabled": True,
    "accent": "azul",
}


def default_data_dir() -> Path:
    """Directorio privado de la app.

    python-for-android define ANDROID_PRIVATE tanto en la app como en los
    servicios; en escritorio se usa una carpeta local para desarrollo.
    """
    private = os.environ.get("ANDROID_PRIVATE")
    if private:
        return Path(private)
    path = Path.home() / ".nova-dev"
    path.mkdir(parents=True, exist_ok=True)
    return path


class Storage:
    """Ajustes clave-valor y progreso del tutorial."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else default_data_dir() / "nova.db"
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=5)

    # --- ajustes -----------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        if default is None:
            default = DEFAULTS.get(key)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return default

    def set(self, key: str, value: Any) -> None:
        payload = json.dumps(value, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, payload),
            )

    # --- historial de chat compartido (app y burbuja) -----------------------
    def append_chat(self, role: str, text: str, kind: str = "") -> None:
        with self._lock, self._connect() as conn:
            conn.execute("INSERT INTO chat_log(role, text, kind) VALUES(?, ?, ?)", (role, text, kind))
            # Solo se conservan los últimos 200 mensajes.
            conn.execute("DELETE FROM chat_log WHERE id <= (SELECT MAX(id) FROM chat_log) - 200")

    def chat_history(self, limit: int = 60) -> list[tuple[str, str, str]]:
        """Últimos mensajes (más antiguos primero): (rol, texto, tipo)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT role, text, kind FROM chat_log ORDER BY id DESC LIMIT ?",
                                (limit,)).fetchall()
        return [tuple(r) for r in reversed(rows)]

    def chat_revision(self) -> tuple[int, int]:
        """Cambia cada vez que se agrega o se borra un mensaje (para refrescar la otra vista)."""
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0), COUNT(*) FROM chat_log").fetchone()
        return int(row[0]), int(row[1])

    def clear_chat(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM chat_log")

    # --- tutorial ----------------------------------------------------------
    def mark_step(self, step: int, completed: bool = True) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO tutorial_progress(step, completed) VALUES(?, ?) "
                "ON CONFLICT(step) DO UPDATE SET completed = excluded.completed, "
                "updated_at = datetime('now')",
                (step, int(completed)),
            )

    def completed_steps(self) -> list[int]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT step FROM tutorial_progress WHERE completed = 1 ORDER BY step"
            ).fetchall()
        return [r[0] for r in rows]
