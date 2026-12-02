"""Table widget + data ownership for the Fixer tab (extracted from fixer_tab.py).

Owns the QTableWidget, the ``_files_data`` list, row rendering/filtering,
the select-all header checkbox and the bidirectional drag-fill interaction.
The FixerTab shell delegates here and keeps the worker/DB orchestration.
"""
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QMouseEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from musichouse import log_setup as logging

logger = logging.get_logger(__name__)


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
        self._select_all_cb: QCheckBox | None = None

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

        # Table widget - sorting DISABLED to prevent data corruption
        # When sorting is enabled, visual row indices don't match files_data
        # indices, causing tags to be written to wrong files (critical bug)
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["", "File", "Artist", "Title"])
        self._table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self._table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self._table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        # Disable selection for the entire table (checkboxes don't need row selection)
        self._table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._table.itemChanged.connect(self._on_item_changed)
        self._table.cellChanged.connect(self._on_cell_changed)
        self._table.setAlternatingRowColors(True)
        # Install event filter for drag-fill handling on OUR viewport
        self._table.viewport().installEventFilter(self)
        # CRITICAL: Disable sorting to prevent row index mismatch bug
        self._table.setSortingEnabled(False)

        layout.addWidget(self._table)

    @property
    def table(self) -> QTableWidget:
        """The underlying QTableWidget."""
        return self._table

    @property
    def files_data(self) -> list[dict[str, Any]]:
        """The data list; mutations keep identity, assignment replaces."""
        return self._files_data

    @files_data.setter
    def files_data(self, value: list[dict[str, Any]]) -> None:
        self._files_data = value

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

        if self._should_show_entry(entry, filter_text):
            self._add_row_to_table(entry)

    def apply_filter(self, filter_text: str, search_pattern: str = "") -> int:
        """Rebuild the table showing only entries matching filter + search.

        Returns the resulting visible row count.
        """
        self._table.setRowCount(0)

        for idx, entry in enumerate(self._files_data):
            should_show = self._should_show_entry(entry, filter_text)
            # Also check search pattern
            if should_show and search_pattern:
                should_show = search_pattern in entry["filename"].lower()
            if should_show:
                self._add_row_to_table(entry, data_index=idx)

        return self._table.rowCount()

    def _should_show_entry(self, entry: dict, filter_text: str) -> bool:
        """Check if entry should be shown based on filter.

        CRITICAL: Only show entries that actually need fixing.
        """
        # First check: entry MUST have at least one missing tag
        if not (entry["missing_artist"] or entry["missing_title"]):
            return False  # Skip files with complete metadata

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

    def _add_row_to_table(self, entry: dict, data_index: int | None = None):
        """Add a row to the table.

        Args:
            data_index: Index into files_data for this entry.
                        If None, assumes entry was just appended (len - 1).
        """
        row = self._table.rowCount()
        self._table.insertRow(row)

        if data_index is None:
            data_index = len(self._files_data) - 1

        # Checkbox
        checkbox_item = QTableWidgetItem()
        checkbox_item.setFlags(
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsUserCheckable
            | Qt.ItemFlag.ItemIsSelectable
        )
        checkbox_item.setCheckState(Qt.CheckState.Unchecked)
        checkbox_item.setData(Qt.ItemDataRole.UserRole, data_index)
        self._table.setItem(row, 0, checkbox_item)

        # File name with tooltip showing full path
        filename_item = QTableWidgetItem(entry["filename"])
        filename_item.setToolTip(str(entry["path"]))  # Show full path on hover
        self._table.setItem(row, 1, filename_item)

        # Artist: show existing, or suggested if missing
        artist_display = (
            entry["existing_artist"] if entry["existing_artist"] else entry["suggested_artist"]
        )
        artist_item = QTableWidgetItem(artist_display)
        artist_item.setFlags(artist_item.flags() | Qt.ItemFlag.ItemIsEditable)
        if entry["missing_artist"]:
            artist_item.setForeground(Qt.GlobalColor.red)
        self._table.setItem(row, 2, artist_item)

        # Title: show existing, or suggested if missing
        title_display = (
            entry["existing_title"] if entry["existing_title"] else entry["suggested_title"]
        )
        title_item = QTableWidgetItem(title_display)
        title_item.setFlags(title_item.flags() | Qt.ItemFlag.ItemIsEditable)
        if entry["missing_title"]:
            title_item.setForeground(Qt.GlobalColor.red)
        self._table.setItem(row, 3, title_item)

    # ------------------------------------------------------------------
    # Checkbox / selection helpers
    # ------------------------------------------------------------------

    def _get_checked_rows(self) -> set:
        """Get set of row indices that are checked."""
        checked = set()
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                checked.add(row)
        return checked

    def _set_all_checkboxes(self, checked: bool):
        """Set all checkboxes to the given state."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item:
                item.setCheckState(state)

    def get_selected_files(self) -> list[Path]:
        """Get list of selected file paths (from checkboxes)."""
        selected = []
        for row in range(self._table.rowCount()):
            checkbox_item = self._table.item(row, 0)
            if checkbox_item and checkbox_item.checkState() == Qt.CheckState.Checked:
                data_idx = checkbox_item.data(Qt.ItemDataRole.UserRole)
                if data_idx is not None and 0 <= data_idx < len(self._files_data):
                    selected.append(self._files_data[data_idx]["path"])
        return selected

    def _get_data_index_for_row(self, row: int) -> int | None:
        """Get the files_data index for a visual row."""
        checkbox_item = self._table.item(row, 0)
        if checkbox_item:
            return checkbox_item.data(Qt.ItemDataRole.UserRole)
        return None

    # ------------------------------------------------------------------
    # Item-change data sync
    # ------------------------------------------------------------------

    def _on_item_changed(self, item: QTableWidgetItem):
        """Handle item changes (e.g., checkbox toggling)."""

    def _on_cell_changed(self, row: int, column: int):
        """Handle cell editing: sync edited text back into files_data."""
        checkbox_item = self._table.item(row, 0)
        data_idx = checkbox_item.data(Qt.ItemDataRole.UserRole) if checkbox_item else None
        if data_idx is None or not (0 <= data_idx < len(self._files_data)):
            return
        if column == 2:  # Artist column
            self._files_data[data_idx]["existing_artist"] = self._table.item(row, 2).text()
        elif column == 3:  # Title column
            self._files_data[data_idx]["existing_title"] = self._table.item(row, 3).text()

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
        """Toggle all row checkboxes based on header checkbox state."""
        checked = state == Qt.CheckState.Checked
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item:
                item.setCheckState(
                    Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                )

    def _update_header_checkbox_state(self):
        """Update header checkbox state based on row checkbox states."""
        if not self._select_all_cb:
            return

        all_checked = True
        any_checked = False

        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item:
                if item.checkState() == Qt.CheckState.Checked:
                    any_checked = True
                else:
                    all_checked = False

        if all_checked and any_checked:
            self._select_all_cb.setCheckState(Qt.CheckState.Checked)
        else:
            # Partial or none - use Unchecked for simplicity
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

        return super().eventFilter(obj, event)

    def _handle_mouse_press(self, event: QMouseEvent) -> bool:
        """Handle mouse press for fill handle detection."""
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        item = self._table.itemAt(event.pos())
        if item is None or item.column() != 2:
            return False

        row = self._table.row(item)

        # Check if click is in bottom-right corner (fill handle area ~10x10px)
        cell_rect = self._table.visualItemRect(item)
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

        item = self._table.itemAt(event.pos())
        if item is None or item.column() != 2:
            return False

        row = self._table.row(item)
        start_row = self._fill_handle_start_row

        if start_row is not None and row != self._fill_handle_current_row:
            # Clamp row to valid range
            row = max(0, min(row, self._table.rowCount() - 1))
            self._fill_handle_current_row = row

            # Highlight the range (works in both directions)
            min_row = min(start_row, row)
            max_row = max(start_row, row)
            self._highlight_fill_range(min_row, max_row)

        return False

    def _handle_mouse_release(self, event: QMouseEvent) -> bool:
        """Handle mouse release to apply fill."""
        if not self._fill_handle_active:
            return False

        self._fill_handle_active = False
        start_row = self._fill_handle_start_row
        current_row = self._fill_handle_current_row

        # Clear highlighting
        self._clear_fill_highlight()

        handled = False
        if start_row is not None and current_row is not None and start_row != current_row:
            # Apply the fill (both directions)
            min_row = min(start_row, current_row)
            max_row = max(start_row, current_row)
            source_item = self._table.item(start_row, 2)
            source_artist = source_item.text() if source_item else ""

            if source_artist:  # Only fill if source is not empty
                self._apply_fill(start_row, min_row, max_row, source_artist)
                handled = True

        self._fill_handle_start_row = None
        self._fill_handle_current_row = None

        return handled

    def _highlight_fill_range(self, start_row: int, end_row: int):
        """Highlight the range of cells being filled."""
        # Clear previous highlights
        self._clear_fill_highlight()

        # Store original backgrounds
        self._fill_original_bg: dict[int, QColor] = {}

        for row in range(start_row, end_row + 1):
            item = self._table.item(row, 2)
            if item:
                self._fill_original_bg[row] = item.background().color()
                # Apply highlight color
                item.setBackground(QColor(255, 255, 200))  # Light yellow

    def _clear_fill_highlight(self):
        """Clear fill highlight and restore original backgrounds."""
        if hasattr(self, "_fill_original_bg"):
            for row, color in self._fill_original_bg.items():
                item = self._table.item(row, 2)
                if item:
                    # Restore original color or clear if none
                    if color.isValid() and color.alpha() > 0:
                        item.setBackground(color)
                    else:
                        # Check if this row had red foreground (missing artist)
                        data_idx = self._get_data_index_for_row(row)
                        if data_idx is not None:
                            entry = self._files_data[data_idx]
                            if entry.get("missing_artist", False):
                                item.setForeground(Qt.GlobalColor.red)
            del self._fill_original_bg

    def _apply_fill(self, source_row: int, min_row: int, max_row: int, artist_value: str):
        """Apply the fill operation to the target rows."""
        # Block signals to prevent multiple re-renders
        self._table.blockSignals(True)

        try:
            for row in range(min_row, max_row + 1):
                if row == source_row:
                    continue  # Skip source row

                # Update table cell
                item = self._table.item(row, 2)
                if item:
                    item.setText(artist_value)

                # Update files_data
                data_idx = self._get_data_index_for_row(row)
                if data_idx is not None and 0 <= data_idx < len(self._files_data):
                    self._files_data[data_idx]["existing_artist"] = artist_value
                    # Mark as no longer missing if we have a value
                    if artist_value:
                        self._files_data[data_idx]["missing_artist"] = False

            # Re-render affected rows
            self.apply_filter(self._current_filter_text(), "")

        finally:
            self._table.blockSignals(False)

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
