"""Panel inferior con detalles del torrent seleccionado."""
from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QPushButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from ..i18n import N_, fmt_datetime, tr
from ..utils import fmt_eta, fmt_ratio, fmt_size, fmt_speed
from . import theme
from .filetree import FileTree
from .speed_graph import SpeedGraph

_RIGHT = Qt.AlignRight | Qt.AlignVCenter


def _ts(t: int) -> str:
    return fmt_datetime(t) if t and t > 0 else "-"


class _Table(QTableWidget):
    def __init__(self, headers: list[str], stretch: int = 0, parent=None):
        super().__init__(0, len(headers), parent)
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(26)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        hdr = self.horizontalHeader()
        for i in range(len(headers)):
            hdr.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch else QHeaderView.ResizeToContents)

    def set_rows(self, rows: list[list], right_cols=()) -> None:
        self.setUpdatesEnabled(False)
        try:
            self.setSortingEnabled(False)
            self.setRowCount(len(rows))
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    it = self.item(r, c)
                    text = str(val)
                    if it is None:
                        it = QTableWidgetItem(text)
                        if c in right_cols:
                            it.setTextAlignment(_RIGHT)
                        self.setItem(r, c, it)
                    elif it.text() != text:
                        it.setText(text)
        finally:
            self.setUpdatesEnabled(True)


