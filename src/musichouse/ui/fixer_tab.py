"""Fixer tab shell for MP3 tag correction in MusicHouse.

Owns layout, toolbar, DB load/save and the TagFixWorker orchestration.
Table rendering, data ownership, select-all header and drag-fill live in
FixerTable (musichouse.ui.fixer_table); this shell delegates to it.
"""
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from musichouse import config
from musichouse import log_setup as logging
from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.parser import get_artist_from_folder, parse_filename
from musichouse.ui.fixer_table import FixerTable
from musichouse.ui.tag_fix_worker import TagFixWorker
from musichouse.utils import load_mp3_safely

logger = logging.get_logger(__name__)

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

    # ------------------------------------------------------------------
    # Compat forwards: table internals owned by FixerTable
    # ------------------------------------------------------------------

    @property
    def _table(self):
        return self._fixer_table.table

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
        )
        self._update_empty_state(visible > 0)

    def add_file_entry(self, entry: dict[str, Any]) -> None:
        """Add a single file entry to the table in real-time.

        Only adds the row if it passes the current filter (efficient - no table rebuild).

        Args:
            entry: Dict with path (must be Path object), filename, existing_artist, existing_title,
                   suggested_artist, suggested_title, missing_artist, missing_title.
        """
        self._fixer_table.add_entry(entry, self._filter_combo.currentText())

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

    def _on_cell_changed(self, row: int, column: int):
        self._fixer_table._on_cell_changed(row, column)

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
        filter_label = QLabel("Filter:")
        self._filter_combo = QComboBox()
        self._filter_combo.addItems(["All", "Missing Artist", "Missing Title", "Both"])
        self._filter_combo.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self._filter_combo)

        # Search input
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search files...")
        self._search_input.textChanged.connect(self._on_search_changed)
        filter_layout.addWidget(self._search_input)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # File table (owned by FixerTable)
        layout.addWidget(self._fixer_table)

        # Empty state label
        self._empty_label = QLabel("No files to fix. Click 'Scan' to find problematic files.")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: gray; font-style: italic;")
        self._empty_label.setVisible(False)
        layout.addWidget(self._empty_label)

        # Button layout
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self._fix_selected_btn = QPushButton("Fix Selected")
        self._fix_selected_btn.clicked.connect(self.fix_selected)
        self._fix_selected_btn.setToolTip("Fix only the files you've selected with checkboxes. Use when you want to review and fix specific files.")

        self._fix_all_btn = QPushButton("Auto-Fix All")
        self._fix_all_btn.clicked.connect(self.auto_fix_all)
        self._fix_all_btn.setToolTip("Automatically fix ALL files without review. Uses suggested values from filename parsing for all missing tags.")

        self._reset_db_btn = QPushButton("Reset DB")
        self._reset_db_btn.clicked.connect(self._reset_database)
        self._reset_db_btn.setToolTip("Delete the scan cache database and reload. All scanned file data will be lost; the next scan will rebuild it from scratch.")

        button_layout.addWidget(self._fix_selected_btn)
        button_layout.addWidget(self._fix_all_btn)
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
        # Load from database instead of re-reading files
        # The scan already read tags and stored them in scan_cache
        try:
            from musichouse import config as app_config
            from musichouse.leaderboard_cache import LeaderboardCache

            cache = LeaderboardCache(app_config.get_config_dir())
            conn = cache._get_connection()

            # Get file paths as strings for SQL
            file_paths_str = [str(f) for f in files]
            if not file_paths_str:
                cache.close()
                return

            # Query for files that need fixing from the scan results
            placeholders = ','.join('?' * len(file_paths_str))
            cursor = conn.execute(
                f"""SELECT path, artist, title,
                       needs_fixing, missing_artist, missing_title,
                       suggested_artist, suggested_title
                  FROM scan_cache
                 WHERE path IN ({placeholders})
                   AND needs_fixing = 1
                   AND (missing_artist = 1 OR missing_title = 1)""",
                file_paths_str
            )

            entries = []
            for row in cursor.fetchall():
                path = Path(row["path"])
                entry = {
                    "path": path,
                    "filename": path.name,
                    "existing_artist": row["artist"] or "",
                    "existing_title": row["title"] or "",
                    "suggested_artist": row["suggested_artist"] or "",
                    "suggested_title": row["suggested_title"] or "",
                    "missing_artist": bool(row["missing_artist"]),
                    "missing_title": bool(row["missing_title"]),
                }
                entries.append(entry)
            # T10: Sort by (directory path, filename) for folder-aware ordering
            entries.sort(key=lambda e: (str(e["path"].parent), e["filename"]))

            cache.close()
            self._files_data = entries
            logger.info(f"Loaded {len(self._files_data)} files from scan cache (no file I/O)")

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
            from musichouse import config as app_config
            from musichouse.leaderboard_cache import LeaderboardCache

            cache = LeaderboardCache(app_config.get_config_dir())
            conn = cache._get_connection()
            cursor = conn.execute(
                """SELECT path, artist, title,
                       needs_fixing, missing_artist, missing_title,
                       suggested_artist, suggested_title
                  FROM scan_cache
                  WHERE needs_fixing = 1 AND (missing_artist = 1 OR missing_title = 1)"""
            )

            entries = []
            for row in cursor.fetchall():
                path = Path(row["path"])  # Convert str to Path
                entry = {
                    "path": path,
                    "filename": path.name,
                    "existing_artist": row["artist"] or "",
                    "existing_title": row["title"] or "",
                    "suggested_artist": row["suggested_artist"] or "",
                    "suggested_title": row["suggested_title"] or "",
                    "missing_artist": bool(row["missing_artist"]),
                    "missing_title": bool(row["missing_title"]),
                }
                entries.append(entry)
            # T10: Sort by (directory path, filename) for folder-aware ordering
            entries.sort(key=lambda e: (str(e["path"].parent), e["filename"]))

            cache.close()
            self._files_data = entries

            if self._files_data:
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
        from musichouse import config as app_config
        from musichouse.leaderboard_cache import LeaderboardCache

        db_path = app_config.get_config_dir() / "leaderboard.db"
        sidecars = [
            db_path,
            db_path.with_suffix(".db-wal"),
            db_path.with_suffix(".db-shm"),
        ]

        reply = QMessageBox.question(
            self,
            "Reset Database",
            f"This will permanently delete the scan cache at:\n{db_path}\n\n"
            "All scanned file data will be lost. The next scan will rebuild it.\n\n"
            "Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            cache = LeaderboardCache(app_config.get_config_dir())
            cache.close()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not close cache before reset: {e}")

        for path in sidecars:
            try:
                if path.exists():
                    path.unlink()
                    logger.info(f"Removed {path}")
            except OSError as e:
                logger.error(f"Failed to remove {path}: {e}")

        self._files_data = []
        self._apply_filter()
        self._update_empty_state(False)
        QMessageBox.information(
            self,
            "Database Reset",
            "The scan cache database has been deleted.\n"
            "Run a scan to rebuild it.",
        )

    def _load_file_entry(self, file_path: Path, artist_counts: dict[str, int]) -> dict | None:
        """Load a single file entry."""
        audiofile = load_mp3_safely(file_path)

        if audiofile is None or audiofile.tag is None:
            return None

        existing_artist = audiofile.tag.artist or ""
        existing_title = audiofile.tag.title or ""

        # Parse filename for suggested fix (uses folder name if no hyphen)
        suggested_artist, suggested_title = parse_filename(file_path.name, file_path)

        # If suggested artist is a number, use folder name instead
        if suggested_artist.strip().isdigit():
            suggested_artist = get_artist_from_folder(file_path)
        # Determine if file needs fixing
        missing_artist = not existing_artist
        missing_title = not existing_title

        # Store entry with current and suggested values
        return {
            "path": file_path,
            "filename": file_path.name,
            "existing_artist": existing_artist,
            "existing_title": existing_title,
            "suggested_artist": suggested_artist,
            "suggested_title": suggested_title,
            "missing_artist": missing_artist,
            "missing_title": missing_title,
        }

    # ------------------------------------------------------------------
    # Worker orchestration
    # ------------------------------------------------------------------

    def fix_selected(self) -> None:
        """Apply fixes to selected files using worker thread."""
        # Reset failure details at start of each fix run
        self._failure_details = []
        # Get data indices from checked rows via UserRole
        checked_rows = self._get_checked_rows()
        if not checked_rows:
            return

        # Prepare files data with current table values
        files_to_fix = []
        for row in checked_rows:
            checkbox_item = self._table.item(row, 0)
            data_idx = checkbox_item.data(Qt.ItemDataRole.UserRole) if checkbox_item else None
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            entry = self._files_data[data_idx].copy()
            # Get current values from table (may have been edited)
            artist_item = self._table.item(row, 2)
            title_item = self._table.item(row, 3)
            entry["current_artist"] = artist_item.text() if artist_item else entry["suggested_artist"]
            entry["current_title"] = title_item.text() if title_item else entry["suggested_title"]
            files_to_fix.append(entry)

        # Create and configure worker
        self._worker = TagFixWorker(files_to_fix, auto_fix=False)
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
        self._progress_bar.setMaximum(len(files_to_fix))
        self._progress_bar.setValue(0)

        # Start worker
        self._worker.start()

    def auto_fix_all(self) -> None:
        """Apply fixes to all files using worker thread."""
        import time
        start_time = time.perf_counter()

        # Reset failure details at start of each fix run
        self._failure_details = []

        if not self._files_data:
            return

        # Prepare files data with current table values (same as fix_selected)
        files_to_fix = []
        for row in range(self._table.rowCount()):
            checkbox_item = self._table.item(row, 0)
            data_idx = checkbox_item.data(Qt.ItemDataRole.UserRole) if checkbox_item else None
            if data_idx is None or not (0 <= data_idx < len(self._files_data)):
                continue
            entry = self._files_data[data_idx].copy()
            # Get current values from table (may have been edited)
            artist_item = self._table.item(row, 2)
            title_item = self._table.item(row, 3)
            entry["current_artist"] = artist_item.text() if artist_item else entry["suggested_artist"]
            entry["current_title"] = title_item.text() if title_item else entry["suggested_title"]
            files_to_fix.append(entry)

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
        failure_count = len(failures)

        # Create summary message
        summary_text = "<b>Fix Complete</b><br/>"
        summary_text += f"Fixed: {success_count} files<br/>"
        summary_text += f"Failed: {failure_count} files"

        if failure_count == 0:
            # No failures - show simple success message
            msg = QMessageBox(self)
            msg.setWindowTitle("Fix Complete")
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setText(f"Successfully fixed {success_count} files.")
            msg.exec()
            return

        # Create custom dialog for failures
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel

        dialog = QDialog(self)
        dialog.setWindowTitle("Fix Complete - Some Files Failed")
        dialog.setMinimumSize(600, 400)

        layout = QVBoxLayout(dialog)

        # Summary label
        summary_label = QLabel(summary_text)
        summary_label.setWordWrap(True)
        layout.addWidget(summary_label)

        # T43: Group failures by error type
        layout.addWidget(QLabel("<b>Failed Files by Error Type:</b>"))
        failure_text = QTextEdit()
        failure_text.setReadOnly(True)
        failure_text.setMinimumHeight(200)

        # Group by error type
        error_groups: dict[str, list[tuple[str, str]]] = {}
        for filename, error_type, error_msg in failures:
            if error_type not in error_groups:
                error_groups[error_type] = []
            error_groups[error_type].append((filename, error_msg))

        # Format grouped failures
        error_type_labels = {
            "corrupted": "🔴 Corrupted Files",
            "deleted": "📁 File No Longer Exists",
            "locked": "🔒 File Locked",
            "readonly": "🔐 Read-Only File",
            "write_error": "⚠️ Write Error"
        }

        failure_html = []
        for error_type, files in error_groups.items():
            label = error_type_labels.get(error_type, f"{error_type.title()} Errors")
            failure_html.append(f"<h4>{label}</h4><ul>")
            for filename, error_msg in files:
                failure_html.append(f"<li><b>{filename}</b>: {error_msg}</li>")
            failure_html.append("</ul>")

        failure_text.setHtml("<br/>".join(failure_html))
        layout.addWidget(failure_text)

        # OK button
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(dialog.accept)
        layout.addWidget(button_box)

        # Show dialog (non-modal since it's a QDialog with parent)
        dialog.exec()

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
            self._table.setRowCount(0)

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

        # Find the row in the table that matches this path
        for row in range(self._table.rowCount()):
            filename_item = self._table.item(row, 1)
            if filename_item:
                # Find the entry in _files_data that matches this row
                # We need to match by filename since the table is filtered
                entry_filename = filename_item.text()
                for entry in self._files_data:
                    if entry["filename"] == entry_filename and str(entry["path"]) == failed_path_str:
                        # Apply colored background to all cells in this row
                        for col in range(self._table.columnCount()):
                            item = self._table.item(row, col)
                            if item:
                                item.setBackground(bg_color)

                        # T40: Add error label for corrupted files
                        if error_type == "corrupted":
                            filename_item.setForeground(QColor(255, 0, 0))  # Red text
                            filename_item.setToolTip("Corrupted file - cannot read MP3 data")
                        elif error_type == "deleted":
                            filename_item.setToolTip("File no longer exists")
                        elif error_type == "locked":
                            filename_item.setToolTip("File is locked by another process")
                        elif error_type == "readonly":
                            filename_item.setToolTip("File is read-only")
                        break

    def _update_db_after_fix(self, fixed_paths: list[Path]) -> None:
        """Update database to mark files as fixed."""
        try:
            cache = LeaderboardCache(config.get_config_dir())
            conn = cache._get_connection()
            for path in fixed_paths:
                conn.execute(
                    "UPDATE scan_cache SET needs_fixing = 0, missing_artist = 0, missing_title = 0 WHERE path = ?",
                    (str(path),)
                )
            # WAL checkpoint in PASSIVE mode to avoid blocking GUI thread.
            # TRUNCATE forces fsync and can freeze UI; PASSIVE checkpoints what's safe
            # without blocking. SQLite will checkpoint naturally otherwise.
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            cache.close()
            logger.info(f"Updated DB for {len(fixed_paths)} fixed files")
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error updating DB after fix: {e}")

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

        # Rebuild the table
        self._table.setRowCount(0)
        for idx, entry in enumerate(self._files_data):
            self._add_row_to_table(entry, data_index=idx)

        # Update empty state
        self._update_empty_state(self._table.rowCount() == 0)

    def _update_empty_state(self, has_data: bool) -> None:
        """Show/hide empty state label."""
        if self._empty_label:
            self._empty_label.setVisible(not has_data)

    def _select_and_scroll_to_file(self, file_path: Path) -> None:
        """Select the row for the given file and scroll it into view (T11).

        Args:
            file_path: Path of the file to select.
        """
        file_path_str = str(file_path)
        for row in range(self._table.rowCount()):
            filename_item = self._table.item(row, 1)
            if filename_item:
                entry_filename = filename_item.text()
                for entry in self._files_data:
                    if entry["filename"] == entry_filename and str(entry["path"]) == file_path_str:
                        # Select and scroll to this row (table is NoSelection by design,
                        # so current cell + scroll is the row-highlight equivalent)
                        self._table.setCurrentCell(row, 1)
                        self._table.scrollTo(self._table.indexFromItem(self._table.item(row, 1)))
                        return

    def _on_search_changed(self, text: str):
        """Handle search box text changes."""
        self._search_timer.stop()
        self._search_timer.start(150)
        self._apply_filter()
