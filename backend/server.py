"""Backend de NOVA (Python 3.14, solo biblioteca estándar).

Protege la clave de la IA: la app nunca la tiene. Expone:
  GET  /health → {"ok": true, "provider": "..."}
  POST /chat   → recibe {"messages": [...], "preferences": {...}}
                 devuelve {"text": "...", "kind": "..."}

Uso:
  NOVA_PROVIDER=demo python -m backend.server --port 8765
Variables opcionales:
  NOVA_APP_TOKEN   si se define, la app debe enviar «Authorization: Bearer <token>»
  NOVA_RATE_LIMIT  preguntas por minuto por cliente (20 por defecto)
"""

from __future__ import annotations

import argparse
import json
import re
import os
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .prompt import build_system_prompt, split_kind
from .providers import Provider, get_provider

MAX_BODY = 64 * 1024
MAX_MESSAGES = 40
MAX_CHARS = 4000
PROVIDER_TIMEOUT = 30.0


class RateLimiter:
    """Ventana deslizante de 60 s por cliente."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[client]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            return True


class ValidationError(ValueError):
    pass


def validate(payload: object) -> tuple[list[dict[str, str]], dict, list[dict]]:
    if not isinstance(payload, dict):
        raise ValidationError("Se esperaba un objeto JSON")
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValidationError("Faltan los mensajes")
    clean = []
    for m in messages[-MAX_MESSAGES:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            raise ValidationError("Mensaje inválido")
        content = str(m.get("content", ""))[:MAX_CHARS].strip()
        if content:
            clean.append({"role": m["role"], "content": content})
    if not clean or clean[-1]["role"] != "user":
        raise ValidationError("El último mensaje debe ser del usuario")
    prefs = payload.get("preferences") or {}
    if not isinstance(prefs, dict):
        raise ValidationError("Preferencias inválidas")
    topics = []
    for t in (payload.get("topics") or [])[:200]:
        if isinstance(t, dict) and re.fullmatch(r"[a-z0-9_]{1,40}", str(t.get("id", ""))):
            topics.append({"id": t["id"], "titulo": str(t.get("titulo", ""))[:120]})
    return clean, prefs, topics


class NovaService:
    """Lógica del backend, separada de HTTP para poder probarla."""

    def __init__(self, provider: Provider, token: str = "", per_minute: int = 20) -> None:
        self.provider = provider
        self.token = token
        self.limiter = RateLimiter(per_minute)
        self.pool = ThreadPoolExecutor(max_workers=8)

    def chat(self, payload: object) -> dict:
        messages, prefs, topics = validate(payload)
        system = build_system_prompt(prefs, topics)
        future = self.pool.submit(self.provider.complete, system, messages)
        try:
            raw = future.result(timeout=PROVIDER_TIMEOUT)
        except FutureTimeout:
            return {"text": "La respuesta está tardando demasiado. Inténtalo de nuevo en un momento.", "kind": "error"}
        text, kind = split_kind(raw)
        return {"text": text, "kind": kind}


def make_handler(service: NovaService):
    class Handler(BaseHTTPRequestHandler):
        server_version = "NOVA/0.2"

        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(HTTPStatus.OK, {"ok": True, "provider": service.provider.name})
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "no encontrado"})

        def do_POST(self) -> None:
            if self.path != "/chat":
                self._send(HTTPStatus.NOT_FOUND, {"error": "no encontrado"})
                return
            auth = self.headers.get("Authorization", "")
            if service.token and auth != f"Bearer {service.token}":
                self._send(HTTPStatus.UNAUTHORIZED, {"error": "no autorizado"})
                return
            client = auth or self.client_address[0]
            if not service.limiter.allow(client):
                self._send(HTTPStatus.TOO_MANY_REQUESTS, {"error": "demasiadas solicitudes"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "tamaño inválido"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                self._send(HTTPStatus.OK, service.chat(payload))
            except (json.JSONDecodeError, UnicodeDecodeError, ValidationError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc) or "JSON inválido"})
            except Exception as exc:  # error del proveedor: no se filtran detalles a la app
                print(f"[NOVA] Error del proveedor de IA: {type(exc).__name__}")
                self._send(HTTPStatus.BAD_GATEWAY, {"error": "el proveedor de IA falló"})

        def log_message(self, fmt: str, *args) -> None:
            # Registro mínimo: nunca se escribe el contenido de las conversaciones.
            print(f"[NOVA] {self.address_string()} {fmt % args}")

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Backend de NOVA")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    service = NovaService(
        get_provider(os.environ.get("NOVA_PROVIDER", "demo")),
        token=os.environ.get("NOVA_APP_TOKEN", ""),
        per_minute=int(os.environ.get("NOVA_RATE_LIMIT", "20")),
    )
    server = ThreadingHTTPServer((args.host, args.port), make_handler(service))
    print(f"NOVA backend en http://{args.host}:{args.port} (proveedor: {service.provider.name})")
    server.serve_forever()


if __name__ == "__main__":
    main()