class GeneralTab(QScrollArea):
    FIELDS = [
        (N_("Guardado en"), "path"), (N_("Tamaño total"), "size"), (N_("Descargado"), "done"),
        (N_("Progreso"), "progress"), (N_("Velocidad bajada"), "down"), (N_("Velocidad subida"), "up"),
        (N_("Tiempo restante"), "eta"), (N_("Ratio"), "ratio"), (N_("Subido (total)"), "uploaded"),
        (N_("Bajado (total)"), "downloaded"), (N_("Semillas"), "seeds"), (N_("Pares"), "peers"),
        (N_("Conexiones"), "conns"), (N_("Disponibilidad"), "avail"), (N_("Piezas"), "pieces"),
        (N_("Añadido"), "added"), (N_("Completado"), "completed"), (N_("Info-hash"), "hash"),
        (N_("Comentario"), "comment"), (N_("Error"), "error"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        self.labels: dict[str, QLabel] = {}
        half = (len(self.FIELDS) + 1) // 2
        for i, (title, key) in enumerate(self.FIELDS):
            col = 0 if i < half else 2
            row = i if i < half else i - half
            k = QLabel(tr(title) + ":")
            k.setObjectName("key")
            val = QLabel("-")
            val.setTextInteractionFlags(Qt.TextSelectableByMouse)
            val.setWordWrap(key in ("path", "comment", "error", "hash"))
            grid.addWidget(k, row, col, Qt.AlignTop)
            grid.addWidget(val, row, col + 1, Qt.AlignTop)
            self.labels[key] = val
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        grid.setRowStretch(half, 1)
        self.setWidget(w)
        self._comment_cache: dict[str, str] = {}

    def show_view(self, v, engine) -> None:
        L = self.labels
        if v is None:
            for lab in L.values():
                lab.setText("-")
            return
        L["path"].setText(v.save_path)
        L["size"].setText(fmt_size(v.size) if v.has_metadata else "?")
        L["done"].setText(fmt_size(v.done))
        L["progress"].setText(f"{v.progress * 100:.2f}%  ·  {tr(v.status_text)}")
        L["down"].setText(fmt_speed(v.down_rate) or "0 B/s")
        L["up"].setText(fmt_speed(v.up_rate) or "0 B/s")
        L["eta"].setText("-" if v.finished else fmt_eta(v.eta))
        L["ratio"].setText(fmt_ratio(v.ratio))
        L["uploaded"].setText(fmt_size(v.uploaded))
        L["downloaded"].setText(fmt_size(v.downloaded))
        L["seeds"].setText(tr("Conectadas: {n} (total: {total})", n=v.seeds, total=v.seeds_total))
        L["peers"].setText(tr("Conectados: {n} (total: {total})", n=v.peers, total=v.peers_total))
        L["conns"].setText(str(v.connections))
        L["avail"].setText(f"{v.availability:.2f}" if v.availability >= 0 else "-")
        L["pieces"].setText(str(v.num_pieces))
        L["added"].setText(_ts(v.added))
        L["completed"].setText(_ts(v.completed_time))
        L["hash"].setText(v.id)
        if v.id not in self._comment_cache and v.has_metadata:
            ti = engine.torrent_info(v.id)
            self._comment_cache[v.id] = (ti.comment() if ti else "") or "-"
        L["comment"].setText(self._comment_cache.get(v.id, "-"))
        L["error"].setText(v.error or "-")


class DetailsPanel(QTabWidget):
    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.tid: str | None = None
        self._files_tid = None

        self.general = GeneralTab()
        self.addTab(self.general, theme.icon("info"), tr("General"))

        self.files = FileTree(show_progress=True)
        self.files.priority_changed.connect(self._on_prio)
        self.addTab(self.files, theme.icon("folder"), tr("Archivos"))

        self.peers = _Table(["IP", tr("Cliente"), tr("Progreso"), tr("Bajada"), tr("Subida"), tr("Descargado"),
                             tr("Subido"), tr("Origen")], 1)
        self.addTab(self.peers, theme.icon("users"), tr("Pares"))

        tw = QWidget()
        tl = QVBoxLayout(tw)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        self.trackers = _Table(["URL", tr("Nivel"), tr("Estado"), tr("Semillas"), tr("Pares"), tr("Mensaje")], 0)
        tl.addWidget(self.trackers, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 6)
        add = QPushButton(theme.icon("add"), tr("Añadir trackers"))
        add.clicked.connect(self._add_trackers)
        ref = QPushButton(theme.icon("refresh"), tr("Reanunciar"))
        ref.clicked.connect(lambda: self.tid and self.engine.reannounce(self.tid))
        bar.addWidget(add)
        bar.addWidget(ref)
        bar.addStretch(1)
        tl.addLayout(bar)
        self.addTab(tw, theme.icon("globe"), tr("Trackers"))

        self.graph = SpeedGraph()
        self.addTab(self.graph, theme.icon("chart"), tr("Velocidad"))

        self.currentChanged.connect(lambda _i: self.refresh(force=True))

    def set_torrent(self, tid: str | None, history_provider) -> None:
        self.tid = tid
        self._history_provider = history_provider
        self.refresh(force=True)

    def refresh(self, force: bool = False) -> None:
        if not self.isVisible() and not force:
            return
        tid = self.tid
        view = self.engine.views.get(tid) if tid else None
        w = self.currentWidget()
        if w is self.general:
            self.general.show_view(view, self.engine)
        elif w is self.files:
            if tid is None:
                self.files.clear()
                self._files_tid = None
                return
            data = self.engine.files(tid)
            key = (tid, len(data))
            if key != self._files_tid:
                self.files.build(data)
                self._files_tid = key
            else:
                self.files.update_progress(data)
        elif w is self.peers:
            self._refresh_peers(tid)
        elif w is self.trackers.parentWidget():
            self._refresh_trackers(tid)
        elif w is self.graph:
            hp = getattr(self, "_history_provider", None)
            hist, title = hp(tid) if hp else (None, "")
            self.graph.set_history(hist, title)

    def _refresh_peers(self, tid) -> None:
        rows = []
        for p in (self.engine.peers(tid) if tid else []):
            try:
                ip, port = p.ip
                src = []
                if p.source & 1:
                    src.append("Tracker")
                if p.source & 2:
                    src.append("DHT")
                if p.source & 4:
                    src.append("PEX")
                if p.source & 8:
                    src.append("LSD")
                client = p.client
                if isinstance(client, bytes):
                    client = client.decode("utf-8", "replace")
                rows.append([
                    f"{ip}:{port}", client or "?", f"{p.progress * 100:.1f}%",
                    fmt_speed(p.payload_down_speed), fmt_speed(p.payload_up_speed),
                    fmt_size(p.total_download), fmt_size(p.total_upload), ", ".join(src) or "-",
                ])
            except Exception:
                continue
        rows.sort(key=lambda r: r[0])
        self.peers.set_rows(rows, right_cols=(2, 3, 4, 5, 6))

    def _refresh_trackers(self, tid) -> None:
        rows = []
        for t in (self.engine.trackers(tid) if tid else []):
            rows.append([
                t["url"], t["tier"], tr(t["status"]),
                t["seeds"] if t["seeds"] >= 0 else "-", t["peers"] if t["peers"] >= 0 else "-",
                t["message"],
            ])
        self.trackers.set_rows(rows, right_cols=(1, 3, 4))

    def _on_prio(self, index: int, prio: int) -> None:
        if self.tid:
            self.engine.set_file_priority(self.tid, index, prio)

    def _add_trackers(self) -> None:
        if not self.tid:
            return
        text, ok = QInputDialog.getMultiLineText(self, tr("Añadir trackers"), tr("Una URL por línea:"))
        if ok:
            urls = [u.strip() for u in text.splitlines() if u.strip()]
            if urls:
                self.engine.add_trackers(self.tid, urls)
                self.refresh(force=True)
