"""Árbol de archivos con casillas (descargar / omitir) y prioridades."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QMenu, QTreeWidget, QTreeWidgetItem

from ..i18n import N_, tr
from ..utils import fmt_size
from . import theme

PRIO_SKIP, PRIO_LOW, PRIO_NORMAL, PRIO_HIGH = 0, 1, 4, 7
PRIO_NAMES = {0: N_("No descargar"), 1: N_("Baja"), 4: N_("Normal"), 7: N_("Alta")}
_SPLIT = re.compile(r"[\\/]+")
INDEX_ROLE = Qt.UserRole + 10


def prio_name(p: int) -> str:
    if p <= 0:
        return tr(PRIO_NAMES[0])
    if p < 4:
        return tr(PRIO_NAMES[1])
    if p < 6:
        return tr(PRIO_NAMES[4])
    return tr(PRIO_NAMES[7])


class FileTree(QTreeWidget):
    priority_changed = Signal(int, int)  # índice de archivo, prioridad

    def __init__(self, show_progress: bool, parent=None):
        super().__init__(parent)
        self.show_progress = show_progress
        cols = [tr("Nombre"), tr("Tamaño")] + ([tr("Progreso"), tr("Prioridad")] if show_progress else [tr("Prioridad")])
        self.setColumnCount(len(cols))
        self.setHeaderLabels(cols)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        hdr = self.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, len(cols)):
            hdr.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self._files: dict[int, QTreeWidgetItem] = {}
        self._sizes: dict[int, int] = {}
        self._prios: dict[int, int] = {}
        self._updating = False
        self.itemChanged.connect(self._on_item_changed)
        self._prio_col = 3 if show_progress else 2

    # ---------------------------------------------------------- construir
    def build(self, files: list[dict]) -> None:
        """files: dicts con index, path, size, priority, [progress, done], pad."""
        self._updating = True
        self.setUpdatesEnabled(False)
        try:
            self.clear()
            self._files.clear()
            self._sizes.clear()
            self._prios.clear()
            folders: dict[tuple, QTreeWidgetItem] = {}
            folder_icon = theme.icon("folder", theme.ACCENT)
            file_icon = theme.icon("file", theme.TEXT_DIM)
            for f in files:
                if f.get("pad"):
                    continue
                parts = [p for p in _SPLIT.split(f["path"]) if p]
                if not parts:
                    continue
                parent = None
                for depth in range(len(parts) - 1):
                    key = tuple(parts[: depth + 1])
                    item = folders.get(key)
                    if item is None:
                        item = QTreeWidgetItem([parts[depth]])
                        item.setIcon(0, folder_icon)
                        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                        item.setCheckState(0, Qt.Checked)
                        item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                        (parent.addChild(item) if parent else self.addTopLevelItem(item))
                        folders[key] = item
                    parent = item
                item = QTreeWidgetItem([parts[-1], fmt_size(f["size"])])
                item.setIcon(0, file_icon)
                item.setData(0, INDEX_ROLE, f["index"])
                item.setFlags((item.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsAutoTristate)
                prio = f.get("priority", PRIO_NORMAL)
                item.setCheckState(0, Qt.Checked if prio > 0 else Qt.Unchecked)
                item.setText(self._prio_col, prio_name(prio))
                item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                if self.show_progress:
                    item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
                    item.setText(2, f"{f.get('progress', 0) * 100:.1f}%")
                (parent.addChild(item) if parent else self.addTopLevelItem(item))
                self._files[f["index"]] = item
                self._sizes[f["index"]] = f["size"]
                self._prios[f["index"]] = prio
            for i in range(self.topLevelItemCount()):
                self._fill_folder(self.topLevelItem(i), {})
            if self.topLevelItemCount() == 1:
                self.topLevelItem(0).setExpanded(True)
        finally:
            self.setUpdatesEnabled(True)
            self._updating = False

    def _fill_folder(self, item: QTreeWidgetItem, done: dict[int, int]) -> tuple[int, int]:
        idx = item.data(0, INDEX_ROLE)
        if idx is not None:
            return self._sizes.get(idx, 0), done.get(idx, 0)
        size = got = 0
        for i in range(item.childCount()):
            s, d = self._fill_folder(item.child(i), done)
            size += s
            got += d
        item.setText(1, fmt_size(size))
        if self.show_progress and done:
            item.setText(2, f"{(got / size * 100) if size else 100:.1f}%")
        return size, got

    # --------------------------------------------------------- actualizar
    def update_progress(self, files: list[dict]) -> None:
        self._updating = True
        try:
            done = {}
            for f in files:
                item = self._files.get(f["index"])
                if item is None:
                    continue
                done[f["index"]] = f["done"]
                txt = f"{f['progress'] * 100:.1f}%"
                if item.text(2) != txt:
                    item.setText(2, txt)
                prio = f["priority"]
                if self._prios.get(f["index"]) != prio:
                    self._prios[f["index"]] = prio
                    item.setText(self._prio_col, prio_name(prio))
                    want = Qt.Checked if prio > 0 else Qt.Unchecked
                    if item.checkState(0) != want:
                        item.setCheckState(0, want)
            for i in range(self.topLevelItemCount()):
                self._fill_folder(self.topLevelItem(i), done)
        finally:
            self._updating = False

    def priorities(self, num_files: int) -> list[int]:
        out = [PRIO_NORMAL] * num_files
        for idx, item in self._files.items():
            if 0 <= idx < num_files:
                if item.checkState(0) == Qt.Checked:
                    out[idx] = self._prios.get(idx, PRIO_NORMAL) or PRIO_NORMAL
                else:
                    out[idx] = PRIO_SKIP
        return out

    def selected_size(self) -> int:
        return sum(self._sizes[i] for i, it in self._files.items() if it.checkState(0) == Qt.Checked)

    def set_all(self, checked: bool) -> None:
        state = Qt.Checked if checked else Qt.Unchecked
        for i in range(self.topLevelItemCount()):
            self.topLevelItem(i).setCheckState(0, state)

    # ----------------------------------------------------------- eventos
    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating or column != 0:
            return
        idx = item.data(0, INDEX_ROLE)
        if idx is None:
            return
        checked = item.checkState(0) == Qt.Checked
        old = self._prios.get(idx, PRIO_NORMAL)
        new = (old if old > 0 else PRIO_NORMAL) if checked else PRIO_SKIP
        if new != old:
            self._prios[idx] = new
            self._updating = True
            item.setText(self._prio_col, prio_name(new))
            self._updating = False
            self.priority_changed.emit(idx, new)

    def _selected_indices(self) -> list[int]:
        out = []

        def walk(it):
            idx = it.data(0, INDEX_ROLE)
            if idx is not None:
                out.append(idx)
            for i in range(it.childCount()):
                walk(it.child(i))

        for it in self.selectedItems():
            walk(it)
        return sorted(set(out))

    def _menu(self, pos) -> None:
        indices = self._selected_indices()
        if not indices:
            return
        m = QMenu(self)
        for prio in (PRIO_HIGH, PRIO_NORMAL, PRIO_LOW, PRIO_SKIP):
            act = m.addAction(tr(PRIO_NAMES[prio]))
            act.setData(prio)
        chosen = m.exec(self.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        prio = chosen.data()
        self._updating = True
        try:
            for idx in indices:
                item = self._files[idx]
                self._prios[idx] = prio
                item.setText(self._prio_col, prio_name(prio))
                item.setCheckState(0, Qt.Checked if prio > 0 else Qt.Unchecked)
        finally:
            self._updating = False
        for idx in indices:
            self.priority_changed.emit(idx, prio)
