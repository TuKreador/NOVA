from unittest.mock import MagicMock
class JavaException(Exception): pass
class PythonJavaClass:
    def __init__(self, *a, **k): pass
def java_method(sig):
    return lambda f: f
_cache={}
def autoclass(name):
    if name not in _cache: _cache[name]=MagicMock(name=name)
    return _cache[name]
def cast(name, obj): return obj
