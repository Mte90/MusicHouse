"""Scan cache repository."""

import json
import os
import sqlite3
import time
from pathlib import Path

from musichouse import log_setup as logging
from musichouse.utils import load_mp3_safely

logger = logging.get_logger(__name__)


class ScanCacheRepository:
    """Repository for scan cache operations."""

    TABLE_NAME = "scan_cache"

    def __init__(self, provider):
        """Initialize with connection provider.

        Args:
            provider: ConnectionProvider instance.
        """
        self._provider = provider

    def update_scan_cache(self, files_info: list) -> None:
        """Update scan cache with file info.

        Args:
            files_info: List of dicts with path, size, mtime, artist, title,
                        needs_fixing, missing_artist, missing_title,
                        suggested_artist, suggested_title, tag_data.
        """
        scan_time = time.time()
        conn = self._provider._get_connection()

        for info in files_info:
            artist = info.get('artist')
            title = info.get('title')
            suggested_artist = info.get('suggested_artist')
            suggested_title = info.get('suggested_title')
            tag_data = info.get('tag_data')

            tag_data_json = None
            if tag_data is not None:
                try:
                    tag_data_json = json.dumps(tag_data)
                except (TypeError, ValueError):
                    pass

            conn.execute(
                """INSERT OR REPLACE INTO scan_cache
                   (path, size, mtime, artist, title, scan_time,
                    needs_fixing, missing_artist, missing_title,
                    suggested_artist, suggested_title, tag_data)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (info['path'], info['size'], info['mtime'],
                 artist if artist is not None else None,
                 title if title is not None else None, scan_time,
                 info.get('needs_fixing', 0), info.get('missing_artist', 0),
                 info.get('missing_title', 0),
                 suggested_artist if suggested_artist is not None else None,
                 suggested_title if suggested_title is not None else None,
                 tag_data_json)
            )
        conn.commit()

    def get_cached_info(self, path: str) -> dict | None:
        """Get cached scan info for a file.

        Args:
            path: File path string.

        Returns:
            Dict with size, mtime, artist, title, tag_data if cached, None otherwise.
        """
        conn = self._provider._get_connection()
        try:
            cursor = conn.execute(
                "SELECT path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title, tag_data FROM scan_cache WHERE path = ?",
                (path,)
            )
        except sqlite3.OperationalError:
            cursor = conn.execute(
                "SELECT path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title FROM scan_cache WHERE path = ?",
                (path,)
            )
        row = cursor.fetchone()
        if row:
            tag_data = None
            if row['tag_data']:
                try:
                    tag_data = json.loads(row['tag_data'])
                except (json.JSONDecodeError, TypeError):
                    pass
            return {
                'path': row['path'],
                'size': row['size'],
                'mtime': row['mtime'],
                'artist': row['artist'],
                'title': row['title'],
                'scan_time': row['scan_time'],
                'needs_fixing': row['needs_fixing'],
                'missing_artist': row['missing_artist'],
                'missing_title': row['missing_title'],
                'tag_data': tag_data
            }
        return None

    def get_fingerprint(self, path: str) -> tuple[bytes | None, float | None]:
        """Get fingerprint and duration for a file from scan_cache.

        Args:
            path: File path string.

        Returns:
            Tuple of (fingerprint, duration) if set, (None, None) otherwise.
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT fingerprint, duration FROM scan_cache WHERE path = ?",
            (path,)
        )
        row = cursor.fetchone()
        if row:
            return (row['fingerprint'], row['duration'])
        return (None, None)

    def get_fingerprinted_paths(self) -> set[str]:
        """Paths of scan_cache rows that already have a fingerprint.

        Lets the fingerprint worker skip already-done files with O(1) set
        membership instead of one SELECT per path (12k+ on a real library).
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT path FROM scan_cache WHERE fingerprint IS NOT NULL"
        )
        return {row[0] for row in cursor.fetchall()}

    def count_fingerprints(self) -> int:
        """Count scan_cache rows that already have a fingerprint.

        Used to show resume progress (files are fingerprinted incrementally
        and committed per file, so a restart continues where it left off).
        """
        conn = self._provider._get_connection()
        cursor = conn.execute(
            "SELECT COUNT(*) FROM scan_cache WHERE fingerprint IS NOT NULL"
        )
        return int(cursor.fetchone()[0])

    def set_fingerprint(self, path: str, fingerprint: bytes, duration: float) -> None:
        """Set fingerprint and duration for a file in scan_cache.

        Args:
            path: File path string.
            fingerprint: Fingerprint bytes.
            duration: Duration in seconds.
        """
        conn = self._provider._get_connection()
        conn.execute(
            """UPDATE scan_cache SET fingerprint = ?, duration = ? WHERE path = ?""",
            (fingerprint, duration, path)
        )
        conn.commit()

    def get_all_scanned_paths(self) -> list[str]:
        """Get all file paths from scan_cache.

        Returns:
            List of file path strings.
        """
        conn = self._provider._get_connection()
        cursor = conn.execute("SELECT path FROM scan_cache")
        return [row['path'] for row in cursor.fetchall()]

    def get_changed_files(self, files: list[Path]) -> tuple[list, int, int, int]:
        """Filter files that have changed since last scan.

        Args:
            files: List of files from MP3Scanner.scan() (already walked).

        Returns:
            Tuple of (changed_files, new_count, modified_count, skipped_count)
        """
        start_time = time.perf_counter()

        if not files:
            return [], 0, 0, 0

        base_dir = files[0].parent
        prefix = f"{base_dir}%"

        conn = self._provider._get_connection()
        cursor = conn.execute("SELECT MAX(mtime) FROM scan_cache WHERE path LIKE ?", (prefix,))
        row = cursor.fetchone()
        cache_max_mtime = row[0] if row and row[0] else 0

        tree_max_mtime = 0
        if cache_max_mtime > 0:
            try:
                for entry in os.scandir(base_dir):
                    if entry.is_file():
                        try:
                            stat = entry.stat()
                            tree_max_mtime = max(tree_max_mtime, stat.st_mtime)
                        except OSError:
                            pass
            except OSError:
                pass

        if cache_max_mtime > 0 and cache_max_mtime >= tree_max_mtime:
            duration = time.perf_counter() - start_time
            logger.debug(f"No-op quick check: cache_max={cache_max_mtime}, tree_max={tree_max_mtime}, skipped in {duration*1000:.1f}ms")
            return [], 0, 0, len(files)

        conn = self._provider._get_connection()
        cursor = conn.execute("SELECT path, mtime, size, needs_fixing FROM scan_cache")
        cached = {Path(row[0]): {'mtime': row[1], 'size': row[2], 'needs_fixing': row[3]} for row in cursor.fetchall()}

        changed_files = []
        new_count = 0
        modified_count = 0
        skipped_count = 0

        for file_path in files:
            path_str = str(file_path)

            try:
                stat = file_path.stat()
                size = stat.st_size
                mtime = stat.st_mtime
            except OSError:
                changed_files.append(file_path)
                new_count += 1
                continue

            cached_info = cached.get(file_path)

            if cached_info is None:
                changed_files.append(file_path)
                new_count += 1
            elif cached_info['size'] != size or cached_info['mtime'] != mtime:
                needs_fixing = self._check_needs_fixing(file_path, self._get_cached_info(path_str))
                if needs_fixing:
                    changed_files.append(file_path)
                    modified_count += 1
                else:
                    skipped_count += 1
            elif cached_info['needs_fixing']:
                changed_files.append(file_path)
                modified_count += 1
            else:
                skipped_count += 1

        duration = time.perf_counter() - start_time
        logger.info(f"get_changed_files: {len(changed_files)} changed in {duration*1000:.1f}ms")
        return changed_files, new_count, modified_count, skipped_count

    def _check_needs_fixing(self, file_path: Path, cached_info: dict | None = None) -> bool:
        """Check if a file needs fixing by verifying ID3 tag correctness.

        Args:
            file_path: Path to the MP3 file.
            cached_info: Optional cached info with tag_data to avoid reload.

        Returns:
            True if file is missing required tags (artist or title),
            or if file cannot be read (corrupted/invalid MP3).
            False if file has valid tags (artist and title are set).
        """
        if cached_info and cached_info.get('tag_data'):
            tag_data = cached_info['tag_data']
            existing_artist = tag_data.get('artist', '') or ''
            existing_title = tag_data.get('title', '') or ''
            return not existing_artist or not existing_title

        try:
            audiofile = load_mp3_safely(file_path)
            if audiofile is None or audiofile.tag is None:
                return True

            existing_artist = getattr(audiofile.tag, 'artist', None) or ''
            existing_title = getattr(audiofile.tag, 'title', None) or ''

            return not existing_artist or not existing_title
        except Exception:  # noqa: BLE001
            return True

    def _get_cached_info(self, path: str) -> dict | None:
        """Internal helper to get cached info with JSON parsed.

        Used by _check_needs_fixing to avoid double JSON parsing.
        """
        conn = self._provider._get_connection()
        try:
            cursor = conn.execute(
                "SELECT path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title, tag_data FROM scan_cache WHERE path = ?",
                (path,)
            )
        except sqlite3.OperationalError:
            cursor = conn.execute(
                "SELECT path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title FROM scan_cache WHERE path = ?",
                (path,)
            )
        row = cursor.fetchone()
        if row:
            info = {
                'path': row['path'],
                'size': row['size'],
                'mtime': row['mtime'],
                'artist': row['artist'],
                'title': row['title'],
                'scan_time': row['scan_time'],
                'needs_fixing': row['needs_fixing'],
                'missing_artist': row['missing_artist'],
                'missing_title': row['missing_title'],
            }
            # Parse tag_data JSON if present
            if row['tag_data']:
                try:
                    info['tag_data'] = json.loads(row['tag_data'])
                except (json.JSONDecodeError, TypeError):
                    info['tag_data'] = None
            else:
                info['tag_data'] = None
            return info
        return None
