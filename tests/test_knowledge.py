"""La base de conocimiento debe llevar cada pregunta al tema correcto."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova.core.assistant import Assistant
from nova.core.conversation import Conversation
from nova.core.engine import HybridEngine, KB_TAG
from nova.core.kb_android import ENTRIES, KB
from nova.core.knowledge import SYNONYMS
from nova.core.preferences import Preferences
from nova.core.storage import Storage

cases = {
 "¿Cómo puedo enviar una fotografía por WhatsApp?":"whatsapp_foto",
 "como le mando fotos por wasap a mi hija":"whatsapp_foto",
 "quiero hacer una videollamada":"whatsapp_videollamada",
 "como mando un audio por whatsapp":"whatsapp_notavoz",
 "como envio mi ubicacion por whats":"whatsapp_ubicacion",
 "como respaldo mis chats de whatsapp":"whatsapp_copia",
 "mi celular no se conecta al wifi":"wifi",
 "no tengo internet en el wi-fi":"wifi",
 "no me funcionan los datos moviles":"datos",
 "como quito el modo avion":"avion",
 "como conecto mis audifonos bluetooth":"bluetooth",
 "quiero conectar mi bocina":"bluetooth",
 "como comparto internet a mi computadora":"hotspot",
 "quiero la letra mas grande":"letra",
 "las letras se ven muy chiquitas":"letra",
 "como le bajo el brillo a la pantalla":"brillo",
 "como pongo el modo oscuro":"oscuro",
 "la pantalla no gira":"rotar",
 "la pantalla se apaga muy rapido":"pantalla_apaga",
 "como subo el volumen":"volumen",
 "como pongo el celular en vibrar":"silencio",
 "como activo no molestar":"nomolestar",
 "quiero cambiar el tono de llamada":"tono",
 "la bateria se acaba muy rapido":"bateria_dura",
 "mi telefono no carga":"no_carga",
 "mi celular esta muy lento":"lento",
 "el telefono se calienta mucho":"caliente",
 "la pantalla se congelo":"congelado",
 "como reinicio el celular":"reiniciar",
 "whatsapp se cierra solo":"app_falla",
 "tengo la memoria llena":"espacio",
 "como tomo una captura de pantalla":"captura",
 "como instalo una aplicacion":"instalar_app",
 "como borro una app":"desinstalar_app",
 "como actualizo las aplicaciones":"actualizar_apps",
 "como actualizo el sistema android":"actualizar_sistema",
 "como le quito el permiso de ubicacion a una app":"permisos_app",
 "quiero quitar las notificaciones de facebook app":"notificaciones_app",
 "como cambio mi pin":"bloqueo_pantalla",
 "quiero desbloquear con mi huella":"huella",
 "perdi mi celular":"perdido",
 "me llego un mensaje que dice que gane un premio":"estafa",
 "me pidieron un codigo por whatsapp":"estafa",
 "como hago una copia de seguridad del telefono":"copia_google",
 "olvide la contraseña de mi gmail":"cuenta_google",
 "como formateo el celular":"restablecer",
 "como hago una llamada":"llamar",
 "como contesto una llamada":"contestar",
 "como guardo un contacto nuevo":"contacto_nuevo",
 "como bloqueo un numero que me molesta":"bloquear_numero",
 "como mando un mensaje de texto":"sms",
 "como me tomo una selfie con la camara":"camara",
 "borre una foto sin querer":"borrar_foto",
 "como comparto un video":"compartir_foto",
 "como prendo la linterna":"linterna",
 "como pongo una alarma":"alarma",
 "como copio y pego":"copiar_pegar",
 "quiero escribir hablando":"dictar",
 "como llego a un lugar con google maps":"mapa",
 "como busco algo en internet":"buscar_internet",
 "quiero ver mi celular en la tele":"tele",
 "mi telefono esta en ingles":"idioma",
 "la hora esta mal":"hora",
 "como activo talkback":"accesibilidad",
 "no veo bien las notificaciones":"notificaciones",
 "me salio que la app no responde":"aviso_no_responde",
 "una app me pide permiso para la camara que significa":"aviso_permiso",
 "me aparece una pagina que dice que tengo virus":"aviso_virus",
 "me salio un aviso de actualizacion del sistema":"aviso_actualizacion",
}


@pytest.mark.parametrize("question,expected", list(cases.items()))
def test_routing(question, expected):
    match = KB.find(question)
    assert match.entry is not None and match.entry.entry_id == expected


def test_every_topic_uses_known_concepts_and_has_steps():
    for e in ENTRIES:
        assert e.steps and e.intro and e.done
        for group in e.must:
            assert set(group) <= set(SYNONYMS), e.entry_id
        assert set(e.extra) <= set(SYNONYMS), e.entry_id


def test_every_topic_is_reachable_by_its_title():
    unreachable = [e.entry_id for e in ENTRIES
                   if not (KB.find(e.title).entry is e or e in KB.find(e.title).options)]
    assert unreachable == []


@pytest.fixture
def nova(tmp_path):
    return Assistant(Storage(tmp_path / "t.db"))


def test_vague_question_asks_for_details(nova):
    r = nova.ask("tengo un problema con mi celular")
    assert "¿Es alguno de estos?" in r.text
    r = nova.ask("2")
    assert "no carga" in r.text.lower() or "Paso 1" in r.text


def test_samsung_menus(tmp_path):
    a = Assistant(Storage(tmp_path / "s.db"), brand="samsung")
    a.ask("como conecto mis audifonos bluetooth")
    r = a.ask("listo")
    assert "Conexiones > Bluetooth" in r.text


def test_change_topic_in_the_middle_of_a_guide(nova):
    nova.ask("como envio fotos por whatsapp")
    r = nova.ask("ya, oye y como mando un audio por whatsapp")
    assert "audio" in r.text


def test_ai_tag_routes_to_exact_kb_steps(tmp_path):
    class FakeRemote:
        def respond(self, conversation, prefs):
            from nova.core.conversation import Reply
            return Reply("[KB:linterna] Claro", "explicación")

    engine = HybridEngine(remote=FakeRemote())
    conv = Conversation()
    conv.add_user("está muy oscuro y no veo nada, ayúdame a alumbrar")
    reply = engine.respond(conv, Preferences())
    assert "linterna" in reply.text and "Paso 1" in reply.text
    assert KB_TAG.match("[KB:wifi] x").group(1) == "wifi"
