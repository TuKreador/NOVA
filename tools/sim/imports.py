import sys, types, importlib.abc, importlib.machinery
class Dummy:
    def __init__(self, *a, **k): pass
    def __getattr__(self, n): return Dummy()
    def __call__(self, *a, **k): return Dummy()
    def __iter__(self): return iter(())
def make_cls(name): return type(name, (Dummy,), {})
class StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith('__'): raise AttributeError(name)
        if name.endswith('Property'): return lambda *a, **k: (a[0] if a else None)
        if name[:1].isupper(): 
            c = make_cls(name); setattr(self, name, c); return c
        return lambda *a, **k: Dummy()
class Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    roots = ('kivy', 'jnius', 'android')
    def find_spec(self, fullname, path, target=None):
        if fullname.split('.')[0] in self.roots:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
    def create_module(self, spec): 
        m = StubModule(spec.name); m.__path__ = []; return m
    def exec_module(self, module): pass
sys.meta_path.insert(0, Finder())
sys.path.insert(0, '.')
import kivy.utils; kivy.utils.platform = 'linux'
mods = ['nova.android_bridge','nova.ui.theme','nova.ui.orb','nova.ui.widgets','nova.ui.app_voice','nova.ui.screens',
        'nova.overlay.jni','nova.overlay.bubble','nova.overlay.chat_window','nova.droid.voice','nova.droid.device']
for m in mods:
    importlib.import_module(m); print('ok', m)
import runpy
g = runpy.run_path('main.py', run_name='not_main'); print('ok main.py ->', 'NovaApp' in g)
