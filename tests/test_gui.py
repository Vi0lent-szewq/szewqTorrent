"""Prueba de la ventana principal sin pantalla (QT_QPA_PLATFORM=offscreen)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from szewqtorrent.engine import Engine
from szewqtorrent.models import COL
from szewqtorrent.settings import Settings
from szewqtorrent.ui.dialogs import AddTorrentDialog, MagnetDialog, PreferencesDialog
from szewqtorrent.ui.main_window import MainWindow

from test_engine import make_torrent, pump


def test_main_window_flow(app, tmp_path, monkeypatch):
    monkeypatch.setattr(Settings, "path", classmethod(lambda cls: str(tmp_path / "settings.json")))
    tmp = str(tmp_path)
    src = os.path.join(tmp, "src")
    t1 = make_torrent(src, "uno", 2 * 1024 * 1024)
    t2 = make_torrent(src, "dos", 1 * 1024 * 1024)

    seeder = Engine(Settings(download_dir=src, listen_port=1), data_dir=os.path.join(tmp, "s"),
                    listen_interfaces="127.0.0.1:0", local_only=True)
    seeder.start()
    seeder.add_torrent_file(t1)
    seeder.add_torrent_file(t2)
    assert pump(app, lambda: len(seeder.views) == 2 and all(v.seeding for v in seeder.views.values()), 20)

    s = Settings(download_dir=os.path.join(tmp, "dl"), listen_port=1, show_add_dialog=False,
                 confirm_on_delete=False, clipboard_monitor=False)
    eng = Engine(s, data_dir=os.path.join(tmp, "c"), listen_interfaces="127.0.0.1:0", local_only=True)
    win = MainWindow(eng, s)
    eng.start()
    win.show()
    assert win.stack.currentWidget() is win.empty
    assert not win.details.isVisible()

    win.open_items([t1, t2, "magnet:?xt=urn:btih:" + "9" * 40 + "&dn=mag", "/no/existe.torrent", ""])
    assert pump(app, lambda: win.model.rowCount() == 3, 10)
    assert win.stack.currentWidget() is win.table
    assert win.details.isVisible()
    for tid in list(eng.handles):
        if tid != "9" * 40:
            eng.handles[tid].connect_peer(("127.0.0.1", seeder.session.listen_port()))
    assert pump(app, lambda: sum(1 for v in eng.views.values() if v.finished) == 2, 30)
    pump(app, lambda: False, 1.2)

    # Filtros y búsqueda
    win.sidebar.setCurrentRow(3)  # completados
    assert win.proxy.rowCount() == 2
    win.sidebar.setCurrentRow(0)
    win.search.setText("uno")
    assert win.proxy.rowCount() == 1
    win.search.clear()
    assert win.proxy.rowCount() == 3
    assert "Todos   3" == win._filter_items["all"].text()

    # Seleccionar y recorrer pestañas de detalle
    tid1 = next(t for t, v in eng.views.items() if v.name == "uno")
    win.select(tid1)
    assert win.selected_ids() == [tid1]
    assert win.a_remove.isEnabled()
    for i in range(win.details.count()):
        win.details.setCurrentIndex(i)
        win.details.refresh(force=True)
        app.processEvents()
    win.details.setCurrentWidget(win.details.files)
    win.details.refresh(force=True)
    assert len(win.details.files._files) == 2
    # Desmarcar un archivo => prioridad 0 en el motor
    item = win.details.files._files[1]
    item.setCheckState(0, Qt.Unchecked)
    assert pump(app, lambda: eng.handles[tid1].file_priority(1) == 0, 5)
    item.setCheckState(0, Qt.Checked)
    assert pump(app, lambda: eng.handles[tid1].file_priority(1) == 4, 5)

    # Pausar / reanudar desde las acciones
    win.a_pause.trigger()
    assert pump(app, lambda: eng.views[tid1].paused, 10)
    assert pump(app, lambda: win.a_resume.isEnabled(), 5)
    win.a_resume.trigger()
    assert pump(app, lambda: not eng.views[tid1].paused, 10)

    # Ordenar por columna sin errores
    for c in range(len(COL)):
        win.table.sortByColumn(c, Qt.DescendingOrder)
        app.processEvents()

    # Copiar magnet
    win.select(tid1)
    win.a_magnet_copy.trigger()
    assert QApplication.clipboard().text().startswith("magnet:?")

    # Preferencias: guardar cambia ajustes y se aplican al motor
    dlg = PreferencesDialog(s, win)
    dlg.down.setValue(500)
    dlg._accept()
    assert s.download_limit_kib == 500
    eng.apply_settings()
    assert eng.session.get_settings()["download_rate_limit"] == 500 * 1024
    win._update_limits_btn()
    assert "Límite" in win.btn_limits.text()

    # Diálogos de añadir
    import libtorrent as lt
    d = AddTorrentDialog(s, ti=lt.torrent_info(t1), parent=win)
    assert d.file_priorities() == [4] * lt.torrent_info(t1).num_files() or len(d.file_priorities()) >= 2
    d.tree.set_all(False)
    assert d.tree.selected_size() == 0
    d.tree.set_all(True)
    assert d.tree.selected_size() > 2 * 1024 * 1024
    m = MagnetDialog("hola\nmagnet:?xt=urn:btih:" + "1" * 40 + "\n" + "2" * 40, win)
    assert len(m.magnets()) == 2

    # Eliminar
    win.select(tid1)
    win.remove_selected()
    assert pump(app, lambda: win.model.rowCount() == 2, 5)
    assert tid1 not in eng.handles

    win.quit_app()
    seeder.shutdown()
    assert os.path.isfile(str(tmp_path / "settings.json"))


def test_engine_error_does_not_block(app, tmp_path):
    """Un error del motor muestra un aviso no modal (antes un QMessageBox modal podía bloquear)."""
    from PySide6.QtCore import QTimer

    s = Settings(download_dir=str(tmp_path / "dl"), listen_port=1, clipboard_monitor=False)
    eng = Engine(s, data_dir=str(tmp_path / "c"), listen_interfaces="127.0.0.1:0", local_only=True)
    win = MainWindow(eng, s)
    win.show()
    done = []
    QTimer.singleShot(0, lambda: (eng.message.emit("error", "fallo de prueba"), done.append(True)))
    assert pump(app, lambda: done, 5), "el aviso de error bloqueó la ventana"
    assert win._error_box.isVisible() and not win._error_box.isModal()
    eng.message.emit("error", "otro fallo")
    assert win._error_box.text() == "otro fallo"
    win._error_box.close()
    win._quitting = True
    eng.shutdown()
    win.close()
