"""Ejecuta las acciones confirmadas por el usuario (abrir ajustes o apps)."""

from __future__ import annotations

import time

from jnius import JavaException, autoclass

from ..core.actions import ACTIONS_BY_ID

Intent = autoclass("android.content.Intent")
Uri = autoclass("android.net.Uri")
FLAG_ACTIVITY_NEW_TASK = 0x10000000

_apps_cache: tuple[float, list[tuple[str, str]]] = (0.0, [])


def launcher_apps(context) -> list[tuple[str, str]]:
    """Apps que aparecen en el menú del teléfono: [(nombre visible, paquete)].

    Requiere <queries> con la intención MAIN/LAUNCHER en el manifiesto (Android 11+).
    Se guarda 60 s en memoria para responder rápido.
    """
    global _apps_cache
    now = time.monotonic()
    if _apps_cache[1] and now - _apps_cache[0] < 60:
        return _apps_cache[1]
    pm = context.getPackageManager()
    main = Intent(Intent.ACTION_MAIN)
    main.addCategory(Intent.CATEGORY_LAUNCHER)
    found: dict[str, str] = {}
    own = str(context.getPackageName())
    infos = pm.queryIntentActivities(main, 0)
    for i in range(infos.size()):
        info = infos.get(i)
        package = str(info.activityInfo.packageName)
        if package == own:
            continue
        raw = info.loadLabel(pm)  # pyjnius puede devolver str o CharSequence
        label = (raw if isinstance(raw, str) else str(raw.toString())).strip()
        if label and package not in found.values():
            found[label] = package
    apps = sorted(found.items())
    _apps_cache = (now, apps)
    print(f"[NOVA] apps instaladas: {len(apps)}")
    return apps


def run_action(context, action_id: str) -> bool:
    """Devuelve True solo si Android abrió la pantalla de verdad."""
    try:
        if action_id.startswith("app:"):
            intent = context.getPackageManager().getLaunchIntentForPackage(action_id[4:])
            if intent is None:  # la app ya no está instalada
                return False
        elif action_id.startswith("store:"):
            query = Uri.encode(action_id[6:])
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(f"market://search?q={query}&c=apps"))
            if intent.resolveActivity(context.getPackageManager()) is None:
                intent = Intent(Intent.ACTION_VIEW,
                                Uri.parse(f"https://play.google.com/store/search?q={query}&c=apps"))
        else:
            action = ACTIONS_BY_ID.get(action_id)
            if action is None:
                return False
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
