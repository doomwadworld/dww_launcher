"""File browser panel: a table of Doom files plus Detail and Maps tabs."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QMimeData, QObject, QRunnable, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDrag, QFontDatabase, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from dww_launcher.fileinfo import (
    DEFAULT_HIDDEN,
    DEMO_EXTENSIONS,
    FILE_CATEGORIES,
    IMAGE_EXTENSIONS,
    OTHER_FILES,
    TEXT_EXTENSIONS,
    VIEWABLE_TEXT_EXTENSIONS,
    FileSummary,
    details,
    ext,
    human_size,
    is_mod_file,
    level_names,
    filter_key,
    is_shown,
    list_maps,
    normalize_hidden,
    quick_summary,
    read_text_preview,
    read_map,
    summarize,
)
from dww_launcher.mapdata import MapData, map_stats
from dww_launcher.sprites import SpriteSource
from dww_launcher.submission import submission_kind
from dww_launcher.ui.map_view import MapViewer, MapWindow
from dww_launcher.wad import WadError, WadFile

DETAILS_TAB, MAPS_TAB, CONTENTS_TAB = range(3)
LAYOUT_KEYS = ("main_split", "maps_split", "right_split", "columns", "map_window_split")
# Default proportions of each divided area (also used by View → Reset Layout).
DEFAULT_SPLITS = {"main_split": (1, 1), "maps_split": (11, 9), "right_split": (1, 2), "map_window_split": (740, 160)}


def split_by_weights(splitter: QSplitter, weights) -> None:
    """Divide a splitter's current space between its parts in proportion to ``weights``."""
    total = sum(splitter.sizes()) or sum(weights)
    splitter.setSizes([max(1, round(total * w / sum(weights))) for w in weights])

COLUMNS = ["Name", "Type", "Levels / Map", "Game / IWAD", "Length", "Size", "Modified"]
NAME, TYPE, LEVELS, GAME, LENGTH, SIZE, MODIFIED = range(len(COLUMNS))
PATH_ROLE = Qt.ItemDataRole.UserRole
SORT_ROLE = Qt.ItemDataRole.UserRole + 1


class _FileTable(QTableWidget):
    """The file table. Selected files can be dragged out (to the mods or zip lists, or other programs)."""

    def mimeData(self, items):
        rows = sorted({i.row() for i in items})
        paths = [self.item(r, NAME).data(PATH_ROLE) for r in rows if self.item(r, NAME)]
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths if p])
        return data

    def mimeTypes(self):
        return ["text/uri-list"]

    def startDrag(self, supported_actions):
        # Copy only: dropping on a file manager must never move the files, and rows stay put.
        items = [self.item(r, NAME) for r in sorted({i.row() for i in self.selectedItems()})]
        if not items:
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData(items))
        drag.exec(Qt.DropAction.CopyAction, Qt.DropAction.CopyAction)


