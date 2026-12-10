"""Funciones de formato y utilidades sin dependencias de Qt."""
from __future__ import annotations

import os
import re
import shutil

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def fmt_size(num: float) -> str:
    """Bytes a texto legible (base 1024)."""
    if num is None or num < 0:
        return "-"
    n = float(num)
    for unit in _UNITS:
        if n < 1024.0 or unit == _UNITS[-1]:
            if unit == "B":
                return f"{int(n)} B"
            return f"{n:.2f} {unit}" if n < 100 else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PB"  # pragma: no cover


def fmt_speed(bps: float) -> str:
    if not bps or bps <= 0:
        return ""
    return fmt_size(bps) + "/s"


def fmt_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0 or seconds == float("inf"):
        return "∞"
    s = int(seconds)
    if s == 0:
        return "0s"
    if s >= 100 * 86400:
        return "∞"
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def fmt_ratio(r: float) -> str:
    if r == float("inf"):
        return "∞"
    return f"{r:.2f}"


def eta_seconds(total_wanted: int, done: int, rate: float) -> float | None:
    remaining = max(0, total_wanted - done)
    if remaining == 0:
        return 0
    if rate <= 0:
        return None
    return remaining / rate


_MAGNET_RE = re.compile(r"magnet:\?[^\s\"'<>]+", re.IGNORECASE)
_HASH_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64}|[A-Z2-7]{32})$")


def extract_magnet(text: str) -> str | None:
    """Devuelve el primer enlace magnet del texto, o lo construye a partir de un info-hash."""
    if not text:
        return None
    text = text.strip()
    m = _MAGNET_RE.search(text)
    if m:
        return m.group(0)
    if _HASH_RE.match(text):
        prefix = "urn:btmh:1220" if len(text) == 64 else "urn:btih:"
        return f"magnet:?xt={prefix}{text}"
    return None


def free_space(path: str) -> int:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return -1


def default_download_dir() -> str:
    from .paths import default_download_dir as _d
    return _d()


def config_dir() -> str:
    """Carpeta de datos (portable junto al ejecutable; ver paths.py)."""
    from .paths import data_dir
    return data_dir()


def atomic_write(path: str, data: bytes) -> None:
    """Escribe un archivo de forma atómica (no se corrompe si se corta la luz)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
