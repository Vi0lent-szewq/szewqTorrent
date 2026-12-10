"""Traducciones: todo texto de tr() tiene inglés, con los mismos marcadores, y nada queda sin envolver."""
import ast
import glob
import os
import re
import string

from szewqtorrent import i18n
from szewqtorrent.i18n_en import EN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = sorted(glob.glob(os.path.join(ROOT, "szewqtorrent", "**", "*.py"), recursive=True))
ACCENTS = re.compile(r"[áéíóúñ¿¡ÁÉÍÓÚÑ]")


def _parents(tree):
    parents = {}
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            parents[ch] = node
    return parents


def _tr_literals():
    found = {}
    for path in SOURCES:
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("tr", "N_", "tr_lang"):
                idx = 1 if node.func.id == "tr_lang" else 0
                arg = node.args[idx]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.setdefault(arg.value, f"{os.path.basename(path)}:{node.lineno}")
    return found


def _fields(s):
    return sorted({f for _, f, _, _ in string.Formatter().parse(s) if f})


def test_every_text_has_english():
    missing = {t: where for t, where in _tr_literals().items() if t not in EN}
    assert not missing, "Sin traducción:\n" + "\n".join(f"{w}: {t!r}" for t, w in missing.items())


def test_placeholders_match():
    bad = [(k, v) for k, v in EN.items() if _fields(k) != _fields(v)]
    assert not bad, bad


def test_no_stale_english_entries():
    used = set(_tr_literals())
    stale = [k for k in EN if k not in used]
    assert not stale, f"Traducciones que ya no se usan: {stale}"


def test_no_untranslated_spanish_literals():
    """Cualquier texto con tildes/ñ fuera de tr() (salvo docstrings, comentarios y registros) es un olvido."""
    problems = []
    for path in SOURCES:
        if path.endswith(("i18n_en.py", "i18n.py")):  # nombres de idioma en su propio idioma
            continue
        tree = ast.parse(open(path, encoding="utf-8").read())
        parents = _parents(tree)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str) and ACCENTS.search(node.value)):
                continue
            p = parents.get(node)
            if isinstance(p, ast.Expr):
                continue  # docstring
            q, ok = node, False
            while q in parents:
                q = parents[q]
                if isinstance(q, ast.Call):
                    f = q.func
                    if getattr(f, "id", None) in ("tr", "N_", "tr_lang"):
                        ok = True
                        break
                    if isinstance(f, ast.Attribute) and getattr(f.value, "id", "") == "log":
                        ok = True
                        break
            if not ok:
                problems.append(f"{os.path.basename(path)}:{node.lineno}: {node.value!r}")
    assert not problems, "\n".join(problems)


def test_tr_switches_language():
    try:
        i18n.set_language("en")
        assert i18n.tr("Añadir torrent") == "Add torrent"
        assert i18n.tr("Espacio libre: {size}", size="1 GB") == "Free space: 1 GB"
        i18n.set_language("es")
        assert i18n.tr("Añadir torrent") == "Añadir torrent"
        assert i18n.tr_lang("en", "Más tarde") == "Later"
        assert i18n.set_language("xx") in ("es", "en")
    finally:
        i18n.set_language("es")


def test_window_in_english(app, tmp_path):
    from szewqtorrent.engine import Engine
    from szewqtorrent.settings import Settings
    from szewqtorrent.ui.dialogs import AboutDialog, PreferencesDialog
    from szewqtorrent.ui.main_window import MainWindow

    i18n.set_language("en")
    try:
        s = Settings(download_dir=str(tmp_path / "dl"), listen_port=1, clipboard_monitor=False)
        eng = Engine(s, data_dir=str(tmp_path / "c"), listen_interfaces="127.0.0.1:0", local_only=True)
        win = MainWindow(eng, s)
        assert win.a_add.text() == "Add torrent"
        assert win._filter_items["all"].text() == "All"
        assert win.model.headerData(0, __import__("PySide6.QtCore").QtCore.Qt.Horizontal) == "Name"
        prefs = PreferencesDialog(s, win)
        assert prefs.windowTitle() == "Preferences"
        assert prefs.lang.findData("en") >= 0
        prefs.lang.setCurrentIndex(prefs.lang.findData("en"))
        prefs._accept()
        assert s.language == "en"
        assert AboutDialog(win).windowTitle() == "About szewqTorrent"
        win._quitting = True
        eng.shutdown()
        win.close()
    finally:
        i18n.set_language("es")
