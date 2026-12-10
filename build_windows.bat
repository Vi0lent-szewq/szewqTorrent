@echo off
REM ============================================================
REM  szewqTorrent - compilar szewqTorrent.exe en Windows
REM  Requisito: Python 3.10-3.13 de python.org (con el lanzador "py")
REM ============================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PYV="
for %%V in (3.12 3.13 3.11 3.10) do (
    if not defined PYV (
        py -%%V -c "import sys" >nul 2>nul && set "PYV=%%V"
    )
)
if not defined PYV (
    echo.
    echo [ERROR] No se encontro Python 3.10, 3.11, 3.12 o 3.13 de 64 bits.
    echo         Descargalo de https://www.python.org/downloads/windows/
    echo         y marca "Add python.exe to PATH" al instalar.
    pause
    exit /b 1
)
echo Usando Python %PYV%

if not exist ".venv-build\Scripts\python.exe" (
    py -%PYV% -m venv .venv-build || goto :error
)
set "PY=.venv-build\Scripts\python.exe"

"%PY%" -m pip install --upgrade pip || goto :error
"%PY%" -m pip install -r requirements-dev.txt || goto :error

echo.
echo === Compilando szewqTorrent.exe ===
"%PY%" -m PyInstaller --noconfirm --clean szewqTorrent.spec || goto :error

echo.
echo === Autoprueba del ejecutable ===
start "" /wait "dist\szewqTorrent.exe" --selftest
if errorlevel 1 (
    echo [ERROR] La autoprueba del ejecutable fallo.
    goto :error
)

echo.
echo ============================================================
echo  LISTO:  dist\szewqTorrent.exe
echo ============================================================
pause
exit /b 0

:error
echo.
echo [ERROR] La compilacion fallo. Revisa los mensajes de arriba.
pause
exit /b 1
