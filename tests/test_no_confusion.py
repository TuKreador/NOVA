"""Regresión: NOVA no debe confundir un procedimiento con otro."""

import pytest

from nova.core.kb_android import KB

CASES = [
    # WhatsApp: cada cosa a su tema
    ("como mando una foto por whats", "whatsapp_foto"),
    ("como envio una foto por whatsapp", "whatsapp_foto"),
    ("cómo le paso una foto a mi hija por wasap", "whatsapp_foto"),
    ("quiero mandar un video por whatsapp", "whatsapp_foto"),
    ("como mando mi ubicacion por whatsapp", "whatsapp_ubicacion"),
    ("como comparto mi ubicación", "whatsapp_ubicacion"),
    ("como mando un audio por whats", "whatsapp_notavoz"),
    ("como envio una nota de voz", "whatsapp_notavoz"),
    ("como hago una videollamada", "whatsapp_videollamada"),
    ("como hago videollamada por whatsapp", "whatsapp_videollamada"),
    ("como respaldo mis chats de whatsapp", "whatsapp_copia"),
    ("whatsapp no abre", "app_falla"),
    ("como actualizo whatsapp", "actualizar_apps"),
    ("como desinstalo whatsapp", "desinstalar_app"),
    ("como instalo whatsapp", "instalar_app"),
    ("como quito las notificaciones de whatsapp", "notificaciones_app"),
    # Fotos fuera de WhatsApp
    ("como comparto una foto", "compartir_foto"),
    ("como borro una foto", "borrar_foto"),
    ("como recupero una foto borrada", "borrar_foto"),
    ("como tomo una foto", "camara"),
    ("como tomo una captura de pantalla", "captura"),
    ("como saco un pantallazo", "captura"),
    # Encender / apagar cosas
    ("como prendo la linterna", "linterna"),
    ("como enciendo la lampara", "linterna"),
    ("como apago la linterna", "linterna"),
    ("como reinicio el celular", "reiniciar"),
    ("como apago el telefono", "reiniciar"),
    ("como activo el modo avion", "avion"),
    ("como prendo el bluetooth", "bluetooth"),
    ("como activo el modo oscuro", "oscuro"),
    ("como prendo los datos", "datos"),
    ("como me conecto al wifi", "wifi"),
    ("como comparto internet", "hotspot"),
    ("como conecto mis audifonos", "bluetooth"),
    # Pantalla y sonido
    ("como hago la letra mas grande", "letra"),
    ("como subo el brillo", "brillo"),
    ("como subo el volumen", "volumen"),
    ("como pongo el cel en silencio", "silencio"),
    ("como cambio el tono de llamada", "tono"),
    ("como hago que la pantalla no gire", "rotar"),
    # Problemas
    ("mi celular esta muy lento", "lento"),
    ("mi telefono no carga", "no_carga"),
    ("la bateria se acaba muy rapido", "bateria_dura"),
    ("el cel se calienta mucho", "caliente"),
    ("la pantalla se congelo", "congelado"),
    ("no tengo espacio", "espacio"),
    ("memoria llena", "espacio"),
    # Seguridad y cuentas
    ("me robaron el celular", "perdido"),
    ("olvide la contraseña de mi gmail", "cuenta_google"),
    ("como cambio mi pin", "bloqueo_pantalla"),
    ("como pongo mi huella", "huella"),
    ("me llego un mensaje de que gané un premio", "estafa"),
    ("como bloqueo un numero", "bloquear_numero"),
    ("como formateo el telefono", "restablecer"),
    ("como hago una copia de seguridad", "copia_google"),
    # Llamadas, contactos, mensajes
    ("como hago una llamada", "llamar"),
    ("como guardo un contacto", "contacto_nuevo"),
    ("como mando un mensaje de texto", "sms"),
    ("como contesto una llamada", "contestar"),
    # Varios
    ("como pongo una alarma", "alarma"),
    ("como copio y pego", "copiar_pegar"),
    ("como llego a un lugar", "mapa"),
    ("como cambio el idioma", "idioma"),
    ("como arreglo la hora", "hora"),
    ("como veo el cel en la tele", "tele"),
    ("como escribo hablando", "dictar"),
]


@pytest.mark.parametrize("question,expected", CASES)
def test_topic(question, expected):
    m = KB.find(question)
    got = m.entry.entry_id if m.entry else [e.entry_id for e in m.options]
    assert got == expected, f"{question!r} → {got}"


@pytest.mark.parametrize("entry", KB.entries, ids=lambda e: e.entry_id)
def test_title_maps_to_itself(entry):
    assert KB.find(entry.title).entry is entry
    assert KB.find("como " + entry.title_lower).entry is entry


# --- La conversación anterior nunca secuestra una pregunta nueva -------------
from nova.core.assistant import Assistant  # noqa: E402
from nova.core.storage import Storage  # noqa: E402

FLOWS = [
    # tras opciones, una pregunta completa nueva
    (["como mando algo por whats"], "como mando una foto por whats", "fotografía"),
    # tras terminar una guía y contestar con «no, …»
    (["como mando mi ubicacion por whats", "listo", "listo", "listo"], "no, como mando una foto por whats",
     "fotografía"),
    # a mitad de una guía
    (["como mando mi ubicacion por whats", "listo"], "como mando una foto por whats", "fotografía"),
    # «para» como preposición no cancela
    (["como mando mi ubicacion por whats"], "como mando una foto para mi hija por whats", "fotografía"),
    # tras ofrecer abrir algo
    (["abre los ajustes de wifi"], "como prendo la linterna", "linterna"),
]


@pytest.mark.parametrize("before,question,expect", FLOWS)
def test_new_question_wins(tmp_path, before, question, expect):
    a = Assistant(Storage(str(tmp_path / "d.db")))
    for m in before:
        a.ask(m)
    assert expect in a.ask(question).text.lower()
