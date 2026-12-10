"""Asociación de .torrent y magnet: en Windows (solo usuario actual, sin admin)."""
from __future__ import annotations

import os
import sys

from .i18n import tr


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.isfile(pyw):
        exe = pyw
    return f'"{exe}" -m szewqtorrent "%1"'


def associate() -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, tr("Solo disponible en Windows.")
    try:
        import ctypes
        import winreg

        cmd = launch_command()
        icon = sys.executable + ",0"
        root = winreg.HKEY_CURRENT_USER

        def setkey(path, value=None, name=""):
            k = winreg.CreateKeyEx(root, path, 0, winreg.KEY_WRITE)
            if value is not None:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            winreg.CloseKey(k)

        prog = r"Software\Classes\szewqTorrent.torrent"
        setkey(prog, tr("Archivo torrent"))
        setkey(prog + r"\DefaultIcon", icon)
        setkey(prog + r"\shell\open\command", cmd)
        setkey(r"Software\Classes\.torrent", "szewqTorrent.torrent")
        setkey(r"Software\Classes\.torrent", "application/x-bittorrent", "Content Type")
        setkey(r"Software\Classes\.torrent\OpenWithProgids", "", "szewqTorrent.torrent")

        mag = r"Software\Classes\magnet"
        setkey(mag, "URL:Magnet link")
        setkey(mag, "", "URL Protocol")
        setkey(mag + r"\DefaultIcon", icon)
        setkey(mag + r"\shell\open\command", cmd)

        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
        return True, tr("Listo. Los archivos .torrent y los enlaces magnet se abrirán con szewqTorrent.\n"
                        "Si Windows pregunta qué aplicación usar, elige szewqTorrent.")
    except Exception as e:  # pragma: no cover - solo Windows
        return False, tr("No se pudo registrar la asociación:\n{error}", error=e)
