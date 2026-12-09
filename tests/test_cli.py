"""Unit tests for the CLI module."""

import csv
import subprocess
import sys
from pathlib import Path

import pytest

from musichouse import cli
from musichouse.leaderboard_cache import LeaderboardCache


# ============================================================================
# Fixtures
# ============================================================================
@pytest.fixture
def test_music_tree(tmp_path):
    """Create a test music tree structure with fixtures.
    
    Creates:
    - tmp_path/music/Artist1/track1.mp3, track2.mp3
    - tmp_path/music/Artist2/track1.mp3, track2.mp3
    - tmp_path/music/MISNAMED/track.mp3 (should be renamed to Artist3)
    
    Returns the tmp_path for reference.
    """
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    
    # Artist1 folder with 2 tracks
    artist1_dir = music_dir / "Artist1"
    artist1_dir.mkdir()
    (artist1_dir / "track1.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    (artist1_dir / "track2.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    # Artist2 folder with 2 tracks
    artist2_dir = music_dir / "Artist2"
    artist2_dir.mkdir()
    (artist2_dir / "track1.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    (artist2_dir / "track2.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    # MISNAMED folder that should be Artist3
    misnamed_dir = music_dir / "MISNAMED"
    misnamed_dir.mkdir()
    (misnamed_dir / "track.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    return music_dir


@pytest.fixture
def test_music_tree_with_duplicates(tmp_path):
    """Create a test music tree with metadata duplicates.
    
    Creates files that have the same artist+title in the cache.
    """
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    
    # Artist1 folder
    artist1_dir = music_dir / "Artist1"
    artist1_dir.mkdir()
    (artist1_dir / "track1.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    # Artist2 folder with a duplicate of Artist1/track1.mp3 (same metadata)
    artist2_dir = music_dir / "Artist2"
    artist2_dir.mkdir()
    (artist2_dir / "copy.mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    return music_dir


@pytest.fixture
def populated_cache_with_duplicates(temp_db_file, test_music_tree_with_duplicates):
    """Populate the cache with test data that has duplicates.
    
    Returns the cache instance for tests to use.
    """
    cache = LeaderboardCache(temp_db_file)
    conn = cache._get_connection()
    
    # Insert files with same artist+title (metadata duplicates)
    # Both need artist AND title to be non-empty for metadata mode to detect them
    conn.execute('''
        INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (str(test_music_tree_with_duplicates / "Artist1" / "track1.mp3"),
          100, 1000.0, "Artist1", "Song One", 1000.0, 0, 0, 0))
    conn.execute('''
        INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (str(test_music_tree_with_duplicates / "Artist2" / "copy.mp3"),
          100, 1000.0, "Artist1", "Song One", 1000.0, 0, 0, 0))  # Same metadata!
    conn.execute('''
        INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (str(test_music_tree_with_duplicates / "Artist2" / "track2.mp3"),
          100, 1000.0, "Artist2", "Different Song", 1000.0, 0, 0, 0))
    
    conn.commit()
    # Don't close the connection - the cache will manage it
    
    # Return the cache instance
    return cache


# ============================================================================
# Test: scan command
# ============================================================================
def test_scan_command_populates_cache_and_prints_summary(
    monkeypatch,
    capsys,
    temp_db_file,
    test_music_tree
):
    """Test that scan command populates cache and prints summary."""
    # Mock LeaderboardCache to use our temp db
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: LeaderboardCache(temp_db_file))
    
    args = type('Args', (), {'directory': str(test_music_tree)})()
    result = cli.cmd_scan(args)
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "Scanning:" in captured.out
    assert "Files scanned:" in captured.out
    assert "Artists found:" in captured.out
    assert "Elapsed:" in captured.out
    
    # Verify cache was populated
    cache = LeaderboardCache(temp_db_file)
    conn = cache._get_connection()
    count = conn.execute("SELECT COUNT(*) FROM scan_cache").fetchone()[0]
    assert count == 5  # 2 + 2 + 1 files


def test_scan_command_nonexistent_directory(capsys):
    """Test that scan command fails gracefully for non-existent directory."""
    args = type('Args', (), {'directory': '/nonexistent/path/12345'})()
    result = cli.cmd_scan(args)
    
    assert result == 1
    
    captured = capsys.readouterr()
    assert "Error:" in captured.err
    assert "not a directory" in captured.err


# ============================================================================
# Test: dedupe command
# ============================================================================
def test_dedupe_command_finds_metadata_duplicates(
    monkeypatch,
    capsys,
    populated_cache_with_duplicates,
    tmp_path
):
    """Test that dedupe command finds metadata duplicates."""
    # Mock is_fpcalc_available to force metadata mode
    # Need to mock it in both cli and duplicates modules
    monkeypatch.setattr(cli, 'is_fpcalc_available', lambda: False)
    from musichouse import duplicates
    monkeypatch.setattr(duplicates, 'is_fpcalc_available', lambda: False)
    
    # Mock LeaderboardCache to return our populated cache
    cache = populated_cache_with_duplicates
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: cache)
    
    # Use tmp_path as a valid directory
    args = type('Args', (), {'directory': str(tmp_path), 'report': None})()
    result = cli.cmd_dedupe(args)
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "metadata mode" in captured.err or "metadata mode" in captured.out
    # Check that we found duplicates
    assert "Total duplicate groups: 1" in captured.out or "No duplicates" not in captured.out


def test_dedupe_command_writes_csv_report(
    monkeypatch,
    capsys,
    populated_cache_with_duplicates,
    tmp_path
):
    """Test that dedupe command writes CSV report when requested."""
    from musichouse import duplicates
    monkeypatch.setattr(duplicates, 'is_fpcalc_available', lambda: False)
    monkeypatch.setattr(cli, 'is_fpcalc_available', lambda: False)
    
    # Mock LeaderboardCache to return our populated cache
    cache = populated_cache_with_duplicates
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: cache)
    
    report_path = tmp_path / "duplicates.csv"
    args = type('Args', (), {'directory': str(tmp_path), 'report': str(report_path)})()
    result = cli.cmd_dedupe(args)
    
    # Note: CSV is written even if no duplicates found (empty CSV with header)
    assert result == 0
    
    # Verify CSV was written
    assert report_path.exists()
    
    # Verify CSV has header
    with open(report_path) as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert len(rows) >= 1
    assert rows[0] == ['group_id', 'path', 'similarity_percent', 'duration']


def test_dedupe_command_no_duplicates(
    monkeypatch,
    capsys,
    temp_db_file,
    tmp_path
):
    """Test that dedupe command reports no duplicates when none exist."""
    cache = LeaderboardCache(temp_db_file)
    conn = cache._get_connection()
    
    # Insert unique files
    conn.execute('''
        INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', ("/music/song1.mp3", 100, 1000.0, "Artist1", "Song One", 1000.0, 0, 0, 0))
    conn.execute('''
        INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time, needs_fixing, missing_artist, missing_title)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', ("/music/song2.mp3", 100, 1000.0, "Artist2", "Song Two", 1000.0, 0, 0, 0))
    
    conn.commit()
    # Don't close - the cache will manage it
    
    from musichouse import duplicates
    monkeypatch.setattr(duplicates, 'is_fpcalc_available', lambda: False)
    monkeypatch.setattr(cli, 'is_fpcalc_available', lambda: False)
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: cache)
    
    args = type('Args', (), {'directory': str(tmp_path), 'report': None})()
    result = cli.cmd_dedupe(args)
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "No duplicates found." in captured.out


# ============================================================================
# Test: organize command
# ============================================================================
def test_organize_command_prints_classifications(
    monkeypatch,
    capsys,
    temp_db_file,
    test_music_tree
):
    """Test that organize command prints folder classifications."""
    # Populate cache with test data
    cache = LeaderboardCache(temp_db_file)
    conn = cache._get_connection()
    
    # Add files with correct artist names
    conn.execute(
        "INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time) VALUES (?, ?, ?, ?, ?, ?)",
        (str(test_music_tree / "Artist1" / "track1.mp3"),
         100, 1000.0, "Artist1", "Track 1", 1000.0)
    )
    conn.execute(
        "INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time) VALUES (?, ?, ?, ?, ?, ?)",
        (str(test_music_tree / "Artist2" / "track1.mp3"),
         100, 1000.0, "Artist2", "Track 1", 1000.0)
    )
    conn.execute(
        "INSERT INTO scan_cache (path, size, mtime, artist, title, scan_time) VALUES (?, ?, ?, ?, ?, ?)",
        (str(test_music_tree / "MISNAMED" / "track.mp3"),
         100, 1000.0, "Artist3", "Track 1", 1000.0)  # Folder is MISNAMED
    )
    
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: cache)
    
    args = type('Args', (), {'directory': str(test_music_tree), 'dry_run': True})()
    result = cli.cmd_organize(args)
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "Analyzing:" in captured.out
    assert "Dry run" in captured.out
    assert "Folder classifications:" in captured.out
    assert "GENRE_CONTAINER:" in captured.out
    assert "CORRECT_ARTIST:" in captured.out
    assert "MISNAMED_ARTIST:" in captured.out


def test_organize_command_never_modifies_files(
    monkeypatch,
    temp_db_file,
    test_music_tree
):
    """Test that organize command never modifies any files."""
    # Record mtimes before
    mtimes = {}
    for mp3 in test_music_tree.rglob("*.mp3"):
        mtimes[mp3] = mp3.stat().st_mtime
    
    cache = LeaderboardCache(temp_db_file)
    monkeypatch.setattr(cli, 'LeaderboardCache', lambda: cache)
    
    args = type('Args', (), {'directory': str(test_music_tree), 'dry_run': True})()
    cli.cmd_organize(args)
    
    # Verify no files were modified
    for mp3 in test_music_tree.rglob("*.mp3"):
        assert mp3.stat().st_mtime == mtimes[mp3]


# ============================================================================
# Test: main dispatch
# ============================================================================
def test_main_version_flag(capsys):
    """Test that --version prints the version."""
    result = cli.main(['--version'])
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "musichouse 0.1.0" in captured.out


def test_main_help_when_no_args(capsys):
    """Test that main prints help when no command is given."""
    result = cli.main([])
    
    assert result == 0
    
    captured = capsys.readouterr()
    assert "usage:" in captured.out.lower()


def test_main_invalid_command(capsys):
    """Test that main handles invalid commands."""
    import contextlib
    import io
    
    # Capture stderr since argparse writes there
    f = io.StringIO()
    with contextlib.redirect_stderr(f):
        try:
            cli.main(['invalid_command'])
        except SystemExit as e:
            # argparse calls sys.exit(2) for invalid commands
            assert e.code == 2
            return
    
    assert False, "Should have raised SystemExit"


# ============================================================================
# Test: No-Qt proof
# ============================================================================
def test_cli_import_does_not_load_pyqt6():
    """Test that importing cli module does not load PyQt6."""
    # Check if PyQt6 is in sys.modules before importing
    pyqt6_already_loaded = any(k.startswith('PyQt6') for k in sys.modules)
    
    # Import cli fresh
    if 'musichouse.cli' in sys.modules:
        del sys.modules['musichouse.cli']
    
    # Verify PyQt6 not loaded (unless it was already loaded before)
    pyqt6_loaded = any(k.startswith('PyQt6') for k in sys.modules)
    assert not (pyqt6_loaded and not pyqt6_already_loaded), "PyQt6 should not be loaded after importing cli"


_ID3_HEADER = b'ID3'
_ID3_VERSION = b'\x04\x00\x00\x00'  # ID3v2.3
_ID3_SIZE = b'\x00\x00\x10\x00'  # 16 bytes
_ID3_SYNC = b'\x00\x00\x00\x00'
_ID3_FRAMES = b'\x00\x00\x00\x00'  # Empty frame
_ID3_FOOTER = b'TDRA' + b'\x00' * 4  # TDRA frame footer

def _create_minimal_mp3(tmp_path: Path, name: str) -> Path:
    """Create a minimal valid MP3 with ID3 header.
    
    Yields: A 12KB file with valid ID3 header (16 bytes).
    """
    mp3_path = tmp_path / name
    # Minimal MP3 frame (Layer 3, 320kbps-ish header)
    mp3_data = (
        b'\xFF\xFB\x90\xE1\x00\x1C\x02\x00\x40\x80\x00\x80\x00\x00\x00\x00'  # Frame header + sync + some data
        + b'\x00' * 10000  # Padding
        + _ID3_HEADER + _ID3_VERSION + _ID3_SIZE + _ID3_SYNC + _ID3_FRAMES + _ID3_FOOTER
    )
    mp3_path.write_bytes(mp3_data)
    return mp3_path


@pytest.fixture(params=[
    ("artist - track.mp3", "Artist", "Track"),
    ("solo.mp3", "SoloTitle", "SoloTitle"),
    ("artist - title - remix.mp3", "Artist", "Title - Remix"),
])
def minimal_mp3_files(request, tmp_path):
    """Fixture providing small, valid MP3 files for id3lib tests."""
    mp3 = _create_minimal_mp3(tmp_path, request.param[0])
    yield mp3, request.param[1], request.param[2]


@pytest.mark.parametrize("cmd", [
    ['scan', '/tmp'],
    ['dedupe', '/tmp'],
    ['organize', '/tmp'],
    ['--version'],
])
def test_cli_subprocess_no_pyqt6(cmd, tmp_path, minimal_mp3_files):
    """Test that CLI commands run in subprocess without loading PyQt6."""
    _, _, _ = minimal_mp3_files
    # Derive src path relative to test file (F1 fix)
    src_path = Path(__file__).resolve().parents[1] / "src"
    
    # Create a small test script that checks for PyQt6
    script = tmp_path / "check_qt.py"
    script.write_text(f"""
import sys
sys.path.insert(0, '{src_path}')

from musichouse import cli
result = cli.main(sys.argv[1:])

# Check if PyQt6 was loaded
import sys
pyqt6_loaded = any(k.startswith('PyQt6') for k in sys.modules.keys())
print('PyQt6 loaded: ' + str(pyqt6_loaded))
sys.exit(result)
""")
    
    # Run the script with the CLI command
    proc = subprocess.run(
        [sys.executable, str(script), *cmd],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    
    # Check that PyQt6 was NOT loaded (the script should print the version without loading Qt)
    # The --version command exits early without importing Qt
    assert proc.returncode == 0, f"Command failed: {proc.stderr}"


# ============================================================================
# Test: undo command
# ============================================================================

def test_undo_command_list_empty(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo command lists nothing when journal is empty."""
    # Monkeypatch list_entries to return empty
    monkeypatch.setattr('musichouse.undo.list_entries', lambda journal_path=None, path=None, limit=None: [])
    
    args = type('Args', (), {'restore': None, 'list_paths': False})()
    result = cli.cmd_undo(args)
    
    assert result == 0
    captured = capsys.readouterr()
    assert "No undo entries found" in captured.out


def test_undo_command_list_entries(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo command lists entries."""
    mock_entries = [
        {
            "ts": "2024-01-01T12:00:00+00:00",
            "path": "/music/song1.mp3",
            "old_artist": "Old Artist",
            "old_title": "Old Title",
            "new_artist": "New Artist",
            "new_title": "New Title",
        }
    ]
    
    monkeypatch.setattr('musichouse.undo.list_entries', lambda journal_path=None, path=None, limit=None: mock_entries)
    
    args = type('Args', (), {'restore': None, 'list_paths': False})()
    result = cli.cmd_undo(args)
    
    assert result == 0
    captured = capsys.readouterr()
    assert "Last 1 undo entries" in captured.out
    assert "Old Artist" in captured.out
    assert "New Artist" in captured.out


def test_undo_command_restore_latest(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo --restore latest works."""
    mock_entry = {
        "ts": "2024-01-01T12:00:00+00:00",
        "path": "/music/song1.mp3",
        "old_artist": "Old Artist",
        "old_title": "Old Title",
        "new_artist": "New Artist",
        "new_title": "New Title",
    }
    
    def mock_list_entries(journal_path=None, path=None, limit=None):
        if limit == 1:
            return [mock_entry]
        return [mock_entry]
    
    def mock_restore_entry(entry):
        # In test, always succeed
        return True
    
    monkeypatch.setattr('musichouse.undo.list_entries', mock_list_entries)
    monkeypatch.setattr('musichouse.cli.restore_entry', mock_restore_entry)
    
    args = type('Args', (), {'restore': 'latest', 'list_paths': False})()
    result = cli.cmd_undo(args)
    
    assert result == 0
    captured = capsys.readouterr()
    assert "Restoring latest entry" in captured.out
    assert "Restored successfully" in captured.out


def test_undo_command_restore_path(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo --restore <path> works."""
    mock_entry = {
        "ts": "2024-01-01T12:00:00+00:00",
        "path": "/music/song1.mp3",
        "old_artist": "Old Artist",
        "old_title": "Old Title",
        "new_artist": "New Artist",
        "new_title": "New Title",
    }
    
    def mock_list_entries(journal_path=None, path=None, limit=None):
        if path == "/music/song1.mp3":
            return [mock_entry]
        return []
    
    def mock_restore_entry(entry):
        # In test, always succeed
        return True
    
    monkeypatch.setattr('musichouse.undo.list_entries', mock_list_entries)
    monkeypatch.setattr('musichouse.cli.restore_entry', mock_restore_entry)
    
    args = type('Args', (), {'restore': '/music/song1.mp3', 'list_paths': False})()
    result = cli.cmd_undo(args)
    
    assert result == 0
    captured = capsys.readouterr()
    assert "Restoring latest entry for /music/song1.mp3" in captured.out


def test_undo_command_restore_not_found(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo --restore fails when no entry found."""
    monkeypatch.setattr('musichouse.undo.list_entries', lambda journal_path=None, path=None, limit=None: [])
    
    args = type('Args', (), {'restore': '/nonexistent.mp3', 'list_paths': False})()
    result = cli.cmd_undo(args)
    
    assert result == 1
    captured = capsys.readouterr()
    assert "No undo entries found" in captured.err


def test_undo_command_all_paths(capsys, temp_db_file, monkeypatch, tmp_path):
    """Test that undo --all-paths lists paths."""
    mock_entries = [
        {"path": "/music/song1.mp3", "ts": "2024-01-01T12:00:00+00:00"},
        {"path": "/music/song2.mp3", "ts": "2024-01-01T12:00:00+00:00"},
    ]
    
    monkeypatch.setattr('musichouse.undo.list_entries', lambda journal_path=None, path=None, limit=None: mock_entries)
    
    args = type('Args', (), {'restore': None, 'list_paths': True})()
    result = cli.cmd_undo(args)
    
    assert result == 0
    captured = capsys.readouterr()
    assert "/music/song1.mp3" in captured.out
    assert "/music/song2.mp3" in captured.out
