"""Unit tests for undo journal module.

Tests for record_undo(), list_entries(), and restore_entry().
Uses real eyed3 and real MP3 files (no mocks for eyed3 paths).
"""

import json

import pytest
from eyed3 import load as load_eyed3

# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def temp_journal(tmp_path):
    """Create a temporary journal file path."""
    return tmp_path / "test_journal.jsonl"


@pytest.fixture
def temp_mp3(tmp_path):
    """Create a minimal valid MP3 file with ID3 tag."""
    mp3_file = tmp_path / "test_song.mp3"
    # Create minimal ID3v2.3 tag
    mp3_file.write_bytes(
        b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 100
    )
    return mp3_file


# ============================================================================
# record_undo() Tests
# ============================================================================

class TestRecordUndo:
    """Tests for record_undo() function."""

    def test_record_creates_journal_entry(self, temp_journal, temp_mp3):
        """Test that record_undo creates a valid JSON entry."""
        from musichouse.undo import record_undo
        
        result = record_undo(
            str(temp_mp3),
            "Old Artist",
            "Old Title",
            "New Artist",
            "New Title",
            journal_path=temp_journal,
        )
        
        assert result is True
        assert temp_journal.exists()
        
        # Verify JSON structure
        with open(temp_journal) as f:
            line = f.readline().strip()
            entry = json.loads(line)
        
        assert entry["path"] == str(temp_mp3)
        assert entry["old_artist"] == "Old Artist"
        assert entry["old_title"] == "Old Title"
        assert entry["new_artist"] == "New Artist"
        assert entry["new_title"] == "New Title"
        assert "ts" in entry

    def test_record_appends_multiple_entries(self, temp_journal, temp_mp3):
        """Test that multiple records append to journal."""
        from musichouse.undo import record_undo
        
        record_undo(str(temp_mp3), "A1", "T1", "A2", "T2", journal_path=temp_journal)
        record_undo(str(temp_mp3), "B1", "T1", "B2", "T2", journal_path=temp_journal)
        
        with open(temp_journal) as f:
            lines = [l.strip() for l in f if l.strip()]
        
        assert len(lines) == 2
        entry1 = json.loads(lines[0])
        entry2 = json.loads(lines[1])
        assert entry1["old_artist"] == "A1"
        assert entry2["old_artist"] == "B1"

    def test_record_handles_unicode(self, temp_journal, temp_mp3):
        """Test that record_undo handles unicode characters."""
        from musichouse.undo import record_undo
        
        result = record_undo(
            str(temp_mp3),
            "Artista Ñoño",
            "Título con acentos",
            "Artista Nuevo",
            "Nuevo Título",
            journal_path=temp_journal,
        )
        
        assert result is True
        
        with open(temp_journal, encoding="utf-8") as f:
            entry = json.loads(f.readline())
        
        assert entry["old_artist"] == "Artista Ñoño"
        assert entry["old_title"] == "Título con acentos"

    def test_record_fails_gracefully_on_invalid_path(self, temp_journal, tmp_path):
        """Test that record_undo returns False on journal write failure."""
        from musichouse.undo import record_undo
        
        # Try to write to a non-existent directory
        bad_journal = tmp_path / "nonexistent" / "journal.jsonl"
        
        result = record_undo(
            str(tmp_path / "file.mp3"),
            "Old", "Old", "New", "New",
            journal_path=bad_journal,
        )
        
        assert result is False


# ============================================================================
# list_entries() Tests
# ============================================================================

