"""Configuración persistente en JSON."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

from .paths import from_stored, to_stored
from .utils import atomic_write, config_dir, default_download_dir


@dataclass
class Settings:
    download_dir: str = field(default_factory=default_download_dir)
    listen_port: int = 0  # 0 = puerto aleatorio estable elegido en el primer arranque
    download_limit_kib: int = 0  # 0 = sin límite
    upload_limit_kib: int = 0
    max_connections: int = 800
    max_connections_per_torrent: int = 200
    max_uploads: int = 16
    active_downloads: int = 8
    active_seeds: int = 8
    encryption: int = 1  # 0 = forzada, 1 = preferida, 2 = desactivada
    enable_dht: bool = True
    enable_lsd: bool = True
    enable_upnp: bool = True
    enable_natpmp: bool = True
    add_public_trackers: bool = True
    preallocate: bool = False
    start_paused: bool = False
    seed_after_download: bool = True
    ratio_limit: float = 0.0  # 0 = sin límite (detener al alcanzar ratio)
    minimize_to_tray: bool = True
    close_to_tray: bool = False
    notify_on_complete: bool = True
    confirm_on_delete: bool = True
    show_add_dialog: bool = True
    clipboard_monitor: bool = True
    language: str = "auto"  # "auto", "es" o "en"
    window_geometry: str = ""
    window_state: str = ""
    header_state: str = ""
    splitter_state: str = ""

    @classmethod
    def path(cls) -> str:
        return os.path.join(config_dir(), "settings.json")

    @classmethod
    def load(cls, path: str | None = None) -> "Settings":
        path = path or cls.path()
        s = cls()
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return s
        if not isinstance(data, dict):
            return s
        for fdef in fields(cls):
            if fdef.name not in data:
                continue
            val = data[fdef.name]
            default = getattr(s, fdef.name)
            # Validar tipo para no romper la app con un JSON editado a mano.
            if isinstance(default, bool):
                if isinstance(val, bool):
                    setattr(s, fdef.name, val)
            elif isinstance(default, int):
                if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
                    setattr(s, fdef.name, val)
            elif isinstance(default, float):
                if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                    setattr(s, fdef.name, float(val))
            elif isinstance(default, str):
                if isinstance(val, str):
                    setattr(s, fdef.name, val)
        s.download_dir = from_stored(s.download_dir) or default_download_dir()
        if s.encryption not in (0, 1, 2):
            s.encryption = 1
        if s.listen_port > 65535:
            s.listen_port = 0
        return s

    def save(self, path: str | None = None) -> None:
        path = path or self.path()
        data = asdict(self)
        data["download_dir"] = to_stored(self.download_dir)
        atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"))
