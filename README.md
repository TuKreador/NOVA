# NOVA · v0.4.1

Asistente personal para Android escrito **solo en Python 3.14**: app en Kivy y
burbuja flotante real, controlada desde Python con pyjnius. No hay archivos
Kotlin ni Java en el proyecto.

![Vista previa aproximada](docs/vista_previa_aproximada.png)

*(Imagen generada por `tools/make_assets.py` para mostrar el estilo; no es una captura del teléfono.)*

## Cobertura del documento maestro

| Sección | Estado en v0.2.0 |
| --- | --- |
| 2. Flujo general (tutorial → permisos → burbuja → chat) | Listo |
| 3. Burbuja: moverla, pegarla al borde, recordar posición, 5 estados, animaciones | Listo |
| 4. Ventana flotante: chat, ayuda, agrandar, minimizar, cerrar | Listo |
| 5. Texto con contexto y respuestas progresivas | Listo (guías incluidas; IA al conectar el servidor) |
| 6. Voz: SpeechRecognizer, ondas animadas, cancelar, errores, respuestas habladas con velocidad | Listo |
| 7. Motor de IA intercambiable, personalidad, honestidad | Listo el backend y el prompt; **falta elegir la IA** |
| 7. Comportamiento educativo (paso a paso, repetir, simplificar, «¿lo lograste?») | Listo sin IA, en 8 guías incluidas |
| 8. Asistencia visual con capturas de pantalla | **No incluida** (fase 2, ver abajo) |
| 9. Tutorial de 7 pasos con prácticas reales | Listo |
| 10. Ayuda y aprendizaje, repetir tutorial, consejos discretos, persistencia | Listo |
| 11. Inicio, Personalización, Ayuda, Privacidad y permisos, Acerca de | Listo |
| 12. Memoria transparente de preferencias | Listo (ver, borrar o apagar) |
| 13. Privacidad, claves solo en el servidor, límites y tiempos de espera | Listo |
| 17. Acciones en el teléfono con confirmación | Listo (abrir ajustes, cámara, alarmas, WhatsApp) |
| 17. Activación por voz («Hola NOVA») | No incluida: requiere micrófono permanente |

## Revisión previa a la compilación (v0.4.1)

Verificado en este entorno: 103 pruebas automáticas, simulación de Android
(`tools/sim/run_all.sh`: burbuja, chat flotante, voz, micrófono ocupado,
acciones y cierre con la «X»), importación de todos los módulos, análisis
estático con ruff y pyright, sintaxis del diseño `.kv`, reglas de GLSL ES del
shader y existencia de cada clase de Android usada.

Corregido en esta revisión:
- Shader del orbe: `smoothstep` con bordes invertidos (no definido en OpenGL ES;
  podía verse negro en GPU Mali).
- Fondo: textura RGB de 1 px desalineada en OpenGL; ahora RGBA.
- La app se cerraba si tocabas el micrófono antes de que la voz terminara de prepararse.
- El primer mensaje del chat salía demasiado angosto.
- Métodos de voz de Android 14 definidos para evitar cierres inesperados.

**No verificable aquí** (no hay Kivy ni Android en este entorno): cómo se
dibuja realmente la interfaz y el comportamiento real del sistema. Eso se
confirma con la primera compilación y la lista de comprobación de abajo.

## Novedades de v0.5.0

- **Ya no confunde instrucciones:** si haces una pregunta nueva justo después de
  una guía o de unas opciones, NOVA responde la pregunta nueva (antes podía
  quedarse con el tema anterior, por ejemplo «ubicación» en vez de «foto»). La
  búsqueda da más peso a las palabras específicas («linterna») que a las
  generales («prender»). 135 pruebas nuevas cubren frases reales.
- **Un solo historial:** la app y la burbuja comparten la conversación (se guarda
  en el teléfono). Una guía empezada en la app sigue en la burbuja, y al revés.
  «✕» borra la conversación en las dos. Con la memoria apagada, cada vez que
  abres NOVA empieza una conversación nueva.
- **Abre cualquier app instalada:** «abre Spotify», «ábreme el face»… Siempre
  pregunta antes. Si la app no está instalada, ofrece buscarla en la Play Store.
- **Solo temas del teléfono:** si le preguntas algo que no tiene que ver
  (recetas, deportes, tareas…), responde que eso no le corresponde.
- **Botón «■ Detener voz»:** pequeño, debajo del mensaje que NOVA está leyendo,
  en la app y en la burbuja. Desaparece solo cuando termina de hablar.
- Tema nuevo: cambiar el fondo de pantalla (65 temas).

## Novedades de v0.4.0

- **Datos sensibles (§13):** si escribes o dictas una contraseña, NIP, código,
  número de tarjeta o CLABE, NOVA lo oculta, no lo guarda, nunca lo envía a la IA
  y te explica por qué. Igual te ayuda con lo que necesitabas.
- **Cerrar la burbuja desde cualquier app (§3):** arrástrala hasta la «X» que
  aparece abajo. Se apaga junto con su notificación.
