"""Shared database connection provider with schema migration."""

import sqlite3
import threading
from pathlib import Path

from musichouse import log_setup as logging

logger = logging.get_logger(__name__)


class ConnectionProvider:
    """Provides database connection and handles schema migration."""

    DB_SCHEMA = """
    CREATE TABLE IF NOT EXISTS schema_version (version INTEGER);

    CREATE TABLE IF NOT EXISTS artists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        count INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS similar_artists (
        artist_name TEXT PRIMARY KEY,
        similar_json TEXT NOT NULL,
        last_updated INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS scan_cache (
        path TEXT PRIMARY KEY,
        size INTEGER NOT NULL,
        mtime REAL NOT NULL,
        artist TEXT,
        title TEXT,
        scan_time REAL NOT NULL,
        needs_fixing INTEGER DEFAULT 0,
        missing_artist INTEGER DEFAULT 0,
        missing_title INTEGER DEFAULT 0,
        suggested_artist TEXT,
        suggested_title TEXT,
        tag_data TEXT,
        fingerprint BLOB,
        duration REAL
    );

    CREATE INDEX IF NOT EXISTS idx_artists_count ON artists(count DESC);
    CREATE INDEX IF NOT EXISTS idx_scan_cache_mtime ON scan_cache(mtime);

    CREATE TABLE IF NOT EXISTS artist_genres (
        artist_name TEXT PRIMARY KEY,
        genres_json TEXT NOT NULL,
        last_updated INTEGER NOT NULL
    );
    """

    def __init__(self, cache_path: Path | None = None):
        """Initialize the connection provider.

        Args:
            cache_path: Path to SQLite database file or directory.
        """
        from musichouse import config

        if cache_path is None:
            cache_path = config.get_config_dir() / "leaderboard.db"
        else:
            cache_path = Path(cache_path) if isinstance(cache_path, str) else cache_path
            if cache_path.is_dir():
                cache_path = cache_path / "leaderboard.db"

        self.cache_path = cache_path
        self._conns: list[sqlite3.Connection] = []
        self._local_thread = threading.local()

        self._ensure_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Get or create thread-local database connection."""
        import sqlite3

        if not hasattr(self._local_thread, 'conn') or self._local_thread.conn is None:
            self._local_thread.conn = sqlite3.connect(
                self.cache_path,
                timeout=5.0,
                check_same_thread=False,
                isolation_level=None,
            )
            self._local_thread.conn.row_factory = sqlite3.Row

            self._conns.append(self._local_thread.conn)

            self._local_thread.conn.execute("PRAGMA journal_mode=WAL;")
            self._local_thread.conn.execute("PRAGMA busy_timeout=5000;")
            self._local_thread.conn.execute("PRAGMA synchronous=NORMAL;")
            self._local_thread.conn.execute("PRAGMA cache_size=-20000;")
            self._local_thread.conn.execute("PRAGMA temp_store=MEMORY;")

        return self._local_thread.conn

    def _ensure_db(self) -> None:
        """Ensure database and tables exist, migrating old schemas."""
        conn = self._get_connection()
        conn.executescript(self.DB_SCHEMA)

        cursor = conn.execute("SELECT version FROM schema_version LIMIT 1")
        row = cursor.fetchone()
        current_version = row[0] if row else 0

        # Migration v2: add tag_data column
        if current_version < 2:
            cols = {row['name'] for row in conn.execute("PRAGMA table_info(scan_cache)")}
            if 'tag_data' not in cols:
                conn.execute("ALTER TABLE scan_cache ADD COLUMN tag_data TEXT")
                logger.info("Migrated scan_cache: added tag_data column")
            conn.execute("UPDATE schema_version SET version = 2")
            conn.commit()
            logger.info("Updated schema version to 2")

        # Migration v3: add fingerprint and duration columns, create artist_genres table
        if current_version < 3:
            cols = {row['name'] for row in conn.execute("PRAGMA table_info(scan_cache)")}
        if current_version < 3:
            cols = {row['name'] for row in conn.execute("PRAGMA table_info(scan_cache)")}
            if 'fingerprint' not in cols:
                conn.execute("ALTER TABLE scan_cache ADD COLUMN fingerprint BLOB")
                logger.info("Migrated scan_cache: added fingerprint column")
            if 'duration' not in cols:
                conn.execute("ALTER TABLE scan_cache ADD COLUMN duration REAL")
                logger.info("Migrated scan_cache: added duration column")

            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='artist_genres'"
            )
            if cursor.fetchone() is None:
                conn.execute(
                    """CREATE TABLE artist_genres (
                        artist_name TEXT PRIMARY KEY,
                        genres_json TEXT NOT NULL,
                        last_updated INTEGER NOT NULL
                    )"""
                )
                logger.info("Created artist_genres table")

            conn.execute("UPDATE schema_version SET version = 3")
            conn.commit()
            logger.info("Updated schema version to 3")

        # Initialize schema version if missing (fresh DB)
        if row is None:
            conn.execute("INSERT INTO schema_version (version) VALUES (3)")
            conn.commit()
            logger.info("Created schema_version table, set to version 3")
        if row is None:
            conn.execute("INSERT INTO schema_version (version) VALUES (3)")
            conn.commit()
            logger.info("Created schema_version table, set to version 3")

    def close(self) -> None:
        """Close all database connections. Idempotent - safe to call multiple times."""
        for conn in self._conns:
            try:
                if conn is not None:
                    conn.close()
            except sqlite3.Error:
                pass

        if hasattr(self._local_thread, 'conn') and self._local_thread.conn is not None:
            self._local_thread.conn = None

        self._conns.clear()

    def _local_thread(self):
        """Property to access thread-local storage (for test compatibility)."""
        return self._local_thread

    def __del__(self) -> None:
        """Best-effort cleanup on garbage collection. Never raise from __del__."""
        try:
            self.close()
        except BaseException:  # noqa: BLE001, S110
            pass
