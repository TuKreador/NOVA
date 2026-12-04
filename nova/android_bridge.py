"""Puente entre la app Kivy y Android: permisos y servicio de la burbuja.

En la computadora (desarrollo) todas las funciones responden de forma segura
sin tocar Android, para poder diseñar la interfaz con `python main.py`.
"""

from __future__ import annotations

from kivy.utils import platform

IS_ANDROID = platform == "android"
# python-for-android nombra la clase: package.domain + package.name + "Service" + Nombre.
# Dos versiones del mismo servicio (mismo código Python):
SERVICE_TEXT = "org.nova.nova.ServiceBubble"  # tipo specialUse: sin micrófono
SERVICE_VOICE = "org.nova.nova.ServiceBubblevoice"  # tipo specialUse|microphone

if IS_ANDROID:
    from jnius import autoclass

    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    Settings = autoclass("android.provider.Settings")
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    BuildVersion = autoclass("android.os.Build$VERSION")


def _activity():
    return PythonActivity.mActivity


def can_draw_overlays() -> bool:
    if not IS_ANDROID:
        return True
    return bool(Settings.canDrawOverlays(_activity()))


def open_overlay_settings() -> None:
    """Abre Ajustes en la pantalla «Mostrar sobre otras apps» de NOVA."""
    if not IS_ANDROID:
        return
    activity = _activity()
    intent = Intent(
        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
        Uri.parse("package:" + activity.getPackageName()),
    )
    activity.startActivity(intent)


def request_notifications(callback) -> None:
    """Android 13+ pide permiso para la notificación que acompaña a la burbuja."""
    if not IS_ANDROID or BuildVersion.SDK_INT < 33:
        callback(True)
        return
    from android.permissions import check_permission, request_permissions

    perm = "android.permission.POST_NOTIFICATIONS"
    if check_permission(perm):
        callback(True)
        return
    request_permissions([perm], lambda perms, results: callback(all(results)))


def start_bubble() -> str | None:
    """Inicia la burbuja. SIEMPRE con la app abierta.

    Android solo deja usar el micrófono a un servicio que se inició mientras la
    app estaba en pantalla. Si el micrófono está permitido, se usa la versión
    con micrófono: así se puede hablar con NOVA aunque estés en otra app.
    Devuelve "voice", "text" o None si no se pudo.
    """
    if not IS_ANDROID:
        print("[NOVA] En Android aquí se iniciaría la burbuja.")
        return "text"
    if not can_draw_overlays():
        return None
    mode = "voice" if mic_granted() else "text"
    other = SERVICE_TEXT if mode == "voice" else SERVICE_VOICE
    autoclass(other).stop(_activity())  # nunca dos burbujas a la vez
    autoclass(SERVICE_VOICE if mode == "voice" else SERVICE_TEXT).start(_activity(), "")
    return mode


def stop_bubble() -> None:
    if IS_ANDROID:
        for name in (SERVICE_TEXT, SERVICE_VOICE):
            autoclass(name).stop(_activity())


def notifications_granted() -> bool:
    if not IS_ANDROID or BuildVersion.SDK_INT < 33:
        return True
    from android.permissions import check_permission

    return bool(check_permission("android.permission.POST_NOTIFICATIONS"))


def mic_granted() -> bool:
    if not IS_ANDROID:
        return False
    from android.permissions import check_permission

    return bool(check_permission("android.permission.RECORD_AUDIO"))


def open_app_settings() -> None:
    """Pantalla de información de NOVA en Ajustes (para permisos negados antes)."""
    if not IS_ANDROID:
        return
    activity = _activity()
    intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + activity.getPackageName()))
    activity.startActivity(intent)


def open_battery_settings() -> None:
    """Lista de optimización de batería, para que el usuario excluya a NOVA si quiere."""
    if not IS_ANDROID:
        return
    _activity().startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))


def run_action(action_id: str) -> bool:
    """Ejecuta una acción confirmada desde la app principal."""
    if not IS_ANDROID:
        print(f"[NOVA] En Android aquí se abriría: {action_id}")
        return False  # en la computadora no se abrió nada: NOVA lo dirá
    from .droid.device import run_action as _run

    return _run(_activity(), action_id)


def installed_apps() -> list[tuple[str, str]]:
    """Apps instaladas que se pueden abrir: [(nombre visible, paquete)]."""
    if not IS_ANDROID:
        return []
    from .droid.device import launcher_apps

    return launcher_apps(_activity())


def device_brand() -> str:
    """Marca del teléfono («samsung», «motorola»…) para dar los menús correctos."""
    if not IS_ANDROID:
        return ""
    return str(autoclass("android.os.Build").MANUFACTURER or "").lower()
