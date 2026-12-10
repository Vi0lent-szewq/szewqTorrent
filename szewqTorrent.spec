# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec de szewqTorrent: un único .exe con ventana (sin consola).
import glob
import os
import sys

import PySide6

block_cipher = None
binaries = []
if sys.platform == "win32":
    # Runtime de Visual C++ que necesita libtorrent (lo trae PySide6; así no hace falta instalarlo aparte).
    pyside_dir = os.path.dirname(PySide6.__file__)
    for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        for path in glob.glob(os.path.join(pyside_dir, name)):
            binaries.append((path, "."))

QT_EXCLUDES = [
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuick3D",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.Qt3DCore", "PySide6.Qt3DRender",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtBluetooth",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtSvgWidgets", "PySide6.QtXml", "PySide6.QtConcurrent",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech",
    "PySide6.QtHttpServer", "PySide6.QtNfc", "PySide6.QtStateMachine", "PySide6.QtUiTools",
]

a = Analysis(
    ["run.py"],
    pathex=["."],
    binaries=binaries,
    datas=[("assets/icon.ico", "assets"), ("assets/icon.png", "assets")],
    hiddenimports=["libtorrent", "PySide6.QtSvg", "PySide6.QtNetwork"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "PIL", "numpy"] + QT_EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="szewqTorrent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX provoca falsos positivos de antivirus y fallos con Qt
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon="assets/icon.ico",
    version="version_info.txt" if sys.platform == "win32" else None,
)