- **Entender avisos del teléfono (§7):** «la app no responde», ventanas de
  permisos, páginas que dicen que tienes virus y avisos de actualización.
- **Animación de bienvenida (§9).**
- **Corrección:** Ayuda y el paso 4 del tutorial se habrían cerrado al abrirse
  (propiedades de kv pasadas al crear widgets).
- La base de conocimiento ahora tiene **64 temas**.

## Novedades de v0.3.0

### Micrófono desde la burbuja, sin bloqueos

- La burbuja tiene dos versiones del mismo servicio: **Bubblevoice** (con tipo
  `microphone`) y **Bubble** (solo texto). Android solo deja usar el micrófono
  desde otra app si el servicio se inició con NOVA en pantalla, así que NOVA
  siempre la inicia desde la app y elige la versión con voz si el micrófono
  está permitido.
- Se pide el micrófono **una sola vez**, explicando para qué. Si el usuario
  prefiere escribir, la burbuja funciona sin micrófono y lo dice con claridad.
- **Micrófono ocupado:** antes de escuchar, NOVA revisa si hay una llamada o si
  otra app está grabando. Solo en ese caso se bloquea, y avisa en el chat y con
  un aviso del sistema: «el micrófono está en uso por otra app».
- **Solo escucha cuando tocas las ondas,** nunca más de 20 segundos seguidos, y
  se detiene sola tras 1.8 s de silencio.

### Base de conocimiento de Android (64 temas en v0.4.0)

`nova/core/kb_android.py` es la fuente de verdad para «¿cómo hago…?»: pasos
exactos, versión sencilla, respuesta para «¿cuál es?» y **26 pasos con la
variante de menús de Samsung** (NOVA detecta la marca del teléfono).

| Área | Temas |
| --- | --- |
| WhatsApp | fotos, videollamada, audios, ubicación, copia de seguridad |
| Conexiones | Wi-Fi, datos móviles, modo avión, Bluetooth, compartir internet |
| Pantalla y sonido | letra, brillo, modo oscuro, giro, tiempo de pantalla, volumen, silencio, No molestar, tono |
| Problemas | lento, no carga, se calienta, se congela, reiniciar, sin espacio, batería, app que falla |
| Apps y sistema | instalar, desinstalar, actualizar apps y sistema, permisos, notificaciones, idioma, hora, accesibilidad, restablecer |
| Seguridad | PIN, huella, teléfono perdido, estafas, copia de seguridad, recuperar cuenta de Google |
| Comunicación y fotos | llamar, contestar, contactos, bloquear números, SMS, cámara, borrar/recuperar y compartir fotos |
| Utilidades | captura, linterna, alarma, copiar y pegar, dictado, Google Maps, buscar en internet, ver en la tele |

- Entiende sinónimos y forma de hablar: «¿cómo le mando fotos por wasap?».
- Si la pregunta es vaga o ambigua, **pregunta cuál** en vez de adivinar.
- Las pruebas verifican que 65 preguntas reales lleguen al tema correcto.

### La IA mejora el trato, la base manda en los procedimientos

Cuando se conecte una IA, la app le manda el índice de los 60 temas. Si la
pregunta corresponde a uno (aunque esté dicha de forma rara, como «la cajita de
las lucecitas no me da señal»), la IA solo responde `[KB:wifi]` y **NOVA muestra
los pasos exactos de su base**. La IA conversa con sus propias palabras solo
cuando no es un procedimiento conocido.

### Lo que NOVA entiende sin IA

- **60 temas paso a paso** (ver tabla de arriba).
- **Dentro de una guía:** «listo», «repite», «¿cuál es?», «no lo encuentro»,
  «más sencillo», «atrás», «dime todo de una vez», «cancelar».
- **Acciones reales:** «abre los ajustes de Wi-Fi» → NOVA pregunta → tú confirmas
  → NOVA dice si de verdad se abrió.
- **Preferencias:** «me llamo Rosa», «háblame más despacio», «con palabras más
  sencillas», «léeme las respuestas», «¿qué recuerdas de mí?», «olvida todo».
- **Honestidad:** si le pides algo que no puede hacer («manda la foto»), lo dice
  y te ofrece guiarte. Si no sabe algo y no hay IA conectada, no inventa.

## Estructura

```
main.py                  App Kivy (pantallas y navegación)
service/main.py          Servicio de la burbuja (proceso aparte)
nova/core/               Lógica pura de Python (probada con pytest)
  kb_android.py  knowledge.py   Base de conocimiento de Android y buscador
  engine.py  actions.py  preferences.py  tutorial.py  assistant.py
nova/overlay/            Burbuja y ventana flotante (vistas nativas vía pyjnius)
nova/droid/              Voz (SpeechRecognizer, TextToSpeech) y acciones
nova/ui/                 Pantallas Kivy, orbe con shader, estilos (nova.kv)
backend/                 Servidor de IA (solo biblioteca estándar, Python 3.14)
android/extra_manifest.xml  <queries> para voz y WhatsApp (Android 11+)
tools/make_assets.py     Icono, pantalla de carga y vista previa
```

