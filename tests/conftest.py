import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging

import pytest


@pytest.fixture(autouse=True)
def no_logged_errors(caplog):
    """Falla la prueba si el motor registró alguna excepción interna."""
    caplog.set_level(logging.WARNING)
    yield
    bad = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert not bad, "\n".join(r.getMessage() + "\n" + (r.exc_text or "") for r in bad)


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    from szewqtorrent.ui import theme

    a = QApplication.instance() or QApplication([])
    theme.apply_theme(a)
    return a
