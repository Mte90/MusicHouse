"""Database repository for the Fixer tab.

Owns all scan_cache database operations:
- load_entries_needing_fix: load files needing fixes from scan cache
- reset_scan_cache: delete the scan cache database files
- mark_files_fixed: mark files as fixed in the scan cache
- load_file_entry: load a single file entry from MP3 tags

Keeps SQL and semantics EXACTLY as they were in fixer_tab.py:
- Same queries
- Same T10 (dir, filename) sort
- Same WAL checkpoint PASSIVE in mark_files_fixed (project rule #6162: never on GUI thread)
"""
from pathlib import Path

from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.parser import get_artist_from_folder, parse_filename
from musichouse.utils import load_mp3_safely

from . import log_setup as logging

logger = logging.get_logger(__name__)


def load_entries_needing_fix(config_dir: Path, paths: list[Path] | None = None) -> list[dict]:
    """Load entries from scan_cache that need fixing.

    Args:
        config_dir: Path to the config directory containing the database.
        paths: Optional list of file paths to filter. If None, loads all entries.

    Returns:
        List of entry dicts with keys: path, filename, existing_artist, existing_title,
        suggested_artist, suggested_title, missing_artist, missing_title.
        Sorted by (directory path, filename) per T10.
    """
    cache = LeaderboardCache(config_dir)
    conn = cache._get_connection()

    if paths:
        # Query for specific files that need fixing from the scan results
        file_paths_str = [str(p) for p in paths]
        placeholders = ','.join('?' * len(file_paths_str))
        cursor = conn.execute(
            f"""SELECT path, artist, title,
                   needs_fixing, missing_artist, missing_title,
                   suggested_artist, suggested_title
              FROM scan_cache
             WHERE path IN ({placeholders})
               AND needs_fixing = 1
               AND (missing_artist = 1 OR missing_title = 1)""",
            file_paths_str
        )
    else:
        # Load all entries needing fix on startup
        cursor = conn.execute(
            """SELECT path, artist, title,
                   needs_fixing, missing_artist, missing_title,
                   suggested_artist, suggested_title
              FROM scan_cache
              WHERE needs_fixing = 1 AND (missing_artist = 1 OR missing_title = 1)"""
        )

    entries = []
    for row in cursor.fetchall():
        path = Path(row["path"])
        entry = {
            "path": path,
            "filename": path.name,
            "existing_artist": row["artist"] or "",
            "existing_title": row["title"] or "",
            "suggested_artist": row["suggested_artist"] or "",
            "suggested_title": row["suggested_title"] or "",
            "missing_artist": bool(row["missing_artist"]),
            "missing_title": bool(row["missing_title"]),
        }
        entries.append(entry)

    # T10: Sort by (directory path, filename) for folder-aware ordering
    entries.sort(key=lambda e: (str(e["path"].parent), e["filename"]))

    cache.close()
    return entries


def reset_scan_cache(config_dir: Path) -> tuple[bool, list[Path]]:
    """Delete the scan cache database files.

    Removes the SQLite database plus its WAL and shared-memory sidecar files.

    Args:
        config_dir: Path to the config directory containing the database.

    Returns:
        Tuple of (success, list_of_removed_paths).
        success is True if all deletions succeeded, False otherwise.
    """
    db_path = config_dir / "leaderboard.db"
    sidecars = [
        db_path,
        db_path.with_suffix(".db-wal"),
        db_path.with_suffix(".db-shm"),
    ]

    removed = []
    all_success = True

    for path in sidecars:
        try:
            if path.exists():
                path.unlink()
                removed.append(path)
                logger.info(f"Removed {path}")
        except OSError as e:
            logger.error(f"Failed to remove {path}: {e}")
            all_success = False

    return all_success, removed


def mark_files_fixed(config_dir: Path, fixed_paths: list[Path]) -> None:
    """Update database to mark files as fixed.

    Args:
        config_dir: Path to the config directory containing the database.
        fixed_paths: List of file paths that were successfully fixed.

    Note:
        WAL checkpoint in PASSIVE mode to avoid blocking GUI thread.
        TRUNCATE forces fsync and can freeze UI; PASSIVE checkpoints what's safe
        without blocking. SQLite will checkpoint naturally otherwise.
        (project rule #6162: never on GUI thread)
    """
    try:
        cache = LeaderboardCache(config_dir)
        conn = cache._get_connection()
        for path in fixed_paths:
            conn.execute(
                "UPDATE scan_cache SET needs_fixing = 0, missing_artist = 0, missing_title = 0 WHERE path = ?",
                (str(path),)
            )
        # WAL checkpoint in PASSIVE mode to avoid blocking GUI thread.
        conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
        cache.close()
        logger.info(f"Updated DB for {len(fixed_paths)} fixed files")
    except Exception as e:  # noqa: BLE001
        logger.error(f"Error updating DB after fix: {e}")


def load_file_entry(file_path: Path, artist_counts: dict[str, int]) -> dict | None:
    """Load a single file entry from MP3 tags.

    Args:
        file_path: Path to the MP3 file.
        artist_counts: Dictionary of artist name counts (unused, kept for API compatibility).

    Returns:
        Entry dict with keys: path, filename, existing_artist, existing_title,
        suggested_artist, suggested_title, missing_artist, missing_title.
        Returns None if file cannot be loaded or has no tag.
    """
    audiofile = load_mp3_safely(file_path)

    if audiofile is None or audiofile.tag is None:
        return None

    existing_artist = audiofile.tag.artist or ""
    existing_title = audiofile.tag.title or ""

    # Parse filename for suggested fix (uses folder name if no hyphen)
    suggested_artist, suggested_title = parse_filename(file_path.name, file_path)

    # If suggested artist is a number, use folder name instead
    if suggested_artist.strip().isdigit():
        suggested_artist = get_artist_from_folder(file_path)
    # Determine if file needs fixing
    missing_artist = not existing_artist
    missing_title = not existing_title

    # Store entry with current and suggested values
    return {
        "path": file_path,
        "filename": file_path.name,
        "existing_artist": existing_artist,
        "existing_title": existing_title,
        "suggested_artist": suggested_artist,
        "suggested_title": suggested_title,
        "missing_artist": missing_artist,
        "missing_title": missing_title,
    }
