"""AI Suggestions tab for MusicHouse."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from musichouse import log_setup as logging
from musichouse.ai_client import AIClient
from musichouse.ui.ai_worker import AIWorker
from musichouse.ui.artist_select_dialog import ArtistSelectDialog
from musichouse.ui.categorize_worker import CategorizeWorker
from musichouse.ui.suggest_worker import SuggestWorker
from musichouse.ui.worker_base import wire_worker

logger = logging.get_logger(__name__)

# Cap for a custom search: more seeds would burn tokens for little signal
CUSTOM_SEARCH_MAX_SEEDS = 20


def parse_artist_input(text: str) -> list[str]:
    """Parse free-form artist input: commas, semicolons or newlines separate
    entries; order is preserved, duplicates and blanks dropped, capped."""
    import re

    seen: list[str] = []
    for part in re.split(r"[,;\n]+", text):
        name = part.strip()
        if name and name not in seen:
            seen.append(name)
    return seen[:CUSTOM_SEARCH_MAX_SEEDS]


class AITab(QWidget):
    """Tab for AI artist suggestions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        # Deferred: constructing AIClient() eagerly reads config (file I/O) at
        # startup. Build it on first use via _get_ai_client() instead.
        self._ai_client: AIClient | None = None
        self._artists_loaded = False
        self._all_artists = []  # Store all artists for filtering
        self._worker: AIWorker | SuggestWorker | CategorizeWorker | None = None
        self._search_timer = QTimer()
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._refresh_artist_combo)
        self._empty_label: QLabel | None = None
        self._load_attempted = False  # Track if load_artists_from_db was called
        self._my_tastes_group: QGroupBox | None = None
        self._load_genres_button: QPushButton | None = None
        self._load_genres_status: QLabel | None = None
        self._genre_checkboxes_layout: QVBoxLayout | None = None
        self._categorize_missing_button: QPushButton | None = None
        self._find_similar_from_genres_button: QPushButton | None = None
        self._selected_genres: set[str] = set()
        self._uncategorized_artists: list[tuple[str, int]] = []  # (artist, count) for uncategorized
        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI components."""
        # Artist selection with search
        self._layout.addWidget(
            QLabel(self.tr("Select an artist to get suggestions:"))
        )
        
        # Search box
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText(self.tr("Search artists..."))
        self._search_input.textChanged.connect(self._on_search_changed)
        self._layout.addWidget(self._search_input)
        
        self._artist_combo = QComboBox()
        self._artist_combo.addItem(self.tr("Select an artist..."))
        self._artist_combo.setMaxVisibleItems(15)  # Show 15 items in dropdown
        self._layout.addWidget(self._artist_combo)

        self._artist_count_label = QLabel("0 artists available")
        # Get suggestions button
        self._get_suggestions_button = QPushButton(self.tr("Get Similar Artists"))
        self._get_suggestions_button.clicked.connect(self._get_similar_artists)
        self._layout.addWidget(self._get_suggestions_button)

        # Suggest artists button
        self._suggest_artists_button = QPushButton(self.tr("Suggest artists for me"))
        self._suggest_artists_button.clicked.connect(self._suggest_artists_flow)
        self._layout.addWidget(self._suggest_artists_button)

        # T45: My tastes - genre-based search (primary input)
        my_tastes_group = QGroupBox(self.tr("My tastes"))
        my_tastes_layout = QVBoxLayout(my_tastes_group)
        
        # Row 1: Load button + status label
        load_row = QHBoxLayout()
        self._load_genres_button = QPushButton(self.tr("Load my genres"))
        self._load_genres_button.clicked.connect(self._load_my_genres)
        load_row.addWidget(self._load_genres_button)
        self._load_genres_status = QLabel()  # Starts empty
        load_row.addWidget(self._load_genres_status)
        my_tastes_layout.addLayout(load_row)
        
        # Genre checkboxes in scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(160)
        scroll_content = QWidget()
        self._genre_checkboxes_layout = QVBoxLayout(scroll_content)
        scroll_content.setLayout(self._genre_checkboxes_layout)
        scroll.setWidget(scroll_content)
        my_tastes_layout.addWidget(scroll)
        
        # Categorize missing button
        self._categorize_missing_button = QPushButton(self.tr("Categorize missing with AI"))
        self._categorize_missing_button.setEnabled(False)
        self._categorize_missing_button.setToolTip(
            self.tr("Categorize uncategorized artists with AI. One batched call. Results saved locally.")
        )
        self._categorize_missing_button.clicked.connect(self._categorize_missing_with_ai)
        my_tastes_layout.addWidget(self._categorize_missing_button)
        
        # Find similar from genres button
        self._find_similar_from_genres_button = QPushButton(self.tr("Find similar from my genres"))
        self._find_similar_from_genres_button.setEnabled(False)
        self._find_similar_from_genres_button.clicked.connect(self._find_similar_from_my_genres)
        my_tastes_layout.addWidget(self._find_similar_from_genres_button)
        
        self._my_tastes_group = my_tastes_group
        self._layout.addWidget(my_tastes_group)

        # T45: custom taste search - free artist list + optional custom prompt
        custom_group = QGroupBox(self.tr("Custom taste search"))
        custom_layout = QVBoxLayout(custom_group)
        self._custom_artists_input = QPlainTextEdit()
        self._custom_artists_input.setPlaceholderText(
            self.tr("Artists you like, one per row or comma separated")
        )
        self._custom_artists_input.setMaximumHeight(80)
        custom_layout.addWidget(self._custom_artists_input)
        self._custom_prompt_input = QLineEdit()
        self._custom_prompt_input.setPlaceholderText(
            self.tr("Optional guidance, e.g. 'dark 80s italo disco, instrumental'")
        )
        custom_layout.addWidget(self._custom_prompt_input)
        self._custom_suggest_button = QPushButton(self.tr("Find similar artists from my list"))
        self._custom_suggest_button.clicked.connect(self._on_custom_suggest_clicked)
        custom_layout.addWidget(self._custom_suggest_button)
        self._layout.addWidget(custom_group)

        # Cancel button
        self._cancel_button = QPushButton(self.tr("Cancel"))
        self._cancel_button.clicked.connect(self._cancel_request)
        self._cancel_button.setEnabled(False)
        self._layout.addWidget(self._cancel_button)

        # Results display
        self._suggestions_display = QTextEdit()
        self._suggestions_display.setReadOnly(True)
        self._suggestions_display.setPlaceholderText("Select an artist and click 'Get Similar Artists'")
        self._layout.addWidget(self._suggestions_display)

        # Genre label
        self._genre_label = QLabel("Genres: None")
        self._genre_label.setStyleSheet("font-style: italic;")
        self._layout.addWidget(self._genre_label)
        
        # Empty state label
        self._empty_label = QLabel("No AI suggestions yet. Click 'Get Similar Artists'.")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: gray; font-style: italic;")
        self._empty_label.setVisible(False)
        self._layout.addWidget(self._empty_label)

    def load_artists(self, artists: list[str]):
        """Populate the artist dropdown (sorted alphabetically)."""
        # Store all artists for filtering
        self._all_artists = sorted(artists)
        
        self._artist_combo.clear()
        self._artist_combo.addItem(self.tr("Select an artist..."))
        
        for artist in self._all_artists:
            self._artist_combo.addItem(artist)
        
        self._artist_count_label.setText(f"{len(artists)} artists available")
        self._artists_loaded = True
    
    def _on_search_changed(self, text: str):
        """Handle search input change with debounce."""
        self._search_timer.stop()
        self._search_timer.start(150)  # 150ms debounce

    def _refresh_artist_combo(self):
        """Refresh artist combo box (called after debounce)."""
        search_text = self._search_input.text().lower()
        search_text = search_text.strip()
        
        if not search_text:
            # Show all artists
            filtered = self._all_artists
        else:
            # Filter artists that contain the search text
            filtered = [a for a in self._all_artists if search_text in a.lower()]
        
        # Update combo box
        self._artist_combo.clear()
        self._artist_combo.addItem(self.tr("Select an artist..."))
        
        for artist in filtered:
            self._artist_combo.addItem(artist)
        
        # Update count label
        self._artist_count_label.setText(f"{len(filtered)} artists found")
        
        # Update empty state based on whether any artists are available
        self._update_empty_state(len(filtered) > 0)
    
    def _update_empty_state(self, has_data: bool) -> None:
        """Show the empty-state label only when there is NO data."""
        if self._empty_label:
            self._empty_label.setVisible(not has_data)

    def _get_ai_client(self) -> AIClient:
        """Build AIClient lazily on first use.

        Keyring access (config.get_api_key) is deferred until the user actually
        requests AI suggestions, avoiding a startup prompt.
        """
        if self._ai_client is None:
            self._ai_client = AIClient()
        return self._ai_client

    def refresh_ai_client(self) -> None:
        """Recreate AIClient with fresh config from settings."""
        logger.info("Refreshing AIClient with updated settings")
        self._ai_client = AIClient()
        logger.info(f"New client configured: endpoint={self._ai_client.endpoint}, model={self._ai_client.model}")

    def load_artists_from_db(self, show_empty_state: bool = True) -> bool:
        """Load artists from database. Return True if artists were found.
        
        Args:
            show_empty_state: If False, don't update empty label visibility (for first show).
        """
        if self._artists_loaded:
            return True

        try:
            from musichouse import config
            from musichouse.leaderboard_cache import LeaderboardCache

            cache = LeaderboardCache(config.get_config_dir())
            artists = [row[0] for row in cache.get_all_artists()]
            cache.close()

            if artists:
                self.load_artists(artists)
                self._update_empty_state(True)
                self._artists_loaded = True
                return True
            else:
                # No artists found - don't mark as loaded, allow retry
                if show_empty_state:
                    self._update_empty_state(False)
                return False
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error loading artists from DB: {e}")
            if show_empty_state:
                self._update_empty_state(False)
            return False
    def showEvent(self, event):
        """Load artists on first show, retry if previously empty."""
        super().showEvent(event)
        if not self._artists_loaded and not self._load_attempted:
            # First show: load but don't show empty label yet
            self._load_attempted = True
            self.load_artists_from_db(show_empty_state=False)  # Don't show on first attempt
        elif not self._artists_loaded and self._load_attempted:
            # Retry load if previously failed - now show empty state if still no data
            self._update_empty_state(False)  # Hide before retry
            result = self.load_artists_from_db(show_empty_state=True)
            if not result and not self._all_artists:
                self._update_empty_state(False)
    
    def _load_my_genres(self):
        """Load genres from cache and populate checkboxes."""
        if not self._my_tastes_group:
            logger.warning("_my_tastes_group not initialized")
            return
        
        try:
            from musichouse import config
            from musichouse.leaderboard_cache import LeaderboardCache
            
            cache = LeaderboardCache(config.get_config_dir())
            all_artists = cache.get_all_artists()  # (artist, count) tuples
            all_genres = cache.get_all_artist_genres()
            cache.close()
            
            # Build genre -> artists mapping
            genre_artists: dict[str, set[str]] = {}
            uncategorized = []
            
            for artist, count in all_artists:
                if artist in all_genres:
                    for genre in all_genres[artist]:
                        genre_artists.setdefault(genre, set()).add(artist)
                else:
                    uncategorized.append((artist, count))
            
            # Sort genres by artist count (desc), then alphabetically
            sorted_genres = sorted(
                genre_artists.items(),
                key=lambda x: (-len(x[1]), x[0])
            )
            
            # Update checkboxes. NOTE: QLayout implements __len__ (count), so
            # an empty layout is FALSY - guard with `is not None`, never truthiness.
            if self._genre_checkboxes_layout is not None:
                # Clear existing widgets (keep the layout itself)
                for i in range(self._genre_checkboxes_layout.count() - 1, -1, -1):
                    widget = self._genre_checkboxes_layout.itemAt(i).widget()
                    if widget:
                        widget.deleteLater()
                
                # Clear selected genres and update find-similar button state
                self._selected_genres.clear()
                if self._find_similar_from_genres_button:
                    self._find_similar_from_genres_button.setEnabled(False)
                
                # Add new checkboxes
                for genre, artists in sorted_genres:
                    checkbox = QCheckBox(self.tr("{0} ({1})").format(genre, len(artists)))
                    checkbox.toggled.connect(self._on_genre_toggled)
                    self._genre_checkboxes_layout.addWidget(checkbox)
                
                # Add spacer at bottom
                spacer = QWidget()
                spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                self._genre_checkboxes_layout.addWidget(spacer)
            
            # Update status label
            num_genres = len(sorted_genres)
            num_artists = sum(len(artists) for _, artists in sorted_genres)
            uncategorized_count = len(uncategorized)
            status_text = self.tr("{0} genres · {1} artists ({2} without a genre)").format(num_genres, num_artists, uncategorized_count)
            if self._load_genres_status:
                self._load_genres_status.setText(status_text)
            
            # Update categorize button
            if self._categorize_missing_button:
                self._categorize_missing_button.setEnabled(uncategorized_count > 0)
                self._categorize_missing_button.setToolTip(
                    self.tr("Categorize uncategorized artists with AI. One batched call. Results saved locally.")
                )
            
            # Store uncategorized artists for later use
            self._uncategorized_artists = uncategorized
            
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error loading genres: {e}")
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("Error: {0}").format(e))
            if self._categorize_missing_button:
                self._categorize_missing_button.setEnabled(False)
    
    def _on_genre_toggled(self, checked: bool):
        """Handle checkbox toggle."""
        checkbox = self.sender()
        if not checkbox:
            return
        
        # Extract genre name (remove count in parentheses)
        genre_text = checkbox.text().rsplit(" (", 1)[0]
        
        if checked:
            self._selected_genres.add(genre_text)
        else:
            self._selected_genres.discard(genre_text)
        
        # Update find similar button
        if self._find_similar_from_genres_button:
            self._find_similar_from_genres_button.setEnabled(len(self._selected_genres) > 0)
    
    def _ai_run_active(self) -> bool:
        """True while any AI worker thread is running.

        Workers must stay referenced on self for their whole life: a QThread
        garbage-collected mid-run aborts the process ("QThread: Destroyed
        while thread is still running").
        """
        worker = getattr(self, "_worker", None)
        return worker is not None and worker.isRunning()

    def _categorize_missing_with_ai(self):
        """Categorize uncategorized artists with AI."""
        if not self._my_tastes_group:
            logger.warning("_my_tastes_group not initialized")
            return
        
        if not self._uncategorized_artists:
            logger.warning("No uncategorized artists to categorize")
            return
        
        if self._ai_run_active():
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("A request is already in progress. Cancel it first."))
            return
        
        # The run is chunked (40 artists per API call): make the cost visible
        # up front instead of surprising the user with a long silent batch
        artist_count = len(self._uncategorized_artists)
        estimated_calls = (artist_count + 39) // 40
        reply = QMessageBox.question(
            self,
            self.tr("Categorize with AI"),
            self.tr("Categorize {0} artists with the AI? About {1} API calls will be made. Results are saved locally and reused.").format(artist_count, estimated_calls),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        
        # Disable buttons during processing
        if self._load_genres_button:
            self._load_genres_button.setEnabled(False)
        if self._categorize_missing_button:
            self._categorize_missing_button.setEnabled(False)
        if self._find_similar_from_genres_button:
            self._find_similar_from_genres_button.setEnabled(False)
        
        try:
            from musichouse import config
            from musichouse.leaderboard_cache import LeaderboardCache
            
            self._categorize_cache = LeaderboardCache(config.get_config_dir())
            ai_client = self._get_ai_client()
            
            uncategorized_artists = [artist for artist, _ in self._uncategorized_artists]
            
            # Keep the worker referenced on self: a local variable would let
            # Python garbage-collect the QThread mid-run and abort the process
            self._worker = CategorizeWorker(
                uncategorized_artists,
                ai_client,
                self._categorize_cache
            )
            
            wire_worker(
                self._worker,
                on_progress=self._on_categorize_progress,
                on_error=self._on_categorize_error,
                extra={"categorization_finished": self._on_categorization_finished}
            )
            self._worker.start()
            
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error starting categorization: {e}")
            self._restore_ui_after_categorization()
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("Error: {0}").format(e))
    
    def _on_categorize_progress(self, message: str):
        """Handle categorization progress."""
        if self._load_genres_status:
            self._load_genres_status.setText(message)
    
    def _on_categorize_error(self, error_msg: str):
        """Handle categorization error."""
        logger.error(f"Categorization error: {error_msg}")
        self._close_categorize_cache()
        self._restore_ui_after_categorization()
        if self._load_genres_status:
            self._load_genres_status.setText(self.tr("Categorization failed: {0}").format(error_msg))
    
    def _on_categorization_finished(self, result: dict[str, list[str]]):
        """Handle categorization completion."""
        logger.info(f"Categorization finished: {len(result)} artists categorized")
        self._close_categorize_cache()
        self._restore_ui_after_categorization()
        
        # Reload genres to show newly categorized artists
        self._load_my_genres()
    
    def _close_categorize_cache(self):
        """Close the categorize cache if open."""
        if hasattr(self, '_categorize_cache') and self._categorize_cache:
            try:
                self._categorize_cache.close()
            except Exception as e:  # noqa: BLE001 - cleanup best effort
                logger.debug(f"Error closing categorize cache: {e}")
            self._categorize_cache = None
    
    def _restore_ui_after_categorization(self):
        """Restore UI state after categorization."""
        if self._load_genres_button:
            self._load_genres_button.setEnabled(True)
        if self._categorize_missing_button:
            self._categorize_missing_button.setEnabled(bool(self._uncategorized_artists))
        if self._find_similar_from_genres_button:
            self._find_similar_from_genres_button.setEnabled(len(self._selected_genres) > 0)
    
    def _find_similar_from_my_genres(self):
        """Find similar artists from selected genres."""
        if not self._my_tastes_group:
            logger.warning("_my_tastes_group not initialized")
            return
        
        if not self._selected_genres:
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("Please select at least one genre."))
            return

        if self._ai_run_active():
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("A request is already in progress. Cancel it first."))
            return
        
        # Disable the genre buttons while the search runs; restored when the
        # run finishes (_on_suggest_finished) and on the early-return and
        # exception paths below
        if self._load_genres_button:
            self._load_genres_button.setEnabled(False)
        if self._categorize_missing_button:
            self._categorize_missing_button.setEnabled(False)
        if self._find_similar_from_genres_button:
            self._find_similar_from_genres_button.setEnabled(False)
        self._set_loading_state(True)
        self._suggestions_display.clear()
        
        try:
            from musichouse import config
            from musichouse.leaderboard_cache import LeaderboardCache
            
            cache = LeaderboardCache(config.get_config_dir())
            all_artists_with_counts = cache.get_all_artists()  # (artist, count)
            all_genres = cache.get_all_artist_genres()
            cache.close()
            
            # Build genre -> artists mapping
            genre_artists: dict[str, list[tuple[str, int]]] = {}
            for artist, count in all_artists_with_counts:
                if artist in all_genres:
                    for genre in all_genres[artist]:
                        genre_artists.setdefault(genre, []).append((artist, count))
            
            # For each selected genre, get top 10 artists by count
            seeds: list[tuple[str, int]] = []  # (artist, count)
            for genre in self._selected_genres:
                if genre in genre_artists:
                    sorted_artists = sorted(genre_artists[genre], key=lambda x: (-x[1], x[0]))
                    seeds.extend(sorted_artists[:10])
            
            # Global cap: top 30 by count (alphabetical tie-break)
            seeds.sort(key=lambda x: (-x[1], x[0]))
            seeds = seeds[:30]
            
            # Truncation notice if needed
            total_needed = sum(len(genre_artists.get(g, [])) for g in self._selected_genres)
            if total_needed > 30 and len(seeds) < total_needed and self._load_genres_status:
                self._load_genres_status.setText(
                    self.tr("Using top {0} of {1} artists from selected genres").format(len(seeds), total_needed)
                )
            
            if not seeds:
                if self._load_genres_status:
                    self._load_genres_status.setText(self.tr("No artists found in selected genres."))
                self._restore_ui_after_categorization()
                self._set_loading_state(False)
                return
            
            # Extract unique artist names for seeds
            unique_seeds = list(dict.fromkeys(s[0] for s in seeds))  # preserve order, remove duplicates
            
            # Use genres_map from bulk cache data
            genres_map = {s: all_genres.get(s) for s in unique_seeds}
            
            # Use existing guidance input
            prompt = self._custom_prompt_input.text().strip()
            
            # Genre runs are prompt-specific (the guidance line applies), so
            # they share the custom-list flow's T45 semantics: read the
            # suggestion cache for filtering, never write results to it.
            self._custom_run = True
            self._current_suggestions = {}
            self._suggestion_cache = LeaderboardCache(config.get_config_dir())

            # Create worker
            self._worker = SuggestWorker(
                unique_seeds,
                self._get_ai_client(),
                genres_map=genres_map,
                extra_context=prompt or None
            )
            
            wire_worker(
                self._worker,
                on_progress=self._on_suggest_progress,
                on_error=self._on_suggest_error,
                extra={"finished": self._on_suggest_finished}
            )
            self._worker.seed_result.connect(self._on_suggest_seed_result)
            self._worker.start()
            
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error finding similar from genres: {e}")
            if hasattr(self, '_suggestion_cache'):
                self._suggestion_cache.close()
            self._restore_ui_after_categorization()
            self._set_loading_state(False)
            if self._load_genres_status:
                self._load_genres_status.setText(self.tr("Error: {0}").format(e))

    def _get_all_indexed_artists(self) -> list[str]:
        """Get distinct artist names from the cache.
        
        Returns:
            List of unique artist strings (excluding None/empty).
        """
        try:
            from musichouse import config
            from musichouse.leaderboard_cache import LeaderboardCache
            
            cache = LeaderboardCache(config.get_config_dir())
            indexed = cache.get_all_indexed_artists()
            cache.close()
            return indexed
        except Exception:  # noqa: BLE001
            return []
    
    def _get_similar_artists(self):
        """Get similar artists for selected artist using background worker."""
        artist = self._artist_combo.currentText()

        if artist == "Select an artist...":
            self._suggestions_display.setText(
                "Please select an artist first."
            )
            return

        if self._ai_run_active():
            self._suggestions_display.setText(self.tr("A request is already in progress. Cancel it first."))
            return

        logger.info(f"Getting suggestions for: {artist}")

        # Show loading state
        self._set_loading_state(True)

        # Create and configure worker
        self._worker = AIWorker(artist, self._get_ai_client())
        wire_worker(self._worker, on_progress=self._on_worker_progress, on_error=self._on_worker_error, extra={"finished": self._on_worker_finished})
        self._worker.start()

    def _set_loading_state(self, loading: bool):
        """Set UI loading state."""
        self._get_suggestions_button.setEnabled(not loading)
        self._cancel_button.setEnabled(loading)
        self._search_input.setEnabled(not loading)
        self._artist_combo.setEnabled(not loading)
        
        if loading:
            self._suggestions_display.setText(self.tr("Loading..."))
            self._genre_label.setText(self.tr("Genres: Loading..."))

    def _on_worker_progress(self, message: str):
        """Handle progress update from worker."""
        logger.info(f"Worker progress: {message}")
        # Update suggestions display with progress
        current = self._suggestions_display.toPlainText()
        if current == "Loading...":
            self._suggestions_display.setText(message)
        else:
            self._suggestions_display.append(message)

    def _on_worker_finished(self, result: str):
        """Handle worker completion."""
        logger.info("Worker completed successfully")
        self._set_loading_state(False)
        
        # Parse result to separate suggestions and genres
        lines = result.split("\n\n")
        if len(lines) >= 2:
            suggestions = lines[0]
            genres_line = lines[1]  # e.g., "Genres: Rock, Pop"
            
            self._suggestions_display.setText(suggestions)
            if genres_line.startswith("Genres: "):
                genres = genres_line[8:]  # Remove "Genres: " prefix
                self._genre_label.setText(f"Genres: {genres}")
        else:
            self._suggestions_display.setText(result)

    def _on_worker_error(self, error_msg: str):
        """Handle worker error."""
        # Map error messages to user-friendly messages
        if "API key not configured" in error_msg or "APIKeyError" in error_msg:
            user_msg = "API key not set. Open Settings to configure."
        elif "timed out" in error_msg.lower() or "APITimeoutError" in error_msg:
            user_msg = "Request timed out. Try again."
        elif "cannot connect" in error_msg.lower() or "Network error" in error_msg or "APIConnectionError" in error_msg:
            user_msg = "Cannot connect to API. Check your endpoint."
        elif "Failed to parse" in error_msg or "APIParseError" in error_msg:
            user_msg = "Invalid response from AI service. Try again."
        else:
            user_msg = f"Error: {error_msg}"
        
        logger.error(f"Worker error: {error_msg}")
        self._set_loading_state(False)
        self._suggestions_display.setText(self.tr(user_msg))
        self._genre_label.setText("Genres: Error")
    def _suggest_artists_flow(self):
        """Flow for suggesting artists based on multiple seed artists."""
        if self._ai_run_active():
            self._suggestions_display.setText(self.tr("A request is already in progress. Cancel it first."))
            return
        if not self._artists_loaded and not self.load_artists_from_db():
            self._suggestions_display.setText(self.tr("No artists available in library to use as seeds."))
            return

        # 1. Artist Selection Dialog
        from musichouse import config
        from musichouse.leaderboard_cache import LeaderboardCache
        
        cache = LeaderboardCache(config.get_config_dir())
        artists_with_counts = cache.get_all_artists()
        cache.close()
        
        dialog = ArtistSelectDialog(artists_with_counts, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
            
        seeds = dialog.get_selected_artists()
        if not seeds:
            return

        # 2. Handle caching and worker
        self._set_loading_state(True)
        self._suggestions_display.clear()
        
        # Track results: { seed: [ {artist, reason}, ... ] }
        self._current_suggestions: dict[str, list[dict]] = {}
        self._remaining_seeds = list(seeds)
        
        # We use a separate cache instance for the actual suggestions loop
        self._suggestion_cache = LeaderboardCache(config.get_config_dir())
        
        # Start the processing loop
        self._process_next_seed()

    def _on_custom_suggest_clicked(self):
        """T45: search from a free list of artists plus optional guidance."""
        seeds = parse_artist_input(self._custom_artists_input.toPlainText())
        if not seeds:
            self._suggestions_display.setText(
                self.tr("Enter at least one artist in the custom list.")
            )
            return

        if self._ai_run_active():
            self._suggestions_display.setText(self.tr("A request is already in progress. Cancel it first."))
            return

        self._custom_run = True
        self._current_suggestions = {}
        self._set_loading_state(True)

        from musichouse import config
        from musichouse.leaderboard_cache import LeaderboardCache

        # Cache instance for genre lookup and indexed-artist filtering;
        # custom runs read it but never write suggestion results (T45)
        self._suggestion_cache = LeaderboardCache(config.get_config_dir())

        genres_map = {
            s: genres for s, genres in (
                (s, self._suggestion_cache.get_artist_genres(s))
                for s in seeds
            ) if genres is not None
        }
        prompt = self._custom_prompt_input.text().strip()
        self._worker = SuggestWorker(
            seeds, self._get_ai_client(), genres_map=genres_map,
            extra_context=prompt or None,
        )
        wire_worker(self._worker, on_progress=self._on_suggest_progress, on_error=self._on_suggest_error, extra={"finished": self._on_suggest_finished})
        self._worker.seed_result.connect(self._on_suggest_seed_result)
        self._worker.start()

    def _process_next_seed(self):
        """Process seeds one by one: check cache, then worker."""
        if not self._remaining_seeds:
            self._finalize_suggestions()
            return
            
        seed = self._remaining_seeds.pop(0)
        
        # Check cache first
        cached = self._suggestion_cache.get_similar_artists(seed)
        if cached:
            logger.info(f"Cache hit for seed: {seed}")
            self._handle_seed_result(seed, cached)
            # Immediately process next
            self._process_next_seed()
        else:
            logger.info(f"Cache miss for seed: {seed}. Starting worker...")
            # Use SuggestWorker for all remaining non-cached seeds
            non_cached_seeds = [seed] + self._remaining_seeds
            self._remaining_seeds = []  # Worker will handle the rest
            
            # Build genres_map for these seeds from the cache
            genres_map = {
                s: genres for s, genres in (
                    (s, self._suggestion_cache.get_artist_genres(s)) 
                    for s in non_cached_seeds
                ) if genres is not None
            }
            
            self._worker = SuggestWorker(non_cached_seeds, self._get_ai_client(), genres_map=genres_map)
            wire_worker(self._worker, on_progress=self._on_suggest_progress, on_error=self._on_suggest_error, extra={"finished": self._on_suggest_finished})
            self._worker.seed_result.connect(self._on_suggest_seed_result)
            self._worker.start()

    def _on_suggest_progress(self, message: str):
        self._suggestions_display.append(f"Processing: {message}...")

    def _on_suggest_seed_result(self, seed: str, results: list[dict]):
        # results is list of {"artist": str, "reason": str}
        self._handle_seed_result(seed, results)

    def _handle_seed_result(self, seed: str, results: list[dict]):
        # Filter out artists already in library and the seeds themselves
        
        # Get current indexed artists to filter - reuse self._suggestion_cache
        indexed_artists = self._suggestion_cache.get_all_indexed_artists()
        
        filtered = [
            r for r in results 
            if r["artist"] not in indexed_artists and r["artist"] != seed
        ]
        
        if filtered:
            self._current_suggestions[seed] = filtered
            # Save raw suggestions to cache - except custom-prompt runs, whose
            # results are prompt-specific and must not poison the standard cache
            if not getattr(self, "_custom_run", False):
                self._suggestion_cache.save_similar_artists(seed, filtered)
        
    def _on_suggest_finished(self):
        self._restore_ui_after_categorization()
        self._finalize_suggestions()

    def _finalize_suggestions(self):
        self._custom_run = False
        self._set_loading_state(False)
        if not self._current_suggestions:
            self._suggestions_display.setText(self.tr("No new suggestions — all similar artists are already in your library."))
            return
            
        # Display grouped results
        output = []
        for seed, results in self._current_suggestions.items():
            output.append(f"Because you listen to {seed}:")
            for r in results:
                output.append(f"  • {r['artist']}: {r['reason']}")
            output.append("") # Spacer
            
        self._suggestions_display.setText("\n".join(output))
        
        if hasattr(self, '_suggestion_cache'):
            self._suggestion_cache.close()

    def _on_suggest_error(self, seed: str, error_msg: str):
        """Handle error for suggest artists flow."""
        # Reuse existing _on_worker_error logic
        full_error = f"{seed}: {error_msg}"
        self._on_worker_error(full_error)
        if hasattr(self, '_suggestion_cache'):
            self._suggestion_cache.close()
        self._genre_label.setText("Genres: Error")

    def _cancel_request(self):
        """Cancel the current worker request."""
        if self._worker:
            logger.info("Cancelling worker request")
            self._worker.stop()
            self._set_loading_state(False)
            self._suggestions_display.append(self.tr("Request cancelled."))
            if hasattr(self, '_suggestion_cache'):
                self._suggestion_cache.close()
