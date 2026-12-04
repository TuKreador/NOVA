"""jnius simulado para probar la burbuja y la voz sin Android.

Cada «constructor» devuelve un objeto nuevo (como Java) y System.identityHashCode
devuelve la identidad de Python, para que NOVA pueda verificar que las vistas son distintas.
"""
from unittest.mock import MagicMock


class JavaException(Exception):
    pass


class PythonJavaClass:
    def __init__(self, *a, **k):
        pass


def java_method(sig):
    return lambda f: f


_cache = {}


def autoclass(name):
    if name not in _cache:
        cls = MagicMock(name=name)
        cls.side_effect = lambda *a, **k: MagicMock(name=f"{name}()")
        if name == "java.lang.System":
            cls.identityHashCode.side_effect = id
        _cache[name] = cls
    return _cache[name]


def cast(name, obj):
    return obj
