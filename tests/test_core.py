"""Pruebas de la lógica de NOVA. Corren en la computadora: `python -m pytest tests`."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova.core.assistant import Assistant
from nova.core.conversation import Conversation, Reply, ReplyKind
from nova.core.engine import BackendEngine, HybridEngine, build_engine
from nova.core.preferences import Preferences
from nova.core.storage import Storage
from nova.core.text import normalize
from nova.core.tutorial import STEPS, TutorialProgress, TutorialState, next_tip


@pytest.fixture
def storage(tmp_path):
    return Storage(tmp_path / "t.db")


@pytest.fixture
def nova(storage):
    return Assistant(storage)


def test_normalize():
    assert normalize("¿Cómo ENVÍO una foto?") == "como envio una foto"


def test_conversation_limit():
    conv = Conversation(max_messages=4)
    for i in range(6):
        conv.add_user(f"m{i}")
    assert [m.text for m in conv.messages] == ["m2", "m3", "m4", "m5"]


def test_whatsapp_guide_step_by_step_like_master_doc(nova):
    r = nova.ask("¿Cómo puedo enviar una fotografía por WhatsApp?")
    assert r.kind is ReplyKind.GUIDE and "Paso 1 de 4" in r.text
    r = nova.ask("Ya estoy ahí.")
    assert "Paso 2 de 4" in r.text and "clip" in r.text
    r = nova.ask("¿Cuál es?")
    assert "adjuntar" in r.text
    r = nova.ask("más sencillo")
    assert r.text.startswith("Más sencillo")
    r = nova.ask("repite")
    assert "Paso 2 de 4" in r.text
    nova.ask("listo")
    nova.ask("listo")
    r = nova.ask("listo")
    assert "¿Lo lograste?" in r.text
    assert "Excelente" in nova.ask("sí").text


def test_guide_all_at_once_and_cancel(nova):
    nova.ask("mi celular no se conecta al wifi")
    r = nova.ask("dime todo de una vez")
    assert "5." in r.text
    nova.ask("quiero hacer la letra más grande")
    assert "dejamos" in nova.ask("cancelar").text


def test_failed_guide_restarts(nova):
    nova.ask("como tomo una captura de pantalla")
    nova.ask("listo")
    nova.ask("listo")
    r = nova.ask("no pude")
    assert "empecemos otra vez" in r.text and "Paso 1" in r.text


def test_wifi_guide_offers_real_action_and_confirms(nova):
    nova.ask("no me funciona el wifi")
    r = nova.ask("listo")
    assert r.action is not None and r.action.action_id == "wifi_settings"
    r = nova.ask("sí")
    assert r.execute is not None and r.execute.action_id == "wifi_settings"
    assert nova.action_result("wifi_settings", True).text == "Listo, abrí los ajustes de Wi-Fi."
    assert "No pude" in nova.action_result("wifi_settings", False).text


def test_open_request_needs_confirmation(nova):
    r = nova.ask("Abre los ajustes de bluetooth")
    assert r.kind is ReplyKind.ACTION and r.execute is None
    assert "no lo abro" in nova.ask("no").text


def test_honesty_cannot_send_messages(nova):
    r = nova.ask("manda la foto por whatsapp a mi hija")
    assert r.text.startswith("Eso no puedo hacerlo por ti")
    assert nova.ask("llama a mi hermano").kind is ReplyKind.CANNOT


def test_no_ai_does_not_invent(nova):
    r = nova.ask("¿Quién ganó el mundial de 1986?")
    assert r.kind is ReplyKind.CANNOT and "no me corresponde" in r.text


def test_preferences_remembered(nova, storage):
    r = nova.ask("me llamo José")
    assert "José" in r.text and "Lo recordaré" in r.text
    assert storage.get("user_name") == "José"
    nova.ask("háblame más despacio")
    assert storage.get("speech_rate") == 0.8
    nova.ask("explícame con palabras más sencillas")
    assert storage.get("explanation_level") == "sencillo"
    r = nova.ask("¿qué recuerdas de mí?")
    assert "José" in r.text
    nova.ask("olvida todo")
    assert storage.get("user_name") == ""


def test_memory_off_keeps_change_only_in_session(nova, storage):
    storage.set("memory_enabled", False)
    r = nova.ask("me llamo Ana")
    assert "memoria está apagada" in r.text
    assert storage.get("user_name") == ""
    assert "Ana" in nova.ask("hola").text


def test_simple_level_used_in_guides(nova, storage):
    storage.set("explanation_level", "sencillo")
    r = nova.ask("como hago una videollamada")
    assert "toca el nombre de la persona" in r.text


def test_inside_guide_mas_despacio_is_not_speech_preference(nova, storage):
    nova.ask("como envio fotos por whatsapp")
    nova.ask("más sencillo")
    assert storage.get("speech_rate") == 1.0


def test_error_reply_removes_failed_question(storage):
    class Failing:
        def respond(self, conversation, prefs):
            return Reply("sin red", ReplyKind.ERROR)

    a = Assistant(storage, engine=Failing())
    a.ask("hola")
    assert a.conversation.messages == []


def test_engine_crash_does_not_propagate(storage):
    class Crashing:
        def respond(self, conversation, prefs):
            raise RuntimeError("boom")

    assert Assistant(storage, engine=Crashing()).ask("hola").kind is ReplyKind.ERROR


def test_backend_unreachable_returns_friendly_error():
    conv = Conversation()
    conv.add_user("hola")
    assert BackendEngine("http://127.0.0.1:9", timeout=1).respond(conv, Preferences()).kind is ReplyKind.ERROR


def test_build_engine():
    assert build_engine("").remote is None
    assert isinstance(build_engine("http://x").remote, BackendEngine)
    assert isinstance(build_engine(""), HybridEngine)


def test_tutorial_progress(storage):
    t = TutorialProgress(storage)
    assert t.should_show_on_launch()
    t.start()
    t.complete_step(1)
    t.complete_step(2)
    assert t.resume_index() == 2 and t.has_unfinished() and not t.should_show_on_launch()
    t.finish()
    assert t.state is TutorialState.COMPLETED and not t.has_unfinished()
    assert len(STEPS) == 7


def test_skip_does_not_force_tutorial(storage):
    t = TutorialProgress(storage)
    t.skip()
    assert not t.should_show_on_launch()


def test_tips_are_discrete(storage):
    first, second = next_tip(storage), next_tip(storage)
    assert first and second and first != second
    storage.set("launch_count", 20)
    assert next_tip(storage) is None


def test_secrets_are_hidden_and_never_stored(nova):
    r = nova.ask("mi contraseña es Perro1234 y no puedo entrar a gmail")
    assert r.text.startswith("Por tu seguridad")
    assert "Perro1234" not in str(nova.conversation.as_payload())
    assert "cuenta de Google" in r.text  # igual ayuda con lo que necesitaba
    r = nova.ask("mi tarjeta es 4111 1111 1111 1111")
    assert "4111" not in str(nova.conversation.as_payload())
    assert not nova.ask("mi contraseña es incorrecta").text.startswith("Por tu seguridad")
