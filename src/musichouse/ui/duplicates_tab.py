"""Tab for finding and managing duplicate MP3 files."""

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from musichouse import log_setup as logging
from musichouse.duplicates import find_duplicates
from musichouse.fingerprint import is_fpcalc_available
from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.ui.delete_worker import DeleteWorker
from musichouse.ui.fingerprint_worker import FingerprintWorker
from musichouse.ui.worker_base import wire_worker

logger = logging.get_logger(__name__)


def _get_fp_available_mode():
    """Get fingerprint mode text.
    
    Called at use site for lazy evaluation - callers import is_fpcalc_available
    from musichouse.fingerprint and invoke it here.
    """
    fp_available = is_fpcalc_available()
    return "Mode: Fingerprint (fpcalc detected)" if fp_available else "Mode: Metadata only (fpcalc not found)"

class DuplicatesTab(QWidget):
    """Tab for finding and managing duplicate MP3 files."""

    def __init__(self, cache: LeaderboardCache, parent=None):
        super().__init__(parent)
        self._cache = cache
        self._files_data: list[dict[str, Any]] = []
        self._worker: FingerprintWorker | None = None
        self._delete_worker: DeleteWorker | None = None
        
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # 1. Toolbar row
        toolbar = QHBoxLayout()
        self._find_dup_btn = QPushButton(self.tr("Find Duplicates"))
        self._find_dup_btn.clicked.connect(self._on_find_clicked)
        
        # Mode label
        fp_available = is_fpcalc_available()
        mode_text = self.tr("Mode: Fingerprint (fpcalc detected)") if fp_available else self.tr("Mode: Metadata only (fpcalc not found)")
        self._mode_label = QLabel(mode_text)
        
        toolbar.addWidget(self._find_dup_btn)
        toolbar.addWidget(self._mode_label)
        toolbar.addStretch()

        # T40: persistent fingerprint coverage indicator - the user must see
        # how much of the library is already fingerprinted without starting
        # a run (fast COUNT query, safe on the GUI thread)
        self._fp_count_label = QLabel("")
        self._fp_count_label.setStyleSheet("color: gray;")
        toolbar.addWidget(self._fp_count_label)
        self._fp_total: int | None = None
        self._refresh_fp_count()
        layout.addLayout(toolbar)

        # 2. Results table
        self._table = QTableWidget()
        self._table.setColumnCount(7)
        self._table.setHorizontalHeaderLabels([
            "Delete", "Path", "Artist", "Title", "Size", "Duration", "Similarity%"
        ])
        
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        
        self._table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._table.setAlternatingRowColors(True)
        # Rule #5991: Sorting disabled as we don't implement sync for _files_data mapping
        self._table.setSortingEnabled(False)
        self._table.itemChanged.connect(self._on_checkbox_toggled)
        
        layout.addWidget(self._table)

        # 3. Progress area
        progress_layout = QVBoxLayout()
        
        self._progress_bar = QProgressBar()
        self._progress_bar.setVisible(False)
        
        self._status_label = QLabel("")
        
        button_row = QHBoxLayout()
        button_row.addStretch()
        self._stop_btn = QPushButton(self.tr("Stop"))
        self._stop_btn.clicked.connect(self._on_stop_clicked)
        self._cancel_btn = QPushButton(self.tr("Cancel"))
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        
        button_row.addWidget(self._stop_btn)
        button_row.addWidget(self._cancel_btn)
        
        progress_layout.addWidget(self._progress_bar)
        progress_layout.addWidget(self._status_label)
        progress_layout.addLayout(button_row)
        layout.addLayout(progress_layout)

        # 4. Delete selected button
        self._delete_btn = QPushButton(self.tr("Delete Selected"))
        self._delete_btn.setEnabled(False)
        self._delete_btn.clicked.connect(self._start_deletion)
        layout.addWidget(self._delete_btn)

    def _refresh_fp_count(self, recompute_total: bool = True) -> None:
        """Update the 'fingerprinted X of Y' indicator from the cache.

        During a run this fires per completed file; the total is cached so
        each tick is a single COUNT query.
        """
        try:
            done = self._cache.count_fingerprints()
            if recompute_total or self._fp_total is None:
                self._fp_total = len(self._cache.get_all_scanned_paths())
        except Exception:  # noqa: BLE001 - indicator only; never break the UI
            self._fp_count_label.setText("")
            return
        self._fp_count_label.setText(f"Fingerprinted: {done} / {self._fp_total}")

    def _on_find_clicked(self):
        if is_fpcalc_available():  # Lazy call to patchable function
            # Need to check if we actually need to fingerprint more files
            # For simplicity in this implementation, we start the worker. 
            # The worker itself checks for existing fingerprints.
            self._start_fingerprinting()
        else:
            self._find_duplicates()

    def _start_fingerprinting(self):
        self._worker = FingerprintWorker(self._cache)
        wire_worker(self._worker, on_progress=self._on_fingerprint_progress, on_error=self._on_fingerprint_error, extra={"fingerprint_finished": self._on_fingerprint_finished})
        self._worker.file_done.connect(self._on_fingerprint_file_done)
        
        self._set_ui_busy(True)
        self._progress_bar.setRange(0, 0)  # Indeterminate
        self._worker.start()

    def _on_fingerprint_progress(self, msg: str):
        self._status_label.setText(self.tr(msg))

    def _on_fingerprint_file_done(self, count: int):
        # Live indicator tick: one cheap COUNT per completed file
        self._refresh_fp_count(recompute_total=False)

    def _on_fingerprint_finished(self, total: int):
        self._status_label.setText(self.tr("Fingerprinting complete. Found {0} new fingerprints.").format(total))
        self._refresh_fp_count()
        self._find_duplicates()

    def _on_fingerprint_error(self, msg: str):
        QMessageBox.critical(self, self.tr("Fingerprint Error"), msg)
        self._set_ui_busy(False)

    def _find_duplicates(self):
        self._status_label.setText(self.tr("Searching for duplicates..."))
        self._progress_bar.setVisible(True)
        self._progress_bar.setRange(0, 0)
        
        try:
            # Use the helper to find duplicates based on cache
            groups = find_duplicates(self._cache)
            self._display_duplicates(groups)
            self._status_label.setText(self.tr("Found {0} groups of duplicates.").format(len(groups)))
        except Exception as e:
            logger.exception("Error finding duplicates")
            QMessageBox.critical(self, "Error", f"Failed to find duplicates: {e}")
            self._status_label.setText(self.tr("Error finding duplicates."))
        finally:
            self._progress_bar.setVisible(False)
            self._set_ui_busy(False)

    def _display_duplicates(self, groups: list[list[dict]]):
        self._table.setRowCount(0)
        self._files_data = []
        
        global_file_idx = 0
        for group_id, group in enumerate(groups, 1):
            for i, file_info in enumerate(group):
                # Store data
                self._files_data.append(file_info)
                
                row = self._table.rowCount()
                self._table.insertRow(row)
                
                # Checkbox: Pre-select all but the first file in each group
                cb_item = QTableWidgetItem()
                cb_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                cb_item.setCheckState(Qt.CheckState.Checked if i > 0 else Qt.CheckState.Unchecked)
                self._table.setItem(row, 0, cb_item)
                
                # Path
                self._table.setItem(row, 1, QTableWidgetItem(file_info['path']))
                # Artist
                self._table.setItem(row, 2, QTableWidgetItem(file_info['artist']))
                # Title
                self._table.setItem(row, 3, QTableWidgetItem(file_info['title']))
                # Size
                size_mb = file_info['size'] / (1024 * 1024)
                self._table.setItem(row, 4, QTableWidgetItem(f"{size_mb:.1f} MB"))
                # Duration
                duration = file_info.get('duration')
                duration_text = "—"
                if duration:
                    mins, secs = divmod(int(duration), 60)
                    duration_text = f"{mins}:{secs:02d}"
                self._table.setItem(row, 5, QTableWidgetItem(duration_text))
                # Similarity
                sim = file_info.get('similarity')
                sim_text = f"{sim:.1f}%" if sim is not None else "—"
                self._table.setItem(row, 6, QTableWidgetItem(sim_text))
                
                # Group number (stored in tooltip or a hidden column, but user wants visual grouping)
                # We can just use the row color or a label. Let's use a tooltip on the path.
                self._table.item(row, 1).setToolTip(f"Group {group_id}")
                
                global_file_idx += 1

        self._update_delete_button()

    def _on_checkbox_toggled(self, item):
        if item.column() == 0:
            self._update_delete_button()

    def _update_delete_button(self):
        has_selected = any(
            self._table.item(r, 0).checkState() == Qt.CheckState.Checked 
            for r in range(self._table.rowCount())
        )
        self._delete_btn.setEnabled(has_selected)

    def _start_deletion(self):
        paths_to_delete = []
        for row in range(self._table.rowCount()):
            if self._table.item(row, 0).checkState() == Qt.CheckState.Checked:
                paths_to_delete.append(self._table.item(row, 1).text())
        
        if not paths_to_delete:
            return
            
        reply = QMessageBox.question(
            self, self.tr("Confirm Deletion"), 
            self.tr("Delete {0} files? This cannot be undone.").format(len(paths_to_delete)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self._delete_worker = DeleteWorker(paths_to_delete)
            wire_worker(self._delete_worker, on_progress=None, on_error=self._on_deletion_error, extra={"deletion_finished": self._on_deletion_finished})
            self._delete_worker.file_deleted.connect(self._on_file_deleted)
            
            self._set_ui_busy(True)
            self._progress_bar.setVisible(True)
            self._progress_bar.setRange(0, 0)
            self._delete_worker.start()

    def _on_file_deleted(self, path: str, success: bool, error: str):
        if not success:
            logger.error(f"Failed to delete {path}: {error}")

    def _on_deletion_finished(self, count: int):
        QMessageBox.information(self, self.tr("Deletion Complete"), self.tr("Successfully deleted {0} files.").format(count))
        self._set_ui_busy(False)
        self._progress_bar.setVisible(False)
        # Refresh the view
        self._find_duplicates()

    def _on_deletion_error(self, msg: str):
        QMessageBox.critical(self, self.tr("Deletion Error"), msg)
        self._set_ui_busy(False)
        self._progress_bar.setVisible(False)

    def _on_stop_clicked(self):
        if self._worker:
            self._worker.stop()
        if self._delete_worker:
            self._delete_worker.stop()

    def _on_cancel_clicked(self):
        self._on_stop_clicked()

    def _set_ui_busy(self, busy: bool):
        self._find_dup_btn.setEnabled(not busy)
        self._delete_btn.setEnabled(not busy and self._delete_btn.isEnabled()) # keep state if not busy
        if not busy:
            self._update_delete_button()
