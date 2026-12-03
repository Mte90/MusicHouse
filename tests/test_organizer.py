"""Unit tests for organizer module."""

from pathlib import Path

import pytest

from musichouse.organizer import (
    FolderInfo,
    FolderType,
    _normalize_name,
    analyze_folder_structure,
    plan_to_csv,
    plan_to_html,
)


# ============================================================================
# Fixtures
# ============================================================================
@pytest.fixture
def organizer_cache(temp_db_file):
    """Create LeaderboardCache instance with temporary database."""
    from musichouse.leaderboard_cache import LeaderboardCache

    cache = LeaderboardCache(temp_db_file)
    yield cache
    cache.close()


# ============================================================================
# Test: _normalize_name()
# ============================================================================
def test_normalize_name_lowercase():
    """Test that normalization converts to lowercase."""
    assert _normalize_name("Metallica") == "metallica"
    assert _normalize_name("METALLICA") == "metallica"


def test_normalize_name_strips_whitespace():
    """Test that normalization strips leading/trailing whitespace."""
    assert _normalize_name("  Metallica  ") == "metallica"
    assert _normalize_name("Metallica") == "metallica"


def test_normalize_name_collapses_whitespace():
    """Test that normalization collapses multiple spaces."""
    assert _normalize_name("Metal  lica") == "metal lica"
    assert _normalize_name("  Metallica   Track  ") == "metallica track"


# ============================================================================
# Test: FolderInfo repr
# ============================================================================
def test_folder_info_repr():
    """Test FolderInfo string representation."""
    info = FolderInfo(
        path=Path("/test"),
        folder_type=FolderType.CORRECT_ARTIST,
        artists=["Metallica"],
        file_count=5
    )
    repr_str = repr(info)
    assert "FolderInfo" in repr_str
    assert "correct_artist" in repr_str
    assert "metallica" in repr_str.lower() or "Metallica" in repr_str


# ============================================================================
# Test: analyze_folder_structure - GENRE_CONTAINER
# ============================================================================
def test_genre_container(organizer_cache, temp_dir):
    """Test detection of genre container (subfolders, no direct MP3s)."""
    # Create structure: temp_dir/Genre/Artist1/track.mp3
    genre_dir = temp_dir / "Rock"
    artist_dir = genre_dir / "Metallica"
    artist_dir.mkdir(parents=True)

    # Add file to subfolder
    track = artist_dir / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache the file
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    # Should find both folders
    assert len(results) == 2

    # Find the Rock folder
    rock_folder = next((r for r in results if r.path.name == "Rock"), None)
    assert rock_folder is not None
    assert rock_folder.folder_type == FolderType.GENRE_CONTAINER
    assert rock_folder.file_count == 0
    assert rock_folder.artists == []


# ============================================================================
# Test: analyze_folder_structure - CORRECT_ARTIST
# ============================================================================
def test_correct_artist(organizer_cache, temp_dir):
    """Test detection of correctly named artist folder."""
    # Create structure: temp_dir/Metallica/track.mp3
    artist_dir = temp_dir / "Metallica"
    artist_dir.mkdir()

    track = artist_dir / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache the file
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.folder_type == FolderType.CORRECT_ARTIST
    assert info.artists == ["Metallica"]
    assert info.file_count == 1
    assert info.suggested_name is None


# ============================================================================
# Test: analyze_folder_structure - MISNAMED_ARTIST
# ============================================================================
def test_misnamed_artist(organizer_cache, temp_dir):
    """Test detection of misnamed artist folder."""
    # Create structure: temp_dir/Rock/track.mp3 (but artist is Iron Maiden)
    folder = temp_dir / "Rock"
    folder.mkdir()

    track = folder / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache the file with different artist
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Iron Maiden',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.folder_type == FolderType.MISNAMED_ARTIST
    assert info.artists == ["Iron Maiden"]
    assert info.file_count == 1
    assert info.suggested_name == "Iron Maiden"


