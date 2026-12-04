"""Abrir cualquier app instalada, siempre pidiendo permiso."""

from nova.core.assistant import Assistant
from nova.core.conversation import ReplyKind
from nova.core.storage import Storage

APPS = [("Spotify", "com.spotify.music"), ("YouTube", "com.google.android.youtube"),
        ("YouTube Music", "com.google.android.apps.youtube.music"), ("Facebook", "com.facebook.katana"),
        ("Mercado Libre", "com.mercadolibre"), ("Cámara", "com.android.camera2")]


def make(tmp_path):
    return Assistant(Storage(tmp_path / "d.db"), app_resolver=lambda: APPS)


def test_open_spotify_asks_then_opens(tmp_path):
    a = make(tmp_path)
    r = a.ask("abre spotify")
    assert r.kind is ReplyKind.ACTION and "Spotify" in r.text and "¿Quieres" in r.text
    assert r.action.action_id == "app:com.spotify.music"
    r2 = a.ask("sí")
    assert r2.execute is not None and r2.execute.action_id == "app:com.spotify.music"
    assert "abrí Spotify" in a.action_result("app:com.spotify.music", True, "Sí, abrir Spotify").text


def test_variants(tmp_path):
    a = make(tmp_path)
    assert a.ask("oye puedes abrir el face por favor").action.action_id == "app:com.facebook.katana"
    a.reset()
    assert a.ask("ábreme youtube").action.action_id == "app:com.google.android.youtube"
    a.reset()
    assert a.ask("abre mercado libre").action.action_id == "app:com.mercadolibre"


def test_not_installed_offers_play_store(tmp_path):
    a = make(tmp_path)
    r = a.ask("abre tiktok")
    assert "No encontré" in r.text and r.action.action_id == "store:tiktok"


def test_decline(tmp_path):
    a = make(tmp_path)
    a.ask("abre spotify")
    assert "no lo abro" in a.ask("no").text.lower()


def test_settings_actions_still_work(tmp_path):
    a = make(tmp_path)
    assert a.ask("abre los ajustes de wifi").action.action_id == "wifi_settings"
    a.reset()
    assert a.ask("abre la cámara").action.action_id == "camera"


def test_feature_not_app_goes_to_guide(tmp_path):
    a = make(tmp_path)
    assert "linterna" in a.ask("abre la linterna").text.lower()
    a.reset()
    assert "Google" in a.ask("olvidé mi contraseña y no puedo entrar a gmail").text


def test_open_during_guide(tmp_path):
    a = Assistant(Storage(tmp_path / "d.db"), app_resolver=lambda: APPS + [("Chrome", "com.android.chrome")])
    a.ask("como prendo la linterna")
    r = a.ask("abre chrome")
    assert r.action is not None and r.action.action_id == "app:com.android.chrome"
