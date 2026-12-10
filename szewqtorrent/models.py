"""Modelo de tabla de torrents con actualizaciones incrementales."""
from __future__ import annotations


from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor

from .engine import TorrentView
from .i18n import N_, fmt_datetime, tr
from .utils import fmt_eta, fmt_ratio, fmt_size, fmt_speed

COLUMNS = [
    ("name", N_("Nombre")),
    ("size", N_("Tamaño")),
    ("progress", N_("Progreso")),
    ("status", N_("Estado")),
    ("down", N_("Bajada")),
    ("up", N_("Subida")),
    ("eta", N_("Tiempo rest.")),
    ("seeds", N_("Semillas")),
    ("peers", N_("Pares")),
    ("ratio", N_("Ratio")),
    ("added", N_("Añadido")),
    ("queue", N_("#")),
]
COL = {key: i for i, (key, _) in enumerate(COLUMNS)}

SORT_ROLE = Qt.UserRole + 1
VIEW_ROLE = Qt.UserRole + 2

_DIM = QColor("#8b93a7")
_DOWN = QColor("#3ddc97")
_UP = QColor("#ff9f43")
_ERR = QColor("#ff5c6c")
_RIGHT = int(Qt.AlignRight | Qt.AlignVCenter)
_CENTER = int(Qt.AlignCenter)


class TorrentModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._ids: list[str] = []
        self._row: dict[str, int] = {}
        self._views: dict[str, TorrentView] = {}

    # --- API
    def view(self, tid: str) -> TorrentView | None:
        return self._views.get(tid)

    def views(self):
        return self._views.values()

    def add(self, v: TorrentView) -> None:
        if v.id in self._row:
            self.update([v])
            return
        n = len(self._ids)
        self.beginInsertRows(QModelIndex(), n, n)
        self._ids.append(v.id)
        self._row[v.id] = n
        self._views[v.id] = v
        self.endInsertRows()

    def remove(self, tid: str) -> None:
        r = self._row.get(tid)
        if r is None:
            return
        self.beginRemoveRows(QModelIndex(), r, r)
        del self._ids[r]
        del self._views[tid]
        self._row = {t: i for i, t in enumerate(self._ids)}
        self.endRemoveRows()

    def update(self, views: list[TorrentView]) -> None:
        lo, hi = None, None
        for v in views:
            r = self._row.get(v.id)
            if r is None:
                continue
            self._views[v.id] = v
            lo = r if lo is None else min(lo, r)
            hi = r if hi is None else max(hi, r)
        if lo is not None:
            self.dataChanged.emit(self.index(lo, 0), self.index(hi, len(COLUMNS) - 1))

    def id_at(self, row: int) -> str | None:
        return self._ids[row] if 0 <= row < len(self._ids) else None

    # --- Qt
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._ids)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return tr(COLUMNS[section][1])
            if role == Qt.TextAlignmentRole:
                return int(Qt.AlignLeft | Qt.AlignVCenter) if section in (0, 3) else _RIGHT
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        v = self._views[self._ids[index.row()]]
        key = COLUMNS[index.column()][0]
        if role == Qt.DisplayRole:
            return self._display(v, key)
        if role == SORT_ROLE:
            return self._sort(v, key)
        if role == VIEW_ROLE:
            return v
        if role == Qt.TextAlignmentRole:
            if key in ("name", "status"):
                return int(Qt.AlignLeft | Qt.AlignVCenter)
            if key == "progress":
                return _CENTER
            return _RIGHT
        if role == Qt.ForegroundRole:
            if key == "down" and v.down_rate > 0:
                return _DOWN
            if key == "up" and v.up_rate > 0:
                return _UP
            if key == "status" and v.error:
                return _ERR
            if key in ("added", "queue", "size", "ratio", "seeds", "peers"):
                return _DIM
        if role == Qt.ToolTipRole:
            if key == "name":
                return f"{v.name}\n{v.save_path}"
            if key == "status" and v.error:
                return v.error
        return None

    @staticmethod
    def _display(v: TorrentView, key: str):
        if key == "name":
            return v.name
        if key == "size":
            return fmt_size(v.size) if v.has_metadata else "?"
        if key == "progress":
            return f"{v.progress * 100:.1f}%"
        if key == "status":
            return tr(v.status_text)
        if key == "down":
            return fmt_speed(v.down_rate)
        if key == "up":
            return fmt_speed(v.up_rate)
        if key == "eta":
            if v.finished or v.paused or not v.has_metadata:
                return ""
            return fmt_eta(v.eta)
        if key == "seeds":
            return f"{v.seeds} ({v.seeds_total})"
        if key == "peers":
            return f"{v.peers} ({v.peers_total})"
        if key == "ratio":
            return fmt_ratio(v.ratio)
        if key == "added":
            return fmt_datetime(v.added) if v.added else ""
        if key == "queue":
            return str(v.queue + 1) if v.queue >= 0 else ""
        return ""

    @staticmethod
    def _sort(v: TorrentView, key: str):
        if key == "name":
            return v.name.lower()
        if key == "size":
            return v.size
        if key == "progress":
            return v.progress
        if key == "status":
            return tr(v.status_text)
        if key == "down":
            return v.down_rate
        if key == "up":
            return v.up_rate
        if key == "eta":
            return float("inf") if v.eta is None else v.eta
        if key == "seeds":
            return v.seeds * 1_000_000 + v.seeds_total
        if key == "peers":
            return v.peers * 1_000_000 + v.peers_total
        if key == "ratio":
            return v.ratio
        if key == "added":
            return v.added
        if key == "queue":
            return v.queue if v.queue >= 0 else 1 << 30
        return 0


FILTERS = ["all", "downloading", "seeding", "completed", "active", "paused", "error"]


def matches_filter(v: TorrentView, f: str) -> bool:
    if f == "all":
        return True
    if f == "downloading":
        return v.category == "downloading"
    if f == "seeding":
        return v.category == "seeding"
    if f == "completed":
        return v.finished
    if f == "active":
        return v.active
    if f == "paused":
        return v.category == "paused"
    if f == "error":
        return v.category == "error"
    return True


class TorrentFilterModel(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._filter = "all"
        self._text = ""
        self.setSortRole(SORT_ROLE)
        self.setDynamicSortFilter(True)

    def _change_filter(self, attr: str, value) -> None:
        # Qt >= 6.10: begin/endFilterChange; versiones anteriores: invalidateRowsFilter.
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            setattr(self, attr, value)
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:  # pragma: no cover
            setattr(self, attr, value)
            self.invalidateRowsFilter()

    def set_category(self, f: str) -> None:
        if f != self._filter:
            self._change_filter("_filter", f)

    def set_text(self, text: str) -> None:
        text = text.strip().lower()
        if text != self._text:
            self._change_filter("_text", text)

    def filterAcceptsRow(self, row, parent):
        model: TorrentModel = self.sourceModel()
        tid = model.id_at(row)
        v = model.view(tid) if tid else None
        if v is None:
            return False
        if self._text and self._text not in v.name.lower():
            return False
        return matches_filter(v, self._filter)
