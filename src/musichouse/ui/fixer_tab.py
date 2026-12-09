"""Fixer tab shell for MP3 tag correction in MusicHouse.

Owns layout, toolbar, DB load/save and the TagFixWorker orchestration.
Table rendering, data ownership, select-all header and drag-fill live in
FixerTable (musichouse.ui.fixer_table); this shell delegates to it.
"""
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from musichouse import config, undo
from musichouse import log_setup as logging
from musichouse.fixer_repository import (
    load_entries_needing_fix,
    load_file_entry,
    mark_files_fixed,
    reset_scan_cache,
)
from musichouse.ui.fixer_dialogs import show_failure_summary
from musichouse.ui.fixer_table import FixerTable, _TableModelItem
from musichouse.ui.tag_fix_worker import TagFixWorker
from musichouse.ui.worker_base import wire_worker

logger = logging.get_logger(__name__)


class _TableViewCompat:
    """Compatibility wrapper for QTableView to provide old item() API for tests.
    
    This allows existing tests to use _table.item(row, col) while the underlying
    implementation uses QAbstractTableModel. The wrapper translates item() calls
    to model().index() calls.
    """
    
    def __init__(self, table_view):
        self._table_view = table_view
    
    def rowCount(self) -> int:
        return self._table_view.model().rowCount()
    
    def columnCount(self) -> int:
        return self._table_view.model().columnCount()
    
    def item(self, row: int, col: int):
        """Return a QTableWidgetItem-like object for the given row/col.
        
        This is a compatibility shim - returns a simple object that provides
        text(), data(), checkState(), setCheckState(), setText() methods
        that delegate to the model.
        """
        model = self._table_view.model()
        index = model.index(row, col)
        return _TableModelItem(index, model)
    
    def indexFromItem(self, item):
        """Compatibility - return the index for a model item."""
        return item._index
    
    def visualItemRect(self, item):
        """Compatibility - return visual rect for an item."""
        return self._table_view.visualRect(item._index)
    
    def setCurrentCell(self, row: int, col: int):
        self._table_view.setCurrentIndex(self._table_view.model().index(row, col))
    
    def scrollTo(self, index):
        self._table_view.scrollTo(index)
    
    def viewport(self):
        """Return the table viewport."""
        return self._table_view.viewport()
    
    def model(self):
        """Return the table model."""
        return self._table_view.model()
    
    def currentRow(self) -> int:
        """Return the current row."""
        return self._table_view.currentIndex().row()
    
    def currentIndex(self):
        """Return the current index."""
        return self._table_view.currentIndex()
    
    def horizontalHeaderItem(self, column: int):
        """Return a header item wrapper for compatibility."""
        # QTableView doesn't have horizontalHeaderItem - return a wrapper
        header = self._table_view.horizontalHeader()
        model = header.model() if hasattr(header, 'model') else self._table_view.model()
        if model and 0 <= column < model.columnCount():
            return _HeaderItemWrapper(header, column)
        return None
    
    def isSortingEnabled(self) -> bool:
        """Return whether sorting is enabled."""
        return self._table_view.isSortingEnabled()
    
    def signalsBlocked(self) -> bool:
        return self._table_view.signalsBlocked()
    
    def blockSignals(self, block: bool):
        return self._table_view.blockSignals(block)
class _HeaderItemWrapper:
    """A QTableWidgetItem-like wrapper for header items."""
    
    def __init__(self, header_view, column: int):
        self._header_view = header_view
        self._column = column
    
    def text(self):
        # Get header text from the header view
        return self._header_view.model().headerData(self._column, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) or ""