class TestListEntries:
    """Tests for list_entries() function."""

    def test_list_returns_empty_when_no_journal(self, temp_journal):
        """Test that list_entries returns empty list when journal doesn't exist."""
        from musichouse.undo import list_entries
        
        entries = list_entries(journal_path=temp_journal)
        assert entries == []

    def test_list_returns_entries_newest_last(self, temp_journal, temp_mp3):
        """Test that entries are ordered with newest last."""
        from musichouse.undo import list_entries, record_undo
        
        record_undo(str(temp_mp3), "A1", "T1", "A2", "T2", journal_path=temp_journal)
        record_undo(str(temp_mp3), "B1", "T1", "B2", "T2", journal_path=temp_journal)
        record_undo(str(temp_mp3), "C1", "T1", "C2", "T2", journal_path=temp_journal)
        
        entries = list_entries(journal_path=temp_journal)
        
        assert len(entries) == 3
        assert entries[0]["old_artist"] == "A1"
        assert entries[1]["old_artist"] == "B1"
        assert entries[2]["old_artist"] == "C1"

    def test_list_filters_by_path(self, temp_journal, temp_mp3, tmp_path):
        """Test that list_entries filters by path."""
        from musichouse.undo import list_entries, record_undo
        
        mp3_2 = tmp_path / "other.mp3"
        mp3_2.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
        
        record_undo(str(temp_mp3), "A1", "T1", "A2", "T2", journal_path=temp_journal)
        record_undo(str(mp3_2), "B1", "T1", "B2", "T2", journal_path=temp_journal)
        
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        
        assert len(entries) == 1
        assert entries[0]["path"] == str(temp_mp3)

    def test_list_limits_results(self, temp_journal, temp_mp3):
        """Test that list_entries respects limit parameter."""
        from musichouse.undo import list_entries, record_undo
        
        for i in range(10):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        entries = list_entries(journal_path=temp_journal, limit=3)
        
        assert len(entries) == 3
        # Should be the 3 most recent
        assert entries[0]["old_artist"] == "A7"
        assert entries[1]["old_artist"] == "A8"
        assert entries[2]["old_artist"] == "A9"

    def test_list_skips_malformed_lines(self, temp_journal, temp_mp3, caplog):
        """Test that list_entries skips malformed JSON lines."""
        from musichouse.undo import list_entries, record_undo
        
        record_undo(str(temp_mp3), "A1", "T1", "A2", "T2", journal_path=temp_journal)
        
        # Add malformed line
        with open(temp_journal, "a") as f:
            f.write("not valid json\n")
        
        record_undo(str(temp_mp3), "B1", "T1", "B2", "T2", journal_path=temp_journal)
        
        entries = list_entries(journal_path=temp_journal)
        
        assert len(entries) == 2
        assert "Skipping malformed journal entry" in caplog.text

    def test_list_uses_default_journal_path(self, temp_mp3, tmp_path, monkeypatch):
        """Test list_entries calls _default_journal_path when journal_path is None."""
        import musichouse.undo
        from musichouse.undo import list_entries, record_undo
        
        # Set a custom default journal
        custom_journal = tmp_path / "default_journal.jsonl"
        monkeypatch.setattr(musichouse.undo, '_default_journal_path', lambda: custom_journal)
        
        # Record without specifying journal_path
        record_undo(str(temp_mp3), "Artist", "Title", "New", "New")
        
        # List without specifying journal_path - should use default
        entries = list_entries()
        assert len(entries) == 1

    def test_list_handles_os_error(self, temp_journal, caplog):
        """Test list_entries handles OSError when reading journal."""
        from musichouse.undo import list_entries
        
        # Create the journal file first
        temp_journal.write_text('{}')
        
        # Make the journal file unreadable
        original_mode = temp_journal.stat().st_mode
        temp_journal.chmod(0o000)
        
        try:
            entries = list_entries(journal_path=temp_journal)
            assert entries == []
            assert "Failed to read journal" in caplog.text
        finally:
            # Restore permissions
            temp_journal.chmod(original_mode)


# ============================================================================
# restore_entry() Tests (Real eyed3)
# ============================================================================

