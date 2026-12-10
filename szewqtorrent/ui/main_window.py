"""Ventana principal de szewqTorrent."""
from __future__ import annotations

import os
import subprocess
import sys
import time

import libtorrent as lt
from PySide6.QtCore import QByteArray, QEvent, QItemSelectionModel, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QSizePolicy,
    QSplitter, QStackedWidget, QSystemTrayIcon, QTableView, QToolBar, QToolButton, QVBoxLayout,
    QWidget,
)

import logging

from .. import APP_NAME
from ..i18n import N_, tr, tr_lang
from ..engine import Engine, TorrentView
from ..models import COL, COLUMNS, FILTERS, TorrentFilterModel, TorrentModel, matches_filter
from ..settings import Settings
from ..utils import extract_magnet, fmt_size, fmt_speed, free_space
from . import theme
from .delegates import NameDelegate, ProgressDelegate
from .details import DetailsPanel
from .dialogs import (
    AboutDialog, AddTorrentDialog, LimitsDialog, MagnetDialog, PreferencesDialog, RemoveDialog,
    clipboard_magnet,
)
from .speed_graph import SpeedHistory

log = logging.getLogger(__name__)

FILTER_LABELS = {
    "all": (N_("Todos"), "all", theme.TEXT),
    "downloading": (N_("Descargando"), "down", theme.DOWN),
    "seeding": (N_("Compartiendo"), "seed", theme.ACCENT),
    "completed": (N_("Completados"), "check", theme.DOWN),
    "active": (N_("Activos"), "bolt", theme.WARN),
    "paused": (N_("Pausados"), "pause", theme.TEXT_DIM),
    "error": (N_("Con error"), "error", theme.ERROR),
}


class TorrentTable(QTableView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setMouseTracking(True)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setIconSize(QSize(10, 10))
        vh = self.verticalHeader()
        vh.hide()
        vh.setDefaultSectionSize(34)
        vh.setSectionResizeMode(QHeaderView.Fixed)
        hh = self.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setStretchLastSection(False)
        hh.setSectionsMovable(True)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)


class EmptyState(QFrame):
    def __init__(self, on_add, on_magnet, parent=None):
        super().__init__(parent)
        self.setObjectName("emptyState")
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(84, 84))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        t = QLabel(tr("Todavía no hay torrents"))
        t.setObjectName("h1")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet(f"color: {theme.TEXT};")
        lay.addWidget(t)
        d = QLabel(tr("Arrastra aquí archivos .torrent o enlaces magnet,\no usa los botones de abajo."))
        d.setAlignment(Qt.AlignCenter)
        lay.addWidget(d)
        row = QHBoxLayout()
        row.addStretch(1)
        from PySide6.QtWidgets import QPushButton
        b1 = QPushButton(theme.icon("file", "#ffffff"), "  " + tr("Abrir .torrent"))
        b1.setObjectName("primary")
        b1.clicked.connect(on_add)
        b2 = QPushButton(theme.icon("magnet"), "  " + tr("Pegar magnet"))
        b2.clicked.connect(on_magnet)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        lay.addSpacing(8)
        lay.addLayout(row)
        lay.addStretch(2)