class FileTypeFilter(QWidget):
    """Check list of file categories and their extensions (lives inside the Files menu)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hidden: set[str] = set(DEFAULT_HIDDEN)  # extensions, and maybe "other"
        self._counts: dict[str, int] = {}
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        buttons = QHBoxLayout()
        for text, slot in (("Show all", self.show_all), ("Hide all", self.hide_all), ("Defaults", self.reset)):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(slot)
            buttons.addWidget(b)
        layout.addLayout(buttons)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setStretchLastSection(False)
        self.tree.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.tree)
        note = QLabel("Folders are always shown.")
        note.setStyleSheet("color: gray;")
        layout.addWidget(note)
        self.setMinimumSize(280, 330)
        self._build()

    def _build(self) -> None:
        self._updating = True
        grey = QColor("#8a8a8a")
        for key, label, extensions in FILE_CATEGORIES:
            item = QTreeWidgetItem([label, ""])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setForeground(1, grey)
            for e in extensions:
                child = QTreeWidgetItem([e, ""])
                child.setData(0, Qt.ItemDataRole.UserRole, e)
                child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                child.setForeground(1, grey)
                item.addChild(child)
            self.tree.addTopLevelItem(item)
        other = QTreeWidgetItem(["Other files", ""])
        other.setData(0, Qt.ItemDataRole.UserRole, OTHER_FILES)
        other.setToolTip(0, "Every file not in one of the categories above")
        other.setFlags(other.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        other.setForeground(1, grey)
        self.tree.addTopLevelItem(other)
        self._updating = False
        self._refresh()

    def _children(self, item: QTreeWidgetItem) -> list[str]:
        return [item.child(i).data(0, Qt.ItemDataRole.UserRole) for i in range(item.childCount())]

    def _refresh(self) -> None:
        """Update check marks and counts in place."""
        self._updating = True
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            keys = self._children(item) or [item.data(0, Qt.ItemDataRole.UserRole)]
            for j in range(item.childCount()):
                child = item.child(j)
                key = child.data(0, Qt.ItemDataRole.UserRole)
                child.setCheckState(0, Qt.CheckState.Unchecked if key in self.hidden else Qt.CheckState.Checked)
                count = self._counts.get(key, 0)
                child.setText(1, str(count) if count else "")
                child.setForeground(0, QColor("#8a8a8a") if not count else self.palette().text().color())
            shown = [k for k in keys if k not in self.hidden]
            item.setCheckState(0, Qt.CheckState.Checked if len(shown) == len(keys) else
                               Qt.CheckState.Unchecked if not shown else Qt.CheckState.PartiallyChecked)
            total = sum(self._counts.get(k, 0) for k in keys)
            item.setText(1, str(total) if total else "")
        self._updating = False

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating or column != 0:
            return
        keys = self._children(item) or [item.data(0, Qt.ItemDataRole.UserRole)]
        if item.checkState(0) == Qt.CheckState.Unchecked:
            self.hidden.update(keys)
        else:
            self.hidden.difference_update(keys)
        self._refresh()  # in place: rebuilding would delete the item whose signal we're in
        self.changed.emit()

    def set_counts(self, counts: dict[str, int]) -> None:
        """Files per extension (and "other") in the current folder."""
        self._counts = dict(counts)
        self._refresh()

    def set_hidden(self, hidden) -> None:
        self.hidden = set(hidden)
        self._refresh()

    def _set_and_emit(self, hidden) -> None:
        self.set_hidden(hidden)
        self.changed.emit()

    def show_all(self) -> None:
        self._set_and_emit(set())

    def hide_all(self) -> None:
        self._set_and_emit({e for _k, _l, exts in FILE_CATEGORIES for e in exts} | {OTHER_FILES})

    def reset(self) -> None:
        self._set_and_emit(DEFAULT_HIDDEN)


class _ImageView(QWidget):
    """Shows a picture scaled down to fit (never up beyond 4x), centred, on a checkerboard."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap = QPixmap()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(80, 60)

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self.pixmap = pixmap
        self.update()

    def scaled_size(self):
        if self.pixmap.isNull():
            return None
        size = self.pixmap.size()
        factor = min(self.width() / size.width(), self.height() / size.height(), 4.0)
        if factor >= 1:  # small pictures (e.g. Doom graphics) are enlarged in whole steps
            factor = max(1, int(factor))
        return size * factor

    def paintEvent(self, _event):
        painter = QPainter(self)
        size = self.scaled_size()
        if size is None:
            return
        x, y = (self.width() - size.width()) // 2, (self.height() - size.height()) // 2
        tile = 8
        light, dark = QColor("#bbbbbb"), QColor("#888888")
        for ty in range(y, y + size.height(), tile):
            for tx in range(x, x + size.width(), tile):
                w, h = min(tile, x + size.width() - tx), min(tile, y + size.height() - ty)
                painter.fillRect(tx, ty, w, h, light if ((tx - x) // tile + (ty - y) // tile) % 2 else dark)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, size.width() < self.pixmap.width())
        painter.drawPixmap(x, y, size.width(), size.height(), self.pixmap)


class _Item(QTableWidgetItem):
    """Table item that sorts by SORT_ROLE when set (numbers, dates, folders first)."""

    def __lt__(self, other):
        a, b = self.data(SORT_ROLE), other.data(SORT_ROLE)
        if a is not None and b is not None:
            try:
                return a < b
            except TypeError:
                pass
        return super().__lt__(other)


# ------------------------------------------------------------------ scanning

class _ScanSignals(QObject):
    result = Signal(int, object)  # generation, FileSummary


class _ScanJob(QRunnable):
    def __init__(self, generation: int, paths: list[Path], signals: _ScanSignals, browser):
        super().__init__()
        self.generation, self.paths, self.signals, self.browser = generation, paths, signals, browser

    def run(self):
        for p in self.paths:
            if self.browser._generation != self.generation:
                return  # a newer scan replaced this one
            self.signals.result.emit(self.generation, summarize(p))


# ------------------------------------------------------------------ panel

def _property_tree() -> QTreeWidget:
    tree = QTreeWidget()
    tree.setColumnCount(2)
    tree.setHeaderHidden(True)
    tree.setRootIsDecorated(False)
    tree.setAlternatingRowColors(True)
    tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    tree.header().setStretchLastSection(True)
    tree.setWordWrap(True)
    tree.setUniformRowHeights(False)
    return tree


class FileBrowser(QWidget):
    add_mods = Signal(list)  # paths
    add_to_submission = Signal(list)  # paths for the submission zip
    use_iwad = Signal(str)
    play_demo = Signal(str)
    directory_changed = Signal(str)
    layers_changed = Signal(dict)
    detach_requested = Signal()

    def __init__(self, places=None, sprite_iwads=None, prefer_submission=None, parent=None):
        super().__init__(parent)
        # Returns True when double-clicking a submittable file should add it to the submission zip.
        self._prefer_submission = prefer_submission or (lambda: False)
        self._map_window_split = QByteArray()  # the pop-out window's divider, kept between openings
        self._places = places or (lambda: [])
        self._sprite_iwads = sprite_iwads or (lambda: [])  # IWAD paths, preferred first
        self._sprite_cache: dict[tuple, SpriteSource] = {}
        self._current_sprites: SpriteSource | None = None
        self._generation = 0
        self._rows: dict[str, _Item] = {}  # path -> name item
        self._summaries: dict[str, FileSummary] = {}
        self._signals = _ScanSignals()
        self._signals.result.connect(self._on_result)
        self._detail_path: str | None = None
        self._current_map: MapData | None = None
        self._current_map_title = ""
        self._map_message = "Select a file with levels"
        self.map_window: MapWindow | None = None
        self.directory = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Path bar
        bar = QHBoxLayout()
        self.up_button = QToolButton()
        self.up_button.setText("↑")
        self.up_button.setToolTip("Parent folder")
        self.up_button.clicked.connect(self.go_up)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Folder")
        self.path_edit.returnPressed.connect(lambda: self.set_directory(self.path_edit.text()))
        browse = QToolButton()
        browse.setText("Browse…")
        browse.clicked.connect(self._browse)
        self.places_button = QToolButton()
        self.places_button.setText("Go to")
        self.places_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.places_menu = QMenu(self)
        self.places_menu.aboutToShow.connect(self._fill_places)
        self.places_button.setMenu(self.places_menu)
        refresh = QToolButton()
        refresh.setText("⟳")
        refresh.setToolTip("Refresh")
        refresh.clicked.connect(self.refresh)
        self.detach_button = QToolButton()
        self.detach_button.clicked.connect(self.detach_requested)
        self.set_detached(False)
        for w in (self.up_button, self.path_edit, browse, self.places_button, refresh, self.detach_button):
            bar.addWidget(w, 1 if w is self.path_edit else 0)
        layout.addLayout(bar)

        # Table
        self.table = _FileTable(0, len(COLUMNS))
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.table.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(NAME, Qt.SortOrder.AscendingOrder)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        for col, width in ((NAME, 170), (TYPE, 78), (LEVELS, 95), (GAME, 120), (LENGTH, 70), (SIZE, 75)):
            self.table.setColumnWidth(col, width)
        self.table.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 6)
        self.table.itemDoubleClicked.connect(self._on_double_click)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")
        self.files_button = QToolButton()
        self.files_button.setText("Filters ▾")
        self.files_button.setToolTip("Choose which kinds of files are listed")
        self.files_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.files_menu = QMenu(self.files_button)
        self.type_filter = FileTypeFilter()
        action = QWidgetAction(self.files_menu)
        action.setDefaultWidget(self.type_filter)
        self.files_menu.addAction(action)
        self.files_button.setMenu(self.files_menu)
        self.type_filter.changed.connect(lambda: self.refresh() if self.directory else None)
        status_row = QHBoxLayout()
        status_row.addWidget(self.files_button)
        status_row.addWidget(self.status, 1)

        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addWidget(self.table, 1)
        top_layout.addLayout(status_row)

        # Detail / Maps tabs
        self.tabs = QTabWidget()
        self.detail_tree = _property_tree()
        self.tabs.addTab(self.detail_tree, "Details")

        self.viewer = MapViewer()
        self.viewer.layers_changed.connect(self._on_layers_changed)
        self.viewer.popout_requested.connect(self.pop_out_map)
        self.preview = self.viewer.preview
        self.map_list = QListWidget()
        self.map_list.currentItemChanged.connect(self._on_map_selected)
        self.map_stats = _property_tree()
        self.right_split = right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self.map_list)
        right.addWidget(self.map_stats)
        right.setStretchFactor(0, 1)
        right.setStretchFactor(1, 2)
        right.setChildrenCollapsible(False)
        self.maps_split = QSplitter(Qt.Orientation.Horizontal)
        # The docked preview is swapped for a note while the map is popped out into its own window.
        self.viewer_stack = QStackedWidget()
        self.viewer_stack.addWidget(self.viewer)
        note = QWidget()
        note_layout = QVBoxLayout(note)
        note_layout.addStretch()
        note_label = QLabel("The map preview is open in its own window.")
        note_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note_label.setWordWrap(True)
        note_layout.addWidget(note_label)
        self.bring_back_button = QPushButton("Bring it back")
        self.bring_back_button.clicked.connect(self.close_map_window)
        note_layout.addWidget(self.bring_back_button, 0, Qt.AlignmentFlag.AlignHCenter)
        note_layout.addStretch()
        self.viewer_stack.addWidget(note)
        self.maps_split.addWidget(self.viewer_stack)
        self.maps_split.addWidget(right)
        self.maps_split.setStretchFactor(0, 11)  # preview gets the larger share
        self.maps_split.setStretchFactor(1, 9)
        self.maps_split.setSizes([550, 450])
        self.maps_split.setChildrenCollapsible(False)
        self.tabs.addTab(self.maps_split, "Maps")
        self.tabs.setTabVisible(MAPS_TAB, False)

        contents = QWidget()
        contents_layout = QVBoxLayout(contents)
        contents_layout.setContentsMargins(0, 4, 0, 0)
        self.contents_stack = QStackedWidget()
        self.text_view = QPlainTextEdit()
        self.text_view.setReadOnly(True)
        self.text_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.image_view = _ImageView()
        self.contents_stack.addWidget(self.text_view)
        self.contents_stack.addWidget(self.image_view)
        contents_layout.addWidget(self.contents_stack, 1)
        info_row = QHBoxLayout()
        self.contents_info = QLabel()
        self.contents_info.setStyleSheet("color: gray;")
        info_row.addWidget(self.contents_info, 1)
        self.wrap_check = QCheckBox("Wrap lines")
        self.wrap_check.toggled.connect(lambda on: self.text_view.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if on else QPlainTextEdit.LineWrapMode.NoWrap))
        info_row.addWidget(self.wrap_check)
        contents_layout.addLayout(info_row)
        self.tabs.addTab(contents, "Contents")
        self.tabs.setTabVisible(CONTENTS_TAB, False)

        self.main_split = split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(top)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)
        self._default_columns = self.table.horizontalHeader().saveState()

    def stop(self) -> None:
        """Cancel any background scan (call before closing)."""
        self._generation += 1

    # -------------------------------------------------------------- navigation
    def set_directory(self, path: str | Path) -> bool:
        p = Path(path).expanduser()
        if not p.is_dir():
            self.status.setText(f"Not a folder: {path}")
            return False
        self.directory = str(p.resolve())
        self.path_edit.setText(self.directory)
        self.up_button.setEnabled(Path(self.directory).parent != Path(self.directory))
        self.refresh()
        self.directory_changed.emit(self.directory)
        return True

    def set_detached(self, detached: bool) -> None:
        self.detach_button.setText("⇤ Attach" if detached else "⧉ Detach")
        self.detach_button.setToolTip("Put the file browser back into the main window" if detached
                                      else "Move the file browser into its own window")

    def reveal(self, path: str | Path) -> bool:
        """Show a file's folder with the file selected."""
        path = Path(path)
        folder = str(path.parent.resolve())
        if not path.is_dir() and not is_shown(path, self.hidden_types()):
            self.type_filter.set_hidden(self.hidden_types() - {filter_key(path)})  # show that kind of file
            if self.directory == folder:
                self.refresh()
        if self.directory != folder and not self.set_directory(folder):
            return False
        item = self._rows.get(str(path)) or self._rows.get(str(path.resolve()))
        if item is None:
            return False
        self.table.clearSelection()
        self.table.selectRow(item.row())
        self.table.scrollToItem(item)
        return True

    def go_up(self) -> None:
        if self.directory:
            self.set_directory(Path(self.directory).parent)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose folder", self.directory)
        if path:
            self.set_directory(path)

    def _fill_places(self) -> None:
        self.places_menu.clear()
        for label, path in self._places():
            if path and Path(path).is_dir():
                self.places_menu.addAction(f"{label}  ({path})", lambda p=path: self.set_directory(p))
        self.places_menu.addAction("Home", lambda: self.set_directory(Path.home()))

    def hidden_types(self) -> set[str]:
        """Extensions (and maybe "other") the file table leaves out."""
        return set(self.type_filter.hidden)

    def set_hidden_types(self, hidden) -> None:
        """Change the file filter (and refresh the table)."""
        self.type_filter.set_hidden(hidden)
        if self.directory:
            self.refresh()

    def refresh(self) -> None:
        self._generation += 1
        self._rows.clear()
        self._summaries.clear()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        entries: list[Path] = []
        counts: dict[str, int] = {}
        hidden = self.hidden_types()
        hidden_count = 0
        try:
            with os.scandir(self.directory) as it:
                for e in it:
                    if e.name.startswith("."):
                        continue
                    try:
                        if e.is_dir():
                            entries.append(Path(e.path))
                        elif e.is_file():
                            key = filter_key(e.name)
                            counts[key] = counts.get(key, 0) + 1
                            if key in hidden:
                                hidden_count += 1
                            else:
                                entries.append(Path(e.path))
                    except OSError:
                        continue
        except OSError as exc:
            self.status.setText(str(exc))
            self.table.setSortingEnabled(True)
            return
        for path in entries:
            self._add_row(quick_summary(path))
        self.table.setSortingEnabled(True)
        self.type_filter.set_counts(counts)
        files = [p for p in entries if not p.is_dir()]
        self.status.setText(f"{len(files)} file(s), {len(entries) - len(files)} folder(s)"
                            + (f", {hidden_count} hidden by the filter" if hidden_count else ""))
        self.files_button.setText("Filters ▾" if hidden == set(DEFAULT_HIDDEN) else "Filters (changed) ▾")
        if files:
            QThreadPool.globalInstance().start(_ScanJob(self._generation, files, self._signals, self))
        self._show_details(None)

    def _add_row(self, s: FileSummary) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        folder = s.kind == "Folder"
        name = _Item(("📁 " if folder else "") + s.path.name)
        name.setData(PATH_ROLE, str(s.path))
        name.setData(SORT_ROLE, (0 if folder else 1, s.path.name.lower()))
        name.setToolTip(str(s.path))
        self.table.setItem(row, NAME, name)
        for col in (TYPE, LEVELS, GAME, LENGTH, SIZE, MODIFIED):
            self.table.setItem(row, col, _Item())
        self._rows[str(s.path)] = name
        self._fill_row(row, s)

    def _fill_row(self, row: int, s: FileSummary) -> None:
        folder = s.kind == "Folder"
        values = {
            TYPE: (s.kind, None),
            LEVELS: (s.levels, (int(s.levels) if s.levels.isdigit() else -1, s.levels)),
            GAME: (s.game, None),
            LENGTH: (s.length, s.seconds if s.seconds is not None else -1.0),
            SIZE: ("" if folder else human_size(s.size), -1 if folder else s.size),
            MODIFIED: (datetime.fromtimestamp(s.mtime).strftime("%Y-%m-%d %H:%M") if s.mtime else "", s.mtime),
        }
        for col, (text, key) in values.items():
            item = self.table.item(row, col)
            item.setText(text)
            item.setData(SORT_ROLE, key)
            if col in (LENGTH, SIZE):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if s.error:
            for col in range(len(COLUMNS)):
                self.table.item(row, col).setForeground(QColor("#c0392b"))
            self.table.item(row, NAME).setToolTip(f"{s.path}\n{s.error}")

    def _on_result(self, generation: int, s: FileSummary) -> None:
        if generation != self._generation:
            return
        item = self._rows.get(str(s.path))
        if item is None:
            return
        self._summaries[str(s.path)] = s
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self._fill_row(item.row(), s)
        self.table.setSortingEnabled(sorting)

    # -------------------------------------------------------------- selection
    def selected_paths(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedItems()})
        return [self.table.item(r, NAME).data(PATH_ROLE) for r in rows]

    def _is_iwad(self, path: str) -> bool:
        s = self._summaries.get(path)
        if s is not None:
            return s.is_iwad
        try:
            return ext(path) in (".wad", ".pwd") and WadFile(path).kind == "IWAD"
        except WadError:
            return False

    def _on_double_click(self, item: QTableWidgetItem) -> None:
        path = self.table.item(item.row(), NAME).data(PATH_ROLE)
        if Path(path).is_dir():
            self.set_directory(path)
        elif submission_kind(path) and self._prefer_submission():
            self.add_to_submission.emit([path])
        elif ext(path) in DEMO_EXTENSIONS:
            self.play_demo.emit(path)
        elif self._is_iwad(path):
            self.use_iwad.emit(path)
        elif is_mod_file(path):
            self.add_mods.emit([path])

    def context_actions(self, paths: list[str]) -> list[QAction]:
        """Actions for the right-click menu (also used by tests)."""
        actions = []
        files = [p for p in paths if not Path(p).is_dir()]
        mods = [p for p in files if is_mod_file(p) and not self._is_iwad(p)]
        if mods:
            a = QAction(f"Add to Mods ({len(mods)})" if len(mods) > 1 else "Add to Mods", self)
            a.triggered.connect(lambda: self.add_mods.emit(mods))
            actions.append(a)
        if len(files) == 1 and self._is_iwad(files[0]):
            a = QAction("Use as IWAD", self)
            a.triggered.connect(lambda: self.use_iwad.emit(files[0]))
            actions.append(a)
        if len(files) == 1 and ext(files[0]) in DEMO_EXTENSIONS:
            a = QAction("Play Demo", self)
            a.triggered.connect(lambda: self.play_demo.emit(files[0]))
            actions.append(a)
        if len(paths) == 1 and Path(paths[0]).is_dir():
            a = QAction("Open Folder", self)
            a.triggered.connect(lambda: self.set_directory(paths[0]))
            actions.append(a)
        zippable = [p for p in files if submission_kind(p)]
        if zippable:
            n = f" ({len(zippable)})" if len(zippable) > 1 else ""
            a = QAction(f"Add to Submission Zip{n}", self)
            a.setToolTip("Add to the files to zip on the Demo Submission tab")
            a.triggered.connect(lambda: self.add_to_submission.emit(zippable))
            actions.append(a)
        if paths:
            a = QAction("Copy Path" if len(paths) == 1 else "Copy Paths", self)
            a.triggered.connect(lambda: QApplication.clipboard().setText("\n".join(paths)))
            actions.append(a)
        a = QAction("Refresh", self)
        a.triggered.connect(self.refresh)
        actions.append(a)
        return actions

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        for a in self.context_actions(self.selected_paths()):
            if a.text() in ("Copy Path", "Copy Paths", "Refresh"):
                if not menu.isEmpty() and not menu.actions()[-1].isSeparator():
                    menu.addSeparator()
            menu.addAction(a)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _on_selection(self) -> None:
        paths = self.selected_paths()
        self._show_details(paths[0] if len(paths) == 1 else None)

    # -------------------------------------------------------------- details
    def _show_details(self, path: str | None) -> None:
        self._detail_path = path
        self.detail_tree.clear()
        if not path or Path(path).is_dir():
            self.tabs.setTabVisible(MAPS_TAB, False)
            self._update_contents_tab(None)
            return
        bold = self.detail_tree.font()
        bold.setBold(True)
        for section, rows in details(path):
            header = QTreeWidgetItem([section, ""])
            header.setFont(0, bold)
            header.setFirstColumnSpanned(False)
            self.detail_tree.addTopLevelItem(header)
            for key, value in rows:
                item = QTreeWidgetItem([f"  {key}", value])
                item.setToolTip(1, value)
                self.detail_tree.addTopLevelItem(item)
        self._update_maps_tab(path)
        self._update_contents_tab(path)

    def _update_maps_tab(self, path: str) -> None:
        try:
            maps = list_maps(path)
        except Exception:  # noqa: BLE001 - an unreadable or damaged file simply has no maps tab
            maps = []
        self.tabs.setTabVisible(MAPS_TAB, bool(maps))
        self.map_list.blockSignals(True)
        self.map_list.clear()
        titles = level_names(path) if maps else {}
        for name in maps:
            item = QListWidgetItem(f"{name}   {titles[name]}" if name in titles else name)
            item.setData(PATH_ROLE, name)
            self.map_list.addItem(item)
        self.map_list.blockSignals(False)
        self.map_list.setVisible(len(maps) > 1)
        if maps:
            self.map_list.blockSignals(True)
            self.map_list.setCurrentRow(0)
            self.map_list.blockSignals(False)
            self._on_map_selected(self.map_list.item(0), None)
        else:
            self._show_map(None, "", "No levels")
            self.map_stats.clear()

    def _update_contents_tab(self, path: str | None) -> None:
        """Show a text or image file's contents on the Contents tab (hidden for other files)."""
        shown = None
        if path:
            e = ext(path)
            try:
                if e in IMAGE_EXTENSIONS:
                    shown = self._show_image(path)
                elif e in VIEWABLE_TEXT_EXTENSIONS or filter_key(path) == OTHER_FILES:
                    shown = self._show_text(path)
            except OSError as exc:
                self.text_view.setPlainText("")
                self.contents_stack.setCurrentWidget(self.text_view)
                self.contents_info.setText(f"Can't read the file: {exc}")
                shown = "text"
        if shown is None:
            self.text_view.clear()
            self.image_view.set_pixmap(QPixmap())
        self.tabs.setTabVisible(CONTENTS_TAB, shown is not None)
        self.wrap_check.setVisible(shown == "text")
        if shown and (ext(path) in TEXT_EXTENSIONS or shown == "image"):
            self.tabs.setCurrentIndex(CONTENTS_TAB)  # the main thing to see for these files

    def _show_text(self, path: str) -> str | None:
        preview = read_text_preview(path)
        if preview is None:
            return None  # binary: nothing to show
        text, truncated = preview
        self.text_view.setPlainText(text)
        self.contents_stack.setCurrentWidget(self.text_view)
        self.contents_info.setText("Showing the first 1 MB" if truncated else "")
        return "text"

    def _show_image(self, path: str) -> str:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        self.contents_stack.setCurrentWidget(self.image_view)
        if image.isNull():
            self.image_view.set_pixmap(QPixmap())
            self.contents_info.setText(f"Can't show this image: {reader.errorString()}")
        else:
            self.image_view.set_pixmap(QPixmap.fromImage(image))
            self.contents_info.setText(f"{image.width()} × {image.height()} pixels")
        return "image"

    def _on_map_selected(self, item, _previous) -> None:
        self.map_stats.clear()
        if item is None or not self._detail_path:
            return
        name = item.data(PATH_ROLE)
        try:
            m = read_map(self._detail_path, name)
        except Exception as exc:  # noqa: BLE001 - damaged map data must not break the panel
            self._show_map(None, name, f"Can't read {name}: {exc}")
            return
        title = item.text().split("   ", 1)[1] if "   " in item.text() else ""
        self._current_sprites = self.sprites_for(self._detail_path)
        self._show_map(m, f"{Path(self._detail_path).name} - {name}" + (f" {title}" if title else ""))
        self._sync_window_maps()
        bold = self.map_stats.font()
        bold.setBold(True)
        title = QTreeWidgetItem([name, item.text().split("   ", 1)[1] if "   " in item.text() else ""])
        title.setFont(0, bold)
        self.map_stats.addTopLevelItem(title)
        for key, value in map_stats(m):
            row = QTreeWidgetItem([key, value])
            row.setToolTip(1, value)
            self.map_stats.addTopLevelItem(row)

    # -------------------------------------------------------------- map views
    def sprites_for(self, path: str) -> SpriteSource | None:
        """Sprites for previewing ``path``: its own pictures first, then the IWADs.

        An IWAD being previewed is used before the launcher's selected IWAD; other known IWADs
        fill in sprites the first ones lack (e.g. Doom II monsters with a Doom 1 IWAD selected).
        """
        iwads = [p for p in self._sprite_iwads() if p]
        sources = []
        if ext(path) in (".wad", ".pwd"):
            sources.append(path)
        sources += [p for p in iwads if p != path]
        key = []
        for p in sources:
            try:
                key.append((p, Path(p).stat().st_mtime))
            except OSError:
                continue
        key = tuple(key)
        if not key:
            return None
        if key not in self._sprite_cache:
            if len(self._sprite_cache) > 8:
                self._sprite_cache.clear()
            self._sprite_cache[key] = SpriteSource.from_paths([p for p, _ in key])
        return self._sprite_cache[key]

    def _show_map(self, m: MapData | None, title: str, message: str = "") -> None:
        self._current_map, self._current_map_title = m, title
        self._map_message = message or "No levels"
        sprites = self._current_sprites if m is not None else None
        if self.map_window is not None:  # only the popped-out window draws the map
            self.map_window.show_map(m, title, message, sprites)
            if m is None:
                self.map_window.set_maps([], -1)
        else:
            self.viewer.set_map(m, message, sprites)

    def _sync_window_maps(self) -> None:
        if self.map_window is not None:
            labels = [self.map_list.item(i).text() for i in range(self.map_list.count())]
            self.map_window.set_maps(labels, self.map_list.currentRow())

    def _on_window_map_chosen(self, row: int) -> None:
        if row != self.map_list.currentRow():
            self.map_list.setCurrentRow(row)

    def pop_out_map(self) -> None:
        """Show the current map in its own resizable window (kept in sync with the selection)."""
        if self.map_window is None:
            self.map_window = MapWindow(self.window())
            if not self._map_window_split.isEmpty():
                self.map_window.split.restoreState(self._map_window_split)
            self.map_window.viewer.layers_changed.connect(self._on_layers_changed)
            self.map_window.closed.connect(self._on_map_window_closed)
            self.map_window.map_chosen.connect(self._on_window_map_chosen)
        self.map_window.viewer.set_layers(self.viewer.layers())
        self.map_window.show_map(self._current_map, self._current_map_title,
                                 "" if self._current_map else self._map_message,
                                 self._current_sprites if self._current_map else None)
        self._sync_window_maps()
        self.viewer_stack.setCurrentIndex(1)
        self.viewer.set_map(None)  # stop drawing the docked copy
        self.map_window.show()
        self.map_window.raise_()
        self.map_window.activateWindow()

    def _on_map_window_closed(self) -> None:
        self._map_window_split = self.map_window.split.saveState()
        self.map_window = None
        self.viewer_stack.setCurrentIndex(0)
        sprites = self._current_sprites if self._current_map is not None else None
        self.viewer.set_map(self._current_map, "" if self._current_map else self._map_message, sprites)

    def _on_layers_changed(self, layers: dict) -> None:
        for viewer in (self.viewer, self.map_window.viewer if self.map_window else None):
            if viewer is not None and viewer.layers() != layers:
                viewer.set_layers(layers)
        self.layers_changed.emit(layers)

    def layers(self) -> dict[str, bool]:
        return self.viewer.layers()

    def set_layers(self, layers: dict[str, bool]) -> None:
        self.viewer.set_layers(layers)

    # -------------------------------------------------------------- persistence
    def save_state(self) -> dict:
        """Layout (dividers, column widths) and filter settings, for the settings file."""
        return {**self.layout_state(),
                "hidden_types": sorted(self.hidden_types()),
                "wrap": "1" if self.wrap_check.isChecked() else ""}

    def layout_state(self) -> dict[str, str]:
        """Divider positions and column widths, as hex strings."""
        if self.map_window is not None:
            self._map_window_split = self.map_window.split.saveState()
        states = {"main_split": self.main_split.saveState(), "maps_split": self.maps_split.saveState(),
                  "right_split": self.right_split.saveState(),
                  "columns": self.table.horizontalHeader().saveState(),
                  "map_window_split": self._map_window_split}
        return {k: v.toHex().data().decode() for k, v in states.items() if not v.isEmpty()}

    def restore_state(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        self.type_filter.set_hidden(normalize_hidden(state.get("hidden_types")))
        self.wrap_check.setChecked(bool(state.get("wrap")))
        targets = {"main_split": self.main_split.restoreState, "maps_split": self.maps_split.restoreState,
                   "right_split": self.right_split.restoreState,
                   "columns": self.table.horizontalHeader().restoreState}
        for key in LAYOUT_KEYS:
            value = state.get(key)
            if not (isinstance(value, str) and value):
                continue
            data = QByteArray.fromHex(value.encode())
            if key == "map_window_split":
                self._map_window_split = data
                continue
            try:
                targets[key](data)
            except (TypeError, ValueError):
                pass

    def reset_layout(self) -> None:
        """Put the dividers and column widths back to how they start out."""
        for key in ("main_split", "maps_split", "right_split"):
            split_by_weights(getattr(self, key), DEFAULT_SPLITS[key])
        self.table.horizontalHeader().restoreState(self._default_columns)
        self._map_window_split = QByteArray()
        if self.map_window is not None:
            split_by_weights(self.map_window.split, DEFAULT_SPLITS["map_window_split"])

    def close_map_window(self) -> None:
        if self.map_window is not None:
            self.map_window.close()