class TestRestoreEntry:
    """Tests for restore_entry() using real eyed3 objects."""

    def test_restore_writes_old_tags(self, temp_journal, temp_mp3):
        """Test that restore_entry writes old tags back using eyed3."""
        from musichouse.undo import list_entries, record_undo, restore_entry
        
        # Write initial tags
        audiofile = load_eyed3(str(temp_mp3))
        audiofile.tag.artist = "Initial Artist"
        audiofile.tag.title = "Initial Title"
        audiofile.tag.save()
        
        # Record undo entry
        record_undo(
            str(temp_mp3),
            "Initial Artist",
            "Initial Title",
            "New Artist",
            "New Title",
            journal_path=temp_journal,
        )
        
        # Write new tags
        audiofile = load_eyed3(str(temp_mp3))
        audiofile.tag.artist = "New Artist"
        audiofile.tag.title = "New Title"
        audiofile.tag.save()
        
        # Verify new tags are set
        audiofile = load_eyed3(str(temp_mp3))
        assert audiofile.tag.artist == "New Artist"
        assert audiofile.tag.title == "New Title"
        
        # Restore
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        result = restore_entry(entries[-1], journal_path=temp_journal)
        
        assert result is True
        
        # Verify old tags are restored
        audiofile = load_eyed3(str(temp_mp3))
        assert audiofile.tag.artist == "Initial Artist"
        assert audiofile.tag.title == "Initial Title"

    def test_restore_returns_false_when_file_missing(self, temp_journal):
        """Test that restore_entry returns False when file doesn't exist."""
        from musichouse.undo import restore_entry
        
        entry = {
            "path": "/nonexistent/path/file.mp3",
            "old_artist": "Old Artist",
            "old_title": "Old Title",
        }
        
        result = restore_entry(entry, journal_path=temp_journal)
        
        assert result is False

    def test_restore_handles_nonexistent_tags(self, temp_journal, temp_mp3):
        """Test that restore works when file has no tags."""
        from musichouse.undo import list_entries, record_undo, restore_entry
        
        # File has no tags (None values)
        record_undo(
            str(temp_mp3),
            None,
            None,
            "New Artist",
            "New Title",
            journal_path=temp_journal,
        )
        
        # Write new tags
        audiofile = load_eyed3(str(temp_mp3))
        audiofile.tag.artist = "New Artist"
        audiofile.tag.title = "New Title"
        audiofile.tag.save()
        
        # Restore
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        result = restore_entry(entries[-1], journal_path=temp_journal)
        
        assert result is True
        
        # Verify None tags restored (eyed3 returns None for empty tags)
        audiofile = load_eyed3(str(temp_mp3))
        assert audiofile.tag.artist is None
        assert audiofile.tag.title is None

    def test_restore_load_returns_none(self, temp_journal, tmp_path, caplog):
        """Test restore_entry returns False when load returns None (invalid file)."""
        from musichouse.undo import restore_entry
        
        # Create a file that's not a valid MP3
        invalid_mp3 = tmp_path / "invalid.mp3"
        invalid_mp3.write_bytes(b"not an mp3 file")
        
        entry = {
            "path": str(invalid_mp3),
            "old_artist": "Old Artist",
            "old_title": "Old Title",
        }
        
        result = restore_entry(entry, journal_path=temp_journal)
        assert result is False
        assert "failed to load" in caplog.text

    def test_restore_init_tag_when_none(self, temp_journal, tmp_path):
        """Test restore_entry calls initTag when tag is None."""

        from musichouse.undo import restore_entry
        
        # Create minimal MP3 without ID3 tag
        mp3_file = tmp_path / "no_tag.mp3"
        # Minimal MP3 frame (just enough to be a valid MP3)
        mp3_file.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 100)
        
        entry = {
            "path": str(mp3_file),
            "old_artist": "Restored Artist",
            "old_title": "Restored Title",
        }
        
        result = restore_entry(entry, journal_path=temp_journal)
        # Should succeed - initTag creates a new tag
        assert result is True
        
        # Verify tags were written
        audiofile = load_eyed3(str(mp3_file))
        assert audiofile.tag is not None
        assert audiofile.tag.artist == "Restored Artist"
        assert audiofile.tag.title == "Restored Title"

    def test_restore_save_fails_permission(self, temp_journal, temp_mp3, monkeypatch, caplog):
        """Test restore_entry returns False when save fails with PermissionError."""
        from eyed3 import load as load_eyed3

        from musichouse.undo import list_entries, record_undo, restore_entry
        
        # Record an entry first
        record_undo(
            str(temp_mp3),
            "Old Artist",
            "Old Title",
            "New Artist",
            "New Title",
            journal_path=temp_journal,
        )
        
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        
        # Monkeypatch load to return our modified audiofile
        def mock_load(path):
            af = load_eyed3(str(temp_mp3))
            def mock_save():
                raise PermissionError("Permission denied")
            af.tag.save = mock_save
            return af
        
        monkeypatch.setattr('eyed3.load', mock_load)
        
        result = restore_entry(entries[-1], journal_path=temp_journal)
        assert result is False
        assert "Failed to write tags" in caplog.text

    def test_restore_unexpected_os_error(self, temp_journal, temp_mp3, monkeypatch, caplog):
        """Test restore_entry handles unexpected OSError."""
        from musichouse.undo import list_entries, record_undo, restore_entry
        
        # Record an entry first
        record_undo(
            str(temp_mp3),
            "Old Artist",
            "Old Title",
            "New Artist",
            "New Title",
            journal_path=temp_journal,
        )
        
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        
        # Monkeypatch eyed3.load to raise OSError
        def mock_load(path):
            raise OSError("Device or resource busy")
        
        monkeypatch.setattr('eyed3.load', mock_load)
        
        result = restore_entry(entries[-1], journal_path=temp_journal)
        assert result is False
        assert "Unexpected error" in caplog.text

    def test_restore_roundtrip(self, temp_journal, temp_mp3):
        """Full round-trip: record → write → restore → verify old tags."""
        from musichouse.undo import list_entries, record_undo, restore_entry
        
        # Setup: write initial tags
        initial_artist = "Original Artist"
        initial_title = "Original Title"
        
        audiofile = load_eyed3(str(temp_mp3))
        audiofile.tag.artist = initial_artist
        audiofile.tag.title = initial_title
        audiofile.tag.save()
        
        # Record undo before changing
        record_undo(
            str(temp_mp3),
            initial_artist,
            initial_title,
            "Changed Artist",
            "Changed Title",
            journal_path=temp_journal,
        )
        
        # Change tags
        audiofile = load_eyed3(str(temp_mp3))
        audiofile.tag.artist = "Changed Artist"
        audiofile.tag.title = "Changed Title"
        audiofile.tag.save()
        
        # Restore
        entries = list_entries(journal_path=temp_journal, path=str(temp_mp3))
        restore_entry(entries[-1], journal_path=temp_journal)
        
        # Verify round-trip
        audiofile = load_eyed3(str(temp_mp3))
        assert audiofile.tag.artist == initial_artist
        assert audiofile.tag.title == initial_title


