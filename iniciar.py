"""Arranque local de Ventas Físicas en Linux, Windows y macOS."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
BACKEND = RAIZ / "backend"
ENTORNO = RAIZ / ".venv"


def ejecutar(args, env, cwd=RAIZ):
    subprocess.run([str(a) for a in args], cwd=cwd, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(
        description="Iniciar la caja registradora académica"
    )
    parser.add_argument(
        "--postgres",
        action="store_true",
        help="Usar PostgreSQL configurado mediante DB_*",
    )
    parser.add_argument("--puerto", default=8000, type=int)
    parser.add_argument("--almacen", action="store_true", help="Conectar al almacén sandbox local (puerto 8001).")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("Se necesita Python 3.10 o superior.")
    env = os.environ.copy()
    env["DB_ENGINE"] = "postgresql" if args.postgres else "sqlite"
    env.setdefault("DJANGO_DEBUG", "True")
    if args.almacen:
        env.setdefault("ALMACEN_URL", "http://127.0.0.1:8001")
        env.setdefault("ALMACEN_TOKEN", "pos-local-demo-2026-cambiar-para-produccion")
        env.setdefault("ALMACEN_EMPRESA", "Local principal")
    python = ENTORNO / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(ENTORNO)
    req = BACKEND / "requirements.txt"
    marca = ENTORNO / "dependencias-caja"
    huella = hashlib.sha256(req.read_bytes()).hexdigest()
    if not marca.is_file() or marca.read_text() != huella:
        ejecutar([python, "-m", "pip", "install", "-r", req], env)
        marca.write_text(huella)
    if not (RAIZ / "frontend/dist/index.html").is_file():
        npm = shutil.which("npm")
        if not npm:
            parser.error(
                "Para compilar desde Git instala Node.js 22 y npm. El ZIP de entrega incluye la interfaz compilada."
            )
        ejecutar([npm, "ci"], env, RAIZ / "frontend")
        ejecutar([npm, "run", "build"], env, RAIZ / "frontend")
    ejecutar([python, "manage.py", "migrate"], env, BACKEND)
    ejecutar([python, "manage.py", "preparar_caja"], env, BACKEND)
    print(
        f"Abre http://127.0.0.1:{args.puerto} e ingresa con el usuario cajero.",
        flush=True,
    )
    ejecutar(
        [python, "manage.py", "runserver", f"127.0.0.1:{args.puerto}", "--noreload"],
        env,
        BACKEND,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode)
