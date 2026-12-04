"""Lo que no tiene que ver con el teléfono: «eso no me corresponde»."""

import pytest

from nova.core.assistant import Assistant
from nova.core.storage import Storage

OFF = ["cuál es la capital de Francia", "dame una receta de pastel", "quién ganó el partido de ayer",
       "cuéntame un chiste", "hazme la tarea de matemáticas", "por quién debo votar",
       "qué medicina tomo para la gripa", "en qué invierto mi dinero", "cuánto es 25 por 4"]
ON = [("como mando una foto por whats", "Paso 1"), ("mi celular está lento", "Paso 1"),
      ("cómo cambio el fondo de pantalla", "fondo"), ("cómo cambio el ícono de la batería", "no quiero inventarte"), ("quién eres", "Soy NOVA"),
      ("hola", "Hola")]


@pytest.mark.parametrize("q", OFF)
def test_off_topic(tmp_path, q):
    a = Assistant(Storage(tmp_path / "d.db"))
    assert "no me corresponde" in a.ask(q).text


@pytest.mark.parametrize("q,expect", ON)
def test_on_topic(tmp_path, q, expect):
    a = Assistant(Storage(tmp_path / "d.db"))
    r = a.ask(q).text
    assert "no me corresponde" not in r and expect in r