# ============================================================================
# Integration: write_tags + undo journal
# ============================================================================

class TestWriteTagsWithUndo:
    """Integration tests for write_tags() with undo journal."""

    def test_write_tags_creates_journal_entry(self, temp_dir, temp_journal, monkeypatch):
        """Test that write_tags creates undo journal entry."""
        # Monkeypatch journal path
        import musichouse.undo
        from musichouse.tag_writer import write_tags
        from musichouse.undo import list_entries
        original_journal_path = musichouse.undo._default_journal_path
        musichouse.undo._default_journal_path = lambda: temp_journal
        
        try:
            mp3_file = temp_dir / "test.mp3"
            mp3_file.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
            
            result = write_tags(mp3_file, "New Artist", "New Title")
            
            assert result is True
            
            entries = list_entries(journal_path=temp_journal, path=str(mp3_file))
            assert len(entries) == 1
            assert entries[0]["new_artist"] == "New Artist"
            assert entries[0]["new_title"] == "New Title"
        finally:
            musichouse.undo._default_journal_path = original_journal_path

    def test_write_tags_skips_journal_when_no_change(self, temp_dir, temp_journal, monkeypatch):
        """Test that write_tags doesn't create journal when tags unchanged."""
        import musichouse.undo
        from musichouse.tag_writer import write_tags
        from musichouse.undo import list_entries
        original_journal_path = musichouse.undo._default_journal_path
        musichouse.undo._default_journal_path = lambda: temp_journal
        
        try:
            mp3_file = temp_dir / "test.mp3"
            mp3_file.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
            
            # Write initial tags
            audiofile = load_eyed3(str(mp3_file))
            audiofile.tag.artist = "Same Artist"
            audiofile.tag.title = "Same Title"
            audiofile.tag.save()
            
            # Write same values (should skip journal)
            result = write_tags(mp3_file, "Same Artist", "Same Title", force=True)
            
            assert result is True
            
            entries = list_entries(journal_path=temp_journal, path=str(mp3_file))
            # force=True skips the "tags already exist" check but still checks values
            # Actually force=True still writes, so let's check the behavior
            # The code checks: if old_artist != artist or old_title != title
            # Since values are same, no journal entry
            assert len(entries) == 0
        finally:
            musichouse.undo._default_journal_path = original_journal_path


# ============================================================================
# Test: prune() function
# ============================================================================