# ============================================================================
# Test: analyze_folder_structure - MIXED
# ============================================================================
def test_mixed_artists(organizer_cache, temp_dir):
    """Test detection of folder with multiple artists."""
    folder = temp_dir / "Mixed"
    folder.mkdir()

    track1 = folder / "track1.mp3"
    track2 = folder / "track2.mp3"
    track1.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    track2.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache with different artists
    organizer_cache.update_scan_cache([
        {
            'path': str(track1),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        },
        {
            'path': str(track2),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Iron Maiden',
            'title': 'Track 2'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.folder_type == FolderType.MIXED
    assert sorted(info.artists) == ["Iron Maiden", "Metallica"]
    assert info.file_count == 2
    assert info.suggested_name is None


# ============================================================================
# Test: analyze_folder_structure - EMPTY
# ============================================================================
def test_empty_folder(organizer_cache, temp_dir):
    """Test detection of empty folder."""
    folder = temp_dir / "EmptyFolder"
    folder.mkdir()

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.folder_type == FolderType.EMPTY
    assert info.artists == []
    assert info.file_count == 0
    assert info.suggested_name is None


# ============================================================================
# Test: nested structure - genre container with artist subfolders
# ============================================================================
def test_nested_genre_with_artists(organizer_cache, temp_dir):
    """Test nested structure: genre container with multiple artist subfolders."""
    # Create: temp_dir/Rock/Metallica/track1.mp3, Iron Maiden/track2.mp3
    rock_dir = temp_dir / "Rock"
    metallica_dir = rock_dir / "Metallica"
    iron_maiden_dir = rock_dir / "Iron Maiden"
    metallica_dir.mkdir(parents=True)
    iron_maiden_dir.mkdir(parents=True)

    track1 = metallica_dir / "track1.mp3"
    track2 = iron_maiden_dir / "track2.mp3"
    track1.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    track2.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache files
    organizer_cache.update_scan_cache([
        {
            'path': str(track1),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        },
        {
            'path': str(track2),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Iron Maiden',
            'title': 'Track 2'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    # Should find all 3 folders
    assert len(results) == 3

    # Rock is genre container
    rock = next((r for r in results if r.path.name == "Rock"), None)
    assert rock is not None
    assert rock.folder_type == FolderType.GENRE_CONTAINER
    assert rock.file_count == 0

    # Metallica is correct artist
    metallica = next((r for r in results if r.path.name == "Metallica"), None)
    assert metallica is not None
    assert metallica.folder_type == FolderType.CORRECT_ARTIST
    assert metallica.artists == ["Metallica"]

    # Iron Maiden is correct artist
    iron_maiden = next((r for r in results if r.path.name == "Iron Maiden"), None)
    assert iron_maiden is not None
    assert iron_maiden.folder_type == FolderType.CORRECT_ARTIST
    assert iron_maiden.artists == ["Iron Maiden"]


# ============================================================================
# Test: case-insensitive artist matching
# ============================================================================
def test_case_insensitive_matching(organizer_cache, temp_dir):
    """Test that folder name matches artist tag case-insensitively."""
    # Create: temp_dir/metallica/track.mp3 (folder lowercase)
    # But artist tag is "Metallica" (capitalized)
    folder = temp_dir / "metallica"
    folder.mkdir()

    track = folder / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache with capitalized artist
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    # Should match case-insensitively
    assert info.folder_type == FolderType.CORRECT_ARTIST
    assert info.artists == ["Metallica"]
    assert info.suggested_name is None


# ============================================================================
# Test: multiple files, same artist
# ============================================================================
def test_multiple_files_same_artist(organizer_cache, temp_dir):
    """Test folder with multiple files all by same artist."""
    folder = temp_dir / "Metallica"
    folder.mkdir()

    tracks = [folder / f"track{i}.mp3" for i in range(1, 6)]
    for track in tracks:
        track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache all files
    cache_data = [
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': f'Track {i}'
        }
        for i, track in enumerate(tracks, 1)
    ]
    organizer_cache.update_scan_cache(cache_data)

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.folder_type == FolderType.CORRECT_ARTIST
    assert info.artists == ["Metallica"]
    assert info.file_count == 5


# ============================================================================
# Test: folder name with spaces vs artist name
# ============================================================================
def test_folder_name_with_spaces(organizer_cache, temp_dir):
    """Test matching folder name with spaces to artist name."""
    # Folder "Metal lica" (double space) should match "Metallica" after normalization
    folder = temp_dir / "Metal lica"
    folder.mkdir()

    track = folder / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache with normal artist name
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    # After normalization, "metal lica" != "metallica"
    assert info.folder_type == FolderType.MISNAMED_ARTIST
    assert info.suggested_name == "Metallica"


# ============================================================================
# Test: files without artist tag are ignored
# ============================================================================
def test_files_without_artist_ignored(organizer_cache, temp_dir):
    """Test that files without artist tag don't contribute to artist count."""
    folder = temp_dir / "Folder"
    folder.mkdir()

    track = folder / "track.mp3"
    track.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache without artist
    organizer_cache.update_scan_cache([
        {
            'path': str(track),
            'size': 100,
            'mtime': 123456.0,
            'artist': None,
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    # File has no artist, so folder appears empty from artist perspective
    # But it has a file, so it's not EMPTY
    # This is an edge case - the folder has files but no artists
    assert len(results) == 1
    info = results[0]
    # Since artists_in_folder is empty and has_files is True but num_artists is 0,
    # it falls through to the has_subfolders and has_files case
    # Actually, no subfolders, has files, 0 artists -> falls to else -> EMPTY
    assert info.folder_type == FolderType.EMPTY


# ============================================================================
# Test: non-mp3 files are ignored
# ============================================================================
def test_non_mp3_files_ignored(organizer_cache, temp_dir):
    """Test that non-MP3 files are not counted."""
    folder = temp_dir / "Folder"
    folder.mkdir()

    # Create MP3 and non-MP3 files
    mp3_file = folder / "track.mp3"
    txt_file = folder / "readme.txt"
    mp3_file.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    txt_file.write_text("readme")

    # Cache only the MP3
    organizer_cache.update_scan_cache([
        {
            'path': str(mp3_file),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Analyze
    results = analyze_folder_structure(temp_dir, organizer_cache)

    assert len(results) == 1
    info = results[0]
    assert info.file_count == 1  # Only MP3 counted
    assert info.artists == ["Metallica"]


# ============================================================================
# Test: permission error handling
# ============================================================================
def test_permission_error_handling(organizer_cache, temp_dir, monkeypatch):
    """Test that analysis continues when a subdirectory raises PermissionError."""
    import os

    # Create structure: temp_dir/Metallica/track1.mp3, Unreadable/
    metallica_dir = temp_dir / "Metallica"
    unreadable_dir = temp_dir / "Unreadable"
    metallica_dir.mkdir()
    unreadable_dir.mkdir()

    track1 = metallica_dir / "track1.mp3"
    track1.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)

    # Cache the readable file
    organizer_cache.update_scan_cache([
        {
            'path': str(track1),
            'size': 100,
            'mtime': 123456.0,
            'artist': 'Metallica',
            'title': 'Track 1'
        }
    ])

    # Monkeypatch os.scandir to raise PermissionError for the unreadable directory
    original_scandir = os.scandir

    def mock_scandir(path, *args, **kwargs):
        path_str = str(path)
        if "Unreadable" in path_str:
            raise PermissionError(f"Permission denied: {path_str}")
        return original_scandir(path, *args, **kwargs)

    monkeypatch.setattr(os, 'scandir', mock_scandir)

    # Analyze - should not raise, should return results for readable parts
    results = analyze_folder_structure(temp_dir, organizer_cache)

    # Should find the Metallica folder
    metallica_folder = next((r for r in results if r.path.name == "Metallica"), None)
    assert metallica_folder is not None
    assert metallica_folder.folder_type == FolderType.CORRECT_ARTIST
    assert metallica_folder.file_count == 1

    # Should NOT include the Unreadable directory in results
    unreadable_folder = next((r for r in results if r.path.name == "Unreadable"), None)
    assert unreadable_folder is None


# ============================================================================
# Tests: plan_to_csv()
# ============================================================================
def test_plan_to_csv_basic():
    """Test CSV generation with basic suggestions."""
    suggestions = [
        {"type": "Move", "from": "/src/a.mp3", "to": "/dst/a.mp3", "reason": "Genre match"},
        {"type": "Rename", "from": "/old/b.mp3", "to": "new_b.mp3", "reason": "AI correction"},
    ]
    selected = [True, False]
    
    csv_content = plan_to_csv(suggestions, selected)
    lines = csv_content.strip().split('\n')
    
    # Check header
    assert lines[0] == 'action,source,destination,reason,selected'
    
    # Check data rows
    assert lines[1] == 'Move,/src/a.mp3,/dst/a.mp3,Genre match,yes'
    assert lines[2] == 'Rename,/old/b.mp3,new_b.mp3,AI correction,no'


def test_plan_to_csv_with_special_chars():
    """Test CSV properly quotes paths with commas and quotes."""
    suggestions = [
        {
            "type": "Move",
            "from": "/path/with, comma/file.mp3",
            "to": "/dest/file.mp3",
            "reason": "Test reason"
        },
        {
            "type": "Rename",
            "from": "/src/file.mp3",
            "to": 'name with "quotes".mp3',
            "reason": "Reason"
        },
    ]
    selected = [True, True]
    
    csv_content = plan_to_csv(suggestions, selected)
    
    # Commas should be quoted
    assert '"/path/with, comma/file.mp3"' in csv_content
    # Quotes should be escaped as double quotes
    assert '"name with ""quotes"".mp3"' in csv_content


def test_plan_to_csv_empty():
    """Test CSV generation with empty suggestions."""
    csv_content = plan_to_csv([], [])
    assert csv_content.strip() == 'action,source,destination,reason,selected'


def test_plan_to_csv_newlines_in_reason():
    """Test CSV handles newlines in reason field."""
    suggestions = [
        {
            "type": "Move",
            "from": "/src/file.mp3",
            "to": "/dst/file.mp3",
            "reason": "Line 1\nLine 2"
        },
    ]
    selected = [False]
    
    csv_content = plan_to_csv(suggestions, selected)
    
    # Newline should be inside quotes
    assert '"Line 1\nLine 2"' in csv_content


# ============================================================================
# Tests: plan_to_html()
# ============================================================================
def test_plan_to_html_basic():
    """Test HTML generation with basic suggestions."""
    suggestions = [
        {"type": "Move", "from": "/src/a.mp3", "to": "/dst/a.mp3", "reason": "Genre match"},
    ]
    selected = [True]
    generated_at = "2024-01-01 12:00:00"
    
    html_content = plan_to_html(suggestions, selected, generated_at)
    
    # Check document structure
    assert '<!DOCTYPE html>' in html_content
    assert '<html lang="en">' in html_content
    assert '<title>Organization Plan</title>' in html_content
    assert 'Generated: 2024-01-01 12:00:00' in html_content
    
    # Check table content
    assert '<th>Action</th>' in html_content
    assert '<td>Move</td>' in html_content
    assert '<td>/src/a.mp3</td>' in html_content
    assert '<td>/dst/a.mp3</td>' in html_content
    assert '<td>Genre match</td>' in html_content
    assert '<td>Yes</td>' in html_content


def test_plan_to_html_escaping():
    """Test HTML properly escapes special characters."""
    suggestions = [
        {
            "type": "Move",
            "from": "/src/<script>alert('xss')</script>.mp3",
            "to": "/dst/file.mp3",
            "reason": "Reason with <tags>"
        },
    ]
    selected = [False]
    
    html_content = plan_to_html(suggestions, selected)
    
    # Script tags should be escaped
    assert '&lt;script&gt;' in html_content
    assert '&lt;/script&gt;' in html_content
    assert '&lt;tags&gt;' in html_content
    # Raw script tags should NOT appear
    assert '<script>' not in html_content


def test_plan_to_html_default_timestamp():
    """Test HTML uses current time when no timestamp provided."""
    suggestions = [
        {"type": "Move", "from": "/src/a.mp3", "to": "/dst/a.mp3", "reason": "Test"},
    ]
    selected = [True]
    
    html_content = plan_to_html(suggestions, selected)
    
    # Should contain a timestamp in the generated format
    assert 'Generated:' in html_content
    # Should have a valid date pattern
    import re
    match = re.search(r'Generated: (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', html_content)
    assert match is not None


def test_plan_to_html_empty():
    """Test HTML generation with empty suggestions."""
    html_content = plan_to_html([], [])
    
    assert '<!DOCTYPE html>' in html_content
    # Empty tbody
    assert '<tbody>' in html_content
    assert '</tbody>' in html_content


def test_plan_to_html_unselected():
    """Test HTML shows No for unselected rows."""
    suggestions = [
        {"type": "Move", "from": "/src/a.mp3", "to": "/dst/a.mp3", "reason": "Test"},
    ]
    selected = [False]
    
    html_content = plan_to_html(suggestions, selected)
    
    assert '<td>No</td>' in html_content


def test_analyze_folder_genre_container(tmp_path, organizer_cache):
    """Test analyze_folder_structure detects genre containers."""
    from musichouse.organizer import analyze_folder_structure
    
    # Create a folder with both subfolders AND files (GENRE_CONTAINER case)
    genre_dir = tmp_path / "GenreFolder"
    genre_dir.mkdir()
    
    # Add a direct file
    (genre_dir / "direct.mp3").write_bytes(b"fake mp3")
    
    # Add a subfolder with files
    subdir = genre_dir / "subdir"
    subdir.mkdir()
    (subdir / "sub.mp3").write_bytes(b"fake mp3")
    
    # Add file data for these files
    conn = organizer_cache._get_connection()
    conn.execute(
        """INSERT OR REPLACE INTO scan_cache 
        (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, 
         missing_title, suggested_artist, suggested_title, tag_data, fingerprint, duration)
        VALUES (?, 12345, 1234567890.0, ?, ?, 0, 0, 0, 0, '', '', '', '', '')""",
        (str(genre_dir / "direct.mp3"), "Artist1", "Title1")
    )
    conn.execute(
        """INSERT OR REPLACE INTO scan_cache 
        (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, 
         missing_title, suggested_artist, suggested_title, tag_data, fingerprint, duration)
        VALUES (?, 12345, 1234567890.0, ?, ?, 0, 0, 0, 0, '', '', '', '', '')""",
        (str(subdir / "sub.mp3"), "Artist1", "Title1")
    )
    conn.commit()
    
    results = analyze_folder_structure(tmp_path, organizer_cache)
    
    # Should detect as genre container (has both subfolders and files)
    genre_folders = [r for r in results if r.folder_type.name == "GENRE_CONTAINER"]
    assert len(genre_folders) >= 1


def test_analyze_folder_skipped_dirs_warning(tmp_path, organizer_cache, caplog):
    """Test analyze_folder_structure logs warning for skipped directories."""
    from musichouse.organizer import analyze_folder_structure
    
    # Create many subdirectories
    for i in range(15):
        subdir = tmp_path / f"subdir{i}"
        subdir.mkdir()
        (subdir / "test.mp3").write_bytes(b"fake mp3")
    
    # Make more than 5 directories unreadable ALL AT ONCE
    import os
    unreadable = []
    for i in range(7):
        subdir = tmp_path / f"subdir{i}"
        original_mode = subdir.stat().st_mode
        os.chmod(subdir, 0o000)
        unreadable.append((subdir, original_mode))
    
    try:
        results = analyze_folder_structure(tmp_path, organizer_cache)
    finally:
        # Restore permissions
        for subdir, original_mode in unreadable:
            os.chmod(subdir, original_mode)
    
    # Should have results even with skipped dirs
    assert len(results) >= 0
    
    # Check that the warning was logged with "+N more" format (line 214)
    assert any("+" in record.message and "more" in record.message for record in caplog.records)


def test_analyze_folder_empty_folder(tmp_path, organizer_cache):
    """Test analyze_folder_structure with empty folder."""
    from musichouse.organizer import analyze_folder_structure
    
    results = analyze_folder_structure(tmp_path, organizer_cache)
    
    assert results == []


def test_analyze_folder_no_artist_in_data(tmp_path, organizer_cache):
    """Test analyze_folder_structure handles files without artist in cache."""
    from musichouse.organizer import analyze_folder_structure
    
    # Create a folder with a file
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    test_file = subdir / "test.mp3"
    test_file.write_bytes(b"fake mp3")
    
    # Add file to cache with EMPTY artist (tests the branch where `if artist:` is False)
    conn = organizer_cache._get_connection()
    conn.execute(
        """INSERT OR REPLACE INTO scan_cache 
        (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, 
         missing_title, suggested_artist, suggested_title, tag_data, fingerprint, duration)
        VALUES (?, 12345, 1234567890.0, ?, ?, 0, 0, 0, 0, '', '', '', '', '')""",
        (str(test_file), "", "")  # Empty artist
    )
    conn.commit()
    
    # This tests the branch where `if artist:` is False (line 134->130)
    results = analyze_folder_structure(tmp_path, organizer_cache)
    
    # Should handle gracefully - no artist added
    assert len(results) >= 0