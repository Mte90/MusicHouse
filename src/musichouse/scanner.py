"""Scanner module for MusicHouse."""

import os
from collections.abc import Callable
from pathlib import Path

from musichouse import config
from musichouse import log_setup as logging

logger = logging.get_logger(__name__)


def _read_tags_fast(path: str):
    """Read artist/title from MP3 tags, skipping Mp3AudioInfo parsing.
    
    Returns (artist, title) or raises exception.
    Uses eyed3.id3.Tag.parse() directly, avoiding the expensive
    Mp3AudioInfo construction in eyed3.mp3.Mp3AudioInfo.
    
    This is a low-level helper; the public read_tags() wraps it with
    fallback to the full eyed3.load() path on any exception.
    """
    from eyed3.id3 import Tag
    from eyed3.id3.tag import FileInfo
    
    with open(path, 'rb') as f:
        tag = Tag()
        tag.file_info = FileInfo(path)
        tag_found = tag.parse(f)
        
        if not tag_found:
            raise ValueError("No tag found")
        
        if tag.isV2() or tag.isV1():
            artist = getattr(tag, 'artist', None)
            title = getattr(tag, 'title', None)
        else:
            raise ValueError("Unknown tag version")
        
        return (artist, title)


def read_tags(path: str) -> tuple[str | None, str | None]:
    """Read artist and title from an MP3 file.
    
    Uses a fast tag-only read path when possible, falling back to
    the full eyed3.load() path on any exception (tagless files,
    corrupt tags, ID3v1-only files, etc.).
    
    Args:
        path: Path to MP3 file.
        
    Returns:
        Tuple of (artist, title) where either or both may be None
        if the tag is missing or unreadable.
        
    Raises:
        OSError: If the file cannot be read.
    """
    try:
        return _read_tags_fast(path)
    except Exception:  # noqa: BLE001
        # Fallback to full eyed3.load() for edge cases (corrupt tags, tagless files, etc.)
        # This is expected behavior - many files have unreadable tags
        import eyed3
        audio_file = eyed3.load(path)
        if audio_file is None:
            return (None, None)
        tag = audio_file.tag
        if tag is None:
            return (None, None)
        artist = getattr(tag, 'artist', None)
        title = getattr(tag, 'title', None)
        return (artist, title)


def _read_id3v1_tags(path: str) -> tuple[str | None, str | None]:
    """Read ID3v1.x tags from end of file.
    
    ID3v1 tags are 128 bytes at the end of the file.
    Returns (artist, title) or (None, None) if not found.
    """
    with open(path, 'rb') as f:
        f.seek(-128, 2)  # Seek to 128 bytes from end
        tag_data = f.read(128)
        
        if len(tag_data) < 128 or tag_data[0:3] != b'TAG':
            return (None, None)
        
        v1_enc = 'latin1'
        
        title = tag_data[3:33].strip(b' \t\x00')
        artist = tag_data[33:63].strip(b' \t\x00')
        
        return (
            str(artist, v1_enc).strip() if artist else None,
            str(title, v1_enc).strip() if title else None
        )


class MP3Scanner:
    """Scans directories recursively for MP3 files."""

    def __init__(self, base_path: Path):
        """Initialize the scanner.
        
        Args:
            base_path: The root directory to scan.
        """
        self.base_path = base_path
        self._results: list[Path] = []
        self._errors: list[tuple[Path, str]] = []
        self._current_directory: Path | None = None
        self._file_count: int = 0
        self._progress_callback: Callable[[str], None] | None = None
        self._file_callback: Callable[[int], None] | None = None
        self._file_callback_batch_size: int = 100
        self._stop_requested: bool = False  # Flag to stop scan

    def scan(self) -> list[Path]:
        """Scan the directory for MP3 files.
        
        Returns:
            List of paths to MP3 files found.
        """
        self._results = []
        self._errors = []
        self._file_count = 0
        
        # Get exclude directories from config
        exclude_dirs = set(config.get_exclude_dirs())
        # Also add hidden dirs (starting with .) and common non-music dirs
        hidden_dirs = {'.svn', 'vendor', 'dist', 'build'}
        all_excluded = exclude_dirs | hidden_dirs
        
        try:
            for root, dirs, files in os.walk(self.base_path):
                # Filter out excluded directories in-place
                dirs[:] = [d for d in dirs if d not in all_excluded]
                
                # Check for stop request
                if self._stop_requested:
                    logger.info("Scan stopped by user")
                    break
                
                self._current_directory = Path(root)
                
                # Emit progress update
                if self._progress_callback:
                    self._progress_callback(str(Path(root)))
                
                for filename in files:
                    # Check for stop request
                    if self._stop_requested:
                        logger.info("Scan stopped by user")
                        break
                    
                    if filename.lower().endswith('.mp3'):
                        file_path = Path(root) / filename
                        self._results.append(file_path)
                        self._file_count += 1
                        
                        # Call file_callback every batch_size files
                        if (self._file_callback and
                            self._file_count % self._file_callback_batch_size == 0):
                            self._file_callback(self._file_count)
                            
        except OSError as e:
            self._errors.append((self.base_path, str(e)))
            logger.warning(f"Could not access directory {self.base_path}: {e}")
        
        # Final callback for incomplete last batch
        if (self._file_callback and 
            self._file_count > 0 and 
            self._file_count % 100 != 0):
            self._file_callback(self._file_count)
        
        return self._results.copy()

    def get_results(self) -> list[Path]:
        """Get the scan results."""
        return self._results.copy()

    def get_errors(self) -> list[tuple[Path, str]]:
        """Get any errors encountered during scanning."""
        return self._errors.copy()

    def set_progress_callback(self, callback: Callable[[str], None]) -> None:
        """Set callback for directory progress updates."""
        self._progress_callback = callback
    
    def set_file_callback(
        self, 
        callback: Callable[[int], None], 
        batch_size: int = 100
    ) -> None:
        """Set callback for file count updates.
        
        Args:
            callback: Function to call with file count
            batch_size: Number of files between callbacks (default 100)
        """
        self._file_callback = callback
        self._file_callback_batch_size = batch_size
    
    def get_file_count(self) -> int:
        """Get the number of files processed."""
        return self._file_count
    
    def stop(self) -> None:
        """Request to stop the scan."""
        self._stop_requested = True
        logger.info("Scan stop requested")
    
    def is_stopped(self) -> bool:
        """Check if stop was requested."""
        return self._stop_requested
