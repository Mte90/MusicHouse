"""Artist leaderboard repository."""


class ArtistLeaderboardRepository:
    """Repository for artist leaderboard operations."""

    ARTISTS_TABLE = "artists"
    SIMILAR_ARTISTS_TABLE = "similar_artists"

    def __init__(self, provider):
        """Initialize with connection provider.

        Args:
            provider: ConnectionProvider instance.
        """
        self._provider = provider

    def update_artists(self, artist_counts: dict) -> None:
        """Update artist counts in database using bulk insert.

        Args:
            artist_counts: Dict mapping artist name to count.
        """
        conn = self._provider._get_connection()
        data = [(artist, count, count) for artist, count in artist_counts.items()]
        conn.executemany(
            """INSERT INTO artists (name, count) 
               VALUES (?, ?) 
               ON CONFLICT(name) DO UPDATE SET count = ?""",
            data
        )
        conn.commit()

    def get_top_artists(self, limit: int = 10) -> list[tuple[str, int]]:
        """Get top N artists by count."""
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT name, count FROM artists ORDER BY count DESC LIMIT ?",
            (limit,)
        )
        return [(row['name'], row['count']) for row in cursor.fetchall()]

    def get_all_artists(self) -> list[tuple[str, int]]:
        """Get all artists sorted by count."""
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT name, count FROM artists ORDER BY count DESC"
        )
        return [(row['name'], row['count']) for row in cursor.fetchall()]

    def clear(self) -> None:
        """Clear all data from cache."""
        conn = self._provider._get_connection()
        conn.execute("DELETE FROM artists")
        conn.execute("DELETE FROM similar_artists")
        conn.execute("DELETE FROM scan_cache")
        conn.commit()

    def get_all_indexed_artists(self) -> list[str]:
        """Get distinct artist names from scan_cache.

        Returns:
            List of unique artist strings (excluding None/empty).
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT DISTINCT artist FROM scan_cache WHERE artist IS NOT NULL AND artist != ''"
        )
        return [row['artist'] for row in cursor.fetchall() if row['artist']]
