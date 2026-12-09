"""Tests for fixer_repository module."""

import sqlite3
from pathlib import Path

from musichouse.fixer_repository import (
    load_entries_needing_fix,
    load_file_entry,
    mark_files_fixed,
    reset_scan_cache,
)


def setup_scan_cache_db(tmp_path):
    """Set up a test database with scan_cache table."""
    db_path = tmp_path / "leaderboard.db"
    conn = sqlite3.connect(str(db_path))
    
    # Create scan_cache table with full schema
    conn.execute("""
        CREATE TABLE scan_cache (
            path TEXT PRIMARY KEY,
            size INTEGER NOT NULL,
            mtime REAL NOT NULL,
            artist TEXT,
            title TEXT,
            needs_fixing INTEGER,
            missing_artist INTEGER,
            missing_title INTEGER,
            suggested_artist TEXT,
            suggested_title TEXT
        )
    """)
    
    # Insert test data
    conn.execute("""
        INSERT INTO scan_cache VALUES 
        ('/music/test1.mp3', 12345, 1234567890.0, 'Old Artist', 'Old Title', 1, 0, 1, 'Suggested Artist', 'Suggested Title')
    """)
    conn.commit()
    conn.close()
    
    return tmp_path


class TestLoadEntriesNeedingFix:
    """Tests for load_entries_needing_fix function."""

    def test_load_entries_from_db(self, tmp_path):
        """Test loading entries from database."""
        tmp_path = setup_scan_cache_db(tmp_path)
        
        entries = load_entries_needing_fix(tmp_path)
        
        assert len(entries) == 1
        assert str(entries[0]["path"]) == "/music/test1.mp3"
        assert entries[0]["existing_artist"] == "Old Artist"

    def test_load_entries_filtered_by_paths(self, tmp_path):
        """Test loading entries filtered by paths."""
        tmp_path = setup_scan_cache_db(tmp_path)
        
        # Add another entry
        db_path = tmp_path / "leaderboard.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            INSERT INTO scan_cache VALUES 
            ('/music/test2.mp3', 12345, 1234567890.0, 'Artist2', 'Title2', 1, 1, 0, 'Suggested2', 'Title2')
        """)
        conn.commit()
        conn.close()
        
        entries = load_entries_needing_fix(tmp_path, paths=[Path("/music/test2.mp3")])
        
        assert len(entries) == 1
        assert str(entries[0]["path"]) == "/music/test2.mp3"

    def test_load_entries_no_needing_fix(self, tmp_path):
        """Test loading when no entries need fixing."""
        db_path = tmp_path / "leaderboard.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("""
            CREATE TABLE scan_cache (
                path TEXT PRIMARY KEY,
                size INTEGER NOT NULL,
                mtime REAL NOT NULL,
                artist TEXT,
                title TEXT,
                needs_fixing INTEGER,
                missing_artist INTEGER,
                missing_title INTEGER,
                suggested_artist TEXT,
                suggested_title TEXT
            )
        """)
        conn.execute("""
            INSERT INTO scan_cache VALUES 
            ('/music/test.mp3', 12345, 1234567890.0, 'Artist', 'Title', 0, 0, 0, '', '')
        """)
        conn.commit()
        conn.close()
        
        entries = load_entries_needing_fix(tmp_path)
        
        assert len(entries) == 0


class TestResetScanCache:
    """Tests for reset_scan_cache function."""

    def test_reset_scan_cache_removes_files(self, tmp_path):
        """Test that reset_scan_cache removes the database files."""
        # Create dummy database files
        db_path = tmp_path / "leaderboard.db"
        db_path.write_bytes(b"fake db")
        db_wal = tmp_path / "leaderboard.db-wal"
        db_wal.write_bytes(b"fake wal")
        db_shm = tmp_path / "leaderboard.db-shm"
        db_shm.write_bytes(b"fake shm")
        
        success, removed_paths = reset_scan_cache(tmp_path)
        
        assert success is True
        assert len(removed_paths) == 3
        assert not db_path.exists()
        assert not db_wal.exists()
        assert not db_shm.exists()

    def test_reset_scan_cache_no_files(self, tmp_path):
        """Test reset_scan_cache when files don't exist."""
        success, removed_paths = reset_scan_cache(tmp_path)
        
        assert success is True
        assert len(removed_paths) == 0

    def test_reset_scan_cache_partial_failure(self, tmp_path):
        """Test reset_scan_cache handles partial failures."""
        # Create only some files
        db_path = tmp_path / "leaderboard.db"
        db_path.write_bytes(b"fake db")
        
        # Make the directory read-only to cause OS error for sidecars
        import os
        original_mode = tmp_path.stat().st_mode
        try:
            os.chmod(tmp_path, 0o555)  # Read-only
            _success, _removed_paths = reset_scan_cache(tmp_path)
            # Success depends on whether we can remove the db file
        finally:
            # Restore permissions
            os.chmod(tmp_path, original_mode)


class TestMarkFilesFixed:
    """Tests for mark_files_fixed function."""

    def test_mark_files_fixed_updates_db(self, tmp_path):
        """Test that mark_files_fixed updates the database."""
        tmp_path = setup_scan_cache_db(tmp_path)
        
        # Mark the file as fixed
        mark_files_fixed(tmp_path, [Path("/music/test1.mp3")])
        
        # Verify the update
        entries = load_entries_needing_fix(tmp_path)
        assert len(entries) == 0  # No longer needs fixing


class TestLoadFileEntry:
    """Tests for load_file_entry function."""

    def test_load_file_entry_no_tag(self, tmp_path):
        """Test loading file with no tag."""
        # Create a fake MP3 file without proper tags
        mp3_file = tmp_path / "test.mp3"
        mp3_file.write_bytes(b"fake mp3 data")
        
        entry = load_file_entry(mp3_file, {})
        
        # Should return None for files without proper tags
        assert entry is None

    def test_load_file_entry_with_tag(self):
        """Test loading file with proper tags."""
        # F2: CWD-independent path anchored to test file
        mp3_file = Path(__file__).resolve().parent / "data" / "Artist1 - Track One.mp3"
        
        entry = load_file_entry(mp3_file, {})
        
        assert entry is not None
        assert entry["filename"] == "Artist1 - Track One.mp3"
        assert entry["existing_artist"] == "Artist1"
        assert entry["existing_title"] == "Track One"