## Probar en la computadora

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install "kivy[base]==2.3.2" pytest
python -m pytest tests        # 103 pruebas: lógica, base de conocimiento y backend
python main.py                # interfaz (la burbuja y la voz solo funcionan en Android)
```

Tipografía: copia `Inter-Regular` e `Inter-Medium` (.ttf u .otf, licencia OFL)
en `assets/fonts/`. Sin ellas se usa Roboto.

## Generar el APK

Buildozer funciona en Linux o macOS; en Windows usa **WSL2 con Ubuntu**.

```bash
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
    pkg-config zlib1g-dev libncurses-dev cmake libffi-dev libssl-dev
pip install --user --upgrade buildozer cython
buildozer -v android debug        # la primera vez tarda: descarga SDK y NDK
buildozer android deploy run logcat
```

## Conectar una IA (cuando la elijamos)

1. Agrega el proveedor en `backend/providers.py` (método `complete`).
2. En un servidor: `NOVA_PROVIDER=<nombre> NOVA_APP_TOKEN=<clave-app> python -m backend.server`
   (la clave de la IA va en una variable de entorno del servidor, nunca en la app).
3. En la app: Configuración > Acerca de NOVA > Conexión con la inteligencia
   artificial → escribe la dirección `https://…` y la clave de la app.

Para pruebas locales: `python -m backend.server` en tu computadora y, con el
teléfono conectado por USB, `adb reverse tcp:8765 tcp:8765` y la dirección
`http://127.0.0.1:8765`.

## Lista de comprobación en el teléfono

- [ ] Primera apertura: bienvenida → tutorial de 7 pasos; «Salir» y volver ofrece continuarlo.
- [ ] Paso 2: la burbuja de demostración se toca y se arrastra.
- [ ] Paso 4: pide el micrófono, escucha y transcribe.
- [ ] Paso 6: activar la burbuja pide notificaciones y «Mostrar sobre otras apps».
- [ ] Burbuja sobre WhatsApp: se mueve, se pega al borde, recuerda la posición.
- [ ] Chat flotante: escribir, hablar (ondas), «¿cómo envío una foto por WhatsApp?», «listo», «¿cuál es?».
- [ ] Voz desde la burbuja estando dentro de WhatsApp, Chrome o la pantalla de inicio.
- [ ] Con una grabadora de voz grabando, tocar las ondas: debe avisar «micrófono en uso por otra app».
- [ ] Durante una llamada, tocar las ondas: debe avisar que estás en una llamada.
- [ ] Elegir «Solo quiero escribir» y luego permitir el micrófono en Privacidad: la burbuja pasa a modo voz.
- [ ] «Abre los ajustes de Wi-Fi» → botón «Sí, abrir…» → se abre de verdad.
- [ ] Respuestas habladas: activar en Personalización; tocar la burbuja interrumpe la voz.
- [ ] Cambiar el color en Personalización cambia la burbuja en menos de 5 s.
- [ ] «Detener NOVA por completo» quita la burbuja y la notificación.
- [ ] Arrastrar la burbuja hasta la «X» de abajo la apaga; al abrir NOVA el botón dice «Activar burbuja».
- [ ] Escribir «mi contraseña es 1234abcd»: NOVA lo oculta y avisa.

## Riesgos que hay que confirmar en el teléfono

Este código se probó con 25 pruebas automáticas y con Android simulado, pero
**no se ha compilado ni ejecutado en un teléfono real**. Lo primero por revisar:

1. **Micrófono desde la burbuja.** El reconocimiento de voz de Android lo hace
   el servicio de voz del sistema (normalmente la app de Google) a nombre de
   NOVA. Con el servicio `microphone` iniciado desde la app debería funcionar en
   cualquier app, pero es lo primero que hay que confirmar en tu teléfono.
2. **Reinicios del sistema:** si Android cierra la burbuja con voz, no se
   reinicia sola (Android no lo permitiría con micrófono): vuelve al abrir NOVA.
3. **Shader del orbe** en la GPU de tu teléfono.
4. **Teclado** en la ventana flotante según el modelo.
5. **Ahorro de batería** de Xiaomi, Samsung, etc. (hay una guía en Privacidad).
6. **Google Play:** los tipos `specialUse` y `microphone` necesitan justificación al publicar.
7. **Menús:** la base usa los nombres de Android de Google y de Samsung; otras
   marcas pueden variar un poco (por eso cada paso trae el truco de la lupa de Ajustes).

## Fase 2 (no incluida)

- **Ver la pantalla con permiso (MediaProjection) y modelos con visión:** requiere
  la IA conectada y un flujo de consentimiento por sesión.
- **Saber qué app está abierta:** requiere AccessibilityService, que Google Play revisa estrictamente.
- **Activación por frase:** requiere micrófono permanente; no se recomienda.
