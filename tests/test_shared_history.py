"""La app y la burbuja comparten la misma conversación."""

from nova.core.assistant import Assistant
from nova.core.storage import Storage


def test_bubble_sees_app_history_and_continues_guide(tmp_path):
    db = tmp_path / "nova.db"
    app = Assistant(Storage(db))
    bubble = Assistant(Storage(db))  # otro proceso, mismo archivo
    app.ask("como mando una foto por whats")
    bubble.sync()
    roles = [r for r, _t, _k in bubble.history()]
    assert roles == ["user", "assistant"]
    # La guía empezada en la app sigue en la burbuja.
    assert "Paso 2 de 4" in bubble.ask("listo").text
    app.sync()
    assert len(app.history()) == 4
    assert "Paso 3 de 4" in app.ask("listo").text


def test_close_clears_both(tmp_path):
    db = tmp_path / "nova.db"
    app, bubble = Assistant(Storage(db)), Assistant(Storage(db))
    app.ask("hola")
    bubble.reset()
    app.sync()
    assert app.history() == []


def test_practice_is_separate(tmp_path):
    db = tmp_path / "nova.db"
    app = Assistant(Storage(db))
    practice = Assistant(Storage(db), shared=False)
    practice.ask("hola")
    assert app.history() == []


def test_secrets_never_stored(tmp_path):
    db = tmp_path / "nova.db"
    app = Assistant(Storage(db))
    app.ask("mi nip es 4821")
    assert "4821" not in str(Storage(db).chat_history())
