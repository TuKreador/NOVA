"""Pruebas del backend: lógica y una llamada HTTP real con el proveedor demo."""

import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.prompt import build_system_prompt, split_kind
from backend.providers import DemoProvider
from backend.server import NovaService, RateLimiter, ValidationError, make_handler, validate
from nova.core.conversation import Conversation, ReplyKind
from nova.core.engine import BackendEngine
from nova.core.preferences import Preferences


def test_prompt_includes_preferences_and_honesty():
    p = build_system_prompt({"user_name": "Rosa", "explanation_level": "sencillo", "step_by_step": False})
    assert "Rosa" in p and "muy sencillas" in p and "todos los pasos juntos" in p
    assert "Nunca digas que hiciste algo" in p


def test_split_kind():
    assert split_kind("[GUIA] Paso 1") == ("Paso 1", "guía paso a paso")
    assert split_kind("Hola") == ("Hola", "explicación")


def test_validate_rejects_bad_payloads():
    with pytest.raises(ValidationError):
        validate({"messages": []})
    with pytest.raises(ValidationError):
        validate({"messages": [{"role": "system", "content": "x"}]})
    msgs, prefs, topics = validate({"messages": [{"role": "user", "content": "a" * 9000}],
                                    "topics": [{"id": "wifi", "titulo": "Wi-Fi"}, {"id": "MAL id!"}]})
    assert len(msgs[0]["content"]) == 4000 and prefs == {} and topics == [{"id": "wifi", "titulo": "Wi-Fi"}]


def test_rate_limiter():
    rl = RateLimiter(2)
    assert rl.allow("a", 0) and rl.allow("a", 1) and not rl.allow("a", 2)
    assert rl.allow("a", 61.5)


def test_http_roundtrip_with_app_client():
    service = NovaService(DemoProvider(), token="secreto", per_minute=5)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        health = json.loads(urllib.request.urlopen(url + "/health").read())
        assert health == {"ok": True, "provider": "demo"}
        conv = Conversation()
        conv.add_user("¿Qué es un navegador?")
        reply = BackendEngine(url, token="secreto").respond(conv, Preferences())
        assert reply.kind is ReplyKind.CANNOT and "todavía no tiene" in reply.text
        bad = BackendEngine(url, token="otro").respond(conv, Preferences())
        assert bad.kind is ReplyKind.ERROR
    finally:
        server.shutdown()


def test_prompt_lists_kb_topics_and_routing_rule():
    p = build_system_prompt({}, [{"id": "wifi", "titulo": "Conectarse al Wi-Fi"}])
    assert "[KB:id]" in p and "- wifi: Conectarse al Wi-Fi" in p


def test_ai_routes_to_knowledge_base_end_to_end():
    """La IA solo señala el tema; los pasos vienen de la base de NOVA."""

    class RouterProvider:
        name = "router"

        def complete(self, system, messages):
            assert "- wifi:" in system  # la app mandó el índice de temas
            return "[KB:wifi]"

    service = NovaService(RouterProvider(), per_minute=5)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        from nova.core.engine import build_engine

        engine = build_engine(f"http://127.0.0.1:{server.server_address[1]}")
        conv = Conversation()
        conv.add_user("la cajita de las lucecitas no me da señal en la casa")
        reply = engine.respond(conv, Preferences())
        assert "Wi-Fi" in reply.text and "Paso 1 de 5" in reply.text
    finally:
        server.shutdown()
