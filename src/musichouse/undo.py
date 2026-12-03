"""Undo journal for tag writes — append-only JSONL recovery log.

Records old tag values before every write in write_tags(). Provides CLI
undo list/restore. Journal grows unbounded; prune is a future feature.

Journal design:
- Location: get_config_dir() / "tag_undo.jsonl"
- Format: one JSON object per line with ts, path, old_artist, old_title, new_artist, new_title
- Crash-safe: append mode + flush; write failure is logged and doesn't block tag write
- Ordering: journal FIRST (before write), so a crash leaves a recoverable record
- Restore: rewrites old tags via eyed3 directly
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from musichouse.config import get_config_dir

logger = logging.getLogger(__name__)


def _default_journal_path() -> Path:
    """Get the default journal path."""
    return get_config_dir() / "tag_undo.jsonl"


def record_undo(
    path: str,
    old_artist: str,
    old_title: str,
    new_artist: str,
    new_title: str,
    journal_path: Path | None = None,
) -> bool:
    """Record an undo entry before a tag write.
    
    Args:
        path: File path as string.
        old_artist: Artist before write.
        old_title: Title before write.
        new_artist: Artist after write (what will be written).
        new_title: Title after write (what will be written).
        journal_path: Override default journal location.
        
    Returns:
        True if journal write succeeded, False otherwise.
        
    Note:
        Called BEFORE the actual tag write. This ordering ensures that if
        a crash occurs between journal write and tag write, we still have
        a record. If the tag write fails, restore will simply rewrite the
        same old values (a no-op), so spurious entries are harmless.
    """
    if journal_path is None:
        journal_path = _default_journal_path()
    
    try:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "path": path,
            "old_artist": old_artist,
            "old_title": old_title,
            "new_artist": new_artist,
            "new_title": new_title,
        }
        
        # Append mode, one JSON line, flush for crash safety
        with open(journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
        
        return True
    except OSError as e:
        logger.warning(f"Failed to write undo journal for {path}: {e}")
        return False


def list_entries(
    journal_path: Path | None = None,
    path: str | None = None,
    limit: int | None = None,
) -> list[dict]:
    """List undo entries, newest last.
    
    Args:
        journal_path: Override default journal location.
        path: Filter to entries for this file path.
        limit: Max entries to return (None = all).
        
    Returns:
        List of entry dicts, newest last. Each entry has:
        ts, path, old_artist, old_title, new_artist, new_title.
    """
    if journal_path is None:
        journal_path = _default_journal_path()
    
    if not journal_path.exists():
        return []
    
    entries = []
    try:
        with open(journal_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    # Filter by path if requested
                    if path is not None and entry.get("path") != path:
                        continue
                    entries.append(entry)
                except json.JSONDecodeError:
                    # Skip malformed lines
                    logger.warning(f"Skipping malformed journal entry: {line[:50]}...")
                    continue
    except OSError as e:
        logger.error(f"Failed to read journal {journal_path}: {e}")
        return []
    
    # Apply limit (most recent first, i.e., last N entries)
    if limit is not None and len(entries) > limit:
        entries = entries[-limit:]
    
    return entries


def restore_entry(entry: dict, journal_path: Path | None = None) -> bool:
    """Restore an entry's old tags via eyed3.
    
    Args:
        entry: Entry dict from list_entries() with path, old_artist, old_title.
        journal_path: Override default journal location (not used for restore,
                     but kept for API consistency).
                     
    Returns:
        True if restore succeeded, False otherwise.
        
    Note:
        Rewrites the old artist/title directly using eyed3. If the file
        no longer exists or tags cannot be written, returns False and
        logs an error.
    """
    from eyed3 import load as load_eyed3

    
    file_path = Path(entry["path"])
    old_artist = entry["old_artist"]
    old_title = entry["old_title"]
    
    if not file_path.exists():
        logger.error(f"Cannot restore: file not found {file_path}")
        return False
    
    try:
        audiofile = load_eyed3(str(file_path))
        if audiofile is None:
            logger.error(f"Cannot restore: failed to load {file_path}")
            return False
        
        if audiofile.tag is None:
            audiofile.initTag()
        
        # Rewrite old values
        audiofile.tag.artist = old_artist
        audiofile.tag.title = old_title
        
        try:
            audiofile.tag.save()
            logger.info(f"Restored old tags for {file_path}")
            return True
        except (PermissionError, OSError) as e:
            logger.error(f"Failed to write tags for {file_path} during restore: {e}")
            return False
            
    except OSError as e:
        logger.error(f"Unexpected error restoring {file_path}: {e}")
        return False


def prune(keep_last: int = 10000, journal_path: Path | None = None) -> int:
    """Prune journal to keep only the last N entries.
    
    Future feature — not currently called.
    
    Args:
        keep_last: Number of most recent entries to keep.
        journal_path: Override default journal location.
        
    Returns:
        Number of entries removed.
    """
    if journal_path is None:
        journal_path = _default_journal_path()
    
    if not journal_path.exists():
        return 0
    
    entries = []
    try:
        with open(journal_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    # Keep malformed lines as-is (will be skipped on read)
                    entries.append(None)
    except OSError as e:
        logger.error(f"Failed to read journal for prune: {e}")
        return 0
    
    # Count removed entries
    removed = max(0, len(entries) - keep_last)
    
    if removed > 0:
        # Keep only the last keep_last entries
        kept = entries[-keep_last:]
        try:
            with open(journal_path, "w", encoding="utf-8") as f:
                for entry in kept:
                    if entry is not None:
                        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                    else:
                        # Write malformed lines as empty (they'll be skipped)
                        pass
            logger.info(f"Pruned {removed} entries from journal")
        except OSError as e:
            logger.error(f"Failed to write pruned journal: {e}")
            return 0
    
    return removed
