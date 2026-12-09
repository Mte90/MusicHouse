"""QThread worker for fingerprinting MP3 files in batches."""

from pathlib import Path

from PyQt6.QtCore import pyqtSignal

from musichouse import log_setup as logging
from musichouse.fingerprint import (
    FingerprintError,
    compute_fingerprint,
    is_fpcalc_available,
)
from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.ui.worker_base import BaseWorker

logger = logging.get_logger(__name__)


class FingerprintWorker(BaseWorker):
    """Worker thread that fingerprints MP3 files using Chromaprint.
    
    Reads all files from the cache, computes fingerprints for those missing them,
    and writes results back to the cache. Emits progress signals for UI updates.
    """
    
    progress = pyqtSignal(str)  # status message
    file_done = pyqtSignal(int)  # count of files fingerprinted so far
    fingerprint_finished = pyqtSignal(int)  # total files fingerprinted
    
    def __init__(self, cache: LeaderboardCache, parent=None):
        """Initialize the worker.
        
        Args:
            cache: LeaderboardCache instance for reading/writing fingerprints.
            parent: Parent QObject.
        """
        super().__init__(parent)
        self._cache = cache
        self._fingerprinted_count = 0
    
    def run_impl(self):
        """Main loop: fingerprint all files missing fingerprints."""
        if not is_fpcalc_available():
            self.error.emit("fpcalc not available. Install libchromaprint-tools.")
            self.fingerprint_finished.emit(0)
            return
        
        paths = self._cache.get_all_scanned_paths()
        total_paths = len(paths)
        _batch_progress_count = 0
        _skipped_count = 0
        _missing_count = 0
        _failed: list[tuple[str, str]] = []

        # T40: make the resume VISIBLE - the user must see what is already
        # done, or a restart looks like a from-zero rerun (data was never lost:
        # set_fingerprint commits per file)
        done_set = self._cache.get_fingerprinted_paths()
        already = len(done_set)
        if already:
            self.progress.emit(f"Resuming: {already} of {total_paths} files already fingerprinted")
        
        for path_str in paths:
            if self._check_stopped():
                logger.info("FingerprintWorker stopped by user")
                break
            
            path = Path(path_str)

            # T41: stale DB rows (file moved/deleted after the scan) are not
            # fingerprint failures - count them once, not one warning per run
            if not path.exists():
                _missing_count += 1
                continue
            
            # T46: skip via set membership - no per-path query
            if path_str in done_set:
                _skipped_count += 1
                continue

            self.progress.emit(f"Fingerprinting: {path.name}")

            try:
                fingerprint_bytes, duration = compute_fingerprint(path_str)
                self._cache.set_fingerprint(path_str, fingerprint_bytes, duration)
                done_set.add(path_str)
                self._fingerprinted_count += 1
                _batch_progress_count += 1
                self.file_done.emit(self._fingerprinted_count)

                # Log progress every 50 files
                if _batch_progress_count % 50 == 0:
                    logger.info(f"Fingerprinted {_batch_progress_count}/{total_paths}")
            except FingerprintError as e:
                self.progress.emit(f"Error fingerprinting {path.name}: {e}")
                _failed.append((str(path), e.args[0] if e.args else str(e)))
                # Continue with next file
        
        self.fingerprint_finished.emit(self._fingerprinted_count)
        if _missing_count:
            logger.warning(
                f"FingerprintWorker: {_missing_count} scanned files no longer exist on disk "
                "(rescan the library to clean them up)"
            )
        if _failed:
            # T42: decode failures are library problems worth acting on -
            # one aggregated warning plus an actionable list file, not a wall
            from musichouse.config import get_config_dir

            failure_file = get_config_dir() / "fingerprint_failures.txt"
            try:
                failure_file.write_text(
                    "\n".join(f"{p} :: {reason}" for p, reason in _failed) + "\n"
                )
                logger.warning(
                    f"FingerprintWorker: failed to fingerprint {len(_failed)} files "
                    f"(invalid or corrupt audio); list saved to {failure_file}"
                )
            except OSError:
                logger.warning(
                    f"FingerprintWorker: failed to fingerprint {len(_failed)} files "
                    f"(invalid or corrupt audio); could not write {failure_file}"
                )
            logger.debug("Fingerprint failures: %s", [p for p, _ in _failed])
        logger.info(
            f"FingerprintWorker completed: {self._fingerprinted_count} files fingerprinted, "
            f"{_skipped_count} skipped (already fingerprinted), {_missing_count} missing"
            + (f", {len(_failed)} failed" if _failed else "")
        )
