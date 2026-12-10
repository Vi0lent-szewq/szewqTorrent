"""Punto de entrada de szewqTorrent."""
from __future__ import annotations

import getpass
import hashlib
import logging
import logging.handlers
import os
import sys
import traceback


def _setup_logging(cfg_dir: str) -> None:
    os.makedirs(cfg_dir, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(cfg_dir, "szewqTorrent.log"), maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None and not getattr(sys, "frozen", False):
        root.addHandler(logging.StreamHandler())


def _server_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return "szewqTorrent-" + hashlib.sha1(user.encode("utf-8", "replace")).hexdigest()[:12]


def _send_to_running(name: str, items: list[str]) -> bool:
    """Si ya hay una instancia abierta le pasamos los argumentos y salimos."""
    from PySide6.QtNetwork import QLocalSocket

    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(500):
        return False
    payload = ("\n".join(items) if items else "__show__").encode("utf-8") + b"\n\0"
    sock.write(payload)
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def _selftest() -> int:
    """Comprueba que el ejecutable empaquetado funciona (motor, Qt, SVG). Código 0 = OK."""
    import tempfile

    from PySide6.QtWidgets import QApplication

    from .engine import Engine
    from .settings import Settings
    from .ui import theme
    from .ui.main_window import MainWindow

    tmp = tempfile.mkdtemp(prefix="szewq_selftest_")
    try:
        app = QApplication.instance() or QApplication([sys.argv[0]])
        theme.apply_theme(app)
        s = Settings(download_dir=os.path.join(tmp, "dl"), listen_port=1, show_add_dialog=False,
                     clipboard_monitor=False)
        eng = Engine(s, data_dir=os.path.join(tmp, "cfg"), listen_interfaces="127.0.0.1:0", local_only=True)
        win = MainWindow(eng, s)
        eng.start()
        win.show()
        eng.add_magnet("magnet:?xt=urn:btih:" + "a" * 40 + "&dn=selftest")
        import time
        end = time.monotonic() + 3
        while time.monotonic() < end and win.model.rowCount() == 0:
            app.processEvents()
            time.sleep(0.02)
        ok = win.model.rowCount() == 1 and not theme.app_icon().isNull()
        win._quitting = True
        eng.shutdown()
        win.close()
        return 0 if ok else 2
    except Exception:
        if sys.stderr is not None:
            traceback.print_exc()
        return 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if "--selftest" in argv:
        return _selftest()
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QMessageBox

    from . import APP_NAME, APP_VERSION
    from .utils import config_dir

    cfg = config_dir()
    _setup_logging(cfg)
    log = logging.getLogger("szewqtorrent")

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("szewq.szewqTorrent")
        except Exception:
            pass

    items = [a for a in argv[1:] if not a.startswith("-")]
    name = _server_name()
    if _send_to_running(name, items):
        return 0

    from PySide6.QtNetwork import QLocalServer

    from .engine import Engine
    from .i18n import install_qt_translator, set_language, tr
    from .settings import Settings
    from .ui import theme
    from .ui.main_window import MainWindow

    theme.apply_theme(app)
    app.setWindowIcon(theme.app_icon())

    def excepthook(etype, value, tb):
        msg = "".join(traceback.format_exception(etype, value, tb))
        log.error("Excepción no controlada:\n%s", msg)
        try:
            QMessageBox.critical(None, APP_NAME, tr("Ocurrió un error inesperado:\n\n{error}\n\nDetalles en: {log}",
                                                error=value, log=os.path.join(cfg, "szewqTorrent.log")))
        except Exception:
            pass

    sys.excepthook = excepthook

    settings = Settings.load()
    set_language(settings.language)
    install_qt_translator(app)
    try:
        os.makedirs(settings.download_dir, exist_ok=True)
    except OSError:
        from .utils import default_download_dir
        settings.download_dir = default_download_dir()
        os.makedirs(settings.download_dir, exist_ok=True)

    try:
        engine = Engine(settings)
    except Exception as e:
        log.exception("No se pudo iniciar el motor")
        QMessageBox.critical(None, APP_NAME, tr("No se pudo iniciar el motor BitTorrent:\n{error}", error=e))
        return 1

    win = MainWindow(engine, settings)

    server = QLocalServer()
    QLocalServer.removeServer(name)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(name):
        log.warning("No se pudo crear el servidor de instancia única: %s", server.errorString())

    def on_conn():
        sock = server.nextPendingConnection()
        if sock is None:
            return
        buf = bytearray()

        def read():
            buf.extend(bytes(sock.readAll()))
            if buf.endswith(b"\0"):
                text = bytes(buf[:-1]).decode("utf-8", "replace")
                lines = [l for l in text.splitlines() if l.strip()]
                win.show_normal()
                win.open_items([l for l in lines if l != "__show__"])
                sock.disconnectFromServer()

        sock.readyRead.connect(read)
        sock.disconnected.connect(sock.deleteLater)

    server.newConnection.connect(on_conn)

    engine.start()
    win.show()
    if items:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(300, lambda: win.open_items(items))

    app.aboutToQuit.connect(lambda: (engine.shutdown(), server.close()))
    rc = app.exec()
    server.close()
    if win.restart_requested:
        _restart()
    return rc


def _restart() -> None:
    """Vuelve a abrir szewqTorrent (p. ej. tras cambiar el idioma)."""
    from PySide6.QtCore import QProcess, QProcessEnvironment

    proc = QProcess()
    if getattr(sys, "frozen", False):
        proc.setProgram(sys.executable)
        proc.setArguments([])
    else:
        proc.setProgram(sys.executable)
        proc.setArguments(["-m", "szewqtorrent"])
        proc.setWorkingDirectory(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env = QProcessEnvironment.systemEnvironment()
    # PyInstaller >= 6.9: que el nuevo proceso se comporte como uno nuevo (su propia extracción).
    env.insert("PYINSTALLER_RESET_ENVIRONMENT", "1")
    proc.setProcessEnvironment(env)
    proc.startDetached()


if __name__ == "__main__":
    sys.exit(main())
