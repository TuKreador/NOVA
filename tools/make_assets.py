"""Genera el icono, la pantalla de carga y una vista previa aproximada de NOVA.

Usa la misma fórmula del shader del orbe (nova/ui/orb.py) con NumPy.
Uso: python tools/make_assets.py   (requiere Pillow y NumPy; no van en el APK)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DEEP, BRIGHT, ALT = np.array((0.07, 0.20, 0.85)), np.array((0.40, 0.80, 1.00)), np.array((0.56, 0.36, 1.00))


def orb(size: int, t: float = 1.7, energy: float = 0.35) -> Image.Image:
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    u = x / (size - 1) * 2 - 1
    v = 1 - y / (size - 1) * 2
    r = np.hypot(u, v)
    a = np.arctan2(v, u)
    tt = t * (0.6 + energy * 1.4)
    wob = 0.022 * np.sin(a * 2 + tt * 1.3) + 0.012 * np.sin(a * 3 - tt * 0.9)
    d = np.abs(r - (0.60 + wob))
    ring = np.clip((0.055 - d) / 0.055, 0, 1)
    ring = ring * ring * (3 - 2 * ring)
    glow = np.exp(-7 * d) * (0.45 + 0.55 * energy)
    veil = np.clip((0.75 - r) / 0.75, 0, 1) ** 2 * 0.18
    sheen = np.clip((0.5 - np.hypot(u + 0.25, v - 0.3)) / 0.5, 0, 1) ** 2 * 0.22
    m1 = (0.5 + 0.5 * np.sin(a * 2 + tt))[..., None]
    m2 = (0.35 + 0.35 * np.sin(a - tt * 0.7))[..., None]
    col = DEEP * (1 - m1) + BRIGHT * m1
    col = col * (1 - m2) + ALT * m2
    inten = (ring * 1.15 + glow * 0.7 + veil + sheen)[..., None]
    rgb = col * inten + np.array((0.85, 0.92, 1.0)) * ring[..., None] * 0.45
    edge = np.clip((1.0 - r) / 0.18, 0, 1)
    alpha = np.clip(inten[..., 0], 0, 1) * edge
    out = np.dstack([np.clip(rgb, 0, 1), alpha])
    return Image.fromarray((out * 255).astype(np.uint8), "RGBA")


def gradient(w: int, h: int, stops) -> Image.Image:
    ys = np.linspace(1, 0, h)  # 0 = abajo
    rows = np.zeros((h, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (ys >= p0) & (ys <= p1)
        tt = (ys[m] - p0) / (p1 - p0)
        tt = tt * tt * (3 - 2 * tt)
        rows[m] = np.array(c0) + (np.array(c1) - np.array(c0)) * tt[:, None]
    return Image.fromarray(np.repeat(rows[:, None, :], w, axis=1).astype(np.uint8), "RGB")


SKY = [(0.00, (92, 140, 230)), (0.10, (40, 92, 200)), (0.30, (10, 36, 110)), (0.55, (3, 10, 32)), (1.00, (0, 0, 0))]


def font(size: int, medium: bool = False):
    for name in (("Inter-Medium.otf", "Inter-Medium.ttf") if medium else ("Inter-Regular.otf", "Inter-Regular.ttf")):
        path = ASSETS / "fonts" / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def icon() -> None:
    img = Image.new("RGBA", (512, 512), (0, 0, 0, 255))
    bg = gradient(512, 512, [(0, (20, 50, 140)), (0.6, (4, 10, 30)), (1, (0, 0, 0))]).convert("RGBA")
    img.alpha_composite(bg)
    o = orb(420)
    img.alpha_composite(o, (46, 46))
    img.save(ASSETS / "icon.png")


def presplash() -> None:
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 255))
    img.alpha_composite(orb(560), (260, 620))
    img.convert("RGB").save(ASSETS / "presplash.png")


def preview() -> None:
    """Vista previa APROXIMADA de la pantalla de inicio (no es una captura real)."""
    w, h = 1080, 2340
    img = gradient(w, h, SKY).convert("RGBA")
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((190, 420, 890, 1120), fill=(40, 90, 255, 70))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))
    o = orb(680)
    img.alpha_composite(o, (200, 430))
    d = ImageDraw.Draw(img)
    d.text((w / 2, 1330), "Hola, Robin", font=font(46), fill=(185, 195, 225), anchor="mm")
    d.multiline_text((w / 2, 1470), "¿En qué te puedo\nayudar hoy?", font=font(92, True), fill=(245, 247, 255),
                     anchor="mm", align="center", spacing=8)
    # Botones superiores (translúcidos: se dibujan en una capa y se mezclan)
    top = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    td.rounded_rectangle((54, 120, 330, 236), radius=58, fill=(255, 255, 255, 20), outline=(255, 255, 255, 46), width=3)
    td.rounded_rectangle((640, 120, 1026, 236), radius=58, fill=(255, 255, 255, 26), outline=(255, 255, 255, 56), width=3)
    img.alpha_composite(top)
    d.text((192, 178), "Ajustes", font=font(40), fill=(240, 244, 255), anchor="mm")
    d.text((833, 178), "Activar burbuja", font=font(40, True), fill=(240, 244, 255), anchor="mm")
    # Barra de cristal
    bar = (54, 2010, 1026, 2180)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle(bar, radius=85, fill=(200, 220, 255, 46), outline=(255, 255, 255, 80), width=3)
    img.alpha_composite(layer)
    d.text((124, 2095), "Pregunta lo que quieras…", font=font(48), fill=(225, 232, 255, 200), anchor="lm")
    for i, hh in enumerate((0.35, 0.65, 1.0, 0.6, 0.35)):
        x = 905 + i * 18
        bh = 70 * hh
        d.rounded_rectangle((x, 2095 - bh / 2, x + 8, 2095 + bh / 2), radius=4, fill=(255, 255, 255, 230))
    (ROOT / "docs").mkdir(exist_ok=True)
    img.convert("RGB").save(ROOT / "docs" / "vista_previa_aproximada.png")


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    icon()
    presplash()
    preview()
    print("Listo: assets/icon.png, assets/presplash.png, docs/vista_previa_aproximada.png")
