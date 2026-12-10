"""Diálogos: añadir torrent, magnet, preferencias, límites, eliminar, acerca de."""
from __future__ import annotations

import os
import random
import sys

import libtorrent as lt
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME, APP_VERSION
from ..i18n import LANGUAGES, tr
from ..engine import file_layout
from ..settings import Settings
from ..utils import extract_magnet, fmt_size, free_space
from . import theme
from .filetree import FileTree


def _folder_row(parent: QWidget, initial: str) -> tuple[QWidget, QLineEdit]:
    w = QWidget(parent)
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    edit = QLineEdit(initial)
    btn = QPushButton(theme.icon("folder"), "")
    btn.setToolTip(tr("Elegir carpeta"))
    btn.setFixedWidth(42)

    def pick():
        d = QFileDialog.getExistingDirectory(parent, tr("Elegir carpeta"), edit.text() or os.path.expanduser("~"))
        if d:
            edit.setText(os.path.normpath(d))

    btn.clicked.connect(pick)
    lay.addWidget(edit, 1)
    lay.addWidget(btn)
    return w, edit


def _existing_parent(path: str) -> str:
    p = os.path.abspath(path or ".")
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


class AddTorrentDialog(QDialog):
    """Muestra el contenido de un torrent (o magnet) antes de añadirlo."""

    def __init__(self, settings: Settings, ti=None, magnet: str = "", parent=None):
        super().__init__(parent)
        self.ti = ti
        self.setWindowTitle(tr("Añadir torrent"))
        self.setMinimumSize(720, 520 if ti else 260)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        title = QLabel(ti.name() if ti else self._magnet_name(magnet))
        title.setObjectName("h1")
        title.setWordWrap(True)
        lay.addWidget(title)
        if ti:
            lay_fs = file_layout(ti)
            real_files = sum(1 for i in range(lay_fs.num_files())
                             if not lay_fs.file_flags(i) & lt.file_storage.flag_pad_file)
            files_txt = tr("1 archivo") if real_files == 1 else tr("{n} archivos", n=real_files)
            kind = tr("privado") if ti.priv() else tr("público")
            info = QLabel(f"{fmt_size(ti.total_size())} · {files_txt} · {kind}"
                          + (f" · {ti.comment()}" if ti.comment() else ""))
        else:
            info = QLabel(tr("Enlace magnet: la lista de archivos aparecerá cuando se obtengan los metadatos."))
        info.setObjectName("dim")
        info.setWordWrap(True)
        lay.addWidget(info)

        form = QFormLayout()
        row, self.path_edit = _folder_row(self, settings.download_dir)
        form.addRow(tr("Guardar en:"), row)
        self.space_label = QLabel()
        self.space_label.setObjectName("dim")
        form.addRow("", self.space_label)
        lay.addLayout(form)

        self.tree = None
        if ti:
            bar = QHBoxLayout()
            b_all = QPushButton(tr("Seleccionar todo"))
            b_none = QPushButton(tr("Ninguno"))
            bar.addWidget(b_all)
            bar.addWidget(b_none)
            bar.addStretch(1)
            lay.addLayout(bar)
            self.tree = FileTree(show_progress=False, parent=self)
            fs = file_layout(ti)
            files = [{
                "index": i, "path": fs.file_path(i), "size": fs.file_size(i), "priority": 4,
                "pad": bool(fs.file_flags(i) & lt.file_storage.flag_pad_file),
            } for i in range(fs.num_files())]
            self.tree.build(files)
            if self.tree.topLevelItemCount() == 1:
                self.tree.expandToDepth(1)
            lay.addWidget(self.tree, 1)
            b_all.clicked.connect(lambda: self.tree.set_all(True))
            b_none.clicked.connect(lambda: self.tree.set_all(False))
            self.tree.itemChanged.connect(lambda *_: self._update_space())

        opts = QHBoxLayout()
        self.chk_paused = QCheckBox(tr("Añadir en pausa"))
        self.chk_paused.setChecked(settings.start_paused)
        self.chk_seq = QCheckBox(tr("Descarga secuencial (para ver mientras descarga)"))
        self.chk_default = QCheckBox(tr("Usar como carpeta predeterminada"))
        opts.addWidget(self.chk_paused)
        opts.addWidget(self.chk_seq)
        opts.addStretch(1)
        lay.addLayout(opts)
        lay.addWidget(self.chk_default)
        self.chk_dont_show = QCheckBox(tr("No volver a mostrar este diálogo"))
        lay.addWidget(self.chk_dont_show)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Descargar"))
        buttons.button(QDialogButtonBox.Ok).setIcon(theme.icon("down", "#ffffff"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.path_edit.textChanged.connect(lambda *_: self._update_space())
        self._update_space()

    @staticmethod
    def _magnet_name(magnet: str) -> str:
        try:
            atp = lt.parse_magnet_uri(magnet)
            return atp.name or str(atp.info_hashes.get_best())
        except Exception:
            return "Magnet"

    def _update_space(self) -> None:
        free = free_space(_existing_parent(self.path_edit.text()))
        txt = tr("Espacio libre: {size}", size=fmt_size(free) if free >= 0 else "?")
        if self.tree:
            need = self.tree.selected_size()
            txt += "   ·   " + tr("Seleccionado: {size}", size=fmt_size(need))
            if 0 <= free < need:
                txt += "   ⚠ " + tr("No hay espacio suficiente")
        self.space_label.setText(txt)

    def _accept(self) -> None:
        path = self.path_edit.text().strip()
        if not path:
            QMessageBox.warning(self, APP_NAME, tr("Elige una carpeta de destino."))
            return
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, tr("No se puede usar esa carpeta:\n{error}", error=e))
            return
        if self.tree and self.tree.selected_size() == 0:
            QMessageBox.warning(self, APP_NAME, tr("No has seleccionado ningún archivo."))
            return
        self.accept()

    def save_path(self) -> str:
        return os.path.normpath(self.path_edit.text().strip())

    def file_priorities(self) -> list[int] | None:
        if not self.tree or not self.ti:
            return None
        return self.tree.priorities(self.ti.num_files())


class MagnetDialog(QDialog):
    def __init__(self, prefill: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Añadir enlaces magnet"))
        self.setMinimumSize(600, 280)
        lay = QVBoxLayout(self)
        lbl = QLabel(tr("Pega uno o varios enlaces magnet (o info-hashes), uno por línea:"))
        lay.addWidget(lbl)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("magnet:?xt=urn:btih:...")
        self.edit.setPlainText(prefill)
        lay.addWidget(self.edit, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Añadir"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def magnets(self) -> list[str]:
        out = []
        for line in self.edit.toPlainText().splitlines():
            m = extract_magnet(line)
            if m and m not in out:
                out.append(m)
        return out

    def _accept(self):
        if not self.magnets():
            QMessageBox.warning(self, APP_NAME, tr("No se encontró ningún enlace magnet válido."))
            return
        self.accept()


class RemoveDialog(QDialog):
    def __init__(self, names: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Eliminar torrent"))
        lay = QVBoxLayout(self)
        if len(names) == 1:
            txt = tr("¿Eliminar «{name}» de la lista?", name=names[0])
        else:
            txt = tr("¿Eliminar {n} torrents de la lista?", n=len(names))
        lbl = QLabel(txt)
        lbl.setWordWrap(True)
        lbl.setObjectName("h1")
        lay.addWidget(lbl)
        self.chk = QCheckBox(tr("Borrar también los archivos descargados del disco"))
        lay.addWidget(self.chk)
        buttons = QDialogButtonBox()
        ok = buttons.addButton(tr("Eliminar"), QDialogButtonBox.AcceptRole)
        ok.setObjectName("danger")
        buttons.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setMinimumWidth(460)

    def delete_files(self) -> bool:
        return self.chk.isChecked()


def _kib_spin(value: int) -> QSpinBox:
    s = QSpinBox()
    s.setRange(0, 10_000_000)
    s.setSuffix(" KiB/s")
    s.setSpecialValueText(tr("Sin límite"))
    s.setValue(value)
    s.setSingleStep(100)
    return s


class LimitsDialog(QDialog):
    def __init__(self, title: str, down: int, up: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        form = QFormLayout(self)
        self.down = _kib_spin(down)
        self.up = _kib_spin(up)
        form.addRow(tr("Bajada:"), self.down)
        form.addRow(tr("Subida:"), self.up)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class PreferencesDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle(tr("Preferencias"))
        self.setMinimumSize(620, 520)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # ---------- General
        g = QWidget()
        gl = QVBoxLayout(g)
        box = QGroupBox("Idioma / Language")
        f = QFormLayout(box)
        self.lang = QComboBox()
        self.lang.addItem(tr("Automático (idioma del sistema)"), "auto")
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        idx = self.lang.findData(settings.language)
        self.lang.setCurrentIndex(idx if idx >= 0 else 0)
        f.addRow(tr("Idioma:"), self.lang)
        gl.addWidget(box)
        box = QGroupBox(tr("Descargas"))
        f = QFormLayout(box)
        row, self.dir_edit = _folder_row(self, settings.download_dir)
        f.addRow(tr("Carpeta:"), row)
        self.chk_add_dialog = QCheckBox(tr("Mostrar diálogo al añadir torrents"))
        self.chk_add_dialog.setChecked(settings.show_add_dialog)
        self.chk_paused = QCheckBox(tr("Añadir torrents en pausa"))
        self.chk_paused.setChecked(settings.start_paused)
        self.chk_prealloc = QCheckBox(tr("Reservar espacio en disco al empezar (evita fragmentación)"))
        self.chk_prealloc.setChecked(settings.preallocate)
        self.chk_confirm = QCheckBox(tr("Confirmar antes de eliminar"))
        self.chk_confirm.setChecked(settings.confirm_on_delete)
        self.chk_clip = QCheckBox(tr("Detectar enlaces magnet en el portapapeles"))
        self.chk_clip.setChecked(settings.clipboard_monitor)
        for w in (self.chk_add_dialog, self.chk_paused, self.chk_prealloc, self.chk_confirm, self.chk_clip):
            f.addRow(w)
        gl.addWidget(box)
        box = QGroupBox(tr("Ventana"))
        f = QFormLayout(box)
        self.chk_min_tray = QCheckBox(tr("Minimizar a la bandeja del sistema"))
        self.chk_min_tray.setChecked(settings.minimize_to_tray)
        self.chk_close_tray = QCheckBox(tr("Cerrar a la bandeja (seguir descargando en segundo plano)"))
        self.chk_close_tray.setChecked(settings.close_to_tray)
        self.chk_notify = QCheckBox(tr("Notificar cuando termine una descarga"))
        self.chk_notify.setChecked(settings.notify_on_complete)
        for w in (self.chk_min_tray, self.chk_close_tray, self.chk_notify):
            f.addRow(w)
        if sys.platform == "win32":
            assoc = QPushButton(tr("Asociar archivos .torrent y enlaces magnet con szewqTorrent"))
            assoc.clicked.connect(self._associate)
            f.addRow(assoc)
        gl.addWidget(box)
        gl.addStretch(1)
        tabs.addTab(g, theme.icon("settings"), tr("General"))

        # ---------- Velocidad
        v = QWidget()
        vl = QVBoxLayout(v)
        box = QGroupBox(tr("Límites globales (0 = sin límite, máxima velocidad)"))
        f = QFormLayout(box)
        self.down = _kib_spin(settings.download_limit_kib)
        self.up = _kib_spin(settings.upload_limit_kib)
        f.addRow(tr("Bajada:"), self.down)
        f.addRow(tr("Subida:"), self.up)
        vl.addWidget(box)
        box = QGroupBox(tr("Conexiones"))
        f = QFormLayout(box)
        self.max_conn = QSpinBox()
        self.max_conn.setRange(50, 10000)
        self.max_conn.setValue(settings.max_connections)
        self.max_conn_t = QSpinBox()
        self.max_conn_t.setRange(0, 5000)
        self.max_conn_t.setSpecialValueText(tr("Sin límite"))
        self.max_conn_t.setValue(settings.max_connections_per_torrent)
        self.max_up = QSpinBox()
        self.max_up.setRange(0, 1000)
        self.max_up.setSpecialValueText(tr("Sin límite"))
        self.max_up.setValue(settings.max_uploads)
        f.addRow(tr("Conexiones totales:"), self.max_conn)
        f.addRow(tr("Conexiones por torrent:"), self.max_conn_t)
        f.addRow(tr("Ranuras de subida:"), self.max_up)
        vl.addWidget(box)
        box = QGroupBox(tr("Cola y compartición"))
        f = QFormLayout(box)
        self.act_dl = QSpinBox()
        self.act_dl.setRange(0, 1000)
        self.act_dl.setSpecialValueText(tr("Sin límite"))
        self.act_dl.setValue(settings.active_downloads)
        self.act_seed = QSpinBox()
        self.act_seed.setRange(0, 1000)
        self.act_seed.setSpecialValueText(tr("Sin límite"))
        self.act_seed.setValue(settings.active_seeds)
        self.ratio = QDoubleSpinBox()
        self.ratio.setRange(0, 100)
        self.ratio.setSingleStep(0.5)
        self.ratio.setSpecialValueText(tr("Sin límite"))
        self.ratio.setValue(settings.ratio_limit)
        self.chk_seed = QCheckBox(tr("Seguir compartiendo al terminar (ayuda a la red)"))
        self.chk_seed.setChecked(settings.seed_after_download)
        f.addRow(tr("Descargas activas a la vez:"), self.act_dl)
        f.addRow(tr("Subidas activas a la vez:"), self.act_seed)
        f.addRow(tr("Parar al alcanzar ratio:"), self.ratio)
        f.addRow(self.chk_seed)
        vl.addWidget(box)
        vl.addStretch(1)
        tabs.addTab(v, theme.icon("speed"), tr("Velocidad"))

        # ---------- Red
        n = QWidget()
        nl = QVBoxLayout(n)
        box = QGroupBox(tr("Puerto de escucha"))
        f = QFormLayout(box)
        prow = QWidget()
        pl = QHBoxLayout(prow)
        pl.setContentsMargins(0, 0, 0, 0)
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(max(1024, settings.listen_port or 6881))
        rnd = QPushButton(tr("Aleatorio"))
        rnd.clicked.connect(lambda: self.port.setValue(random.randint(20000, 60000)))
        pl.addWidget(self.port)
        pl.addWidget(rnd)
        pl.addStretch(1)
        f.addRow(tr("Puerto:"), prow)
        self.chk_upnp = QCheckBox(tr("Abrir el puerto automáticamente en el router (UPnP)"))
        self.chk_upnp.setChecked(settings.enable_upnp)
        self.chk_natpmp = QCheckBox(tr("Abrir el puerto automáticamente (NAT-PMP)"))
        self.chk_natpmp.setChecked(settings.enable_natpmp)
        f.addRow(self.chk_upnp)
        f.addRow(self.chk_natpmp)
        nl.addWidget(box)
        box = QGroupBox(tr("Búsqueda de pares"))
        f = QFormLayout(box)
        self.chk_dht = QCheckBox(tr("DHT (red descentralizada, necesario para magnets)"))
        self.chk_dht.setChecked(settings.enable_dht)
        self.chk_lsd = QCheckBox(tr("Descubrimiento en red local (LSD)"))
        self.chk_lsd.setChecked(settings.enable_lsd)
        self.chk_trackers = QCheckBox(tr("Añadir trackers públicos extra (más pares = más velocidad)"))
        self.chk_trackers.setChecked(settings.add_public_trackers)
        for w in (self.chk_dht, self.chk_lsd, self.chk_trackers):
            f.addRow(w)
        self.enc = QComboBox()
        self.enc.addItems([tr("Obligatorio"), tr("Preferido (recomendado)"), tr("Desactivado")])
        self.enc.setCurrentIndex(settings.encryption)
        f.addRow(tr("Cifrado:"), self.enc)
        nl.addWidget(box)
        nl.addStretch(1)
        tabs.addTab(n, theme.icon("globe"), tr("Red"))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Guardar"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _associate(self):
        from ..winreg_assoc import associate
        ok, msg = associate()
        (QMessageBox.information if ok else QMessageBox.warning)(self, APP_NAME, msg)

    def _accept(self):
        path = self.dir_edit.text().strip()
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, tr("No se puede usar esa carpeta:\n{error}", error=e))
            return
        s = self.s
        s.download_dir = os.path.normpath(path)
        s.show_add_dialog = self.chk_add_dialog.isChecked()
        s.start_paused = self.chk_paused.isChecked()
        s.preallocate = self.chk_prealloc.isChecked()
        s.confirm_on_delete = self.chk_confirm.isChecked()
        s.clipboard_monitor = self.chk_clip.isChecked()
        s.minimize_to_tray = self.chk_min_tray.isChecked()
        s.close_to_tray = self.chk_close_tray.isChecked()
        s.notify_on_complete = self.chk_notify.isChecked()
        s.download_limit_kib = self.down.value()
        s.upload_limit_kib = self.up.value()
        s.max_connections = self.max_conn.value()
        s.max_connections_per_torrent = self.max_conn_t.value()
        s.max_uploads = self.max_up.value()
        s.active_downloads = self.act_dl.value()
        s.active_seeds = self.act_seed.value()
        s.ratio_limit = self.ratio.value()
        s.seed_after_download = self.chk_seed.isChecked()
        s.listen_port = self.port.value()
        s.enable_upnp = self.chk_upnp.isChecked()
        s.enable_natpmp = self.chk_natpmp.isChecked()
        s.enable_dht = self.chk_dht.isChecked()
        s.enable_lsd = self.chk_lsd.isChecked()
        s.add_public_trackers = self.chk_trackers.isChecked()
        s.encryption = self.enc.currentIndex()
        s.language = self.lang.currentData()
        self.accept()


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6 import __version__ as qt_ver

        self.setWindowTitle(tr("Acerca de {app}", app=APP_NAME))
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(96, 96))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        t = QLabel(f"{APP_NAME} {APP_VERSION}")
        t.setObjectName("h1")
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(t)
        from ..paths import data_dir, is_portable

        d = QLabel(tr("Cliente BitTorrent rápido, ligero y de código abierto (licencia MIT).") + "\n"
                   + tr("Motor libtorrent {lt} · Qt {qt}", lt=lt.__version__, qt=qt_ver))
        d.setObjectName("dim")
        d.setAlignment(Qt.AlignCenter)
        lay.addWidget(d)
        mode = tr("Modo portable") if is_portable() else tr("Modo instalado")
        folder = QPushButton(theme.icon("folder"), "  " + tr("{mode}: abrir carpeta de datos", mode=mode))
        folder.setToolTip(data_dir())
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(data_dir())))
        lay.addWidget(folder)
        b = QDialogButtonBox(QDialogButtonBox.Ok)
        b.accepted.connect(self.accept)
        lay.addWidget(b)
        self.setMinimumWidth(360)


def clipboard_magnet() -> str:
    cb = QGuiApplication.clipboard()
    return extract_magnet(cb.text() if cb else "") or ""
