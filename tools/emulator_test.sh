#!/usr/bin/env bash
# Prueba de NOVA en un Android virtual (la ejecuta GitHub Actions).
# Guarda capturas y registros en pruebas/. Falla si Python reporta un error o si la app se cierra.
set -u
APK="$(ls apk/*.apk | head -1)"
PKG=org.nova.nova
mkdir -p pruebas
shot() { sleep "${2:-3}"; adb exec-out screencap -p > "pruebas/$1.png"; echo "captura: $1"; }

adb install -r -g "$APK" || exit 1
adb shell appops set $PKG SYSTEM_ALERT_WINDOW allow
adb logcat -c

# 1) Primera apertura: bienvenida y tutorial
adb shell am start -n $PKG/org.kivy.android.PythonActivity
shot 1_bienvenida 35
adb shell pidof $PKG > /dev/null || echo "LA APP SE CERRÓ AL ABRIR" >> pruebas/fallas.txt

# 2) Autoprueba: la app enciende la burbuja sola (archivo solo creable en APK debug)
adb shell am force-stop $PKG
adb shell run-as $PKG touch files/nova_autoprueba
adb shell am start -n $PKG/org.kivy.android.PythonActivity
shot 2_inicio_con_burbuja 30

# 3) La burbuja sobre la pantalla de inicio de Android
adb shell input keyevent KEYCODE_HOME
shot 3_burbuja_sobre_android 5

# 4) Tocar la burbuja (posición inicial: borde derecho, y = 320 px)
SIZE=$(adb shell wm size | tail -1 | grep -oE '[0-9]+x[0-9]+'); W=${SIZE%x*}; H=${SIZE#*x}
DPI=$(adb shell wm density | tail -1 | grep -oE '[0-9]+$')
DP() { echo $(( $1 * DPI / 160 )); }
HALO=$(DP 84)
adb shell input tap $(( W - HALO / 2 )) $(( 320 + HALO / 2 ))
shot 4_chat_abierto 4

# 5) Escribir una pregunta y enviarla con Enter
adb shell input tap $(( W / 2 - $(DP 40) )) $(( H - $(DP 61) ))
sleep 1
adb shell input text "como%sprendo%sla%slinterna"
adb shell input keyevent 66
shot 5_respuesta 6
# Con el teclado abierto la ventana sube: la barra queda a ~54 % de la altura.
adb shell input tap $(( W * 40 / 100 )) $(( H * 54 / 100 ))
sleep 1
adb shell input text "abre%schrome"
adb shell input keyevent 66
shot 6_abrir_app 5
# Historial compartido: se minimiza el chat («–») y se abre la app.
adb shell input tap $(( W * 725 / 1000 )) $(( H * 975 / 10000 ))
sleep 2
adb shell input keyevent 3
sleep 2
adb shell am start -n "$PKG/org.kivy.android.PythonActivity" >/dev/null
shot 7_historial_en_app 6

# Registros
adb logcat -d > pruebas/logcat.txt
adb shell ps -A | grep -i nova > pruebas/procesos.txt || true
grep -E " (python|Bubble|Bubblevoice) *:" pruebas/logcat.txt > pruebas/python.txt || true
echo "===== PROCESOS DE NOVA ====="; cat pruebas/procesos.txt
echo "===== ERRORES DE PYTHON ====="; grep -A25 "Traceback" pruebas/python.txt | head -150
grep -q "Traceback" pruebas/python.txt && echo "PYTHON REPORTÓ UN ERROR" >> pruebas/fallas.txt
grep -q "burbuja visible" pruebas/python.txt || echo "LA BURBUJA NO SE MOSTRÓ" >> pruebas/fallas.txt
grep -q "no pude leer las apps" pruebas/python.txt && echo "NO SE PUDIERON LEER LAS APPS INSTALADAS" >> pruebas/fallas.txt
grep -q "apps instaladas: [1-9]" pruebas/python.txt || echo "NO SE ENCONTRARON APPS INSTALADAS" >> pruebas/fallas.txt
echo "===== DIAGNÓSTICO NOVA ====="; grep "\[NOVA\]" pruebas/python.txt
grep -q "$PKG" pruebas/procesos.txt || echo "LA APP NO ESTÁ CORRIENDO AL FINAL" >> pruebas/fallas.txt
if [ -s pruebas/fallas.txt ]; then echo "===== FALLAS ====="; cat pruebas/fallas.txt; exit 1; fi
echo "Prueba en emulador: OK"