class MainWindow(QMainWindow):
    def __init__(self, engine: Engine, settings: Settings):
        super().__init__()
        self.engine = engine
        self.settings = settings
        self._quitting = False
        self.restart_requested = False
        self._last_clip = ""
        self._recent_msgs: dict[str, float] = {}
        self.global_history = SpeedHistory()
        self.histories: dict[str, SpeedHistory] = {}

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(theme.app_icon())
        self.setAcceptDrops(True)
        self.resize(1280, 780)

        self.model = TorrentModel(self)
        self.proxy = TorrentFilterModel(self)
        self.proxy.setSourceModel(self.model)

        self._build_actions()
        self._build_toolbar()
        self._build_central()
        self._build_statusbar()
        self._build_tray()
        self._restore_state()

        e = engine
        e.torrent_added.connect(self._on_added)
        e.torrents_updated.connect(self._on_updated)
        e.torrent_removed.connect(self._on_removed)
        e.torrent_finished.connect(self._on_finished)
        e.session_stats.connect(self._on_stats)
        e.message.connect(self._on_message)

        self._update_actions()
        self._update_empty()

    # ================================================================ UI
    def _act(self, text, icon_name, slot, shortcut=None, color=theme.TEXT, tip=None) -> QAction:
        a = QAction(theme.icon(icon_name, color), text, self)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.WindowShortcut)
        a.setToolTip(tip or (f"{text} ({QKeySequence(shortcut).toString(QKeySequence.NativeText)})" if shortcut else text))
        self.addAction(a)
        return a

    def _build_actions(self) -> None:
        self.a_add = self._act(tr("Añadir torrent"), "file", self.add_torrent_dialog, "Ctrl+O", "#ffffff")
        self.a_magnet = self._act(tr("Añadir magnet"), "magnet", self.add_magnet_dialog, "Ctrl+U")
        self.a_resume = self._act(tr("Reanudar"), "play", self.resume_selected, None, theme.DOWN)
        self.a_pause = self._act(tr("Pausar"), "pause", self.pause_selected, None, theme.WARN)
        self.a_force = self._act(tr("Forzar inicio"), "bolt", self.force_selected, None, theme.WARN,
                                 tr("Iniciar ignorando la cola"))
        self.a_remove = self._act(tr("Eliminar"), "trash", self.remove_selected, "Del", theme.ERROR)
        self.a_remove_files = self._act(tr("Eliminar con archivos"), "trash", lambda: self.remove_selected(True),
                                        "Shift+Del", theme.ERROR)
        self.a_up = self._act(tr("Subir en la cola"), "up", lambda: self._each(self.engine.queue_up))
        self.a_down = self._act(tr("Bajar en la cola"), "down", lambda: self._each(self.engine.queue_down))
        self.a_top = self._act(tr("Al principio de la cola"), "top", lambda: self._each(self.engine.queue_top))
        self.a_bottom = self._act(tr("Al final de la cola"), "bottom", lambda: self._each(self.engine.queue_bottom))
        self.a_open = self._act(tr("Abrir carpeta"), "folder", self.open_selected_folder, "Ctrl+E")
        self.a_recheck = self._act(tr("Verificar datos"), "check", lambda: self._each(self.engine.recheck))
        self.a_reannounce = self._act(tr("Reanunciar"), "refresh", lambda: self._each(self.engine.reannounce))
        self.a_magnet_copy = self._act(tr("Copiar enlace magnet"), "copy", self.copy_magnet, "Ctrl+Shift+C")
        self.a_move = self._act(tr("Mover a otra carpeta…"), "folder", self.move_selected)
        self.a_limits = self._act(tr("Límite de velocidad…"), "speed", self.limit_selected)
        self.a_seq = QAction(tr("Descarga secuencial"), self)
        self.a_seq.setCheckable(True)
        self.a_seq.triggered.connect(self.toggle_sequential)
        self.a_pause_all = self._act(tr("Pausar todo"), "pause", self.engine.pause_all)
        self.a_resume_all = self._act(tr("Reanudar todo"), "play", self.engine.resume_all)
        self.a_prefs = self._act(tr("Preferencias"), "settings", self.preferences, "Ctrl+,")
        self.a_about = self._act(tr("Acerca de"), "info", lambda: AboutDialog(self).exec())
        self.a_quit = self._act(tr("Salir"), "power", self.quit_app, "Ctrl+Q")
        self.a_find = QAction(self)
        self.a_find.setShortcut(QKeySequence.Find)
        self.a_find.triggered.connect(lambda: (self.search.setFocus(), self.search.selectAll()))
        self.addAction(self.a_find)

    def _build_toolbar(self) -> None:
        tb = QToolBar(tr("Principal"), self)
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        tb.addAction(self.a_add)
        tb.widgetForAction(self.a_add).setObjectName("primary")
        tb.addAction(self.a_magnet)
        tb.addSeparator()
        for a in (self.a_resume, self.a_pause, self.a_remove):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_up, self.a_down):
            tb.addAction(a)
            tb.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonIconOnly)
        tb.addAction(self.a_open)
        tb.widgetForAction(self.a_open).setToolButtonStyle(Qt.ToolButtonIconOnly)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("Buscar torrents…") + "  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(theme.icon("search", theme.TEXT_DIM), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.proxy.set_text)
        tb.addWidget(self.search)
        menu_btn = QToolButton()
        menu_btn.setIcon(theme.icon("settings"))
        menu_btn.setToolTip(tr("Menú"))
        menu_btn.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(menu_btn)
        m.addAction(self.a_prefs)
        m.addSeparator()
        m.addAction(self.a_resume_all)
        m.addAction(self.a_pause_all)
        m.addSeparator()
        m.addAction(self.a_about)
        m.addAction(self.a_quit)
        menu_btn.setMenu(m)
        tb.addWidget(menu_btn)

    def _build_central(self) -> None:
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(200)
        self.sidebar.setIconSize(QSize(18, 18))
        self.sidebar.setFocusPolicy(Qt.NoFocus)
        self._filter_items: dict[str, QListWidgetItem] = {}
        for f in FILTERS:
            label, icon_name, color = FILTER_LABELS[f]
            it = QListWidgetItem(theme.icon(icon_name, color), tr(label))
            it.setData(Qt.UserRole, f)
            self.sidebar.addItem(it)
            self._filter_items[f] = it
        self.sidebar.setCurrentRow(0)
        self.sidebar.currentItemChanged.connect(self._on_filter)

        self.table = TorrentTable()
        self.table.setModel(self.proxy)
        self.table.setItemDelegateForColumn(COL["progress"], ProgressDelegate(self.table))
        self.table.setItemDelegateForColumn(COL["name"], NameDelegate(self.table))
        hh = self.table.horizontalHeader()
        widths = {"name": 360, "size": 90, "progress": 150, "status": 140, "down": 100, "up": 100,
                  "eta": 95, "seeds": 90, "peers": 90, "ratio": 60, "added": 130, "queue": 40}
        for key, w in widths.items():
            self.table.setColumnWidth(COL[key], w)
        hh.setSectionResizeMode(COL["name"], QHeaderView.Stretch)
        hh.setMinimumSectionSize(40)
        hh.setSortIndicator(COL["added"], Qt.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.setColumnHidden(COL["queue"], True)
        self.table.setColumnHidden(COL["added"], True)
        self.table.customContextMenuRequested.connect(self._table_menu)
        hh.customContextMenuRequested.connect(self._header_menu)
        self.table.doubleClicked.connect(lambda _i: self.open_selected_folder())
        self.table.selectionModel().selectionChanged.connect(self._on_selection)

        self.empty = EmptyState(self.add_torrent_dialog, self.add_magnet_dialog)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.table)

        self.details = DetailsPanel(self.engine)
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(self.details)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([480, 300])
        self.splitter.setChildrenCollapsible(False)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.sidebar)
        lay.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.lbl_down = QLabel("↓ 0 B/s")
        self.lbl_down.setObjectName("statDown")
        self.lbl_up = QLabel("↑ 0 B/s")
        self.lbl_up.setObjectName("statUp")
        self.lbl_dht = QLabel("DHT: 0")
        self.lbl_peers = QLabel(tr("Pares: {n}", n=0))
        self.lbl_disk = QLabel("")
        self.lbl_port = QLabel("")
        self.btn_limits = QToolButton()
        self.btn_limits.setIcon(theme.icon("speed", theme.TEXT_DIM))
        self.btn_limits.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_limits.clicked.connect(self.global_limits)
        self._update_limits_btn()
        for w in (self.lbl_port, self.lbl_dht, self.lbl_peers, self.lbl_disk, self.btn_limits,
                  self.lbl_down, self.lbl_up):
            sb.addPermanentWidget(w)

    def _build_tray(self) -> None:
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(theme.app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        m = QMenu()
        show = m.addAction(theme.icon("window"), tr("Mostrar szewqTorrent"))
        show.triggered.connect(self.show_normal)
        m.addSeparator()
        m.addAction(self.a_add)
        m.addAction(self.a_magnet)
        m.addSeparator()
        m.addAction(self.a_resume_all)
        m.addAction(self.a_pause_all)
        m.addSeparator()
        m.addAction(self.a_quit)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self.show_normal)
        self.tray.show()

    def _restore_state(self) -> None:
        s = self.settings
        try:
            if s.window_geometry:
                self.restoreGeometry(QByteArray.fromBase64(s.window_geometry.encode()))
            if s.header_state:
                self.table.horizontalHeader().restoreState(QByteArray.fromBase64(s.header_state.encode()))
            if s.splitter_state:
                self.splitter.restoreState(QByteArray.fromBase64(s.splitter_state.encode()))
        except Exception:
            pass

    def _save_state(self) -> None:
        s = self.settings
        s.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        s.header_state = bytes(self.table.horizontalHeader().saveState().toBase64()).decode()
        s.splitter_state = bytes(self.splitter.saveState().toBase64()).decode()
        try:
            s.save()
        except OSError:
            pass

    # ======================================================== selección
    def selected_ids(self) -> list[str]:
        ids = []
        for idx in self.table.selectionModel().selectedRows():
            src = self.proxy.mapToSource(idx)
            tid = self.model.id_at(src.row())
            if tid:
                ids.append(tid)
        return ids

    def current_id(self) -> str | None:
        idx = self.table.currentIndex()
        if idx.isValid() and self.table.selectionModel().isRowSelected(idx.row(), idx.parent()):
            return self.model.id_at(self.proxy.mapToSource(idx).row())
        ids = self.selected_ids()
        return ids[0] if ids else None

    def _each(self, fn) -> None:
        for tid in self.selected_ids():
            fn(tid)

    def _on_selection(self, *_):
        self._update_actions()
        self.details.set_torrent(self.current_id(), self._history_for)

    def _history_for(self, tid):
        if tid and tid in self.histories:
            v = self.model.view(tid)
            return self.histories[tid], (v.name if v else "")
        return self.global_history, tr("Velocidad global")

    def _update_actions(self) -> None:
        ids = self.selected_ids()
        has = bool(ids)
        views = [self.model.view(t) for t in ids]
        views = [v for v in views if v]
        any_paused = any(v.paused or v.category == "error" for v in views)
        any_running = any(not v.paused for v in views)
        for a in (self.a_remove, self.a_remove_files, self.a_up, self.a_down, self.a_top, self.a_bottom,
                  self.a_open, self.a_recheck, self.a_reannounce, self.a_magnet_copy, self.a_move,
                  self.a_limits, self.a_force, self.a_seq):
            a.setEnabled(has)
        self.a_resume.setEnabled(has and any_paused)
        self.a_pause.setEnabled(has and any_running)
        self.a_seq.setChecked(bool(views) and all(v.sequential for v in views))

    def _on_filter(self, cur, _prev):
        if cur:
            self.proxy.set_category(cur.data(Qt.UserRole))
            self._update_empty()

    # ========================================================== eventos motor
    def _on_added(self, v: TorrentView) -> None:
        self.model.add(v)
        self.histories.setdefault(v.id, SpeedHistory())
        self._update_counts()
        self._update_empty()

    def _on_updated(self, views: list) -> None:
        self.model.update(views)
        self._update_counts()
        cur = self.current_id()
        if cur and any(v.id == cur for v in views):
            self.details.refresh()
        self._update_actions()

    def _on_removed(self, tid: str) -> None:
        self.model.remove(tid)
        self.histories.pop(tid, None)
        self._update_counts()
        self._update_empty()
        self._on_selection()

    def _on_finished(self, tid: str, name: str) -> None:
        if self.settings.notify_on_complete and self.tray is not None:
            self.tray.showMessage(tr("Descarga completada"), name, theme.app_icon(), 6000)
        self.statusBar().showMessage("✔ " + tr("Completado: {name}", name=name), 8000)

    def _on_stats(self, st: dict) -> None:
        down, up = st["down_rate"], st["up_rate"]
        self.global_history.push(down, up)
        for tid, v in self.engine.views.items():
            h = self.histories.get(tid)
            if h is not None:
                h.push(v.down_rate, v.up_rate)
        self.lbl_down.setText(f"↓ {fmt_speed(down) or '0 B/s'}")
        self.lbl_up.setText(f"↑ {fmt_speed(up) or '0 B/s'}")
        self.lbl_dht.setText(tr("Nodos DHT: {n}", n=st["dht_nodes"]) if self.settings.enable_dht
                             else tr("DHT: desactivado"))
        self.lbl_peers.setText(tr("Pares: {n}", n=st["peers"]))
        self.lbl_port.setText(tr("Puerto: {port}", port=st["port"]) if st["port"] else tr("Puerto: cerrado"))
        free = free_space(self.settings.download_dir) if os.path.isdir(self.settings.download_dir) else -1
        self.lbl_disk.setText(tr("Libre: {size}", size=fmt_size(free)) if free >= 0 else "")
        title = APP_NAME
        if down or up:
            title = f"↓ {fmt_speed(down) or '0'}  ↑ {fmt_speed(up) or '0'} — {APP_NAME}"
        self.setWindowTitle(title)
        if self.tray is not None:
            self.tray.setToolTip(f"{APP_NAME}\n↓ {fmt_speed(down) or '0 B/s'}   ↑ {fmt_speed(up) or '0 B/s'}")
        if self.details.currentWidget() is self.details.graph:
            self.details.refresh()
        elif self.details.currentWidget() is not self.details.general:
            self.details.refresh()  # pares/trackers/archivos: 1 vez por segundo

    def _on_message(self, level: str, text: str) -> None:
        if level == "metadata":
            if text == self.current_id():
                self.details.refresh(force=True)
            return
        now = time.monotonic()
        if now - self._recent_msgs.get(text, -1e9) < 30:
            return
        self._recent_msgs[text] = now
        if level == "info":
            self.statusBar().showMessage(text, 6000)
        elif level == "warning":
            self.statusBar().showMessage("⚠ " + text.replace("\n", " "), 10000)
        else:
            log.warning("Error del motor: %s", text)
            self.statusBar().showMessage("✖ " + text.replace("\n", " "), 10000)
            if self.isVisible():
                self._show_error_box(text)
            elif self.tray is not None:
                self.tray.showMessage(APP_NAME, text, QSystemTrayIcon.Warning, 6000)

    def _show_error_box(self, text: str) -> None:
        """Aviso NO modal: los errores llegan en segundo plano y no deben bloquear la ventana."""
        box = getattr(self, "_error_box", None)
        if box is None:
            box = QMessageBox(QMessageBox.Warning, APP_NAME, "", QMessageBox.Ok, self)
            box.setWindowModality(Qt.NonModal)
            self._error_box = box
        box.setText(text)
        box.show()
        box.raise_()

    def _update_counts(self) -> None:
        counts = dict.fromkeys(FILTERS, 0)
        for v in self.model.views():
            for f in FILTERS:
                if matches_filter(v, f):
                    counts[f] += 1
        for f, it in self._filter_items.items():
            label = tr(FILTER_LABELS[f][0])
            txt = f"{label}   {counts[f]}" if counts[f] else label
            if it.text() != txt:
                it.setText(txt)

    def _update_empty(self) -> None:
        has = self.model.rowCount() > 0
        self.stack.setCurrentWidget(self.table if has else self.empty)
        self.details.setVisible(has)

    # ============================================================ añadir
    def add_torrent_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Abrir archivos .torrent"), "",
                                                tr("Archivos torrent") + " (*.torrent);;" + tr("Todos los archivos") + " (*)")
        for p in paths:
            self.add_torrent_path(p)

    def add_magnet_dialog(self) -> None:
        dlg = MagnetDialog(clipboard_magnet() if self.settings.clipboard_monitor else "", self)
        if dlg.exec():
            for m in dlg.magnets():
                self.add_magnet(m, ask=len(dlg.magnets()) == 1)

    def add_torrent_path(self, path: str) -> None:
        try:
            ti = lt.torrent_info(path)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, tr("No se pudo abrir el archivo torrent:\n{path}\n\n{error}", path=path, error=e))
            return
        tid = str(ti.info_hashes().get_best())
        if tid in self.engine.handles:
            self.engine.add_torrent_info(ti)  # fusiona trackers y avisa
            self.select(tid)
            return
        if self.settings.show_add_dialog:
            dlg = AddTorrentDialog(self.settings, ti=ti, parent=self)
            if not dlg.exec():
                return
            self._after_add_dialog(dlg)
            self.engine.add_torrent_info(ti, dlg.save_path(), dlg.chk_paused.isChecked(),
                                         dlg.chk_seq.isChecked(), dlg.file_priorities())
        else:
            self.engine.add_torrent_info(ti)

    def add_magnet(self, uri: str, ask: bool = True) -> None:
        if self.settings.show_add_dialog and ask:
            dlg = AddTorrentDialog(self.settings, magnet=uri, parent=self)
            if not dlg.exec():
                return
            self._after_add_dialog(dlg)
            self.engine.add_magnet(uri, dlg.save_path(), dlg.chk_paused.isChecked(), dlg.chk_seq.isChecked())
        else:
            self.engine.add_magnet(uri)

    def _after_add_dialog(self, dlg: AddTorrentDialog) -> None:
        changed = False
        if dlg.chk_default.isChecked():
            self.settings.download_dir = dlg.save_path()
            changed = True
        if dlg.chk_dont_show.isChecked():
            self.settings.show_add_dialog = False
            changed = True
        if changed:
            try:
                self.settings.save()
            except OSError:
                pass

    def open_items(self, items: list[str]) -> None:
        """Abre rutas .torrent o enlaces magnet (línea de comandos, otra instancia, arrastrar)."""
        for it in items:
            it = it.strip()
            if not it:
                continue
            log.info("Abriendo: %s", it[:200])
            m = extract_magnet(it) if it.lower().startswith("magnet:") else None
            if m:
                self.add_magnet(m)
            elif os.path.isfile(it):
                self.add_torrent_path(it)

    def select(self, tid: str) -> None:
        r = self.model._row.get(tid)
        if r is None:
            return
        idx = self.proxy.mapFromSource(self.model.index(r, 0))
        if idx.isValid():
            self.table.selectionModel().setCurrentIndex(
                idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
            self.table.scrollTo(idx)

    # ============================================================ acciones
    def resume_selected(self):
        self._each(self.engine.resume)

    def pause_selected(self):
        self._each(self.engine.pause)

    def force_selected(self):
        self._each(self.engine.force_start)

    def remove_selected(self, with_files: bool = False):
        ids = self.selected_ids()
        if not ids:
            return
        names = [self.model.view(t).name for t in ids if self.model.view(t)]
        delete = with_files
        if self.settings.confirm_on_delete or with_files:
            dlg = RemoveDialog(names, self)
            dlg.chk.setChecked(with_files)
            if not dlg.exec():
                return
            delete = dlg.delete_files()
        for tid in ids:
            self.engine.remove(tid, delete)

    def open_selected_folder(self):
        tid = self.current_id()
        v = self.model.view(tid) if tid else None
        if not v:
            return
        target = os.path.join(v.save_path, v.name) if v.has_metadata else v.save_path
        if sys.platform == "win32" and os.path.exists(target):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])
            return
        folder = target if os.path.isdir(target) else v.save_path
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def copy_magnet(self):
        links = [self.engine.magnet_uri(t) for t in self.selected_ids()]
        links = [l for l in links if l]
        if links:
            QGuiApplication.clipboard().setText("\n".join(links))
            self._last_clip = links[-1]
            self.statusBar().showMessage(tr("Enlace magnet copiado"), 3000)

    def move_selected(self):
        ids = self.selected_ids()
        if not ids:
            return
        v = self.model.view(ids[0])
        d = QFileDialog.getExistingDirectory(self, tr("Mover a…"), v.save_path if v else "")
        if d:
            for tid in ids:
                self.engine.move_storage(tid, os.path.normpath(d))

    def limit_selected(self):
        ids = self.selected_ids()
        if not ids:
            return
        d, u = self.engine.torrent_limits(ids[0])
        dlg = LimitsDialog(tr("Límite de velocidad del torrent"), d, u, self)
        if dlg.exec():
            for tid in ids:
                self.engine.set_torrent_limits(tid, dlg.down.value(), dlg.up.value())

    def toggle_sequential(self, on: bool):
        for tid in self.selected_ids():
            self.engine.set_sequential(tid, on)

    def global_limits(self):
        s = self.settings
        dlg = LimitsDialog(tr("Límites globales de velocidad"), s.download_limit_kib, s.upload_limit_kib, self)
        if dlg.exec():
            s.download_limit_kib = dlg.down.value()
            s.upload_limit_kib = dlg.up.value()
            self.engine.apply_settings()
            self._update_limits_btn()
            try:
                s.save()
            except OSError:
                pass

    def _update_limits_btn(self):
        s = self.settings
        if s.download_limit_kib or s.upload_limit_kib:
            d = fmt_speed(s.download_limit_kib * 1024) or "∞"
            u = fmt_speed(s.upload_limit_kib * 1024) or "∞"
            self.btn_limits.setText(tr("Límite ↓{down} ↑{up}", down=d, up=u))
        else:
            self.btn_limits.setText(tr("Sin límite"))
        self.btn_limits.setToolTip(tr("Cambiar límites globales de velocidad"))

    def preferences(self):
        old_lang = self.settings.language
        dlg = PreferencesDialog(self.settings, self)
        if dlg.exec():
            try:
                self.settings.save()
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, tr("No se pudieron guardar las preferencias:\n{error}", error=e))
            self.engine.apply_settings()
            self._update_limits_btn()
            if self.settings.language != old_lang:
                self._ask_restart_for_language()

    def _ask_restart_for_language(self):
        from ..i18n import resolve
        lang = resolve(self.settings.language)
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText(tr_lang(lang, "El nuevo idioma se aplicará al reiniciar szewqTorrent. ¿Reiniciar ahora?"))
        now = box.addButton(tr_lang(lang, "Reiniciar ahora"), QMessageBox.AcceptRole)
        box.addButton(tr_lang(lang, "Más tarde"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is now:
            self.restart_requested = True
            self.quit_app()

    # ============================================================== menús
    def _table_menu(self, pos):
        if not self.selected_ids():
            return
        m = QMenu(self)
        for a in (self.a_resume, self.a_pause, self.a_force):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_open)
        m.addAction(self.a_magnet_copy)
        m.addSeparator()
        m.addAction(self.a_seq)
        m.addAction(self.a_limits)
        m.addAction(self.a_move)
        q = m.addMenu(theme.icon("list"), tr("Cola"))
        for a in (self.a_top, self.a_up, self.a_down, self.a_bottom):
            q.addAction(a)
        m.addAction(self.a_recheck)
        m.addAction(self.a_reannounce)
        m.addSeparator()
        m.addAction(self.a_remove)
        m.addAction(self.a_remove_files)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _header_menu(self, pos):
        m = QMenu(self)
        hh = self.table.horizontalHeader()
        for i, (key, title) in enumerate(COLUMNS):
            if key == "name":
                continue
            a = m.addAction(tr(title))
            a.setCheckable(True)
            a.setChecked(not self.table.isColumnHidden(i))
            a.toggled.connect(lambda on, col=i: self.table.setColumnHidden(col, not on))
        m.exec(hh.mapToGlobal(pos))

    # ============================================================ ventana
    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_normal()

    def show_normal(self):
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized() and self.settings.minimize_to_tray and self.tray is not None:
                QTimer.singleShot(0, self.hide)
        elif event.type() == QEvent.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(150, self._check_clipboard)
        super().changeEvent(event)

    def _check_clipboard(self):
        if not self.settings.clipboard_monitor or QApplication.activeModalWidget() is not None:
            return
        m = clipboard_magnet()
        if not m or m == self._last_clip:
            return
        self._last_clip = m
        try:
            tid = str(lt.parse_magnet_uri(m).info_hashes.get_best())
        except Exception:
            return
        if tid in self.engine.handles:
            return
        r = QMessageBox.question(self, APP_NAME, tr("Se detectó un enlace magnet en el portapapeles.\n¿Quieres añadirlo?"))
        if r == QMessageBox.Yes:
            self.add_magnet(m)

    def closeEvent(self, event):
        if not self._quitting and self.settings.close_to_tray and self.tray is not None:
            event.ignore()
            self.hide()
            self.tray.showMessage(APP_NAME, tr("Sigue funcionando en segundo plano."), theme.app_icon(), 3000)
            return
        event.accept()
        self.quit_app()

    def quit_app(self):
        if self._quitting:
            return
        self._quitting = True
        self._save_state()
        self.hide()
        if self.tray is not None:
            self.tray.hide()
        QApplication.processEvents()
        self.engine.shutdown()
        QApplication.quit()

    # ========================================================= arrastrar
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasUrls() or (md.hasText() and extract_magnet(md.text())):
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        items = []
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    items.append(u.toLocalFile())
                elif u.scheme().lower() == "magnet":
                    items.append(u.toString())
        if not items and md.hasText():
            items = [m for m in (extract_magnet(l) for l in md.text().splitlines()) if m]
        e.acceptProposedAction()
        QTimer.singleShot(0, lambda: self.open_items(items))