class FixerTab(QWidget):
    """Tab for scanning and fixing MP3 tags."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._fixer_table = FixerTable(self)
        # Let the table read the shell-owned filter combo during internal
        # re-renders (drag-fill) without owning the toolbar widgets.
        self._fixer_table._filter_text_provider = lambda: self._filter_combo.currentText()
        self._empty_label: QLabel | None = None
        self._setup_ui()
        self._load_saved_files()
        # T43: Track failure details with error types
        self._failure_details: list[tuple[str, str, str]] = []  # (filename, error_type, error_message)
        # Search debounce timer (150ms)
        self._search_timer = QTimer()
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._apply_filter)
        
        # Connect current row change to update Fix && Next button state
        self._fixer_table.table.selectionModel().currentRowChanged.connect(self._on_current_row_changed)
        
        # T34: Ctrl+D shortcut for fill-down checked rows
        self._ctrl_d_shortcut = QShortcut(QKeySequence("Ctrl+D"), self)
        self._ctrl_d_shortcut.activated.connect(self._on_ctrl_d_fill)
        self._ctrl_d_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._ctrl_d_shortcut.setAutoRepeat(False)

    # ------------------------------------------------------------------
    # Compat forwards: table internals owned by FixerTable
    # ------------------------------------------------------------------

    @property
    def _table(self):
        # Return compatibility wrapper instead of raw QTableView
        if not hasattr(self, '_table_compat'):
            self._table_compat = _TableViewCompat(self._fixer_table.table)
        return self._table_compat

    @property
    def _files_data(self) -> list[dict[str, Any]]:
        return self._fixer_table.files_data

    @_files_data.setter
    def _files_data(self, value: list[dict[str, Any]]) -> None:
        self._fixer_table.files_data = value

    @property
    def _select_all_cb(self):
        return self._fixer_table._select_all_cb

    @_select_all_cb.setter
    def _select_all_cb(self, value) -> None:
        self._fixer_table._select_all_cb = value

    @property
    def _fill_handle_active(self) -> bool:
        return self._fixer_table._fill_handle_active

    @property
    def _fill_handle_start_row(self):
        return self._fixer_table._fill_handle_start_row

    @property
    def _fill_handle_current_row(self):
        return self._fixer_table._fill_handle_current_row

    def _apply_filter(self):
        """Apply the current toolbar filter + search to the table."""
        visible = self._fixer_table.apply_filter(
            self._filter_combo.currentText(),
            self._search_input.text().lower(),
            self._folder_combo.currentData() or "",
        )
        self._update_empty_state(visible > 0)
        self._count_label.setText(f"{visible} of {len(self._files_data)}")

    def _populate_folder_filter(self):
        """Populate the folder filter combo with unique parent directories.
        
        Keeps the current selection if still valid; otherwise defaults to "All Folders".
        """
        current_selection = self._folder_combo.currentText()
        self._folder_combo.blockSignals(True)
        self._folder_combo.clear()
        self._folder_combo.addItem("All Folders", userData="")
        
        # Collect unique folder paths
        folders: dict[str, Path] = {}  # basename -> full path
        for entry in self._files_data:
            folder_path = entry["path"].parent
            folder_name = folder_path.name
            if folder_name not in folders:
                folders[folder_name] = folder_path
        
        # Sort by folder name and add
        for folder_name in sorted(folders.keys()):
            folder_path = folders[folder_name]
            self._folder_combo.addItem(folder_name, userData=folder_path)
            self._folder_combo.setItemData(
                self._folder_combo.count() - 1,
                str(folder_path),
                Qt.ItemDataRole.ToolTipRole
            )
        
        # Restore selection if still valid, otherwise default to "All Folders"
        if current_selection and current_selection != "All Folders":
            idx = self._folder_combo.findText(current_selection)
            if idx >= 0:
                self._folder_combo.setCurrentIndex(idx)
            else:
                self._folder_combo.setCurrentIndex(0)
        else:
            self._folder_combo.setCurrentIndex(0)
        
        self._folder_combo.blockSignals(False)

    def add_file_entry(self, entry: dict[str, Any]) -> None:
        """Add a single file entry to the table in real-time.

        Only adds the row if it passes the current filter (efficient - no table rebuild).

        Args:
            entry: Dict with path (must be Path object), filename, existing_artist, existing_title,
                   suggested_artist, suggested_title, missing_artist, missing_title.
        """
        self._fixer_table.add_entry(entry, self._filter_combo.currentText())
        self._count_label.setText(f"{self._table.rowCount()} of {len(self._files_data)}")

    def get_selected_files(self) -> list[Path]:
        """Get list of selected file paths (from checkboxes)."""
        return self._fixer_table.get_selected_files()

    def _get_checked_rows(self) -> set:
        return self._fixer_table._get_checked_rows()

    def _set_all_checkboxes(self, checked: bool):
        self._fixer_table._set_all_checkboxes(checked)

    def _toggle_all_rows(self, state):
        self._fixer_table._toggle_all_rows(state)

    def _on_header_clicked(self, logical_index: int):
        self._fixer_table._on_header_clicked(logical_index)

    def _update_header_checkbox_state(self):
        self._fixer_table._update_header_checkbox_state()

    def _setup_select_all_header(self):
        self._fixer_table._setup_select_all_header()

    def _should_show_entry(self, entry: dict, filter_text: str) -> bool:
        return self._fixer_table._should_show_entry(entry, filter_text)

    def _add_row_to_table(self, entry: dict, data_index: int | None = None):
        self._fixer_table._add_row_to_table(entry, data_index)

    def _on_item_changed(self, item):
        self._fixer_table._on_item_changed(item)

    def _on_data_changed(self, top_left, bottom_right, roles):
        """Handle data changes from the model."""
        self._fixer_table._on_data_changed(top_left, bottom_right, roles)

    def eventFilter(self, obj, event):
        return self._fixer_table.eventFilter(obj, event)

    def _highlight_fill_range(self, start_row: int, end_row: int):
        self._fixer_table._highlight_fill_range(start_row, end_row)

    def _clear_fill_highlight(self):
        self._fixer_table._clear_fill_highlight()

    def _apply_fill(self, source_row: int, min_row: int, max_row: int, artist_value: str):
        self._fixer_table._apply_fill(source_row, min_row, max_row, artist_value)

    # ------------------------------------------------------------------
    # UI shell
    # ------------------------------------------------------------------

    def _setup_ui(self):
        """Setup the user interface."""
        layout = QVBoxLayout(self)

        # Filter dropdown
        filter_layout = QHBoxLayout()
        filter_label = QLabel(self.tr("Filter:"))
        self._filter_combo = QComboBox()
        self._filter_combo.addItems([self.tr("All"), self.tr("Missing Artist"), self.tr("Missing Title"), self.tr("Both")])
        self._filter_combo.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self._filter_combo)

        # Folder filter dropdown
        folder_label = QLabel(self.tr("Folder:"))
        self._folder_combo = QComboBox()
        self._folder_combo.setMinimumWidth(150)
        self._folder_combo.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(folder_label)
        filter_layout.addWidget(self._folder_combo)

        # Search input
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText(self.tr("Search files..."))
        self._search_input.textChanged.connect(self._on_search_changed)
        filter_layout.addWidget(self._search_input)

        # Visible/total counter (orientation aid on large libraries)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet("color: gray;")
        filter_layout.addWidget(self._count_label)

        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # File table (owned by FixerTable)
        layout.addWidget(self._fixer_table)

        # Empty state label
        self._empty_label = QLabel(self.tr("No files to fix. Click 'Scan' to find problematic files."))
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: gray; font-style: italic;")
        self._empty_label.setVisible(False)
        layout.addWidget(self._empty_label)

        # Button layout
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self._fix_selected_btn = QPushButton(self.tr("Fix Selected"))
        self._fix_selected_btn.clicked.connect(self.fix_selected)
        self._fix_selected_btn.setToolTip(self.tr("Fix only the files you've selected with checkboxes. Use when you want to review and fix specific files."))

        self._fix_next_btn = QPushButton(self.tr("Fix && Next"))
        self._fix_next_btn.clicked.connect(self.fix_and_next)
        self._fix_next_btn.setToolTip(self.tr("Fix the current file and automatically move to the next one. Disabled when no file is selected."))
        self._fix_next_btn.setEnabled(False)

        self._fix_all_btn = QPushButton(self.tr("Auto-Fix All"))
        self._fix_all_btn.clicked.connect(self.auto_fix_all)
        self._fix_all_btn.setToolTip(self.tr("Automatically fix ALL files without review. Uses suggested values from filename parsing for all missing tags."))
        
        self._undo_last_btn = QPushButton(self.tr("Undo Last Fix"))
        self._undo_last_btn.clicked.connect(self.undo_last_fix)
        self._undo_last_btn.setToolTip(self.tr("Restore the last undone tag change from the undo journal."))

        self._reset_db_btn = QPushButton(self.tr("Reset DB"))
        self._reset_db_btn.clicked.connect(self._reset_database)
        self._reset_db_btn.setToolTip(self.tr("Delete the scan cache database and reload. All scanned file data will be lost; the next scan will rebuild it from scratch."))

        button_layout.addWidget(self._fix_selected_btn)
        button_layout.addWidget(self._fix_next_btn)
        button_layout.addWidget(self._fix_all_btn)
        button_layout.addWidget(self._undo_last_btn)
        button_layout.addWidget(self._reset_db_btn)

        layout.addLayout(button_layout)

        # Progress bar
        self._progress_bar = QProgressBar()
        self._progress_bar.setVisible(False)
        layout.addWidget(self._progress_bar)

    def load_from_scan(self, files: list[Path], artist_counts: dict[str, int]):
        """Load files from a scan result.

        Loads from database instead of re-reading files to avoid blocking UI.

        Args:
            files: List of MP3 file paths (used to filter which files to load).
            artist_counts: Dictionary of artist name counts (for filtering).
        """
        # Early return if no paths provided
        if not files:
            return
        
        try:
            self._files_data = load_entries_needing_fix(config.get_config_dir(), files)
            logger.info(f"Loaded {len(self._files_data)} files from scan cache (no file I/O)")

            self._populate_folder_filter()
            self._apply_filter()
            self._update_empty_state(len(self._files_data) > 0)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error loading scan results from DB: {e}")
            # Fallback: clear data
            self._files_data = []
            self._apply_filter()
            self._update_empty_state(False)

    def _load_saved_files(self):
        """Load files with needs_fixing=1 from database on startup."""
        try:
            self._files_data = load_entries_needing_fix(config.get_config_dir())

            if self._files_data:
                self._populate_folder_filter()
                self._apply_filter()
                self._update_empty_state(True)
                logger.info(f"Loaded {len(self._files_data)} files needing fix from DB")
            else:
                self._update_empty_state(False)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error loading saved files from DB: {e}")

    def _reset_database(self) -> None:
        """Delete the scan cache database file and reload the table.

        Asks for confirmation first. Removes the SQLite database plus its
        WAL and shared-memory sidecar files, then reloads the (now empty)
        file list.
        """
        db_path = config.get_config_dir() / "leaderboard.db"

        reply = QMessageBox.question(
            self,
            self.tr("Reset Database"),
            self.tr(f"This will permanently delete the scan cache at:\n{db_path}\n\n" +
                    "All scanned file data will be lost. The next scan will rebuild it.\n\n" +
                    "Continue?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Call repository to delete the database files
        reset_scan_cache(config.get_config_dir())

        self._files_data = []
        self._populate_folder_filter()
        self._apply_filter()
        self._update_empty_state(False)
        QMessageBox.information(
            self,
            self.tr("Database Reset"),
            self.tr("The scan cache database has been deleted.\n" +
                    "Run a scan to rebuild it."),
        )

    def undo_last_fix(self) -> None:
        """Restore the last undo entry from the journal.
        
        Reads undo.list_entries(); if empty shows info box. Otherwise
        restores the latest entry via undo.restore_entry, reloads files
        via fixer_repository.load_entries_needing_fix, refreshes table +
        counter, and shows an info box with the restored values.
        """
        # Get latest undo entry (list_entries returns newest last, so take last)
        entries = undo.list_entries()
        if not entries:
            QMessageBox.information(
                self,
                self.tr("Nothing to Undo"),
                self.tr("No undo entries available."),
            )
            return
        
        # Get the latest entry (last in the list since list_entries returns newest last)
        latest_entry = entries[-1]
        
        # Restore the entry
        try:
            success = undo.restore_entry(latest_entry)
        except Exception:  # noqa: BLE001 - intentional broad catch for undo failures
            QMessageBox.critical(
                self,
                self.tr("Undo Failed"),
                self.tr("Failed to restore tags for {path}\n".format(path=latest_entry['path']) +
                        "An unexpected error occurred."),
            )
            return
        
        if not success:
            QMessageBox.critical(
                self,
                self.tr("Undo Failed"),
                self.tr("Failed to restore tags for {path}\n".format(path=latest_entry['path']) +
                        "The file may no longer exist or could not be written."),
            )
            return
        
        # Reload files from database
        from musichouse.fixer_repository import load_entries_needing_fix
        self._files_data = load_entries_needing_fix(config.get_config_dir())
        
        # Refresh table and counter
        self._populate_folder_filter()
        self._apply_filter()
        visible = len(self._files_data)
        self._update_empty_state(visible > 0)
        self._count_label.setText(f"{visible} of {len(self._files_data)}")
        
        # Show success message
        path = latest_entry["path"]
        filename = Path(path).name
        old_artist = latest_entry["old_artist"]
        old_title = latest_entry["old_title"]
        QMessageBox.information(
            self,
            self.tr("Undo Successful"),
            self.tr(f"Restored: {filename}\n" +
                    f"Old values: Artist='{old_artist}', Title='{old_title}'"),
        )

    def _on_current_row_changed(self, current, previous):
        """Handle current row change to update Fix && Next button state."""
        if hasattr(self, '_fix_next_btn'):
            self._fix_next_btn.setEnabled(current.isValid())

    def _load_file_entry(self, file_path: Path, artist_counts: dict[str, int]) -> dict | None:
        """Load a single file entry (delegates to repository)."""
        return load_file_entry(file_path, artist_counts)

    # ------------------------------------------------------------------
    # Worker orchestration
    # ------------------------------------------------------------------

    def fix_and_next(self) -> None:
        """Fix the current file and advance to the next one.
        
        Builds a single-file fix job from the current row and runs it through
        the existing TagFixWorker machinery. After finish, T11 auto-select
        lands on the fixed file's row which, once removed, naturally shows
        the next file.
        """
        # Get current row
        current_row = self._table.currentRow()
        if current_row < 0:
            return
        
        # Reset failure details
        self._failure_details = []
        
        # Get the entry for the current row
        model = self._table.model()
        checkbox_index = model.index(current_row, 0)
        data_idx = checkbox_index.data(Qt.ItemDataRole.UserRole)
        if data_idx is None or not (0 <= data_idx < len(self._files_data)):
            return
        
        # Build single-file fix job
        entry = self._files_data[data_idx].copy()
        artist_index = model.index(current_row, 2)
        title_index = model.index(current_row, 3)
        entry["current_artist"] = artist_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_artist"]
        entry["current_title"] = title_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_title"]
        files_to_fix = [entry]
        
        # Create and configure worker
        self._worker = TagFixWorker(files_to_fix, auto_fix=False)
        wire_worker(self._worker, on_progress=self._on_fix_progress, on_error=None, extra={"finished": self._on_fix_finished})
        self._worker.failures.connect(self._on_failures)
        self._worker.file_fixed.connect(self._on_file_fixed)
        
        # Store fixed paths for DB update
        self._fixed_paths: list[Path] = []
        self._failed_paths: list[Path] = []
        # T11: Track first fixed file for auto-selection
        self._first_fixed_path: Path | None = None
        
        # Update UI
        self._set_buttons_enabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setMaximum(1)
        self._progress_bar.setValue(0)
        
        # Start worker
        self._worker.start()

    def fix_selected(self) -> None:
        """Apply fixes to selected files using worker thread."""
        # Reset failure details at start of each fix run
        self._failure_details = []
        # Get data indices from checked rows via UserRole
        checked_rows = self._get_checked_rows()
        if not checked_rows:
            QMessageBox.information(
                self,
                self.tr("Fix"),
                self.tr("No files are checked. Check the files to fix first."),
            )
            return

        # Prepare files data with current table values
        files_to_fix = []
        model = self._table.model()
        for row in checked_rows:
            checkbox_index = model.index(row, 0)
            data_idx = checkbox_index.data(Qt.ItemDataRole.UserRole)
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            entry = self._files_data[data_idx].copy()
            # Get current values from table (may have been edited)
            artist_index = model.index(row, 2)
            title_index = model.index(row, 3)
            entry["current_artist"] = artist_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_artist"]
            entry["current_title"] = title_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_title"]
            files_to_fix.append(entry)

        # Create and configure worker
        self._worker = TagFixWorker(files_to_fix, auto_fix=False)
        wire_worker(self._worker, on_progress=self._on_fix_progress, on_error=None, extra={"finished": self._on_fix_finished})
        self._worker.failures.connect(self._on_failures)
        self._worker.file_fixed.connect(self._on_file_fixed)

        # Store fixed paths for DB update
        self._fixed_paths: list[Path] = []
        self._failed_paths: list[Path] = []
        # T11: Track first fixed file for auto-selection
        self._first_fixed_path: Path | None = None

        # Update UI
        self._set_buttons_enabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setMaximum(len(files_to_fix))
        self._progress_bar.setValue(0)

        # Start worker
        self._worker.start()

    def auto_fix_all(self) -> None:
        """Apply fixes to all files using worker thread.
        
        Shows a dry-run preview dialog before starting the worker.
        """
        import time
        start_time = time.perf_counter()

        # Reset failure details at start of each fix run
        self._failure_details = []

        if not self._files_data:
            return

        # Prepare files data with current table values (same as fix_selected)
        files_to_fix = []
        model = self._table.model()
        for row in range(self._table.rowCount()):
            checkbox_index = model.index(row, 0)
            data_idx = checkbox_index.data(Qt.ItemDataRole.UserRole)
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            entry = self._files_data[data_idx].copy()
            # Get current values from table (may have been edited)
            artist_index = model.index(row, 2)
            title_index = model.index(row, 3)
            entry["current_artist"] = artist_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_artist"]
            entry["current_title"] = title_index.data(Qt.ItemDataRole.DisplayRole) or entry["suggested_title"]
            files_to_fix.append(entry)
        
        # Show dry-run preview dialog
        from musichouse.ui.fixer_dialogs import show_dry_run_preview
        if not show_dry_run_preview(self, files_to_fix):
            # User cancelled - abort without starting worker
            return

        # Create and configure worker
        self._worker = TagFixWorker(files_to_fix, auto_fix=True)
        self._worker.progress.connect(self._on_fix_progress)
        self._worker.file_fixed.connect(self._on_file_fixed)
        self._worker.failures.connect(self._on_failures)
        self._worker.finished.connect(self._on_fix_finished)

        # Store fixed paths for DB update
        self._fixed_paths: list[Path] = []
        self._failed_paths: list[Path] = []
        # T11: Track first fixed file for auto-selection
        self._first_fixed_path: Path | None = None

        # Update UI
        self._set_buttons_enabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setMaximum(len(self._files_data))
        self._progress_bar.setValue(0)

        # Store start time for duration logging
        self._fix_start_time = start_time

        # Start worker
        self._worker.start()

    def _set_buttons_enabled(self, enabled: bool):
        """Enable or disable fix buttons."""
        self._fix_selected_btn.setEnabled(enabled)
        self._fix_next_btn.setEnabled(enabled and self._table.currentRow() >= 0)
        self._fix_all_btn.setEnabled(enabled)

    def _on_fix_progress(self, index: int, filename: str):
        """Handle progress signal from worker."""
        self._progress_bar.setValue(index + 1)

    def _on_file_fixed(self, file_path: str, success: bool, filename: str):
        """Handle file_fixed signal from worker.

        Args:
            file_path: Full path of the file that was processed (as string).
            success: True if file was fixed successfully.
            filename: Name of the file (for logging).
        """
        if success:
            # Find the entry by matching path directly
            for entry in self._files_data:
                if str(entry["path"]) == file_path:
                    path = entry["path"] if isinstance(entry["path"], Path) else Path(entry["path"])
                    self._fixed_paths.append(path)
                    # T11: Track first successful file for auto-selection
                    if not hasattr(self, '_first_fixed_path') or self._first_fixed_path is None:
                        self._first_fixed_path = path
                    break
        else:
            # Find the entry by matching path directly
            for entry in self._files_data:
                if str(entry["path"]) == file_path:
                    path = entry["path"] if isinstance(entry["path"], Path) else Path(entry["path"])
                    self._failed_paths.append(path)
                    break

    def _on_failures(self, failures: list[tuple[str, str, str]]):
        """Handle failures signal from worker - collect failure details with error types.

        Args:
            failures: List of (filename, error_type, error_message) tuples.
        """
        self._failure_details.extend(failures)

    def _show_failure_summary(self, failures: list[tuple[str, str, str]], success_count: int):
        """Show a non-modal summary dialog with failure details grouped by error type.

        Args:
            failures: List of (filename, error_type, error_message) tuples.
            success_count: Number of successfully fixed files.
        """
        show_failure_summary(self, failures, success_count)

    def _on_fix_finished(self, success_count: int, failure_count: int):
        """Handle finished signal from worker."""
        # T11: Auto-select first fixed file before removing rows
        first_fixed_path = getattr(self, '_first_fixed_path', None)

        # Update DB for fixed files
        if self._fixed_paths:
            self._update_db_after_fix(self._fixed_paths)

        # Remove fixed files from table
        if self._fixed_paths:
            self._remove_fixed_rows(self._fixed_paths)

        # T11: Select and scroll to first fixed file if it still exists in table
        if first_fixed_path is not None:
            self._select_and_scroll_to_file(first_fixed_path)

        # If auto-fix all, clear everything
        if self._worker._auto_fix and self._files_data:
            self._files_data = []
            # Clear the model's filtered indices
            self._fixer_table._model.set_filtered_indices([])

        # Show failure summary if there were failures
        if self._failure_details:
            self._show_failure_summary(self._failure_details, success_count)

        # Mark failed rows in the table with red background
        for failed_path in self._failed_paths:
            error_type = next(
                (et for fn, et, msg in self._failure_details if fn == failed_path.name),
                None,
            )
            self._mark_failed_row(failed_path, error_type)

        # Reset UI
        self._progress_bar.setVisible(False)
        self._set_buttons_enabled(True)

        # Log summary
        if failure_count > 0:
            logger.warning(f"Fix complete: {success_count} succeeded, {failure_count} failed")
        else:
            logger.info(f"Fix complete: {success_count} files fixed")

    def _mark_failed_row(self, failed_path: Path, error_type: str | None = None):
        """Mark a failed row in the table with a color based on error type.

        Uses the data index stored in each row's checkbox (UserRole): O(visible
        rows) with an exact path match (the old filename-based scan could color
        a same-named file from a different folder).

        Args:
            failed_path: Path of the failed file.
            error_type: Type of error ("corrupted", "deleted", "locked", "readonly").
        """
        failed_path_str = str(failed_path)

        # T40/T41/T42/T43: Different colors for different error types
        color_map = {
            "corrupted": QColor(255, 100, 100),  # Bright red for corrupted
            "deleted": QColor(200, 200, 200),     # Gray for deleted
            "locked": QColor(255, 200, 0),        # Orange for locked
            "readonly": QColor(200, 100, 255),    # Purple for readonly
        }
        bg_color = color_map.get(error_type, QColor(255, 200, 200))  # Default light red

        # Find the rows whose entry matches this exact path
        model = self._table.model()
        for row in range(self._table.rowCount()):
            checkbox_index = model.index(row, 0)
            data_idx = checkbox_index.data(Qt.ItemDataRole.UserRole)
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            if str(self._files_data[data_idx]["path"]) != failed_path_str:
                continue

            # Apply colored background to all cells in this row
            for col in range(model.columnCount()):
                index = model.index(row, col)
                model.setData(index, bg_color, Qt.ItemDataRole.BackgroundRole)
            
            # T40: Add error label for corrupted files
            if error_type == "corrupted":
                # Set tooltip via the model
                filename_index = model.index(row, 1)
                model.setData(filename_index, "Corrupted file - cannot read MP3 data", Qt.ItemDataRole.ToolTipRole)
            elif error_type == "deleted":
                filename_index = model.index(row, 1)
                model.setData(filename_index, "File no longer exists", Qt.ItemDataRole.ToolTipRole)
            elif error_type == "locked":
                filename_index = model.index(row, 1)
                model.setData(filename_index, "File is locked by another process", Qt.ItemDataRole.ToolTipRole)
            elif error_type == "readonly":
                filename_index = model.index(row, 1)
                model.setData(filename_index, "File is read-only", Qt.ItemDataRole.ToolTipRole)

    def _update_db_after_fix(self, fixed_paths: list[Path]) -> None:
        """Update database to mark files as fixed."""
        mark_files_fixed(config.get_config_dir(), fixed_paths)

    def closeEvent(self, a0):
        """Handle tab close - cancel worker if running."""
        if hasattr(self, '_worker') and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait()
        a0.accept()

    def _remove_fixed_rows(self, fixed_paths: list[Path]) -> None:
        """Remove fixed rows from the table (in reverse order to preserve indices)."""
        # Find row indices that match the fixed paths
        rows_to_remove = []
        # Convert fixed_paths to set of strings for efficient comparison
        fixed_paths_str = {str(p) for p in fixed_paths}
        for i, entry in enumerate(self._files_data):
            # Compare as strings to handle both Path and str entries
            if str(entry["path"]) in fixed_paths_str:
                rows_to_remove.append(i)

        # Remove from _files_data in reverse order to preserve indices
        for data_index in sorted(rows_to_remove, reverse=True):
            del self._files_data[data_index]

        # Rebuild the table via the model
        self._fixer_table._model.set_filtered_indices(list(range(len(self._files_data))))

        # Update empty state
        self._update_empty_state(self._table.rowCount() == 0)

    def _update_empty_state(self, has_data: bool) -> None:
        """Show/hide empty state label."""
        if self._empty_label:
            self._empty_label.setVisible(not has_data)

    def _select_and_scroll_to_file(self, file_path: Path) -> None:
        """Select the row for the given file and scroll it into view (T11).

        Uses the model's filtered_indices to directly compute the visual row,
        making the lookup O(1) instead of O(visible rows).

        Args:
            file_path: Path of the file to select.
        """
        # Find the data index for the file
        data_idx = None
        file_path_str = str(file_path)
        for idx, entry in enumerate(self._files_data):
            if str(entry["path"]) == file_path_str:
                data_idx = idx
                break
        
        if data_idx is None:
            return
        
        # Find the visual row by searching filtered_indices
        model = self._table.model()
        for visual_row, filtered_idx in enumerate(model._filtered_indices):
            if filtered_idx == data_idx:
                # Select and scroll to this row (table is NoSelection by design,
                # so current cell + scroll is the row-highlight equivalent)
                self._table.setCurrentCell(visual_row, 1)
                self._table.scrollTo(model.index(visual_row, 1))
                return

    def _on_ctrl_d_fill(self):
        """Ctrl+D: Fill current row's artist into all CHECKED rows.
        
        If the current row is itself checked, it is excluded from the fill.
        No-op if no rows are checked or if current row has no artist.
        """
        current_row = self._table.currentIndex()
        if not current_row.isValid():
            return
        
        current_col = current_row.column()
        if current_col != 2:  # Only work on Artist column
            return
        
        current_data_idx = current_row.data(Qt.ItemDataRole.UserRole)
        if current_data_idx is None or not (0 <= current_data_idx < len(self._files_data)):
            return
        
        # Get source artist from current cell
        current_artist = current_row.data(Qt.ItemDataRole.DisplayRole) or ""
        if not current_artist:
            return
        
        # Get all checked rows
        checked_rows = self._get_checked_rows()
        if not checked_rows:
            return
        
        # Get model to access data
        model = self._table.model()
        
        # Fill all checked rows except the current one
        for row in checked_rows:
            if row == current_row.row():
                continue  # Skip current row if it's checked
            
            data_idx = model.index(row, 0).data(Qt.ItemDataRole.UserRole)
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            
            # Update the artist
            self._files_data[data_idx]["existing_artist"] = current_artist
            # Mark as no longer missing if we have a value
            if current_artist:
                self._files_data[data_idx]["missing_artist"] = False
        
        # Re-render the table
        self._fixer_table.apply_filter(self._filter_combo.currentText(), self._search_input.text().lower(), self._folder_combo.currentData() or "")

    def _on_search_changed(self, text: str):
        """Handle search box text changes."""
        self._search_timer.stop()
        self._search_timer.start(150)
        self._apply_filter()
