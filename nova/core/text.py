"""Normalización de texto en español para reconocer peticiones."""

from __future__ import annotations

import re
import unicodedata


def normalize(text: str) -> str:
    """Minúsculas, sin acentos ni signos: «¿Cómo envío?» → «como envio»."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9ñ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def has_any(text: str, phrases: tuple[str, ...]) -> bool:
    """True si alguna frase aparece como palabras completas en el texto normalizado."""
    padded = f" {text} "
    return any(f" {p} " in padded for p in phrases)


def matches_all(text: str, groups: tuple[tuple[str, ...], ...]) -> bool:
    """True si el texto contiene al menos una palabra de cada grupo."""
    return all(has_any(text, g) for g in groups)
