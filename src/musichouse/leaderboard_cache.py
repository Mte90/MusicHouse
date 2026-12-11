"""SQLite cache for leaderboard data - façade pattern."""

import json
import os
import sqlite3
import time
from pathlib import Path

from musichouse.repositories import (
    ArtistLeaderboardRepository,
    ConnectionProvider,
    ScanCacheRepository,
    SuggestionsRepository,
)


class LeaderboardCache:
    """Facade that delegates to repository classes.

    This maintains the original public API for compatibility with existing
    code that imports from musichouse.leaderboard_cache.
    """

    def __init__(self, cache_path: Path | None = None):
        """Initialize the leaderboard cache.

        Args:
            cache_path: Path to SQLite database file or directory.
        """
        self._provider = ConnectionProvider(cache_path)

        self._artist_repo = ArtistLeaderboardRepository(self._provider)
        self._scan_repo = ScanCacheRepository(self._provider)
        self._suggestions_repo = SuggestionsRepository(self._provider)

        # Backward compatibility: expose attributes for tests
        self._local = self._provider._local_thread
        self._conns = self._provider._conns
        self.cache_path = self._provider.cache_path

        # Expose modules for monkeypatching (test compatibility)
        self.time = time
        self.os = os
        self.json = json
        self.Path = Path

    def _check_needs_fixing(self, file_path: Path, cached_info: dict | None = None) -> bool:
        """Check if a file needs fixing (backward compatibility passthrough)."""
        return self._scan_repo._check_needs_fixing(file_path, cached_info)

    # ==================== Artist Leaderboard ====================

    def update_artists(self, artist_counts: dict) -> None:
        """Update artist counts in database using bulk insert.

        Args:
            artist_counts: Dict mapping artist name to count.
        """
        self._artist_repo.update_artists(artist_counts)

    def get_top_artists(self, limit: int = 10) -> list[tuple[str, int]]:
        """Get top N artists by count."""
        return self._artist_repo.get_top_artists(limit)

    def get_all_artists(self) -> list[tuple[str, int]]:
        """Get all artists sorted by count."""
        return self._artist_repo.get_all_artists()

    # ==================== Scan Cache ====================

    def update_scan_cache(self, files_info: list) -> None:
        """Update scan cache with file info.

        Args:
            files_info: List of dicts with path, size, mtime, artist, title,
                        needs_fixing, missing_artist, missing_title,
                        suggested_artist, suggested_title, tag_data.
        """
        self._scan_repo.update_scan_cache(files_info)

    def get_cached_info(self, path: str) -> dict | None:
        """Get cached scan info for a file.

        Args:
            path: File path string.

        Returns:
            Dict with size, mtime, artist, title, tag_data if cached, None otherwise.
        """
        return self._scan_repo.get_cached_info(path)

    def get_fingerprint(self, path: str) -> tuple[bytes | None, float | None]:
        """Get fingerprint and duration for a file from scan_cache.

        Args:
            path: File path string.

        Returns:
            Tuple of (fingerprint, duration) if set, (None, None) otherwise.
        """
        return self._scan_repo.get_fingerprint(path)

    def get_fingerprinted_paths(self) -> set[str]:
        """Paths of scan_cache rows that already have a fingerprint.

        Lets the fingerprint worker skip already-done files with O(1) set
        membership instead of one SELECT per path (12k+ on a real library).
        """
        return self._scan_repo.get_fingerprinted_paths()

    def count_fingerprints(self) -> int:
        """Count scan_cache rows that already have a fingerprint.

        Used to show resume progress (files are fingerprinted incrementally
        and committed per file, so a restart continues where it left off).
        """
        return self._scan_repo.count_fingerprints()

    def set_fingerprint(self, path: str, fingerprint: bytes, duration: float) -> None:
        """Set fingerprint and duration for a file in scan_cache.

        Args:
            path: File path string.
            fingerprint: Fingerprint bytes.
            duration: Duration in seconds.
        """
        self._scan_repo.set_fingerprint(path, fingerprint, duration)

    def get_all_scanned_paths(self) -> list[str]:
        """Get all file paths from scan_cache.

        Returns:
            List of file path strings.
        """
        return self._scan_repo.get_all_scanned_paths()

    def get_changed_files(self, files: list[Path]) -> tuple[list, int, int, int]:
        """Filter files that have changed since last scan.

        Args:
            files: List of files from MP3Scanner.scan() (already walked).

        Returns:
            Tuple of (changed_files, new_count, modified_count, skipped_count)
        """
        return self._scan_repo.get_changed_files(files)

    # ==================== Suggestions / Genre Cache ====================

    def save_similar_artists(self, seed: str, suggestions: list[dict]) -> None:
        """Save similar artists for a seed (replaces all existing).

        Args:
            seed: Seed artist name.
            suggestions: List of dicts with "artist" and "reason" keys.
        """
        self._suggestions_repo.save_similar_artists(seed, suggestions)

    def get_similar_artists(self, seed: str) -> list[dict]:
        """Get cached similar artists for a seed.

        Args:
            seed: Seed artist name.

        Returns:
            List of dicts with "artist" and "reason" keys, or empty list if none cached.
        """
        return self._suggestions_repo.get_similar_artists(seed)

    def set_artist_genres(self, artist_name: str, genres: list[str]) -> None:
        """Cache genres for an artist.

        Args:
            artist_name: Name of the artist.
            genres: List of genre strings.
        """
        self._suggestions_repo.set_artist_genres(artist_name, genres)

    def get_artist_genres(self, artist_name: str) -> list[str] | None:
        """Get cached genres for an artist.

        Args:
            artist_name: Name of the artist.

        Returns:
            List of genres if cached, None otherwise.
        """
        return self._suggestions_repo.get_artist_genres(artist_name)

    def get_all_artist_genres(self) -> dict[str, list[str]]:
        """Get all artist-genre pairs in a single query.

        Returns:
            Dict mapping artist name to list of genres.
            Artists with no genres are simply absent.
        """
        return self._suggestions_repo.get_all_artist_genres()

    # ==================== Shared ====================



    def get_all_indexed_artists(self) -> list[str]:
        """Get distinct artist names from scan_cache.

        Returns:
            List of unique artist strings (excluding None/empty).
        """
        return self._artist_repo.get_all_indexed_artists()

    def clear(self) -> None:
        """Clear all data from cache."""
        self._artist_repo.clear()

    def close(self) -> None:
        """Close all database connections. Idempotent - safe to call multiple times."""
        self._provider.close()

    def _get_connection(self) -> sqlite3.Connection:
        """Get or create thread-local database connection (for test compatibility)."""
        return self._provider._get_connection()

    def __del__(self) -> None:
        """Best-effort cleanup on garbage collection. Never raise from __del__."""
        try:
            self.close()
        except BaseException:  # noqa: BLE001, S110
            pass
