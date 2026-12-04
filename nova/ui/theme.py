"""Paleta y acentos de NOVA (modo oscuro por defecto)."""

from __future__ import annotations

# Colores del orbe por acento: (profundo, brillante, secundario) en RGB 0..1
ACCENTS: dict[str, dict] = {
    "azul": {
        "label": "Azul",
        "orb": ((0.07, 0.20, 0.85), (0.40, 0.80, 1.00), (0.56, 0.36, 1.00)),
        "button": (0.31, 0.49, 1.0, 1),
        "hex": ("#DCE8FF", "#4F7CFF", "#5B2FD6", "#3D6BFF"),
    },
    "violeta": {
        "label": "Violeta",
        "orb": ((0.30, 0.10, 0.80), (0.75, 0.55, 1.00), (0.25, 0.45, 1.00)),
        "button": (0.49, 0.36, 1.0, 1),
        "hex": ("#EFE3FF", "#8A5CFF", "#3B2FD6", "#8A5CFF"),
    },
    "aurora": {
        "label": "Aurora",
        "orb": ((0.03, 0.35, 0.70), (0.35, 1.00, 0.90), (0.55, 0.40, 1.00)),
        "button": (0.16, 0.62, 0.86, 1),
        "hex": ("#E0FFFB", "#2BC4D9", "#4B3FE0", "#2BC4D9"),
    },
}

INK = (0.96, 0.97, 1.0, 1)
INK_SOFT = (0.74, 0.78, 0.90, 1)
CARD = (1, 1, 1, 0.07)
CARD_LINE = (1, 1, 1, 0.12)
DANGER = (1.0, 0.36, 0.48, 1)
OK = (0.35, 0.85, 0.6, 1)


def accent(name: str) -> dict:
    return ACCENTS.get(name, ACCENTS["azul"])
