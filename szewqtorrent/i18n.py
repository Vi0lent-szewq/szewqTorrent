"""Traducciones de la interfaz (español / inglés).

Los textos se escriben en español en el código, envueltos en ``tr()``. El inglés está en
``i18n_en.py``. Las pruebas comprueban que todo texto de ``tr()`` tiene traducción y que los
marcadores ``{nombre}`` coinciden.
"""
from __future__ import annotations

LANGUAGES = {"es": "Español", "en": "English"}

_lang = "es"


def detect_system_language() -> str:
    try:
        from PySide6.QtCore import QLocale
        return "es" if QLocale.system().language() == QLocale.Language.Spanish else "en"
    except Exception:
        return "en"


def resolve(lang: str) -> str:
    return lang if lang in LANGUAGES else detect_system_language()


def set_language(lang: str) -> str:
    """Activa un idioma ("es", "en" o "auto"). Devuelve el idioma efectivo."""
    global _lang
    _lang = resolve(lang)
    return _lang


def language() -> str:
    return _lang


def tr(text: str, **kwargs) -> str:
    if _lang == "en":
        from .i18n_en import EN
        text = EN.get(text, text)
    return text.format(**kwargs) if kwargs else text


def install_qt_translator(app) -> None:
    """Traduce los textos propios de Qt (botones Sí/No, diálogos de archivos…)."""
    if _lang == "en":
        return
    try:
        from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        t = QTranslator(app)
        if t.load(QLocale(QLocale.Language.Spanish), "qtbase", "_", path):
            app.installTranslator(t)
            app._szewq_translator = t  # mantener referencia
    except Exception:
        pass


def N_(text: str) -> str:
    """Marca un texto para traducir más tarde con tr() (constantes de módulo)."""
    return text


def fmt_datetime(t: float) -> str:
    import time
    fmt = "%Y-%m-%d %H:%M" if _lang == "en" else "%d/%m/%Y %H:%M"
    return time.strftime(fmt, time.localtime(t))


def tr_lang(lang: str, text: str, **kwargs) -> str:
    """Traduce a un idioma concreto sin cambiar el idioma activo."""
    if lang == "en":
        from .i18n_en import EN
        text = EN.get(text, text)
    return text.format(**kwargs) if kwargs else text
