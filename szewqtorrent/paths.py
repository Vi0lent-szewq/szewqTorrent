"""Rutas de la aplicación en modo portable.

szewqTorrent es siempre portable: guarda ajustes, datos de reanudación y registro en
``szewqTorrent_data`` junto al ejecutable, y descarga por defecto en ``Descargas`` junto a él.
Así puede llevarse en un USB. Las rutas dentro de la carpeta de la app se guardan como
relativas (prefijo ``@app``), de modo que siguen funcionando aunque cambie la letra de la unidad.

Si la carpeta del ejecutable no permite escribir (p. ej. ``C:\\Program Files``), se usa
``%APPDATA%\\szewqTorrent`` como respaldo.
"""
from __future__ import annotations

import os
import sys
import uuid
from functools import lru_cache

APP_PREFIX = "@app"
DATA_DIRNAME = "szewqTorrent_data"
DOWNLOADS_DIRNAME = "Descargas"


def app_dir() -> str:
    """Carpeta del ejecutable (empaquetado) o raíz del proyecto (desde el código)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _legacy_config_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "szewqTorrent")


def _writable(folder: str) -> bool:
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, f".write_test_{uuid.uuid4().hex}")
        with open(probe, "wb") as f:
            f.write(b"ok")
        os.remove(probe)
        return True
    except OSError:
        return False


@lru_cache(maxsize=1)
def _resolve() -> tuple[str, bool]:
    """(carpeta de datos, es_portable)."""
    override = os.environ.get("SZEWQ_DATA_DIR")
    if override:
        return os.path.abspath(override), False
    portable = os.path.join(app_dir(), DATA_DIRNAME)
    if _writable(portable):
        return portable, True
    return _legacy_config_dir(), False


def data_dir() -> str:
    return _resolve()[0]


def is_portable() -> bool:
    return _resolve()[1]


def default_download_dir() -> str:
    if is_portable():
        return os.path.join(app_dir(), DOWNLOADS_DIRNAME)
    home = os.path.expanduser("~")
    for name in ("Downloads", "Descargas"):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            return os.path.join(p, "szewqTorrent")
    return os.path.join(home, "szewqTorrent")


def _inside(path: str, base: str) -> bool:
    try:
        p = os.path.normcase(os.path.abspath(path))
        b = os.path.normcase(os.path.abspath(base))
        return os.path.commonpath([p, b]) == b
    except ValueError:  # unidades distintas en Windows
        return False


def to_stored(path: str, base: str | None = None) -> str:
    """Ruta absoluta -> forma guardada (relativa a la app si está dentro de ella)."""
    if not path or path.startswith(APP_PREFIX):
        return path
    if base is None:
        if not is_portable():
            return path
        base = app_dir()
    if _inside(path, base):
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(base))
        return APP_PREFIX if rel == "." else APP_PREFIX + "/" + rel.replace("\\", "/")
    return path


def from_stored(path: str, base: str | None = None) -> str:
    """Forma guardada -> ruta absoluta en esta máquina/unidad."""
    if not path or not path.startswith(APP_PREFIX):
        return path
    base = base or app_dir()
    rest = path[len(APP_PREFIX):].lstrip("/\\")
    return os.path.normpath(os.path.join(base, *rest.split("/"))) if rest else os.path.normpath(base)
