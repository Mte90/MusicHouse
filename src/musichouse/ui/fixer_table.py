"""Table widget + data ownership for the Fixer tab (extracted from fixer_tab.py).

Owns the QTableView + QAbstractTableModel, the ``_files_data`` list, row rendering/filtering,
the select-all header checkbox and the bidirectional drag-fill interaction.
The FixerTab shell delegates here and keeps the worker/DB orchestration.
"""
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QMouseEvent,
    QPainter,
    QPen,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QHeaderView,
    QStyledItemDelegate,
    QTableView,
    QWidget,
)

from musichouse import log_setup as logging

logger = logging.get_logger(__name__)


class _TableModelItem:
    """A QTableWidgetItem-like wrapper around a model index for compatibility."""
    
    def __init__(self, index, model):
        self._index = index
        self._model = model
    
    def text(self):
        return self._index.data(Qt.ItemDataRole.DisplayRole) or ""
    
    def toolTip(self):
        return self._index.data(Qt.ItemDataRole.ToolTipRole) or ""
    
    def data(self, role):
        return self._index.data(role)
    
    def setData(self, role, value):
        self._model.setData(self._index, value, role)
    
    def checkState(self):
        return self._index.data(Qt.ItemDataRole.CheckStateRole) or Qt.CheckState.Unchecked
    
    def setCheckState(self, state):
        self._model.setData(self._index, state, Qt.ItemDataRole.CheckStateRole)
    
    def setText(self, text):
        self._model.setData(self._index, text, Qt.ItemDataRole.EditRole)
    
    def setBackground(self, color):
        self._model.setData(self._index, color, Qt.ItemDataRole.BackgroundRole)
    
    def background(self):
        bg = self._index.data(Qt.ItemDataRole.BackgroundRole)
        if bg is None:
            return None
        class _ColorWrapper:
            def __init__(self, color):
                self._color = color
            def color(self):
                return self._color
        return _ColorWrapper(bg)
    
    def setForeground(self, color):
        self._model.setData(self._index, color, Qt.ItemDataRole.ForegroundRole)
    
    def foreground(self):
        fg = self._index.data(Qt.ItemDataRole.ForegroundRole)
        if fg is None:
            return None
        # Wrap QColor to provide .color() method for compatibility
        class _ColorWrapper:
            def __init__(self, color):
                self._color = color
            def color(self):
                return self._color
        return _ColorWrapper(fg)


