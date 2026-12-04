"""Protección de datos sensibles (documento maestro §13: «No recopilar contraseñas»).

Si el usuario escribe o dicta una contraseña, NIP, código de verificación,
número de tarjeta o cuenta bancaria, NOVA:
  - lo oculta antes de guardarlo en la conversación,
  - nunca lo envía al servidor de IA,
  - y se lo explica con calma.
"""

from __future__ import annotations

import re

HIDDEN = "[dato privado oculto]"

_DIGITS = r"(?:\d[ -]?){%d,%d}\d"
_CARD = re.compile(_DIGITS % (12, 18))  # 13 a 19 dígitos (tarjetas)
_CLABE = re.compile(r"\b\d{18}\b")  # cuenta CLABE (México)
_SECRET_PHRASE = re.compile(
    r"\b(mi |la |el )?(contrase[nñ]a|clave|password|nip|pin|cvv|cvc|c[oó]digo( de (verificaci[oó]n|seguridad|whatsapp))?)"
    r"( es| era|:| =)?\s*(es )?[\"'«]?([^\s\"'»,.;]{3,})",
    re.IGNORECASE,
)


def _luhn_ok(number: str) -> bool:
    digits = [int(d) for d in number if d.isdigit()]
    checksum = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


def redact(text: str) -> tuple[str, bool]:
    """Devuelve (texto sin datos sensibles, ¿se ocultó algo?)."""
    found = False

    def card(m: re.Match) -> str:
        nonlocal found
        raw = m.group(0)
        if _luhn_ok(raw):
            found = True
            return HIDDEN
        return raw

    out = _CARD.sub(card, text)
    if _CLABE.search(out):
        out, found = _CLABE.sub(HIDDEN, out), True

    def secret(m: re.Match) -> str:
        nonlocal found
        value = m.group(m.lastindex)
        # «mi contraseña es incorrecta» no es una contraseña: solo se oculta si parece un secreto.
        if value.lower() in {"incorrecta", "incorrecto", "mala", "nueva", "vieja", "segura", "larga", "corta",
                             "de", "del", "que", "para", "olvidada", "bloqueada", "correcta"}:
            return m.group(0)
        if not (any(c.isdigit() for c in value) or len(value) >= 6 or m.group(2).lower() in ("nip", "pin", "cvv", "cvc")):
            return m.group(0)
        found = True
        return m.group(0)[: m.start(m.lastindex) - m.start(0)] + HIDDEN

    out = _SECRET_PHRASE.sub(secret, out)
    return out, found


WARNING = (
    "Por tu seguridad, no compartas contraseñas, NIP, códigos ni números de tarjeta, ni conmigo ni con "
    "nadie. Ese dato lo oculté: no lo guardé ni lo envié a ningún lado."
)
