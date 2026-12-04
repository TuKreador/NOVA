import sys, os, tempfile; sys.path.insert(0, "tools/sim"); sys.path.insert(0, ".")
os.environ["ANDROID_PRIVATE"]=tempfile.mkdtemp()
from unittest.mock import MagicMock
import jnius
import nova.overlay.jni as jni
def now(fn, delay_ms=0):
    if delay_ms < 500:  # los temporizadores (voz, animaciones) no se simulan
        fn()
jni.on_ui = now
import nova.overlay.chat_window as cw; cw.on_ui = now
import nova.droid.voice as voice; voice.on_ui = lambda fn, delay_ms=0: None  # no dispara el límite de 20 s
svc = jnius.autoclass("org.kivy.android.PythonService").mService
m = svc.getResources().getDisplayMetrics(); m.density=2.75; m.widthPixels=1080; m.heightPixels=2400
svc.checkSelfPermission.return_value = 0
svc.getClass().getName.return_value = "org.nova.nova.ServiceBubblevoice"
jnius.autoclass("android.provider.Settings").canDrawOverlays.return_value = True
jnius.autoclass("android.os.Build").MANUFACTURER = "samsung"
AM = jnius.autoclass("android.media.AudioManager"); AM.MODE_IN_CALL=2; AM.MODE_IN_COMMUNICATION=3
audio = svc.getSystemService.return_value
import importlib.util
spec = importlib.util.spec_from_file_location("svc", "service/main.py"); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
mod.on_ui = now
c = mod.BubbleController(); c.start()
print("modo voz:", c.voice_mode, "| marca:", c.assistant.brand)
last = lambda: c.chat.messages.addView.call_args_list[-1]
def last_text():
    tv = c.chat.messages.addView.call_args_list[-1][0][0]
    return tv
# 1) micrófono libre
audio.getMode.return_value = 0; audio.getActiveRecordingConfigurations.return_value.size.return_value = 0
c._toggle_mic(); print("1) escuchando:", c.mic.listening); c.mic.cancel()
# 2) otra app usa el micrófono
audio.getActiveRecordingConfigurations.return_value.size.return_value = 1
c._toggle_mic(); print("2) escuchando:", c.mic.listening, "| burbuja:", c.bubble.state, "| toast:", mod.Toast.makeText.called)
# 3) llamada activa
audio.getMode.return_value = 2
print("3) motivo:", voice.mic_busy_reason(svc)[:40])
# 4) error de audio a mitad: vuelve a revisar
audio.getMode.return_value = 0
c.mic.listening=True; c.mic._listener.onError(3); print("4) tras error 3 -> burbuja:", c.bubble.state)
# 5) modo solo texto
c.voice_mode = False; audio.getActiveRecordingConfigurations.return_value.size.return_value = 0
c._toggle_mic(); print("5) escuchando en modo texto:", c.mic.listening)
# 6) guía con menús de Samsung
c.assistant.ask("como conecto mis audifonos bluetooth"); r = c.assistant.ask("listo"); print("6)", r.text.split("\n")[0][:70])
print("SMOKE3 OK")
# 7) arrastrar a la X para cerrar
b = c.bubble
def ev(a,x,y):
    e=MagicMock(); e.getActionMasked.return_value=a; e.getRawX.return_value=x; e.getRawY.return_value=y; return e
b.params.x, b.params.y = 800, 800
b._on_touch(ev(0, 900, 900))
tx, ty = b._close_center
b._on_touch(ev(2, 900 + (tx - (800 + b.halo_px/2)), 900 + (ty - (800 + b.halo_px/2))))
print("7) X visible al arrastrar:", b.close_shown)
b._on_touch(ev(1, 900 + (tx - (800 + b.halo_px/2)), 900 + (ty - (800 + b.halo_px/2))))
print("   burbuja apagada:", c.storage.get("bubble_enabled") is False, "| stopSelf:", c.service.stopSelf.called)
