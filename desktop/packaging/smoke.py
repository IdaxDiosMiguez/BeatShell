"""Prueba de humo del ejecutable ya construido (la usa CI).

Arranca la app sin pantalla, espera unos segundos y comprueba que llegó a cargarlo todo.
En CI no suele haber tarjeta de sonido: un error de audio se avisa, pero no falla la prueba.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"


# La consola de Windows usa cp1252 y no sabe imprimir → ✔ ✖.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def executable() -> Path:
    if sys.platform == "darwin":
        return DIST / "BeatShell.app" / "Contents" / "MacOS" / "BeatShell"
    return DIST / "BeatShell" / ("BeatShell.exe" if sys.platform == "win32" else "BeatShell")


def selftest(seconds: int, **extra: str) -> tuple[int, dict | None]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "selftest.json"
        env = dict(os.environ, BEATSHELL_HOME=str(Path(tmp) / "home"), BEATSHELL_SELFTEST=str(out),
                   BEATSHELL_SELFTEST_SECONDS=str(seconds), **extra)
        code = subprocess.run([str(executable())], env=env, timeout=seconds + 80,
                              check=False).returncode
        data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    if data is not None:
        print(json.dumps(data, indent=1, ensure_ascii=False))
    return code, data


def long_playlist(ref: str, total: int) -> int:
    """Una playlist de más de 100 canciones, leída de la web con el visor del sistema."""
    # Con pantalla de verdad: el visor del sistema no pinta en «offscreen».
    _code, data = selftest(90, BEATSHELL_SELFTEST_SPOTIFY=ref)
    if data is None:
        print("✖ la app no llegó a escribir el informe")
        return 1
    if not data.get("webview"):
        print("! sin visor web en este sistema: las playlists largas se quedan en 100")
        return 0
    if data.get("spotify_songs") != total:
        print(f"✖ playlist larga: {data.get('spotify_songs')} de {total} canciones")
        return 1
    print(f"✔ playlist larga entera ({total} canciones)")
    return 0


def main() -> int:
    if len(sys.argv) == 3:
        return long_playlist(sys.argv[1], int(sys.argv[2]))
    code, data = selftest(10, QT_QPA_PLATFORM="offscreen")
    if data is None:
        print("✖ la app no llegó a escribir el informe")
        return 1
    if not data.get("booted"):
        print("✖ no terminó de arrancar")
        return 1
    if code:
        print(f"✖ se cayó al cerrarse (código {code})")
        return 1
    if data.get("engine_error"):
        print("! sin audio en esta máquina (normal en CI):", data["engine_error"])
    print("✔ arranca bien")
    return 0


if __name__ == "__main__":
    sys.exit(main())
