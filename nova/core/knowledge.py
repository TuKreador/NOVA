"""Base de conocimiento de NOVA: modelo de datos y búsqueda.

La base (kb_android.py) es la fuente de verdad para «cómo hago X» en Android:
pasos exactos, versión sencilla, detalle para «¿cuál es?» y variante para
Samsung cuando sus menús cambian. La IA (cuando se conecte) no reemplaza estos
pasos: ayuda a entender preguntas raras y a conversar.

Búsqueda: el texto se normaliza, se convierten sinónimos a conceptos
(«cel», «celular», «móvil» → telefono) y cada tema exige ciertos conceptos.
Si dos temas empatan o la pregunta es ambigua, NOVA pregunta cuál.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import normalize


@dataclass(frozen=True, slots=True)
class Step:
    text: str
    simple: str = ""  # versión con palabras más sencillas
    detail: str = ""  # responde «¿cuál es?» / «no lo encuentro»
    samsung: str = ""  # variante si los menús de Samsung son distintos


@dataclass(frozen=True, slots=True)
class Entry:
    entry_id: str
    title: str
    category: str
    must: tuple[tuple[str, ...], ...]  # un concepto de cada grupo
    extra: tuple[str, ...]  # conceptos que suman puntos
    intro: str
    steps: tuple[Step, ...]
    done: str
    search: str = ""  # palabra para la lupa de Ajustes
    action_id: str | None = None
    action_step: int = 0
    warning: str = ""  # advertencia que se muestra antes de empezar
    at_once: bool = False  # consejos (no pasos): se muestran todos juntos

    @property
    def is_problem(self) -> bool:
        return self.category in ("problemas", "bateria") or self.entry_id in ("wifi", "datos", "app_falla")

    @property
    def title_lower(self) -> str:
        return self.title[:1].lower() + self.title[1:]

    def step_text(self, i: int, level: str, brand: str) -> str:
        step = self.steps[i]
        base = step.samsung if (brand == "samsung" and step.samsung) else step.text
        if level == "sencillo" and step.simple and not (brand == "samsung" and step.samsung):
            return step.simple
        if level == "detallado":
            return f"{base} {self.step_detail(i)}"
        return base

    def step_simple(self, i: int, brand: str) -> str:
        step = self.steps[i]
        if brand == "samsung" and step.samsung:
            return step.samsung
        return step.simple or step.text

    def step_detail(self, i: int) -> str:
        step = self.steps[i]
        if step.detail:
            return step.detail
        if self.search:
            return (f"Los nombres cambian un poco según la marca. Un truco que siempre funciona: abre "
                    f"Ajustes, toca la lupa de arriba y escribe «{self.search}».")
        return (f"Tómate tu tiempo. {step.simple or step.text} Si este paso no aplica a tu teléfono, "
                "dime «siguiente» y seguimos.")


# --- Sinónimos → conceptos ---------------------------------------------------
# Frases de varias palabras primero (se reemplazan antes de separar palabras).
PHRASES: dict[str, str] = {
    "wi fi": "wifi", "video llamada": "videollamada", "llamada de video": "videollamada",
    "datos moviles": "datos", "datos celulares": "datos", "plan de datos": "datos",
    "modo avion": "avion", "no molestar": "nomolestar", "no interrumpir": "nomolestar",
    "modo oscuro": "oscuro", "tema oscuro": "oscuro", "modo noche": "oscuro", "fondo negro": "oscuro",
    "foto de la pantalla": "captura", "nota de voz": "notavoz", "mensaje de voz": "notavoz",
    "mensajes de voz": "notavoz", "notas de voz": "notavoz",
    "copia de seguridad": "copia", "valores de fabrica": "restablecer", "de fabrica": "restablecer",
    "compartir internet": "hotspot", "comparto internet": "hotspot", "comparto el internet": "hotspot",
    "compartir mi internet": "hotspot", "pasar internet": "hotspot", "pasarle internet": "hotspot",
    "compartirle internet": "hotspot", "compartir tu internet": "hotspot", "compartir el wifi": "hotspot", "dar internet": "hotspot", "compartir datos": "hotspot", "compartir el internet": "hotspot",
    "punto de acceso": "hotspot", "zona wifi": "hotspot", "zona de acceso": "hotspot",
    "como llegar": "mapa", "google maps": "mapa", "google fotos": "galeria",
    "se cierra": "falla", "no abre": "falla", "deja de funcionar": "falla", "se traba": "lento",
    "se pega": "congelado", "no responde": "congelado", "se quedo pegado": "congelado",
    "pantalla negra": "congelado", "se congelo": "congelado",
    "se acaba": "dura", "se descarga": "dura", "dura poco": "dura", "se gasta": "dura",
    "no carga": "nocarga", "no esta cargando": "nocarga", "no quiere cargar": "nocarga",
    "mas grande": "grande", "mas chica": "chica", "mas pequena": "chica",
    "play store": "playstore", "tienda de aplicaciones": "playstore", "google play": "playstore",
    "leer la pantalla": "accesibilidad", "lector de pantalla": "accesibilidad",
    "me robaron": "perdido", "lo perdi": "perdido", "se me perdio": "perdido",
    "olvide": "olvide", "no me acuerdo": "olvide", "no recuerdo": "olvide",
    "en ingles": "idioma", "en espanol": "idioma",
    "luz de la pantalla": "brillo", "tiempo de espera": "apaga", "se apaga la pantalla": "pantalla apaga",
    "manos libres": "altavoz", "fondo de pantalla": "fondo", "imagen de fondo": "fondo",
    "foto de fondo": "fondo", "debil visual": "accesibilidad",
}

SYNONYMS: dict[str, tuple[str, ...]] = {
    "whatsapp": ("whatsapp", "whats", "wasap", "guasap", "wsp", "watsap", "wats", "whatsap", "wasa"),
    "foto": ("foto", "fotos", "fotografia", "fotografias", "imagen", "imagenes", "fotito"),
    "video": ("video", "videos", "grabar", "grabo"),
    "videollamada": ("videollamada", "videollamadas", "videoconferencia"),
    "llamada": ("llamada", "llamadas", "llamar", "llamo", "marcar", "marco", "telefonear"),
    "contestar": ("contestar", "contesto", "atender", "responder", "colgar", "cuelgo"),
    "altavoz": ("altavoz",),
    "fondo": ("fondo", "wallpaper", "fondos"),
    "enviar": ("enviar", "envio", "enviarle", "envie", "mandar", "mando", "manda", "mandarle", "mande",
               "compartir", "comparto", "comparte", "pasar", "paso"),
    "telefono": ("telefono", "celular", "cel", "movil", "smartphone", "equipo"),
    "wifi": ("wifi", "guifi", "wifii", "inalambrico", "modem", "router"),
    "internet": ("internet", "red", "conexion", "senal"),
    "datos": ("datos", "megas", "gigas"),
    "avion": ("avion",),
    "bluetooth": ("bluetooth", "blutu", "bluetooh", "blutooth"),
    "audifonos": ("audifonos", "auriculares", "cascos", "bocina", "bocinas", "parlante", "reloj", "smartwatch",
                  "coche", "carro", "auto"),
    "conectar": ("conectar", "conecto", "conecta", "conectarme", "conectarlo", "conectarla", "conectarlos",
                 "vincular", "emparejar", "enlazar", "conectado", "conectada"),
    "letra": ("letra", "letras", "texto", "fuente", "leer", "leo"),
    "grande": ("grande", "grandes", "agrandar", "aumentar", "ampliar", "zoom", "grandote"),
    "chica": ("chica", "chico", "pequena", "pequeno", "chiquita", "diminuta", "achicar", "reducir"),
    "brillo": ("brillo", "brillante", "oscura"),
    "oscuro": ("oscurox",),  # solo por frase: «modo oscuro», «tema oscuro»
    "pantalla": ("pantalla",),
    "captura": ("captura", "capturas", "pantallazo", "screenshot", "capturar"),
    "espacio": ("espacio", "almacenamiento", "memoria"),
    "lleno": ("lleno", "llena", "liberar", "falta", "insuficiente", "poco", "sin"),
    "bateria": ("bateria", "pila"),
    "cargar": ("cargar", "carga", "cargando", "cargador", "cable"),
    "nocarga": ("nocarga",),
    "dura": ("dura", "dure", "durar", "rinda", "descarga", "consume", "gasta"),
    "lento": ("lento", "lenta", "tarda", "trabado", "trabada", "alentado"),
    "caliente": ("caliente", "calienta", "calentando", "sobrecalienta"),
    "congelado": ("congelado", "congelada", "congela", "pegado", "trabo"),
    "reiniciar": ("reiniciar", "reinicio", "reinicia", "reiniciarlo", "reinicie"),
    # Verbo genérico: «prender la linterna» no es «reiniciar el teléfono».
    "prender": ("prender", "prendo", "prende", "prenderlo", "prenderla", "encender", "enciendo", "enciende",
                "encenderlo", "apagar", "apago", "apagarlo", "apagarla", "activar", "activo", "activa",
                "desactivar", "desactivo"),
    "apaga": ("apaga", "apagando", "apagarse", "oscurece"),
    "tomar": ("tomar", "tomo", "tomarme", "sacar", "saco", "sacarme"),
    "cambiar": ("cambiar", "cambio", "cambia", "modificar", "poner", "pongo"),
    "guardar": ("guardar", "guardo", "agregar", "agrego", "anadir", "nuevo", "nueva", "registrar"),
    "spam": ("spam", "molesta", "molestan", "acoso", "desconocido", "desconocidos"),
    "rapido": ("rapido", "rapida", "pronto"),
    "sistema": ("sistema", "android", "software"),
    "significa": ("significa", "dice", "aparece", "salio", "letrero", "ventanita", "ventana", "recuadro"),
    "actualizar": ("actualizar", "actualizacion", "actualizaciones", "actualizo", "update"),
    "app": ("app", "apps", "aplicacion", "aplicaciones", "programa", "juego", "juegos"),
    "playstore": ("playstore",),
    "instalar": ("instalar", "instalo", "descargar", "descargo", "bajar", "bajo", "poner"),
    "desinstalar": ("desinstalar", "desinstalo", "quitar", "eliminar", "borrar"),
    "falla": ("falla", "error", "funciona", "sirve", "jala"),
    "volumen": ("volumen", "sonido", "suena", "escucho", "oigo", "fuerte", "bajito"),
    "silencio": ("silencio", "silenciar", "vibrar", "vibracion", "mute", "silenciado"),
    "nomolestar": ("nomolestar",),
    "tono": ("tono", "timbre", "ringtone", "melodia", "tonos"),
    "notificacion": ("notificacion", "notificaciones", "avisos", "alertas", "aviso"),
    "bloquear": ("bloquear", "bloqueo", "bloqueado", "bloqueada"),
    "contrasena": ("contrasena", "clave", "pin", "patron", "password", "contrasenas"),
    "huella": ("huella", "huellas", "dactilar", "rostro", "cara", "facial"),
    "perdido": ("perdido", "perdi", "robaron", "robado", "extravie", "extraviado", "encontrar", "localizar"),
    "copia": ("copia", "respaldo", "respaldar", "backup", "respaldos"),
    "estafa": ("estafa", "fraude", "engano", "sospechoso", "hackeo", "hackearon", "premio"),
    "virus": ("virus", "infectado", "infectada", "malware"),
    "contacto": ("contacto", "contactos", "agenda", "numero", "numeros"),
    "mensaje": ("mensaje", "mensajes", "sms", "mensajito"),
    "notavoz": ("notavoz", "audio", "audios"),
    "ubicacion": ("ubicacion", "localizacion", "gps"),
    "copiar": ("copiar", "pegar", "copio", "pego", "copiarlo", "pegarlo"),
    "dictar": ("dictar", "dictado", "hablando"),
    "linterna": ("linterna", "lampara", "foco"),
    "alarma": ("alarma", "alarmas", "despertador", "despertar"),
    "mapa": ("mapa", "mapas", "maps", "ruta", "direccion", "llegar", "llego", "ubicar"),
    "buscar": ("buscar", "busco", "googlear", "investigar"),
    "tele": ("tele", "tv", "television", "televisor", "chromecast"),
    "idioma": ("idioma", "lenguaje", "ingles", "espanol"),
    "hora": ("hora", "fecha"),
    "accesibilidad": ("accesibilidad", "talkback", "ciego", "ampliacion"),
    "restablecer": ("restablecer", "formatear", "formateo", "formatearlo", "resetear", "resetearlo", "reset",
                    "fabrica"),
    "cuenta": ("cuenta", "gmail", "google", "correo", "email", "mail"),
    "camara": ("camara", "selfie", "frontal"),
    "galeria": ("galeria",),
    "hotspot": ("hotspot",),
    "rotar": ("girar", "gira", "gire", "giren", "rotar", "rota", "rotacion", "voltear", "voltea", "horizontal", "acostada"),
    "navegador": ("chrome", "navegador", "pagina", "web", "sitio"),
    "permiso": ("permiso", "permisos"),
    "olvide": ("olvide", "olvidado"),
    "borrar": ("borrar", "borro", "borre", "borrada", "borrado", "borraron", "eliminar", "elimine", "quitar",
               "papelera", "recuperar"),
    "codigo": ("codigo", "codigos", "verificacion"),
    "pregunta": ("pregunta", "pide", "piden", "pidiendo", "permitir"),
}
_WORD_TO_CONCEPT = {w: c for c, words in SYNONYMS.items() for w in words}
_STOP = set("el la los las un una unos unas de del al a en y o que como mi mis tu me se lo le les por para con "
            "es esta estan este esto eso hay hacer hago puedo quiero necesito ayuda ayudame favor "
            "porque cuando donde cual muy mas ya no si nova".split())


def concepts(text: str) -> set[str]:
    """«¿Cómo le mando fotos por wasap?» → {"enviar", "foto", "whatsapp"}."""
    norm = f" {normalize(text)} "
    found = set()
    for phrase, concept in PHRASES.items():
        if f" {phrase} " in norm:
            found.add(concept)
            norm = norm.replace(f" {phrase} ", f" {concept} ")
    for word in norm.split():
        if word in _STOP:
            continue
        concept = _WORD_TO_CONCEPT.get(word) or _WORD_TO_CONCEPT.get(re.sub(r"s$", "", word))
        if concept:
            found.add(concept)
    return found


# Verbos o ideas muy generales: por sí solos no bastan para elegir un tema
# («tomo medicina» no es «tomar fotos»; «cambiar» no dice qué cambiar).
GENERIC = frozenset({"tomar", "enviar", "cambiar", "prender", "guardar", "conectar", "buscar", "borrar",
                     "instalar", "desinstalar", "actualizar", "pregunta", "significa", "rapido", "lleno",
                     "grande", "chica", "falla"})


@dataclass
class Match:
    entry: Entry | None = None
    options: list[Entry] = field(default_factory=list)  # si es ambiguo: «¿te refieres a…?»


class KnowledgeBase:
    def __init__(self, entries: tuple[Entry, ...]) -> None:
        self.entries = entries
        self.by_id = {e.entry_id: e for e in entries}
        # Peso de cada concepto: los que aparecen en pocos temas («linterna») pesan
        # más que los genéricos («enviar», «prender»). Así no se confunden temas.
        import math

        df: dict[str, int] = {}
        for e in entries:
            for c in set(e.extra).union(*e.must):
                df[c] = df.get(c, 0) + 1
        n = len(entries)
        self.weight = {c: 1.0 + math.log(n / k) for c, k in df.items()}

    def _score(self, entry: Entry, found: set[str]) -> tuple[int, int]:
        groups_hit = sum(1 for g in entry.must if found.intersection(g))
        extra_hit = len(found.intersection(entry.extra))
        return groups_hit, extra_hit

    def _fit(self, entry: Entry, found: set[str]) -> float:
        """Qué tan bien explica este tema la pregunta (conceptos raros pesan más)."""
        vocabulary = set(entry.extra).union(*entry.must)
        must_words = set().union(*entry.must)
        score = 0.0
        for c in found:
            w = self.weight.get(c, 1.0)
            if c in must_words:
                score += 2.0 * w
            elif c in vocabulary:
                score += 1.0 * w
            else:
                score -= 0.6 * w  # la pregunta habla de algo que este tema no cubre
        return score

    def find(self, text: str) -> Match:
        found = concepts(text)
        if not found:
            return Match()
        full: list[tuple[float, Entry]] = []
        partial: list[tuple[float, Entry]] = []
        for entry in self.entries:
            groups_hit, _extra_hit = self._score(entry, found)
            vocabulary = set(entry.extra).union(*entry.must)
            distinct = len(found & vocabulary)
            specific = (found & vocabulary) - GENERIC
            if groups_hit == len(entry.must) and specific:
                full.append((self._fit(entry, found), entry))
            elif groups_hit and distinct >= 2 and specific and found.intersection(entry.must[0]):
                partial.append((self._fit(entry, found), entry))
        if full:
            full.sort(key=lambda x: -x[0])
            best = full[0][0]
            tied = [e for s, e in full if best - s < 0.5]
            if len(tied) == 1:
                return Match(entry=tied[0])
            return Match(options=tied[:3])
        if partial:
            partial.sort(key=lambda x: -x[0])
            return Match(options=[e for _s, e in partial[:3]])
        return Match()

    def pick(self, text: str, options: list[Entry]) -> Entry | None:
        """Elige entre opciones ya mostradas solo por lo que las DISTINGUE."""
        found = concepts(text)
        if not found or not options:
            return None
        shared = set.intersection(*(set(e.extra).union(*e.must) for e in options))
        distinctive = found - shared
        if not distinctive:
            return None
        hits = [e for e in options if distinctive & (set(e.extra).union(*e.must))]
        if len(hits) == 1:
            return hits[0]
        return None

    def topics(self, category: str | None = None) -> list[Entry]:
        return [e for e in self.entries if category is None or e.category == category]
