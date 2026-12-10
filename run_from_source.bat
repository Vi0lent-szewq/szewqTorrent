@echo off
REM Ejecuta szewqTorrent directamente desde el codigo (sin compilar).
cd /d "%~dp0"
if not exist ".venv-build\Scripts\python.exe" (
    py -3.12 -m venv .venv-build || py -m venv .venv-build
    ".venv-build\Scripts\python.exe" -m pip install -r requirements.txt
)
start "" ".venv-build\Scripts\pythonw.exe" -m szewqtorrent %*
