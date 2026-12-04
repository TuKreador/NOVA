import sys; sys.path.insert(0, "tools/sim"); sys.path.insert(0, ".")
from unittest.mock import MagicMock
import nova.overlay.jni as jni
jni.on_ui = lambda fn, delay_ms=0: fn()
import nova.overlay.chat_window as cw; cw.on_ui = jni.on_ui
from nova.overlay.bubble import Bubble, BubbleState
from nova.overlay.chat_window import ChatWindow
from nova.core.conversation import ReplyKind
ctx = MagicMock(); m = ctx.getResources().getDisplayMetrics(); m.density=2.75; m.widthPixels=1080; m.heightPixels=2400
wm = MagicMock()
taps=[]; moves=[]
b = Bubble(ctx, wm, on_tap=lambda: taps.append(1), on_moved=lambda x,y: moves.append((x,y)), start_xy=(-1,320))
b.show()
for s in BubbleState: b.set_state(s)
def ev(action,x,y):
    e=MagicMock(); e.getActionMasked.return_value=action; e.getRawX.return_value=x; e.getRawY.return_value=y; return e
b._on_touch(ev(0,100,100)); b._on_touch(ev(1,101,101))
b._on_touch(ev(0,100,100)); b._on_touch(ev(2,400,600)); b._on_touch(ev(1,400,600))
print("taps",taps,"moves",moves, "x", b.params.x)
sent=[]
c = ChatWindow(ctx, wm, on_send=sent.append, on_minimize=lambda:None, on_close=lambda:None, on_mic=lambda:None)
c.input.getText().toString.return_value = "  hola  "
c.show(); c._submit(); c.add_message("err", False, ReplyKind.ERROR); c.toggle_expand(); c.show_help(); c.clear(); c.hide()
print("sent", sent, "visible", c.visible)
