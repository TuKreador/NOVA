"""Ejecuta las acciones confirmadas por el usuario (abrir ajustes o apps)."""

from __future__ import annotations

from jnius import JavaException, autoclass

from ..core.actions import ACTIONS_BY_ID

Intent = autoclass("android.content.Intent")
FLAG_ACTIVITY_NEW_TASK = 0x10000000


def run_action(context, action_id: str) -> bool:
    """Devuelve True solo si Android abrió la pantalla de verdad."""
    action = ACTIONS_BY_ID.get(action_id)
    if action is None:
        return False
    try:
        if action.package:
            intent = context.getPackageManager().getLaunchIntentForPackage(action.package)
            if intent is None:  # la app no está instalada
                return False
        else:
            intent = Intent(action.intent_action)
        intent.addFlags(FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        return True
    except JavaException:
        return False
