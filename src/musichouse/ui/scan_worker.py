"""Worker thread for scanning directories.

Extracted from main_window.py to separate scanning logic from UI.
Reimplemented on BaseWorker for consistency with other workers.
"""
import json
import threading
import time
from pathlib import Path

import eyed3
from PyQt6.QtCore import pyqtSignal

from musichouse import log_setup as logging
from musichouse.leaderboard import Leaderboard
from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.scanner import MP3Scanner
from musichouse.ui.worker_base import BaseWorker

logger = logging.get_logger(__name__)


class ScanWorker(BaseWorker):
    """Worker thread for scanning directories.
    
    CRITICAL:
    - Uses threading.Event for pause/resume without freezing
    - Emits signals for all UI updates (never access UI directly)
    - All UI interactions happen via signal/slot in main thread
    """
    
    # Signals for communicating with main thread
    progress = pyqtSignal(str)  # Progress message (e.g., "Scanning: /path" or "Reading tags: 5000/12000")
    directory_scanned = pyqtSignal(str, int)  # (directory_path, file_count)
    file_processed = pyqtSignal(int)  # Total files processed
    scan_finished = pyqtSignal(list, dict)  # (files_list, artist_counts)
    error = pyqtSignal(str)  # Error message
    artist_count_updated = pyqtSignal(str, int)  # (artist_name, count) - emitted when artist count changes during scan
    tag_read_progress = pyqtSignal(int, int)  # (current, total) - progress during tag reading
    scan_total_work = pyqtSignal(int)  # NEW: emit total work once at scan start
    scan_stats = pyqtSignal(int, int, int)  # (new_count, modified_count, skipped_count)
    partial_results_ready = pyqtSignal()  # emitted when partial results are flushed to cache
    
    def __init__(self, base_path: Path):
        super().__init__()
        self.base_path = base_path
        self._pause_event = threading.Event()
        self._pause_event.set()  # Start in resume state
        self._scanner: MP3Scanner | None = None
        self._leaderboard: Leaderboard | None = None
        self._artist_counts: dict[str, int] = {}  # Track artist counts for real-time updates
        self._files_found: list[Path] = []
        self._scan_start_time: float = 0  # For duration tracking
    
    def run_impl(self) -> None:
        """Execute the scan in worker thread.
        
        CRITICAL:
        - FIRST finds MP3 files (fast filesystem scan)
        - THEN reads ID3 tags (slow, shows progress)
        - Uses incremental scanning to skip unchanged files
        """
        self._scan_start_time = time.perf_counter()
        logger.info(f"Starting scan of {self.base_path}")
        
        try:
            # Initialize scanner
            self._scanner = MP3Scanner(self.base_path)
            
            # Set up callbacks that emit signals
            def on_directory(dir_path: str):
                self.progress.emit(f"Scanning: {dir_path}")
            
            def on_file_batch(file_count: int):
                self.file_processed.emit(file_count)
            
            self._scanner.set_progress_callback(on_directory)
            self._scanner.set_file_callback(on_file_batch)
            
            # Phase 1: Perform filesystem scan - ONLY finds files, does NOT read tags
            phase1_start = time.perf_counter()
            self._files_found = self._scanner.scan()
            errors = self._scanner.get_errors()
            phase1_duration = time.perf_counter() - phase1_start
            
            if errors:
                for err_path, err_msg in errors:
                    logger.warning(f"Error scanning {err_path}: {err_msg}")
            
            logger.info(f"Filesystem scan complete: {len(self._files_found)} files found ({phase1_duration:.2f}s)")
            
            # Phase 1.5: Incremental filtering - get only changed files
            # Pass already-scanned files to avoid re-walking directory tree
            cache = LeaderboardCache()
            changed_files, new_count, modified_count, skipped_count = cache.get_changed_files(self._files_found)
            
            # Emit scan statistics
            self.scan_stats.emit(new_count, modified_count, skipped_count)
            logger.info(f"Incremental scan: {new_count} new, {modified_count} modified, {skipped_count} skipped")
            
            # If no files changed, skip tag reading
            if not changed_files:
                total_duration = time.perf_counter() - self._scan_start_time
                logger.info(f"No files changed, skipping tag reading (total: {total_duration:.2f}s)")
                cache.close()
                self.scan_finished.emit([], {})
                return
            
            # Filter to only changed files for tag reading
            files_to_process = changed_files
            total_files = len(files_to_process)
            
            # Phase 2: Read ID3 tags, update cache incrementally, and emit real-time fixes in single pass
            if total_files > 0:
                # Calculate total work: only tag reading (no cache-ops doubling)
                self.scan_total_work.emit(total_files)

                files_info = []  # Initialize list to collect file info for cache update
                files_info_batch = []  # Batch for incremental cache writes every 100 files

                
                self.progress.emit(f"Processing: 0/{total_files} files")
                
                for i, file_path in enumerate(files_to_process, 1):
                    # Check for stop
                    if self.is_stopped():
                        logger.info("Scan stopped by user")
                        break
                    
                    # Check for pause - block until resumed or stopped
                    if not self._pause_event.is_set():
                        logger.debug("Scan PAUSED - blocking on wait()")
                        # Wait with timeout so we can check stopRequested periodically
                        while not self._pause_event.is_set():
                            # Wait with timeout to allow checking stop flag
                            self._pause_event.wait(timeout=0.1)  # 100ms timeout
                            if self.is_stopped():
                                logger.info("Scan stopped while paused")
                                break
                        if self.is_stopped():
                            logger.info("Scan stopped by user after pause")
                            break
                        logger.debug("Scan RESUMED - continuing processing")
                    
                    try:
                        audio_file = eyed3.load(str(file_path))
                        artist = getattr(audio_file.tag, 'artist', None) if audio_file and audio_file.tag else None
                        title = getattr(audio_file.tag, 'title', None) if audio_file and audio_file.tag else None
                        stat = file_path.stat() if file_path.exists() else None
                        
                        # Calculate missing flags
                        missing_artist = 1 if (not artist or (isinstance(artist, str) and artist.strip() == '')) else 0
                        missing_title = 1 if (not title or (isinstance(title, str) and title.strip() == '')) else 0
                        needs_fixing = 1 if (missing_artist or missing_title) else 0
                        
                        # Store tag data for caching - avoids redundant eyed3.load() calls
                        tag_data = None
                        if audio_file and audio_file.tag:
                            tag_data = {
                                'artist': artist,
                                'title': title
                            }
                        
                        # Compute suggestions using parse_filename
                        from musichouse.parser import parse_filename
                        sug_artist, sug_title = parse_filename(file_path.name, file_path)
                        suggested_artist = sug_artist or ''
                        suggested_title = sug_title or ''
                        
                        files_info.append({
                            'path': str(file_path),
                            'size': stat.st_size if stat else 0,
                            'mtime': stat.st_mtime if stat else 0,
                            'artist': artist,
                            'title': title,
                            'missing_artist': missing_artist,
                            'missing_title': missing_title,
                            'needs_fixing': needs_fixing,
                            'tag_data': tag_data,
                            'suggested_artist': suggested_artist,
                            'suggested_title': suggested_title
                        })
                        
                        # Track artist counts for leaderboard
                        if artist and isinstance(artist, str) and artist.strip():
                            self._artist_counts[artist] = self._artist_counts.get(artist, 0) + 1
                            
                            # Emit artist_count_updated signal every 100 files for real-time leaderboard updates
                            if i % 100 == 0:
                                self.artist_count_updated.emit(artist, self._artist_counts[artist])
                        
                        # Add to batch for incremental cache writes
                        files_info_batch.append(files_info[-1])
                        
                        # Flush batch every 100 files
                        if i % 100 == 0:
                            conn = cache._get_connection()
                            self._flush_batch_to_cache(files_info_batch, conn)
                            files_info_batch = []  # Clear batch after flush
                    except Exception:  # noqa: BLE001
                        # Include failed files with None values
                        stat = file_path.stat() if file_path.exists() else None
                        from musichouse.parser import parse_filename
                        sug_artist, sug_title = parse_filename(file_path.name, file_path)
                        files_info.append({
                            'path': str(file_path),
                            'size': stat.st_size if stat else 0,
                            'mtime': stat.st_mtime if stat else 0,
                            'artist': None,
                            'title': None,
                            'missing_artist': 1,
                            'missing_title': 1,
                            'needs_fixing': 1,
                            'suggested_artist': sug_artist or '',
                            'suggested_title': sug_title or ''
                        })
                    
                    if i % 10 == 0 or i == total_files:
                        self.progress.emit(f"Reading tags: {i}/{total_files}")
                        self.tag_read_progress.emit(i, total_files)
                    
                    # Check for pause AFTER processing each file
                    if not self._pause_event.is_set():
                        # Flush remaining batch before pausing
                        if files_info_batch:
                            conn = cache._get_connection()
                            self._flush_batch_to_cache(files_info_batch, conn)
                            files_info_batch = []
                        # Emit signal to update Fixer tab with partial results
                        self.partial_results_ready.emit()
                        logger.debug("Scan PAUSED - blocking on wait()")
                        # Wait with timeout so we can check stopRequested periodically
                        while not self._pause_event.is_set():
                            # Wait with timeout to allow checking stop flag
                            self._pause_event.wait(timeout=0.1)  # 100ms timeout
                            if self.is_stopped():
                                logger.info("Scan stopped while paused")
                                break
                        if self.is_stopped():
                            logger.info("Scan stopped by user after pause")
                            break
                        logger.debug("Scan RESUMED - continuing processing")
                
                # Check stop flag after loop
                if self.is_stopped():
                    logger.info("Scan stopped by user")
                    # Flush remaining batch before exiting
                    if files_info_batch:
                        conn = cache._get_connection()
                        self._flush_batch_to_cache(files_info_batch, conn)
                    cache.close()
                    return
                
                # Phase 3: Flush final batch if any, then emit 100% progress
                if files_info_batch:
                    conn = cache._get_connection()
                    self._flush_batch_to_cache(files_info_batch, conn)
                    files_info_batch = []
                
                # Emit 100% progress to indicate completion
                self.progress.emit(f"Updating cache: {total_files}/{total_files} entries")
                self.tag_read_progress.emit(total_files, total_files)
                
                total_duration = time.perf_counter() - self._scan_start_time
                logger.info("Cache update complete, emitting scan_finished signal")
                self.scan_finished.emit(self._files_found, self._artist_counts)
                logger.info(f"Scan complete: {len(self._files_found)} files, {total_duration:.2f}s total")
        except Exception as e:  # noqa: BLE001
            logger.error(f"Scan error: {e}")
            self.error.emit(f"Scan failed: {e!s}")
        finally:
            total_duration = time.perf_counter() - self._scan_start_time
            self._scanner = None
            self._pause_event.set()  # Ensure thread doesn't block if stopped
            logger.info(f"ScanWorker thread cleanup complete (total: {total_duration:.2f}s)")
    
    def pause(self) -> None:
        """Pause the scan."""
        logger.debug("Scan PAUSE requested - clearing event")
        self._pause_event.clear()
        logger.debug("Pause event cleared - worker will block on wait()")

    def resume(self) -> None:
        """Resume the scan."""
        logger.debug("Scan RESUME requested - setting event")
        self._pause_event.set()
        logger.debug("Resume event set - worker can continue")

    def stop(self) -> None:
        """Stop the scan."""
        logger.debug("Scan stop requested")
        super().stop()
        self._pause_event.set()  # Ensure it doesn't wait if stopped
        # Stop the scanner if it exists
        if self._scanner:
            self._scanner.stop()
    
    def is_paused(self) -> bool:
        """Check if scan is paused."""
        return not self._pause_event.is_set()
    
    def _flush_batch_to_cache(self, batch: list, conn) -> None:
        """Flush a batch of file info to the scan_cache table.
        
        Args:
            batch: List of file info dicts to flush
            conn: Database connection
        """
        if not batch:
            return
        
        cache_data = [(info['path'], info['size'], info['mtime'],
                       info.get('artist'), info.get('title'), time.time(),
                       info.get('needs_fixing', 0), info.get('missing_artist', 0),
                       info.get('missing_title', 0), info.get('suggested_artist'),
                       info.get('suggested_title'),
                       json.dumps(info.get('tag_data')) if info.get('tag_data') else None)
                      for info in batch]
        
        conn.executemany(
            """INSERT OR REPLACE INTO scan_cache
               (path, size, mtime, artist, title, scan_time,
                needs_fixing, missing_artist, missing_title,
                suggested_artist, suggested_title, tag_data)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            cache_data
        )
        conn.commit()
        logger.debug(f"Flushed {len(batch)} entries to cache")
