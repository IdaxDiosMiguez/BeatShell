"""Genera el icono de la app (PNG, ICO e ICNS): el pixel art de logo.py en la paleta por defecto."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "beatshell_desktop" / "assets"


def _art() -> tuple[list[str], tuple[str, str, str, str]]:
    """El dibujo y los colores, sin cargar Qt (esto corre también donde no hay pantalla)."""
    src = (HERE / "beatshell_desktop" / "logo.py").read_text("utf-8")
    ns: dict = {}
    start = src.index("ART = ")
    exec(src[start:src.index("def paint(")], ns)  # noqa: S102 - código propio del repositorio
    return ns["ART"], ns["COLORS"]["gameboy"]


def draw(size: int = 1024) -> Image.Image:
    art, (prompt, pads, band, bg) = _art()
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Cuadrado redondeado con el margen que usan los iconos de macOS
    pad = round(size * 0.098)
    big = Image.new("L", (size * 2, size * 2), 0)
    ImageDraw.Draw(big).rounded_rectangle([pad * 2, pad * 2, (size - pad) * 2, (size - pad) * 2],
                                          radius=size * 0.185 * 2, fill=255)
    img.paste(Image.new("RGBA", (size, size), bg), (0, 0), big.resize((size, size), Image.LANCZOS))
    cell = int((size - 2 * pad) * 20 / 28 / len(art[0]))
    ox, oy = (size - cell * len(art[0])) // 2, (size - cell * len(art)) // 2
    colors = {"P": prompt, "C": pads, "W": band}
    for y, row in enumerate(art):
        for x, ch in enumerate(row):
            if ch in colors:
                d.rectangle([ox + x * cell, oy + y * cell, ox + (x + 1) * cell - 1, oy + (y + 1) * cell - 1],
                            fill=colors[ch])
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img = draw()
    img.save(OUT / "icon.png")
    img.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.save(OUT / "icon.icns")
    print("iconos en", OUT)


if __name__ == "__main__":
    sys.exit(main())
