"""Main window for MusicHouse application."""

from pathlib import Path

from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from musichouse import config
from musichouse import log_setup as logging
from musichouse.leaderboard import Leaderboard
from musichouse.scanner import MP3Scanner
from musichouse.translator import get_translator
from musichouse.ui.ai_tab import AITab
from musichouse.ui.duplicates_tab import DuplicatesTab
from musichouse.ui.fixer_tab import FixerTab
from musichouse.ui.leaderboard_tab import LeaderboardTab
from musichouse.ui.organize_tab import OrganizeTab
from musichouse.ui.scan_worker import ScanWorker
from musichouse.ui.settings_dialog import SettingsDialog
from musichouse.ui.worker_base import wire_worker

# Re-export for backward compatibility (tests patch main_window.X)
__all__ = ["MP3Scanner", "MainWindow", "ScanWorker"]

logger = logging.get_logger(__name__)


class MainWindow(QMainWindow):
    """Main window for MusicHouse application.
    
    CRITICAL:
    - All UI operations happen in main thread
    - ScanWorker communicates via signals only
    - DB updates happen via signal/request pattern
    """
    
    def __init__(self):
        super().__init__()
        self._scan_worker: ScanWorker | None = None
        self._leaderboard: Leaderboard | None = None
        self._artist_counts: dict[str, int] = {}  # Track artist counts for real-time updates
        self._artist_update_counter: int = 0  # Counter to throttle leaderboard updates
        self._file_update_counter: int = 0  # Counter to throttle FixerTab updates
        # Load last scan directory from config
        last_dir = config.get_last_directory()
        self._last_scan_path: Path | None = Path(last_dir) if last_dir else None
        self._is_scanning = False
        self._scan_stats_summary: tuple[int, int, int] | None = None
        self._setup_ui()
        self._connect_signals()
        logger.info("MainWindow initialized")
        # Install translator
        translator = get_translator()
        if translator:
            QApplication.instance().installTranslator(translator)
    
    def _setup_ui(self) -> None:
        """Set up the main window UI."""
        self.setWindowTitle(self.tr("MusicHouse"))
        self.setMinimumSize(800, 600)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Menu bar
        
        # Toolbar
        self._setup_toolbar()
        
        # Status bar
        self._setup_statusbar()
        
        # Progress bar
        self._setup_progress_bar()
        
        # Tab widget
        self._setup_tabs()
        
        # Layout
        main_layout.addWidget(self._toolbar_widget)
        main_layout.addWidget(self._status_label)
        main_layout.addWidget(self._progress_bar)
        main_layout.addWidget(self._tab_widget)
        
        # Install keyboard shortcuts
        self._install_shortcuts()
    
    def _setup_menubar(self) -> None:
        """Set up the menu bar."""
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu(self.tr("&File"))
        
        scan_action = QAction(self.tr("&Scan"), self)
        scan_action.setShortcut("Ctrl+O")
        scan_action.triggered.connect(self._start_scan)
        scan_action.setStatusTip(self.tr("Scan a directory for MP3 files"))
        file_menu.addAction(scan_action)
        
        settings_action = QAction(self.tr("&Settings"), self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(self._open_settings)
        settings_action.setStatusTip(self.tr("Open settings dialog"))
        file_menu.addAction(settings_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction(self.tr("E&xit"), self)
        exit_action.setShortcut("Alt+F4")
        exit_action.triggered.connect(self.close)
        exit_action.setStatusTip(self.tr("Exit application"))
        file_menu.addAction(exit_action)
        
        # Edit menu
        edit_menu = menubar.addMenu(self.tr("&Edit"))
        
        stop_action = QAction(self.tr("&Stop"), self)
        stop_action.setShortcut("Esc")
        stop_action.triggered.connect(self._stop_scan)
        stop_action.setStatusTip(self.tr("Stop current scan"))
        edit_menu.addAction(stop_action)
        
        # Help menu
        help_menu = menubar.addMenu(self.tr("&Help"))
        
        about_action = QAction(self.tr("&About"), self)
        about_action.triggered.connect(self._show_about)
        about_action.setStatusTip(self.tr("Show about dialog"))
        help_menu.addAction(about_action)
    
    def _show_about(self) -> None:
        """Show about dialog."""
        QMessageBox.about(
            self,
            self.tr("About MusicHouse"),
            self.tr("<b>MusicHouse</b><br/>"
                    "MP3 Tag Correction Tool<br/><br/>"
                    "Version 1.0<br/>"
                    "A tool for fixing missing MP3 metadata.")
        )
    
    def _setup_toolbar(self) -> None:
        """Set up the toolbar."""
        self._toolbar_widget = QWidget()
        toolbar_layout = QHBoxLayout(self._toolbar_widget)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        
        # Scan button
        self._scan_btn = QPushButton(self.tr("Scan"))
        self._scan_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
        self._scan_btn.clicked.connect(self._start_scan)
        self._scan_btn.setToolTip(self.tr("Scan a directory for MP3 files (Ctrl+O)"))
        toolbar_layout.addWidget(self._scan_btn)
        
        # Settings button
        self._settings_btn = QPushButton(self.tr("Settings"))
        self._settings_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView))
        self._settings_btn.clicked.connect(self._open_settings)
        self._settings_btn.setToolTip(self.tr("Open settings dialog (Ctrl+,)"))
        toolbar_layout.addWidget(self._settings_btn)
        
        # Pause/Resume button
        self._pause_btn = QPushButton(self.tr("Pause"))
        self._pause_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
        self._pause_btn.clicked.connect(self._toggle_pause)
        self._pause_btn.setEnabled(False)
        self._pause_btn.setToolTip(self.tr("Pause the current scan"))
        toolbar_layout.addWidget(self._pause_btn)
        
        # Stop button
        self._stop_btn = QPushButton(self.tr("Stop"))
        self._stop_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogCloseButton))
        self._stop_btn.clicked.connect(self._stop_scan)
        self._stop_btn.setEnabled(False)
        self._stop_btn.setToolTip(self.tr("Stop the current scan (Esc)"))
        toolbar_layout.addWidget(self._stop_btn)
        
        toolbar_layout.addStretch()
    
    def _setup_statusbar(self) -> None:
        """Set up the status bar."""
        self._status_label = QLabel(self.tr("Ready"))
        # DPI-safe: use minimum height based on font metrics instead of fixed height
        font_height = self._status_label.fontMetrics().height()
        self._status_label.setMinimumHeight(font_height + 4)
        
        # Add fingerprint mode indicator
        from musichouse.fingerprint import is_fpcalc_available
        fp_available = is_fpcalc_available()
        mode_text = "🔍 Duplicate mode: Fingerprint (fpcalc detected)" if fp_available else "🔍 Duplicate mode: Metadata only (fpcalc not found)"
        self._mode_indicator = QLabel(mode_text)
        self._mode_indicator.setToolTip("When fpcalc is available, duplicate detection uses audio fingerprinting for higher accuracy. Otherwise, it falls back to metadata (artist + title) matching.")
        self.statusBar().addPermanentWidget(self._mode_indicator)
    
    def _setup_progress_bar(self) -> None:
        """Set up the progress bar."""
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)  # Default range, will be updated during tag reading
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
    def _setup_tabs(self) -> None:
        """Set up the tab widget."""
        self._tab_widget = QTabWidget()
        
        # Fixer tab
        self._fixer_tab = FixerTab()
        self._tab_widget.addTab(self._fixer_tab, self.tr("Fixer"))
        
        # Leaderboard tab
        self._leaderboard_tab = LeaderboardTab()
        self._tab_widget.addTab(self._leaderboard_tab, self.tr("Leaderboard"))
        
        # AI tab
        self._ai_tab = AITab()
        self._tab_widget.addTab(self._ai_tab, self.tr("AI Suggestions"))
        
        # Duplicates tab
        from musichouse.leaderboard_cache import LeaderboardCache
        cache = LeaderboardCache()
        self._duplicates_tab = DuplicatesTab(cache)
        self._tab_widget.addTab(self._duplicates_tab, self.tr("Duplicates"))
        
        # Organize tab
        from musichouse.ai_client import AIClient
        ai_client = AIClient()
        base_path = Path(config.get_last_directory()) if config.get_last_directory() else Path.home()
        self._organize_tab = OrganizeTab(cache, ai_client, base_path)
        self._tab_widget.addTab(self._organize_tab, self.tr("Organize"))
    
    def _connect_signals(self) -> None:
        """Connect signals from ScanWorker to slots."""
        # Note: Signals are connected when worker is created
        # This is done in _start_scan to ensure worker exists
    
    def _start_scan(self) -> None:
        """Start scanning a directory."""
        # Select directory
        # Use last directory from config as default
        last_dir = config.get_last_directory() or str(Path.home())
        directory = QFileDialog.getExistingDirectory(
            self,
            self.tr("Select directory to scan"),
            last_dir
        )
        
        if not directory:
            return
        
        # Save selected directory for next time
        config.set_last_directory(directory)
        
        self._last_scan_path = Path(directory)
        self._is_scanning = True
        
        # Update UI
        self._status_label.setText(self.tr("Scanning filesystem... (0 files found)"))
        self._progress_bar.setVisible(True)
        self._progress_bar.setRange(0, 0)
        self._scan_btn.setEnabled(False)
        self._scan_btn.setEnabled(False)
        self._pause_btn.setEnabled(True)
        self._pause_btn.setText(self.tr("Pause"))
        
        # Initialize leaderboard
        self._leaderboard = Leaderboard()
        
        # Create and start worker
        self._scan_worker = ScanWorker(Path(directory))
        # Reset artist counts for new scan
        self._artist_counts = {}
        wire_worker(self._scan_worker, on_progress=self._on_scan_progress, on_error=self._on_scan_error, extra={"scan_finished": self._on_scan_finished})
        self._scan_worker.directory_scanned.connect(self._on_directory_scanned)
        self._scan_worker.file_processed.connect(self._on_file_processed)
        self._scan_worker.artist_count_updated.connect(self._on_artist_count_updated)
        self._scan_worker.tag_read_progress.connect(self._on_tag_read_progress)
        self._scan_worker.scan_total_work.connect(self._on_scan_total_work)
        self._scan_worker.scan_stats.connect(self._on_scan_stats)
        self._scan_worker.partial_results_ready.connect(self._on_partial_results_ready)
        
        self._scan_worker.start()
        logger.info(f"Scan started for {directory}")
    
    def _toggle_pause(self) -> None:
        """Toggle pause/resume of scan."""
        if not self._scan_worker:
            return
        
        if self._scan_worker.is_paused():
            self._scan_worker.resume()
            self._pause_btn.setText(self.tr("Pause"))
            self._pause_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
            self._status_label.setText(self.tr("Scanning (resumed)"))
            logger.debug("Scan resumed")
        else:
            self._scan_worker.pause()
            self._pause_btn.setText(self.tr("Resume"))
            self._pause_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
            self._status_label.setText("Scan paused")
            logger.debug("Scan paused")
            self._fixer_tab._load_saved_files()
    
    def _stop_scan(self) -> None:
        """Stop the current scan."""
        if not self._scan_worker:
            return
        
        self._scan_worker.stop()
        # Use quit() followed by wait() to avoid deadlock
        self._scan_worker.quit()
        self._scan_worker.wait(3000)  # Wait up to 3 seconds for thread to finish
        
        if self._scan_worker.isRunning():
            # Worker still running - show status and disable button
            self._status_label.setText("Stopping…")
            self._stop_btn.setEnabled(False)
        else:
            # Worker finished cleanly
            self._scan_worker = None
            self._is_scanning = False
            
            # Reset UI
            self._scan_btn.setEnabled(True)
            self._pause_btn.setEnabled(False)
            self._pause_btn.setText(self.tr("Pause"))
            self._status_label.setText(self.tr("Scan stopped"))
            logger.info("Scan stopped")
    
    def _open_settings(self) -> None:
        """Open settings dialog."""
        dialog = SettingsDialog(self)
        dialog.settings_saved.connect(self._ai_tab.refresh_ai_client)
        dialog.settings_saved.connect(self._organize_tab.refresh_ai_client)
        dialog.exec()
        logger.info("Settings opened")
    
    def _install_shortcuts(self) -> None:
        """Install keyboard shortcuts for Ctrl+C, Ctrl+Q, Ctrl+O, Esc, and Ctrl+,"""
        # Ctrl+O: Start scan
        self._scan_shortcut = QShortcut(QKeySequence("Ctrl+O"), self)
        self._scan_shortcut.activated.connect(self._start_scan)
        
        # Esc: Stop scan
        self._stop_esc_shortcut = QShortcut(QKeySequence("Esc"), self)
        self._stop_esc_shortcut.activated.connect(self._stop_scan)
        
        # Ctrl+C: Stop scan if scanning, otherwise do nothing
        self._stop_shortcut = QShortcut(QKeySequence("Ctrl+C"), self)
        self._stop_shortcut.activated.connect(self._handle_stop_shortcut)
        
        # Ctrl+Q: Close window
        self._quit_shortcut = QShortcut(QKeySequence("Ctrl+Q"), self)
        self._quit_shortcut.activated.connect(self.close)
        
        # Ctrl+, : Open settings
        self._settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), self)
        self._settings_shortcut.activated.connect(self._open_settings)
    
    def _handle_stop_shortcut(self) -> None:
        """Handle Ctrl+C shortcut."""
        if self._is_scanning:
            self._stop_scan()
        # If not scanning, do nothing (ignore the shortcut)
    
    # Signal handlers (all run in main thread)
    
    def _on_scan_progress(self, message: str) -> None:
        """Handle progress update from scan worker."""
        self._status_label.setText(message)

    def _on_directory_scanned(self, directory: str, file_count: int) -> None:
        """Handle directory scanned event."""
        logger.debug(f"Directory scanned: {directory} ({file_count} files)")

    def _on_file_processed(self, file_count: int) -> None:
        """Handle file processed event during filesystem scan."""
        # Only update if not in tag reading phase
        if not self._status_label.text().startswith("Reading tags"):
            self._status_label.setText(f"Scanning filesystem... ({file_count} files found)")

    def _on_scan_total_work(self, total: int) -> None:
        """Set progress bar range ONCE at scan start."""
        self._progress_bar.setRange(0, total)
        self._progress_bar.setValue(0)
        self._status_label.setText(f"Reading tags: 0/{total}")

    def _on_tag_read_progress(self, current: int, total: int) -> None:
        """Handle tag reading progress update."""
        self._status_label.setText(f"Reading tags: {current}/{total}")
        # Only update value - range is set once by _on_scan_total_work
        self._progress_bar.setValue(current)
    def _on_scan_stats(self, new_count: int, modified_count: int, skipped_count: int) -> None:
        """Handle scan statistics from incremental scan."""
        self._scan_stats_summary = (new_count, modified_count, skipped_count)
        if skipped_count > 0:
            self._status_label.setText(
                f"Incremental: {new_count} new, {modified_count} modified, {skipped_count} skipped"
            )
        else:
            self._status_label.setText(f"Found {new_count + modified_count} files to process")
    
    def _on_partial_results_ready(self) -> None:
        """Handle partial results ready signal - reload Fixer tab from cache."""
        logger.debug("Partial results ready - reloading Fixer tab from cache")
        # Reload Fixer tab from cache to show partial results
        # We need to get the files from the cache and pass them to load_from_scan
        # For now, just reload the existing data from cache
        from musichouse.leaderboard_cache import LeaderboardCache
        cache = LeaderboardCache()
        conn = cache._get_connection()
        cursor = conn.execute("SELECT path FROM scan_cache")
        cached_paths = [Path(row[0]) for row in cursor.fetchall()]
        cache.close()
        
        if cached_paths:
            # Use empty artist_counts for partial reload
            self._fixer_tab.load_from_scan(cached_paths, self._artist_counts)
    def _on_scan_finished(self, files: list[Path], artist_counts: dict[str, int]) -> None:
        """Handle scan completion."""
        logger.info(f"Scan finished signal received: {len(files)} files, {len(artist_counts)} artists")
        
        # Update UI
        self._is_scanning = False
        self._scan_btn.setEnabled(True)
        self._pause_btn.setEnabled(False)
        self._pause_btn.setText(self.tr("Pause"))
        self._stop_btn.setEnabled(False)
        # Show final status with statistics if available
        if self._scan_stats_summary:
            new_count, modified_count, skipped_count = self._scan_stats_summary
            if skipped_count > 0:
                self._status_label.setText(
                    self.tr("Scan complete: {total} files processed ({new} new, {modified} modified, {skipped} skipped)").format(
                        total=len(files), new=new_count, modified=modified_count, skipped=skipped_count
                    )
                )
            else:
                self._status_label.setText(
                    self.tr("Scan complete: {total} files found ({new} new, {modified} modified)").format(
                        total=len(files), new=new_count, modified=modified_count
                    )
                )
        else:
            self._status_label.setText(self.tr("Scan complete: {total} files found").format(total=len(files)))
        
        # Populate fixer tab
        logger.info("Loading fixer tab from scan cache...")
        self._fixer_tab.load_from_scan(files, artist_counts)
        logger.info("Fixer tab loaded successfully")
        
        # Update leaderboard using pre-computed artist_counts (already calculated during scan)
        if self._leaderboard:
            logger.info(f"Updating leaderboard with {len(artist_counts)} pre-computed artist counts...")
            top_artists = self._leaderboard.update_from_artist_counts(artist_counts)
            self._leaderboard_tab.update_leaderboard(top_artists)
            logger.info("Leaderboard updated successfully from cached counts")

        # Update AI tab artist list
        self._ai_tab.load_artists(list(artist_counts.keys()))
        
        # WAL checkpoint on scan completion
        try:
            from musichouse.leaderboard_cache import LeaderboardCache
            cache = LeaderboardCache()
            conn = cache._get_connection()
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            cache.close()
            logger.debug("WAL checkpoint completed after scan")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"WAL checkpoint failed: {e}")
        
        self._progress_bar.setVisible(False)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        logger.info("Scan completion handler finished - UI should be responsive")
    def _on_artist_count_updated(self, artist: str, count: int) -> None:
        """Handle artist count update during scan (throttled for UI performance)."""
        # Update local artist counts
        self._artist_counts[artist] = count
        # Throttle leaderboard updates to every 100 artist updates (prevents UI blocking)
        self._artist_update_counter += 1
        if self._artist_update_counter % 100 != 0:
            return  # Skip UI update
        # Update leaderboard every 100 updates
        if self._leaderboard:
            top_artists = self._leaderboard.update_from_artist_counts(self._artist_counts)
            self._leaderboard_tab.update_leaderboard(top_artists)
        # Note: AI tab dropdown will be updated on first show via load_artists()
        # Note: AI tab dropdown will be updated on first show via load_artists()
        # We don't update it here to avoid disrupting user's current selection

    def _on_scan_error(self, error_msg: str) -> None:
        """Handle scan error."""
        logger.error(f"Scan error: {error_msg}")
        self._is_scanning = False
        self._scan_btn.setEnabled(True)
        self._pause_btn.setEnabled(False)
        self._pause_btn.setText(self.tr("Pause"))
        self._stop_btn.setEnabled(False)
        self._status_label.setText(self.tr("Error"))
        QMessageBox.critical(self, self.tr("Scan Error"), error_msg)
        self._progress_bar.setVisible(False)
    
    def _on_db_update_request(self, files: list[Path]) -> None:
        """Handle DB update request from worker.
        
        This runs in main thread, safe to update UI and DB.
        """
        logger.debug(f"DB update request for {len(files)} files")
        # DB update is already handled in _on_scan_finished via leaderboard.update_from_files
        # This signal is available for future extensions
    
    def closeEvent(self, event):
        """Handle window close."""
        if self._is_scanning and self._scan_worker:
            reply = QMessageBox.question(
                self,
                self.tr("Scan in Progress"),
                self.tr("Scan is still running. Stop and exit?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                # Signal the worker to stop
                self._scan_worker.stop()
                
                # Use quit() followed by wait() to avoid deadlock
                # See project constraint: "QThread.wait called after start with an intervening time.sleep can deadlock"
                self._scan_worker.quit()
                self._scan_worker.wait(5000)  # Wait up to 5 seconds
                
                # Clean up the worker regardless of whether it finished
                self._scan_worker = None
                self._is_scanning = False
                
                # Reset UI elements
                self._scan_btn.setEnabled(True)
                self._pause_btn.setEnabled(False)
                self._pause_btn.setText(self.tr("Pause"))
                self._status_label.setText("Scan stopped")
                logger.info("Scan stopped during window close")
                
                event.accept()
            else:
                event.ignore()
        else:
            # Worker not running - safe to cleanup immediately
            if self._scan_worker and not self._scan_worker.isRunning():
                # Worker exists but is not running, clean it up
                self._scan_worker = None
                self._is_scanning = False
            event.accept()
        
        # Cleanup
        self._leaderboard = None
