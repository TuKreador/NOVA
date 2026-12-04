"""Proveedores de IA intercambiables.

Para conectar una IA real:
1. Crea una clase con el método `complete(system, messages) -> str`.
2. Regístrala en PROVIDERS.
3. Arranca el servidor con NOVA_PROVIDER=<nombre> y la clave en una variable
   de entorno del servidor (nunca en la app).

La app no cambia: siempre habla con este backend.
"""

from __future__ import annotations

from typing import Protocol


class Provider(Protocol):
    name: str

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        """Devuelve el texto de la respuesta (con su etiqueta [GUIA], etc.)."""
        ...


class DemoProvider:
    """Sin IA: confirma que la app y el servidor se comunican bien."""

    name = "demo"

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        last = messages[-1]["content"] if messages else ""
        return (
            "[NO_PUEDO] El servidor de NOVA funciona, pero todavía no tiene una inteligencia "
            f"artificial conectada. Recibí tu mensaje: «{last[:200]}»."
        )


PROVIDERS: dict[str, type] = {
    "demo": DemoProvider,
    # "mi_proveedor": MiProveedor,   ← aquí se agregará la IA elegida
}


def get_provider(name: str) -> Provider:
    try:
        return PROVIDERS[name]()
    except KeyError:
        raise SystemExit(f"Proveedor desconocido: {name!r}. Opciones: {', '.join(PROVIDERS)}") from None
