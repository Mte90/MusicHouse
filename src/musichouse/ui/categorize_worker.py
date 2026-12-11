"""Worker thread for AI artist categorization."""

from PyQt6.QtCore import pyqtSignal

from musichouse import log_setup as logging
from musichouse.ai_client import AIClient
from musichouse.ui.worker_base import BaseWorker

logger = logging.get_logger(__name__)


class CategorizeWorker(BaseWorker):
    """Worker thread for batch AI artist categorization.
    
    Runs multiple artists sequentially, calling the AI client to categorize each.
    Emits progress updates and a completion signal with the full categorization result.
    
    Signals:
        progress: Emitted with current artist name before each request
        categorization_finished: Emitted with dict mapping artist to genres on success
        error: Emitted with error message on failure
    """
    
    progress = pyqtSignal(str)
    categorization_finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    
    def __init__(self, artists: list[str], ai_client: AIClient, cache, extra_context: str | None = None):
        super().__init__()
        self._artists = artists
        self._ai_client = ai_client
        self._cache = cache
        self._extra_context = extra_context
        self._categorized_count = 0
        self._had_error = False
    
    def run_impl(self):
        """Execute batch categorization in background thread."""
        # Chunk artists into batches of 40
        CHUNK_SIZE = 40
        for chunk_idx in range(0, len(self._artists), CHUNK_SIZE):
            if self._check_stopped():
                logger.info(f"Stop requested, stopping after categorizing {self._categorized_count} artists")
                break
            
            chunk = self._artists[chunk_idx:chunk_idx + CHUNK_SIZE]
            
            self.progress.emit(f"Categorizing {chunk_idx // CHUNK_SIZE + 1} batches ({len(chunk)} artists)...")
            
            try:
                # Categorize this chunk
                chunk_result = self._ai_client.categorize_artists(chunk)
                
                # Persist results for this chunk
                for artist, genres in chunk_result.items():
                    self._cache.set_artist_genres(artist, genres)
                    self._categorized_count += 1
                
                self.progress.emit(f"Categorized {self._categorized_count} of {len(self._artists)} artists")
                
            except Exception as e:  # noqa: BLE001
                self._had_error = True
                error_msg = f"Failed to categorize artists: {self._categorized_count} categorized so far. Error: {e}"
                logger.error(error_msg)
                self.error.emit(error_msg)
                break
        
        # Emit the merged result only when the run was not interrupted by an
        # error - the error handler owns the UI message in that case
        if self._categorized_count and not self._had_error:
            all_genres = self._cache.get_all_artist_genres()
            # Filter to only include artists that were categorized in this run
            filtered_result = {
                artist: genres for artist, genres in all_genres.items()
                if artist in self._artists
            }
            self.categorization_finished.emit(filtered_result)
