"""Genera el icono de Android (pixel art) en todas sus paletas, sin dependencias.

    python3 android/tools/make_icons.py

Escribe en app/src/main/res: el primer plano de cada paleta, el monocromo (iconos temáticos), el de
las notificaciones y los mipmap. Las paletas son las mismas que `AppPalette` en ui/AppPalette.kt.
"""

from pathlib import Path

RES = Path(__file__).resolve().parents[1] / "app/src/main/res"

# P: prompt · C: almohadillas · W: diadema
ART = """
......WWWWWWWW......
....WWWWWWWWWWWW....
...WWW........WWW...
..WWW..........WWW..
..WW............WW..
.CCC............CCC.
CCCC.PP.........CCCC
CCCC.PPPP.......CCCC
CCCC...PPPP.....CCCC
CCCC.....PP.....CCCC
CCCC...PPPP.....CCCC
CCCC.PPPP.......CCCC
CCCC.PP..PPPPPP.CCCC
.CCC.....PPPPPP.CCC.
""".split()

#: nombre → prompt, almohadillas, diadema, fondo
PALETTES = {
    "gameboy": ("#9BBC0F", "#E0F8D0", "#C4DC8C", "#10260F"),
    "neon": ("#FF4FD8", "#5EE7FF", "#FFFFFF", "#1A1430"),
    "sunset": ("#FF8A3D", "#FFE066", "#FFF1E0", "#2A1218"),
    "ice": ("#5AB8FF", "#7FF0D8", "#E6F1FF", "#0D1830"),
    "mono": ("#FFFFFF", "#8E8E9B", "#FFFFFF", "#0E0E11"),
    "light": ("#C916A8", "#0A9CC2", "#2A2440", "#F6F5FA"),
}


def outline(cells: set[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Contornos de un grupo de píxeles: un solo trazado, sin costuras entre cuadraditos."""
    edges: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y in cells:  # en el sentido de las agujas del reloj; los agujeros salen al revés
        for a, b, near in (((x, y), (x + 1, y), (x, y - 1)), ((x + 1, y), (x + 1, y + 1), (x + 1, y)),
                           ((x + 1, y + 1), (x, y + 1), (x, y + 1)), ((x, y + 1), (x, y), (x - 1, y))):
            if near not in cells:
                edges.setdefault(a, []).append(b)
    loops = []
    while edges:
        start = cur = next(iter(edges))
        loop = []
        while True:
            loop.append(cur)
            nxt = edges[cur].pop()
            if not edges[cur]:
                del edges[cur]
            cur = nxt
            if cur == start:
                break
        loops.append([p for i, p in enumerate(loop)  # solo las esquinas
                      if not (loop[i - 1][0] == p[0] == loop[(i + 1) % len(loop)][0]
                              or loop[i - 1][1] == p[1] == loop[(i + 1) % len(loop)][1])])
    return loops


def path(keys: str, cell: float, size: float, art: list[str] = ART) -> str:
    ox, oy = (size - len(art[0]) * cell) / 2, (size - len(art) * cell) / 2
    cells = {(x, y) for y, row in enumerate(art) for x, ch in enumerate(row) if ch in keys}
    return "".join("M" + "L".join(f"{ox + x * cell:g},{oy + y * cell:g}" for x, y in loop) + "z" for loop in outline(cells))


def vector(dp: int, size: float, paths: list[tuple[str, str]], note: str) -> str:
    body = "".join(f'\n    <path android:fillColor="{c}" android:pathData="{d}" />' for c, d in paths)
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!-- {note}. Generado por android/tools/make_icons.py -->\n'
            f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="{dp}dp"\n    android:height="{dp}dp"\n'
            f'    android:viewportWidth="{size:g}"\n    android:viewportHeight="{size:g}">{body}\n</vector>\n')


def write(rel: str, text: str) -> None:
    f = RES / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def main() -> None:
    # Lienzo de 108 con 72 visibles: a 2,5 por píxel cae en píxeles enteros en las densidades pares
    # y entra en el círculo seguro de 66.
    cell = 2.5
    for name, (p, c, w, bg) in PALETTES.items():
        write(f"drawable/ic_icon_{name}.xml", vector(108, 108, [(w, path("W", cell, 108)), (c, path("C", cell, 108)), (p, path("P", cell, 108))], f"Icono, paleta {name}"))
        write(f"mipmap-anydpi-v26/ic_launcher_{name}.xml",
              '<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
              f'    <background android:drawable="@color/icon_bg_{name}" />\n    <foreground android:drawable="@drawable/ic_icon_{name}" />\n'
              '    <monochrome android:drawable="@drawable/ic_icon_mask" />\n</adaptive-icon>\n')
        # Android 7: sin iconos adaptables, va con su propio fondo redondeado.
        square = "M22,8h56a14,14 0,0 1,14 14v56a14,14 0,0 1,-14 14h-56a14,14 0,0 1,-14 -14v-56a14,14 0,0 1,14 -14z"
        write(f"mipmap-anydpi/ic_launcher_{name}.xml",
              vector(48, 100, [(bg, square), (w, path("W", 3, 100)), (c, path("C", 3, 100)), (p, path("P", 3, 100))], f"Icono para Android 7, paleta {name}"))
    write("drawable/ic_icon_mask.xml", vector(108, 108, [("#FFFFFFFF", path("PCW", cell, 108))], "Monocromo (iconos temáticos)"))
    write("drawable/ic_stat_beatshell.xml", vector(24, 24, [("#FFFFFFFF", path("PCW", 1.1, 24))], "Icono de las notificaciones"))
    colors = "".join(f'    <color name="icon_bg_{n}">{v[3]}</color>\n' for n, v in PALETTES.items())
    write("values/icon_colors.xml", f'<?xml version="1.0" encoding="utf-8"?>\n<!-- Generado por android/tools/make_icons.py -->\n<resources>\n{colors}</resources>\n')


if __name__ == "__main__":
    main()