class FixerTableModel(QAbstractTableModel):
    """Model for the Fixer table.
    
    Holds the filtered view of _files_data. Visual rows map to indices
    in the filtered list, and each filtered entry stores its original
    data_index into _files_data for UserRole compatibility.
    """
    
    def __init__(self, files_data: list[dict[str, Any]]):
        super().__init__()
        self._files_data = files_data
        self._filtered_indices: list[int] = []  # indices into _files_data
        self._checkbox_states: dict[int, Qt.CheckState] = {}  # data_idx -> CheckState
        self._headers = ["", "File", "Artist", "Title"]
        self._custom_tooltips: dict[tuple[int, int], str] = {}  # (data_idx, col) -> tooltip
        self._custom_backgrounds: dict[tuple[int, int], QColor] = {}  # (data_idx, col) -> color
        self._custom_data_indices: dict[int, int | None] = {}  # visual_row -> custom data_idx (for testing)
    
    @property
    def files_data(self) -> list[dict[str, Any]]:
        """Reference to the source data list."""
        return self._files_data
    
    @property
    def filtered_indices(self) -> list[int]:
        """List of indices into _files_data for current filter."""
        return self._filtered_indices
    
    def set_filtered_indices(self, indices: list[int]) -> None:
        """Replace the filtered view and emit modelReset."""
        self.beginResetModel()
        self._filtered_indices = indices
        self.endResetModel()
    
    def remove_data_indices(self, data_indices: list[int]) -> None:
        """Remove entries from _files_data and re-key all data_idx-keyed dicts.
        
        Args:
            data_indices: List of data indices (into _files_data) to remove.
            
        Raises:
            ValueError: If any data_index is out of range.
        """
        # Validate all indices are in range first
        for idx in data_indices:
            if idx < 0 or idx >= len(self._files_data):
                raise ValueError(f"data_index {idx} out of range (0-{len(self._files_data)-1})")
        
        # Deduplicate and sort
        data_indices = sorted(set(data_indices))
        
        # Return early if nothing to remove
        if not data_indices:
            return
        
        # Build old->new index map over the FULL data range (not filtered view)
        # For each old data_idx d not in data_indices:
        # new = d - (number of removed indices < d)
        old_to_new: dict[int, int] = {}
        removed_count = 0
        for d in range(len(self._files_data)):
            if d in data_indices:
                removed_count += 1
            else:
                old_to_new[d] = d - removed_count
        
        # beginResetModel to notify view of complete rebuild
        self.beginResetModel()
        
        # Drop states for REMOVED indices FIRST
        for removed_idx in data_indices:
            if removed_idx in self._checkbox_states:
                del self._checkbox_states[removed_idx]
        
        # Re-key _checkbox_states: remap surviving keys via old_to_new
        for old_idx, new_idx in old_to_new.items():
            if old_idx in self._checkbox_states:
                self._checkbox_states[new_idx] = self._checkbox_states.pop(old_idx)
        
        # Drop tooltips for REMOVED indices
        for removed_idx in data_indices:
            for col in range(4):
                if (removed_idx, col) in self._custom_tooltips:
                    del self._custom_tooltips[(removed_idx, col)]
        
        # Re-key _custom_tooltips: remap surviving keys via old_to_new
        for old_idx, new_idx in old_to_new.items():
            for col in range(4):
                key = (old_idx, col)
                if key in self._custom_tooltips:
                    self._custom_tooltips[(new_idx, col)] = self._custom_tooltips.pop(key)
        
        # Drop backgrounds for REMOVED indices
        for removed_idx in data_indices:
            for col in range(4):
                if (removed_idx, col) in self._custom_backgrounds:
                    del self._custom_backgrounds[(removed_idx, col)]
        
        # Re-key _custom_backgrounds: remap surviving keys via old_to_new
        for old_idx, new_idx in old_to_new.items():
            for col in range(4):
                key = (old_idx, col)
                if key in self._custom_backgrounds:
                    self._custom_backgrounds[(new_idx, col)] = self._custom_backgrounds.pop(key)
        
        # Map _filtered_indices through old_to_new (preserves active filter)
        self._filtered_indices = [old_to_new[idx] for idx in self._filtered_indices if idx not in data_indices]
        
        # Delete entries from _files_data in reverse order to preserve indices
        for data_idx in sorted(data_indices, reverse=True):
            del self._files_data[data_idx]
        
        # Clear _custom_data_indices (visual-row keys are stale after reset)
        self._custom_data_indices.clear()
        
        self.endResetModel()
    
    def rowCount(self, parent: QModelIndex | None = None) -> int:
        if parent and parent.isValid():
            return 0
        return len(self._filtered_indices)
    
    def columnCount(self, parent: QModelIndex | None = None) -> int:
        if parent and parent.isValid():
            return 0
        return 4  # Checkbox, File, Artist, Title
    
    def data(self, index: QModelIndex, role: int | None = None):
        if not index.isValid() or not (0 <= index.row() < len(self._filtered_indices)):
            return None
        
        data_idx = self._filtered_indices[index.row()]
        if data_idx < 0 or data_idx >= len(self._files_data):
            return None
        
        entry = self._files_data[data_idx]
        col = index.column()
        
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:  # Checkbox column - empty display
                return None
            elif col == 1:  # Filename
                return entry["filename"]
            elif col == 2:  # Artist
                return entry["existing_artist"] if entry["existing_artist"] else entry["suggested_artist"]
            elif col == 3:  # Title
                return entry["existing_title"] if entry["existing_title"] else entry["suggested_title"]
        
        elif role == Qt.ItemDataRole.CheckStateRole and col == 0:
            # Checkbox state - stored by data_idx. Normalize to the enum:
            # the real click path stores a plain int through QVariant, and
            # int == Qt.CheckState.Checked is False on Python 3.10 (T31 trap).
            data_idx = self._filtered_indices[index.row()]
            return Qt.CheckState(self._checkbox_states.get(data_idx, Qt.CheckState.Unchecked))
        
        elif role == Qt.ItemDataRole.UserRole:
            # Check for custom data_idx first (for testing invalid states)
            if index.row() in self._custom_data_indices:
                return self._custom_data_indices[index.row()]
            # Return the data_index for this row (critical for filter mapping)
            return data_idx
        
        elif role == Qt.ItemDataRole.ToolTipRole and col == 1:
            # Check for custom tooltip first, then default to path
            data_idx = self._filtered_indices[index.row()]
            custom_tooltip = self._custom_tooltips.get((data_idx, col))
            if custom_tooltip:
                return custom_tooltip
            return str(entry["path"])
        
        elif role == Qt.ItemDataRole.BackgroundRole:
            # Check for custom background
            data_idx = self._filtered_indices[index.row()]
            return self._custom_backgrounds.get((data_idx, col))
        
        elif role == Qt.ItemDataRole.ForegroundRole and (col == 2 and entry["missing_artist"] or col == 3 and entry["missing_title"]):
            return QColor(Qt.GlobalColor.red)
        
        return None
    
    def setData(self, index: QModelIndex, value: Any, role: int | None = None) -> bool:
        if not index.isValid():
            return False
        
        data_idx = self._filtered_indices[index.row()]
        if data_idx < 0 or data_idx >= len(self._files_data):
            return False
        
        col = index.column()
        
        if role == Qt.ItemDataRole.EditRole:
            if col == 2:  # Artist
                self._files_data[data_idx]["existing_artist"] = value
                self.dataChanged.emit(index, index, [role])
                self._auto_check_row(index)
                return True
            elif col == 3:  # Title
                self._files_data[data_idx]["existing_title"] = value
                self.dataChanged.emit(index, index, [role])
                self._auto_check_row(index)
                return True
        
        elif role == Qt.ItemDataRole.CheckStateRole and col == 0:
            # Checkbox state changes - store by data_idx, always as the enum
            # (Qt delivers a plain int here on real clicks)
            data_idx = self._filtered_indices[index.row()]
            self._checkbox_states[data_idx] = Qt.CheckState(value)
            self.dataChanged.emit(index, index, [role])
            return True
        
        elif role == Qt.ItemDataRole.ToolTipRole:
            # Store custom tooltip by (data_idx, col)
            data_idx = self._filtered_indices[index.row()]
            self._custom_tooltips[(data_idx, index.column())] = value
            self.dataChanged.emit(index, index, [role])
            return True
        
        elif role == Qt.ItemDataRole.BackgroundRole:
            # Store custom background by (data_idx, col)
            data_idx = self._filtered_indices[index.row()]
            self._custom_backgrounds[(data_idx, index.column())] = value
            self.dataChanged.emit(index, index, [role])
            return True
        
        elif role == Qt.ItemDataRole.UserRole:
            # Allow setting custom data_idx (for testing invalid states)
            self._custom_data_indices[index.row()] = value
            return True
        
        return False

    def _auto_check_row(self, index: QModelIndex) -> None:
        """Check a row's checkbox when its Artist/Title cell is edited.

        Editing means the user prepared a fix for that file, so it joins the
        fix set without a separate click (drag-fill ranges get this too).
        """
        self._checkbox_states[self._filtered_indices[index.row()]] = Qt.CheckState.Checked
        check_index = self.index(index.row(), 0)
        self.dataChanged.emit(check_index, check_index, [Qt.ItemDataRole.CheckStateRole])
    
    def headerData(self, section: int, orientation, role: int | None = None):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole and 0 <= section < len(self._headers):
            return self._headers[section]
        return None
    
    def flags(self, index: QModelIndex) -> "Qt.ItemFlag":
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        
        col = index.column()
        base_flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        
        if col == 0:  # Checkbox
            return base_flags | Qt.ItemFlag.ItemIsUserCheckable
        elif col in (2, 3):  # Editable columns
            return base_flags | Qt.ItemFlag.ItemIsEditable
        else:
            return base_flags


