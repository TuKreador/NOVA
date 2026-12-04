[app]
title = NOVA
package.name = nova
package.domain = org.nova
source.dir = .
source.include_exts = py,kv,png,jpg,ttf,otf,json
source.exclude_dirs = tests, bin, .buildozer, docs, backend, android, tools, .github
version = 0.4.1

# Python 3.14 es la versión por defecto de python-for-android v2026.05.09.
# Kivy 2.3.2 es la primera versión de Kivy que soporta Python 3.14.
# certifi: certificados para conexiones https desde Python en Android.
requirements = python3,kivy==2.3.2,pyjnius,android,certifi

orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #000000

# Burbuja: dos versiones del mismo servicio (mismo código), en primer plano.
# - Bubble: sin micrófono (si el usuario solo quiere escribir).
# - Bubblevoice: con micrófono. Android solo permite usar el micrófono desde otra app
#   si este servicio se inició con NOVA en pantalla; por eso NO es «sticky»:
#   si el sistema lo cierra, se vuelve a iniciar la próxima vez que abras NOVA.
services = Bubble:service/main.py:foreground:sticky:foregroundServiceType=specialUse, Bubblevoice:service/main.py:foreground:foregroundServiceType=specialUse|microphone

android.permissions = INTERNET, SYSTEM_ALERT_WINDOW, FOREGROUND_SERVICE, FOREGROUND_SERVICE_SPECIAL_USE, FOREGROUND_SERVICE_MICROPHONE, POST_NOTIFICATIONS, RECORD_AUDIO

# <queries> para voz, texto a voz y WhatsApp (Android 11+).
android.extra_manifest_xml = ./android/extra_manifest.xml

# API 26 = Android 8: primera versión con TYPE_APPLICATION_OVERLAY.
android.api = 36
android.minapi = 26
# Un solo procesador por compilación (ver .github/workflows/build-apk.yml).
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False

# Fija la versión de python-for-android que trae Python 3.14.
p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 1
