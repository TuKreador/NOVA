import sys, os, tempfile; sys.path.insert(0, "tools/sim"); sys.path.insert(0, ".")
os.environ["ANDROID_PRIVATE"]=tempfile.mkdtemp()
import jnius
import nova.overlay.jni as jni
def now(fn, delay_ms=0):
    if delay_ms < 500:  # los temporizadores (voz, animaciones) no se simulan
        fn()
jni.on_ui = now
import nova.overlay.chat_window as cw; cw.on_ui = now
svc = jnius.autoclass("org.kivy.android.PythonService").mService
m = svc.getResources().getDisplayMetrics(); m.density=2.75; m.widthPixels=1080; m.heightPixels=2400
svc.checkSelfPermission.return_value = 0
jnius.autoclass("android.provider.Settings").canDrawOverlays.return_value = True
jnius.autoclass("android.speech.tts.TextToSpeech").SUCCESS = 0
import importlib.util
spec = importlib.util.spec_from_file_location("svc", "service/main.py"); svcmod = importlib.util.module_from_spec(spec); spec.loader.exec_module(svcmod)
svcmod.on_ui = now
c = svcmod.BubbleController(); assert c.start()
c.speaker._tts.setLanguage.return_value = 0; c.speaker._on_init(True)
def turn(q):
    c.chat.add_message(q, True)
    c._set_busy(); r = c.assistant.ask(q); c._show_reply(r); return r
r = turn("no me funciona el wifi"); print(r.kind, "|", r.text[:60])
r = turn("listo"); print(r.kind, r.action)
r = turn("si"); print("execute ->", r.execute, "| chat visible", c.chat.visible)
c._on_action_choice(r.execute, False)
c._toggle_mic(); print("listening", c.mic.listening)
c.mic._listener.onRmsChanged(5.0); c.mic._listener.onEndOfSpeech()
c._on_voice_result("hola"); print("queued", c.jobs.get_nowait())
c._on_voice_error("No escuché nada."); print("bubble state", c.bubble.state)
c.storage.set("voice_replies", True); r = turn("gracias"); print("spoke:", c.speaker._tts.speak.called)
print("stop button", c.chat.stop_voice_btn is not None); c._stop_speaking(); print("stopped", c.chat.stop_voice_btn is None)
# Historial compartido: lo que se habló en la app aparece al abrir la burbuja.
from nova.core.assistant import Assistant
app_side = Assistant(c.storage)
app_side.ask("como prendo la linterna")
c.chat.visible = False; c._on_bubble_tap(); print("history rows", len(c.assistant.history()))
# Abrir apps instaladas (lista simulada).
import nova.droid.device as dev
dev._apps_cache = (1e18, [("Spotify", "com.spotify.music")])
r = turn("abre spotify"); print("app action", r.action)
c._close_conversation(); print("messages", len(c.assistant.conversation.messages))
print("SMOKE OK")
