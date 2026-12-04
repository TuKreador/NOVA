#!/usr/bin/env bash
# Simulación de Android: ejecuta la burbuja, el chat flotante, la voz y las acciones
# con clases de Android falsas (jnius simulado). No sustituye probar en un teléfono.
set -e
cd "$(dirname "$0")/../.."
python tools/sim/smoke.py
python tools/sim/smoke2.py
python tools/sim/smoke3.py
python tools/sim/imports.py
echo "Simulación completa: OK"
