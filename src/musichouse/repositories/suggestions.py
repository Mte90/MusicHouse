"""Suggestions/genre cache repository."""

import json
import time


class SuggestionsRepository:
    """Repository for suggestions and genre cache operations."""

    ARTIST_GENRES_TABLE = "artist_genres"

    def __init__(self, provider):
        """Initialize with connection provider.

        Args:
            provider: ConnectionProvider instance.
        """
        self._provider = provider

    def save_similar_artists(self, seed: str, suggestions: list[dict]) -> None:
        """Save similar artists for a seed (replaces all existing).

        Args:
            seed: Seed artist name.
            suggestions: List of dicts with "artist" and "reason" keys.
        """
        conn = self._provider._get_connection()
        conn.execute(
            "DELETE FROM similar_artists WHERE artist_name = ?",
            (seed,)
        )
        conn.execute(
            """INSERT INTO similar_artists (artist_name, similar_json, last_updated)
               VALUES (?, ?, ?)""",
            (seed, json.dumps(suggestions), int(time.time()))
        )
        conn.commit()

    def get_similar_artists(self, seed: str) -> list[dict]:
        """Get cached similar artists for a seed.

        Args:
            seed: Seed artist name.

        Returns:
            List of dicts with "artist" and "reason" keys, or empty list if none cached.
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT similar_json FROM similar_artists WHERE artist_name = ?",
            (seed,)
        )
        row = cursor.fetchone()
        if row and row['similar_json']:
            try:
                return json.loads(row['similar_json'])
            except (json.JSONDecodeError, TypeError):
                return []
        return []

    def set_artist_genres(self, artist_name: str, genres: list[str]) -> None:
        """Cache genres for an artist.

        Args:
            artist_name: Name of the artist.
            genres: List of genre strings.
        """
        conn = self._provider._get_connection()
        conn.execute(
            """INSERT OR REPLACE INTO artist_genres (artist_name, genres_json, last_updated)
               VALUES (?, ?, ?)""",
            (artist_name, json.dumps(genres), int(time.time()))
        )
        conn.commit()

    def get_artist_genres(self, artist_name: str) -> list[str] | None:
        """Get cached genres for an artist.

        Args:
            artist_name: Name of the artist.

        Returns:
            List of genres if cached, None otherwise.
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT genres_json FROM artist_genres WHERE artist_name = ?",
            (artist_name,)
        )
        row = cursor.fetchone()
        if row and row['genres_json']:
            try:
                return json.loads(row['genres_json'])
            except (json.JSONDecodeError, TypeError):
                return None
        return None

    def get_all_artist_genres(self) -> dict[str, list[str]]:
        """Get all artist-genre pairs in a single query.

        Returns:
            Dict mapping artist name to list of genres.
            Artists with no genres are simply absent.
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT artist_name, genres_json FROM artist_genres"
        )
        result: dict[str, list[str]] = {}
        for row in cursor:
            try:
                result[row[0]] = json.loads(row[1])
            except (json.JSONDecodeError, TypeError):
                # Skip corrupted rows
                pass
        return result
