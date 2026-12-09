"""AI worker thread for off-GUI-thread API calls."""

from PyQt6.QtCore import pyqtSignal

from musichouse import log_setup as logging
from musichouse.ai_client import AIClient
from musichouse.ui.worker_base import BaseWorker

logger = logging.get_logger(__name__)


class AIWorker(BaseWorker):
    """Worker thread for AI API calls.
    
    Signals:
        finished: Emitted when work completes with result string
        progress: Emitted with progress messages
        error: Emitted when an error occurs
    """
    
    finished = pyqtSignal(str)
    progress = pyqtSignal(str)
    error = pyqtSignal(str)
    
    def __init__(self, artist: str, ai_client: AIClient, similar_cache=None):
        super().__init__()
        self._artist = artist
        self._ai_client = ai_client
        self._similar_cache = similar_cache  # LeaderboardCache instance for similar_artists cache
    
    def run_impl(self):
        """Execute AI calls in background thread."""
        self.progress.emit("Fetching similar artists...")
        
        # Check similar_artists cache first if available
        similar = None
        if self._similar_cache:
            cached = self._similar_cache.get_similar_artists(self._artist)
            if cached:
                logger.info(f"Similar artists cache hit for: {self._artist}")
                similar = cached
        
        # Call API if not cached
        if similar is None:
            similar = self._ai_client.get_similar_artists(self._artist)
        
        if self._check_stopped():
            return
        
        self.progress.emit("Fetching artist genres...")
        
        genres = self._ai_client.get_artist_genres(self._artist)
        
        if self._check_stopped():
            return
        
        similar_str = "\n".join(f"• {a}" for a in similar) if similar else "No similar artists found."
        genres_str = ", ".join(genres) if genres else "Unknown"
        
        result = f"{similar_str}\n\nGenres: {genres_str}"
        self.finished.emit(result)
    
    def stop(self):
        """Stop the worker gracefully."""
        super().stop()
        self.quit()