class HandleDelegate(QStyledItemDelegate):
    """Custom delegate that draws a fill handle in the bottom-right corner of Artist cells.
    
    The handle is an 8x8px dark square with a light border, styled like Excel's fill handle.
    It appears on the last visible row's Artist cell to indicate drag-fill is available.
    Paints on every visible Artist cell but only the last row's handle is noticeable.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        # Handle styling: dark border, light fill
        self._handle_pen = QPen(QColor(80, 80, 80), 1)
        self._handle_brush = QBrush(QColor(220, 230, 255))
    
    def paint(self, painter, option, index):
        """Paint the item, then the fill handle on every Artist cell.

        Excel shows the handle on the selected cell; with NoSelection the
        next-best affordance is a subtle handle on every Artist cell — the
        previous "last visible row only" design made the handle practically
        undiscoverable (bottom of a 200+ row scroll).
        """
        super().paint(painter, option, index)

        if index.column() != 2:
            return

        self._draw_handle(painter, option)
    
    def _draw_handle(self, painter: QPainter, option):
        """Draw the 8x8px fill handle in the bottom-right corner."""
        rect = option.rect

        # Calculate handle position (8x8px in bottom-right corner)
        handle_size = 8
        x = rect.right() - handle_size - 2  # -2 for spacing from border
        y = rect.bottom() - handle_size - 2
        
        # Ensure we're within bounds
        x = max(0, x)
        y = max(0, y)
        
        # Draw handle rectangle
        painter.setPen(self._handle_pen)
        painter.setBrush(self._handle_brush)
        painter.drawRect(x, y, handle_size, handle_size)


class FixerTable(QWidget):
    """Table of MP3 files needing tag fixes.

    Invariants (project rules):
    - ``files_data`` order matches visual row order; sorting stays DISABLED
      so row indices always line up with data indices.
    - Selection mode is NoSelection by design; "selecting" a row means
      setting the current cell.
    - Widget structure is built eagerly in __init__ (no lazy members).
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._files_data: list[dict[str, Any]] = []
        self._model = FixerTableModel(self._files_data)
        self._select_all_cb: QCheckBox | None = None
        self._artist_delegate: HandleDelegate | None = None

        # Fill handle state for drag-fill operation
        self._fill_handle_active = False
        self._fill_handle_start_row: int | None = None
        self._fill_handle_current_row: int | None = None

        self._setup_table()
        self._setup_select_all_header()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def _setup_table(self):
        """Create and configure the file table."""
        from PyQt6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Table view with model - sorting DISABLED to prevent data corruption
        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        # Disable selection for the entire table (checkboxes don't need row selection)
        self._table.setSelectionMode(QTableView.SelectionMode.NoSelection)
        # Note: itemChanged/signal connections moved to FixerTab shell
        # self._table.itemChanged.connect(self._on_item_changed)
        self._model.dataChanged.connect(self._on_data_changed)
        self._table.setAlternatingRowColors(True)
        # Install event filter for drag-fill handling on OUR viewport
        self._table.viewport().installEventFilter(self)
        # CRITICAL: Disable sorting to prevent row index mismatch bug
        self._table.setSortingEnabled(False)
        # Set custom delegate for Artist column (col 2) to draw fill handle
        self._artist_delegate = HandleDelegate(self)
        self._table.setItemDelegateForColumn(2, self._artist_delegate)

        layout.addWidget(self._table)

    @property
    def table(self) -> QTableView:
        """The underlying QTableView."""
        return self._table
    
    def item(self, row: int, column: int):
        """Return a QTableWidgetItem-like wrapper for compatibility."""
        model = self._model
        index = model.index(row, column)
        if index.isValid():
            return _TableModelItem(index, model)
        return None

    @property
    def model(self) -> FixerTableModel:
        """The underlying model."""
        return self._model
    
    @property
    def files_data(self) -> list[dict[str, Any]]:
        """The data list; mutations keep identity, assignment replaces."""
        return self._files_data

    @files_data.setter
    def files_data(self, value: list[dict[str, Any]]) -> None:
        self._files_data = value
        self._model._files_data = value

    # ------------------------------------------------------------------
    # Data + row rendering
    # ------------------------------------------------------------------

    def add_entry(self, entry: dict[str, Any], filter_text: str) -> None:
        """Append one entry and show it only if it passes the current filter.

        Args:
            entry: Dict with path (must be Path object), filename, existing_,
                   suggested_, missing_ keys.
            filter_text: Current filter combo text.
        """
        # Ensure path is a Path object (convert string paths for consistency)
        if isinstance(entry["path"], str):
            entry["path"] = Path(entry["path"])

        self._files_data.append(entry)
        
        # Auto-populate existing_ fields from suggested_ when existing is empty.
        # This matches the old QTableWidget behavior where cellChanged signal
        # would update _files_data when cells were set via setItem.
        # CRITICAL: Do NOT change missing_artist/missing_title - those control filtering.
        if not entry["existing_artist"] and entry["suggested_artist"]:
            entry["existing_artist"] = entry["suggested_artist"]
        if not entry["existing_title"] and entry["suggested_title"]:
            entry["existing_title"] = entry["suggested_title"]

        if self._should_show_entry(entry, filter_text):
            # Model handles rendering via filtered_indices
            pass

    def apply_filter(self, filter_text: str, search_pattern: str = "", folder_path: str = "") -> int:
        """Rebuild the table showing only entries matching filter + search + folder.

        The rebuild is wrapped in blockSignals + setUpdatesEnabled(False) so
        creating thousands of rows does not dispatch per-item signals nor
        repaint per row (the previous blocking state is restored, keeping
        callers like _apply_fill free to block around us).

        Args:
            filter_text: Filter combo text ("All", "Missing Artist", etc.).
            search_pattern: Search pattern for filename matching.
            folder_path: Optional folder path to filter by (empty string = all folders).

        Returns:
            The resulting visible row count.
        """
        was_blocked = self._table.signalsBlocked()
        self._table.setUpdatesEnabled(False)
        self._table.blockSignals(True)
        try:
            # Build filtered indices list
            filtered = []
            for idx, entry in enumerate(self._files_data):
                should_show = self._should_show_entry(entry, filter_text, folder_path)
                # Also check search pattern
                if should_show and search_pattern:
                    should_show = search_pattern in entry["filename"].lower()
                if should_show:
                    filtered.append(idx)
            
            # Update model with new filtered view
            self._model.set_filtered_indices(filtered)
        finally:
            self._table.blockSignals(was_blocked)
            self._table.setUpdatesEnabled(True)

        return self._model.rowCount()

    def _should_show_entry(self, entry: dict, filter_text: str, folder_path: str = "") -> bool:
        """Check if entry should be shown based on filter + folder.

        CRITICAL: Only show entries that actually need fixing.
        
        Args:
            entry: Entry dict with path, missing_artist, missing_title keys.
            filter_text: Filter combo text ("All", "Missing Artist", etc.).
            folder_path: Optional folder path to filter by (empty = all folders).
            
        Returns:
            True if entry passes all filters.
        """
        # First check: entry MUST have at least one missing tag
        if not (entry["missing_artist"] or entry["missing_title"]):
            return False  # Skip files with complete metadata

        # Folder filter: check if entry's parent matches
        if folder_path:
            entry_folder = str(entry["path"].parent)
            # Handle both str and Path types for folder_path
            if str(folder_path) != entry_folder:
                return False

        # Then apply specific filter
        if filter_text == "All":
            return True
        elif filter_text == "Missing Artist":
            return entry["missing_artist"]
        elif filter_text == "Missing Title":
            return entry["missing_title"]
        elif filter_text == "Both":
            return entry["missing_artist"] and entry["missing_title"]
        return True

    def _add_row_to_table(self, entry: dict):
        """Add a row to the table (called during initial population).
        
        Note: With the model approach, rows are not individually added.
        This method exists for compatibility but the model handles rendering.
        """
        # Model handles rendering via filtered_indices

    # ------------------------------------------------------------------
    # Checkbox / selection helpers
    # ------------------------------------------------------------------

    def _get_checked_rows(self) -> set:
        """Get set of row indices that are checked."""
        checked = set()
        for row in range(self._table.model().rowCount()):
            index = self._table.model().index(row, 0)
            state = index.data(Qt.ItemDataRole.CheckStateRole)
            if state == Qt.CheckState.Checked:
                checked.add(row)
        return checked

    def _set_all_checkboxes(self, checked: bool):
        """Set all checkboxes to the given state."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        model = self._table.model()
        for row in range(model.rowCount()):
            index = model.index(row, 0)
            data_idx = index.data(Qt.ItemDataRole.UserRole)
            if data_idx is not None:
                model.setData(index, state, Qt.ItemDataRole.CheckStateRole)

    def get_selected_files(self) -> list[Path]:
        """Get list of selected file paths (from checkboxes)."""
        selected = []
        for row in range(self._table.model().rowCount()):
            index = self._table.model().index(row, 0)
            state = index.data(Qt.ItemDataRole.CheckStateRole)
            if state == Qt.CheckState.Checked:
                data_idx = index.data(Qt.ItemDataRole.UserRole)
                if data_idx is not None and 0 <= data_idx < len(self._files_data):
                    selected.append(self._files_data[data_idx]["path"])
        return selected

    def _get_data_index_for_row(self, row: int) -> int | None:
        """Get the files_data index for a visual row."""
        index = self._table.model().index(row, 0)
        return index.data(Qt.ItemDataRole.UserRole)

    # ------------------------------------------------------------------
    # Item-change data sync
    # ------------------------------------------------------------------

    def _on_item_changed(self, item):
        """Handle item changes (e.g., checkbox toggling)."""
        # Note: With model approach, itemChanged signal is not used

    def _on_data_changed(self, top_left, bottom_right, roles):
        """Handle data changes: sync edited text back into files_data.
        
        When called from tests, top_left/bottom_right may be (row, col) integers.
        When called from the model signal, they are QModelIndex objects.
        """
        
        # Handle test calls with integer args
        if isinstance(top_left, int):
            row = top_left
            column = bottom_right
            index = self._table.model().index(row, column)
        else:
            # Model signal call
            row = top_left.row()
            column = top_left.column()
            index = top_left
        
        data_idx = index.data(Qt.ItemDataRole.UserRole)
        if data_idx is None or not (0 <= data_idx < len(self._files_data)):
            return
        if column == 2:  # Artist column
            self._files_data[data_idx]["existing_artist"] = index.data(Qt.ItemDataRole.DisplayRole)
        elif column == 3:  # Title column
            self._files_data[data_idx]["existing_title"] = index.data(Qt.ItemDataRole.DisplayRole)

    # ------------------------------------------------------------------
    # Select-all header
    # ------------------------------------------------------------------

    def _setup_select_all_header(self):
        """Add Select All checkbox wiring to the table header."""
        if not self._select_all_cb:
            self._select_all_cb = QCheckBox("Select All")
            self._select_all_cb.stateChanged.connect(self._toggle_all_rows)

            header = self._table.horizontalHeader()
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionsClickable(True)
            header.sectionClicked.connect(self._on_header_clicked)

    def _on_header_clicked(self, logical_index: int):
        """Handle header click - toggle select all if first column clicked."""
        if logical_index == 0 and self._select_all_cb:
            current_state = self._select_all_cb.checkState()
            new_state = (
                Qt.CheckState.Unchecked
                if current_state == Qt.CheckState.Checked
                else Qt.CheckState.Checked
            )
            self._select_all_cb.setCheckState(new_state)
            self._toggle_all_rows(new_state)

    def _toggle_all_rows(self, state):
        """Toggle all row checkboxes based on header checkbox state.

        stateChanged delivers an int; direct callers may pass the enum —
        normalize before comparing (int == enum is always False on Python 3.10).
        """
        checked = Qt.CheckState(state) == Qt.CheckState.Checked
        self._set_all_checkboxes(checked)

    def _update_header_checkbox_state(self):
        """Update header checkbox state based on row checkbox states."""
        if not self._select_all_cb:
            return

        all_checked = True
        any_checked = False

        for row in range(self._table.model().rowCount()):
            index = self._table.model().index(row, 0)
            state = index.data(Qt.ItemDataRole.CheckStateRole)
            if state == Qt.CheckState.Checked:
                any_checked = True
            else:
                all_checked = False

        if all_checked and any_checked:
            self._select_all_cb.setCheckState(Qt.CheckState.Checked)
        else:
            self._select_all_cb.setCheckState(Qt.CheckState.Unchecked)

    # ------------------------------------------------------------------
    # Drag-fill (bidirectional) on the Artist column
    # ------------------------------------------------------------------

    def eventFilter(self, obj, event):
        """Handle events for drag-fill on Artist column."""
        from PyQt6.QtCore import QEvent

        if obj == self._table.viewport():
            if event.type() == QEvent.Type.MouseButtonPress:
                return self._handle_mouse_press(event)
            elif event.type() == QEvent.Type.MouseMove:
                return self._handle_mouse_move(event)
            elif event.type() == QEvent.Type.MouseButtonRelease:
                return self._handle_mouse_release(event)
            elif event.type() == QEvent.Type.MouseButtonDblClick:
                return self._handle_double_click(event)

        return super().eventFilter(obj, event)
    
    def _handle_mouse_move(self, event: QMouseEvent) -> bool:
        """Handle mouse move during drag."""
        if not self._fill_handle_active:
            # Check if hovering over handle zone - show cursor
            index = self._table.indexAt(event.pos())
            if index.isValid() and index.column() == 2:
                row = index.row()
                cell_rect = self._table.visualRect(index)
                handle_rect = cell_rect.adjusted(
                    cell_rect.width() - 10, cell_rect.height() - 10, 0, 0
                )
                if handle_rect.contains(event.pos()):
                    self._table.viewport().setCursor(QCursor(Qt.CursorShape.CrossCursor))
                else:
                    self._table.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return False

        index = self._table.indexAt(event.pos())
        if not index.isValid() or index.column() != 2:
            return False

        row = index.row()
        start_row = self._fill_handle_start_row

        if start_row is not None and row != self._fill_handle_current_row:
            # Clamp row to valid range
            row = max(0, min(row, self._table.model().rowCount() - 1))
            self._fill_handle_current_row = row

            # Highlight the range (works in both directions)
            min_row = min(start_row, row)
            max_row = max(start_row, row)
            self._highlight_fill_range(min_row, max_row)

        return False

    def _handle_mouse_press(self, event: QMouseEvent) -> bool:
        """Handle mouse press for fill handle detection.
        
        Returns True if handle is activated. Zero-distance press+release
        (double-click case) will be a no-op.
        """
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        # Use indexAt instead of itemAt for model-based access
        index = self._table.indexAt(event.pos())
        if not index.isValid() or index.column() != 2:
            return False

        row = index.row()

        # Check if click is in bottom-right corner (fill handle area ~10x10px)
        cell_rect = self._table.visualRect(index)
        handle_rect = cell_rect.adjusted(
            cell_rect.width() - 10, cell_rect.height() - 10, 0, 0
        )

        if handle_rect.contains(event.pos()):
            self._fill_handle_active = True
            self._fill_handle_start_row = row
            self._fill_handle_current_row = row

            # Highlight the source cell
            self._highlight_fill_range(row, row)
            return True

        return False

    def _handle_mouse_move(self, event: QMouseEvent) -> bool:
        """Handle mouse move during drag."""
        if not self._fill_handle_active:
            return False

        index = self._table.indexAt(event.pos())
        if not index.isValid() or index.column() != 2:
            return False

        row = index.row()
        start_row = self._fill_handle_start_row

        if start_row is not None and row != self._fill_handle_current_row:
            # Clamp row to valid range
            row = max(0, min(row, self._table.model().rowCount() - 1))
            self._fill_handle_current_row = row

            # Highlight the range (works in both directions)
            min_row = min(start_row, row)
            max_row = max(start_row, row)
            self._highlight_fill_range(min_row, max_row)

        return False

    def _handle_mouse_release(self, event: QMouseEvent) -> bool:
        """Handle mouse release to apply fill.
        
        Zero-distance press+release (double-click case) is a no-op.
        Double-click on the handle zone triggers fill-down to last filtered row.
        """
        if not self._fill_handle_active:
            return False

        self._fill_handle_active = False
        start_row = self._fill_handle_start_row
        current_row = self._fill_handle_current_row

        # Clear highlighting
        self._clear_fill_highlight()

        handled = False
        
        # Zero-distance drag: no-op (this is the double-click case)
        if start_row is None or current_row is None or start_row == current_row:
            return False
        
        # Apply the fill (both directions)
        min_row = min(start_row, current_row)
        max_row = max(start_row, current_row)
        
        # Get source value via model
        source_index = self._table.model().index(start_row, 2)
        source_artist = source_index.data(Qt.ItemDataRole.DisplayRole) or ""

        if source_artist:  # Only fill if source is not empty
            self._apply_fill(start_row, min_row, max_row, source_artist)
            handled = True

        self._fill_handle_start_row = None
        self._fill_handle_current_row = None

        return handled

    def _highlight_fill_range(self, start_row: int, end_row: int):
        """Highlight the range of cells being filled by setting a temporary background color."""
        # Clear previous highlights
        self._clear_fill_highlight()

        # Store original backgrounds as QColor
        self._fill_original_bg: dict[int, QColor] = {}

        highlight_color = QColor(100, 180, 255, 120)  # Light blue highlight with partial alpha
        highlight_brush = QBrush(highlight_color)

        for row in range(start_row, end_row + 1):
            # Get the data index for this row
            data_idx = self._get_data_index_for_row(row)
            if data_idx is not None and 0 <= data_idx < len(self._files_data):
                # Store original background
                self._fill_original_bg[row] = QColor()
                
                # Apply temporary highlight to all visible columns (1-3, skip checkbox)
                for col in range(1, 4):
                    index = self._table.model().index(row, col)
                    if index.isValid():
                        self._table.model().setData(index, highlight_brush, Qt.ItemDataRole.BackgroundRole)

    def _clear_fill_highlight(self):
        """Clear fill highlight and restore original backgrounds."""
        if hasattr(self, "_fill_original_bg"):
            for row in list(self._fill_original_bg.keys()):
                data_idx = self._get_data_index_for_row(row)
                if data_idx is not None and 0 <= data_idx < len(self._files_data):
                    # Remove highlight background from all visible columns
                    for col in range(1, 4):
                        index = self._table.model().index(row, col)
                        if index.isValid():
                            self._table.model().setData(index, None, Qt.ItemDataRole.BackgroundRole)
            del self._fill_original_bg

    def _apply_fill(self, source_row: int, min_row: int, max_row: int, artist_value: str):
        """Apply the fill operation to the target rows.
        
        Does NOT mark rows as non-missing - the filter logic should determine
        visibility. This prevents the regression where filling a row would
        cause it to disappear when the filter is "Missing Artist".
        """
        # Block signals to prevent multiple re-renders
        self._table.blockSignals(True)

        try:
            for row in range(min_row, max_row + 1):
                if row == source_row:
                    continue  # Skip source row

                # Update files_data via model
                data_idx = self._get_data_index_for_row(row)
                if data_idx is not None and 0 <= data_idx < len(self._files_data):
                    self._files_data[data_idx]["existing_artist"] = artist_value
                    # Do NOT mark as no longer missing - let the filter decide

            # Re-render affected rows
            self.apply_filter(self._current_filter_text(), "")

        finally:
            self._table.blockSignals(False)

    def _apply_fill_down(self, source_row: int, target_row: int):
        """Double-click fill-down: fill source artist from source_row down to target_row (last visible).
        
        This is Excel's double-click fill handle behavior - fills down to the last row
        of the current filter, not beyond.
        """
        if target_row < source_row:
            return  # Nothing to fill
        
        # Get last visible row (end of filtered_indices)
        last_row = self._table.model().rowCount() - 1
        if last_row <= source_row:
            return  # No rows to fill to
        
        target_row = last_row
        
        # Get source value via model
        source_index = self._table.model().index(source_row, 2)
        source_artist = source_index.data(Qt.ItemDataRole.DisplayRole) or ""

        if source_artist:  # Only fill if source is not empty
            # Use _apply_fill with source_row and target_row as both min and max
            # to fill down (not bidirectional)
            self._apply_fill(source_row, source_row, target_row, source_artist)

    def _handle_double_click(self, event: QMouseEvent) -> bool:
        """Handle double-click on the handle zone to trigger fill-down.
        
        Returns True if double-click was handled.
        """
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        # Use indexAt instead of itemAt for model-based access
        index = self._table.indexAt(event.pos())
        if not index.isValid() or index.column() != 2:
            return False

        row = index.row()

        # Check if click is in bottom-right corner (fill handle area ~10x10px)
        cell_rect = self._table.visualRect(index)
        handle_rect = cell_rect.adjusted(
            cell_rect.width() - 10, cell_rect.height() - 10, 0, 0
        )

        if handle_rect.contains(event.pos()):
            # Perform fill-down to last visible row
            self._apply_fill_down(row, row)
            return True

        return False

    def _current_filter_text(self) -> str:
        """Filter text to use for internal re-renders.

        The shell (FixerTab) owns the filter combo; when it is not reachable
        (standalone FixerTable use) fall back to showing everything that
        needs fixing.
        """
        filter_provider = getattr(self, "_filter_text_provider", None)
        if filter_provider is not None:
            return filter_provider()
        return "All"