class TestPrune:
    """Tests for prune() function."""

    def test_prune_empty_journal(self, temp_journal):
        """Test prune returns 0 when journal doesn't exist."""
        from musichouse.undo import prune
        
        result = prune(keep_last=100, journal_path=temp_journal)
        assert result == 0

    def test_prune_nothing_to_prune(self, temp_journal, temp_mp3):
        """Test prune returns 0 when entries <= keep_last."""
        from musichouse.undo import list_entries, prune, record_undo
        
        # Add 5 entries
        for i in range(5):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        result = prune(keep_last=10, journal_path=temp_journal)
        assert result == 0
        
        # All entries still there
        entries = list_entries(journal_path=temp_journal)
        assert len(entries) == 5

    def test_prune_removes_oldest_entries(self, temp_journal, temp_mp3):
        """Test prune keeps only the last N entries."""
        from musichouse.undo import list_entries, prune, record_undo
        
        # Add 10 entries
        for i in range(10):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        result = prune(keep_last=5, journal_path=temp_journal)
        
        assert result == 5  # Removed 5 entries
        
        # Only last 5 entries remain
        entries = list_entries(journal_path=temp_journal)
        assert len(entries) == 5
        # Should be entries 5-9 (0-indexed)
        assert entries[0]["old_artist"] == "A5"
        assert entries[-1]["old_artist"] == "A9"

    def test_prune_skips_malformed_lines(self, temp_journal, temp_mp3):
        """Test prune removes malformed lines during pruning."""
        from musichouse.undo import list_entries, prune, record_undo
        
        # Add 7 valid entries
        for i in range(7):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        # Add 2 malformed lines
        with open(temp_journal, "a") as f:
            f.write("not valid json\n")
            f.write("also invalid\n")
        
        # Add 1 more valid entry (total: 8 valid + 2 malformed = 10 lines)
        record_undo(str(temp_mp3), "A8", "T1", "A9", "T2", journal_path=temp_journal)
        
        # Prune to keep 5 (should remove 5 entries)
        result = prune(keep_last=5, journal_path=temp_journal)
        
        # We had 10 lines, keep 5, so remove 5
        assert result == 5
        
        # The last 5 lines include: A4-A8 (5 valid) + 2 malformed = 7 lines, keep last 5
        # Actually: lines are [A0, A1, A2, A3, A4, A5, A6, malformed, malformed, A7]
        # Last 5: [A3, A4, A5, A6, malformed, malformed, A7][-5:] = [A5, A6, malformed, malformed, A7]
        # After pruning, only valid entries are written: A5, A6, A7 = 3 entries
        entries = list_entries(journal_path=temp_journal)
        # The last 5 lines include 2 malformed, so only 3 valid entries written
        assert len(entries) == 3
        # Should be the most recent valid entries
        assert entries[-1]["old_artist"] == "A8"

    def test_prune_returns_0_on_write_error(self, temp_journal, temp_mp3, caplog):
        """Test prune returns 0 when write fails."""
        from musichouse.undo import prune, record_undo
        
        # Add entries
        for i in range(10):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        # Make journal read-only
        temp_journal.chmod(0o444)
        
        try:
            result = prune(keep_last=5, journal_path=temp_journal)
            assert result == 0
            assert "Failed to write pruned journal" in caplog.text
        finally:
            # Restore permissions
            temp_journal.chmod(0o644)

    def test_prune_uses_default_journal_path(self, temp_mp3, tmp_path, monkeypatch):
        """Test prune calls _default_journal_path when journal_path is None."""
        import musichouse.undo
        from musichouse.undo import prune, record_undo
        
        # Set a custom default journal
        custom_journal = tmp_path / "default_journal.jsonl"
        monkeypatch.setattr(musichouse.undo, '_default_journal_path', lambda: custom_journal)
        
        # Record without specifying journal_path
        for i in range(10):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2")
        
        # Prune without specifying journal_path
        result = prune(keep_last=5)
        
        assert result == 5  # Removed 5 entries

    def test_prune_handles_os_error(self, temp_journal, temp_mp3, caplog):
        """Test prune handles OSError when reading journal."""
        from musichouse.undo import prune, record_undo
        
        # Add entries
        for i in range(10):
            record_undo(str(temp_mp3), f"A{i}", "T1", f"A{i+1}", "T2", journal_path=temp_journal)
        
        # Make the journal file unreadable
        original_mode = temp_journal.stat().st_mode
        temp_journal.chmod(0o000)
        
        try:
            result = prune(keep_last=5, journal_path=temp_journal)
            assert result == 0
            assert "Failed to read journal for prune" in caplog.text
        finally:
            # Restore permissions
            temp_journal.chmod(original_mode)
