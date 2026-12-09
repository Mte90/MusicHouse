"""Shared pytest fixtures and configuration for MusicHouse tests."""

import os

# Render every widget the suite creates offscreen: no windows flash on the
# developer's desktop, deterministic, headless-friendly. setdefault so a
# developer can still debug with real windows via QT_QPA_PLATFORM=xcb pytest.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sqlite3
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication


# ============================================================================
# Pytest Markers
# ============================================================================
def pytest_configure(config):
    """Register custom pytest markers and set hermetic config env pre-import.
    
    MUSICHOUSE_CONFIG_DIR must be set before any test imports to ensure
    config/DB/journal isolation works from the start of test execution.
    """
    # Set env before any test imports (autouse fixture runs after imports)
    if "MUSICHOUSE_CONFIG_DIR" not in os.environ:
        import tempfile
        config_dir = tempfile.mkdtemp()
        os.environ["MUSICHOUSE_CONFIG_DIR"] = config_dir
    
    config.addinivalue_line(
        "markers", "ui: mark test as UI test requiring Qt"
    )
    config.addinivalue_line(
        "markers", "fast: mark test as fast test (no real files)"
    )


# ============================================================================
# Hermetic config isolation (structural guarantee, not discipline)
# ============================================================================
# autouse fixture kept for Path yield; env already set in pytest_configure


# ============================================================================
# Qt Application Fixture
# ============================================================================
@pytest.fixture(scope="session", autouse=True)
def qapp() -> Generator[QApplication, None, None]:
    """Create QApplication instance for pytest-qt tests.
    
    Runs headless via QT_QPA_PLATFORM=offscreen environment variable.
    Set QT_QPA_PLATFORM=offscreen before running pytest for headless mode.
    
    Usage:
        QT_QPA_PLATFORM=offscreen pytest -v
    """
    # Ensure headless mode if not already set
    if "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    
    yield app
    
    app.quit()


# ============================================================================
# Temporary Database Fixture
# ============================================================================
@pytest.fixture
def temp_db() -> Generator[sqlite3.Connection, None, None]:
    """Create a temporary in-memory SQLite database for testing.
    
    Returns:
        sqlite3.Connection: Connection to in-memory database.
        
    Usage:
        def test_cache(temp_db):
            cursor = temp_db.execute("SELECT * FROM ...")
    """
    # Use :memory: for true in-memory database (fastest, isolated per test)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    
    yield conn
    
    conn.close()


# Alternative: temporary file-based database (useful for testing persistence)
@pytest.fixture
def temp_db_file() -> Generator[Path, None, None]:
    """Create a temporary file-based SQLite database for testing.
    
    Returns:
        Path: Path to temporary database file.
        
    Usage:
        def test_cache(temp_db_file):
            cache = LeaderboardCache(temp_db_file)
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)
    
    yield db_path
    
    # Cleanup
    if db_path.exists():
        db_path.unlink()
    # Remove WAL and SHM files if they exist
    for ext in ["-wal", "-shm"]:
        wal_path = db_path.with_suffix(f".db{ext}")
        if wal_path.exists():
            wal_path.unlink()


# ============================================================================
# Temporary Directory Fixture
# ============================================================================
@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test files.
    
    Returns:
        Path: Path to temporary directory.
        
    Usage:
        def test_scanner(temp_dir):
            test_file = temp_dir / "test.mp3"
            test_file.write_bytes(b"fake mp3 data")
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


# ============================================================================
# Mock MP3 Files Fixture
# ============================================================================
@pytest.fixture
def mock_mp3_files(temp_dir) -> list[Path]:
    """Create mock MP3 files in temporary directory for testing.
    
    Creates mock MP3 files with standard test data patterns.
    Files are created in temp_dir with structure:
        temp_dir/
            artist1/
                track1.mp3
                track2.mp3
            artist2/
                track1.mp3
    
    Returns:
        List[Path]: List of paths to mock MP3 files.
        
    Usage:
        def test_scanner(mock_mp3_files):
            scanner = MP3Scanner(temp_dir)
            files = scanner.scan()
    """
    # Create mock directory structure
    artists = ["Test Artist 1", "Test Artist 2", "Another Artist"]
    mock_files = []
    
    for artist in artists:
        artist_dir = temp_dir / artist
        artist_dir.mkdir(parents=True, exist_ok=True)
        
        # Create 2-3 mock MP3 files per artist
        for i in range(1, 3):
            filename = f"{artist} - Track {i}.mp3"
            file_path = artist_dir / filename
            
            # Create minimal valid MP3 file (ID3v2 header + dummy data)
            # This is a minimal valid MP3 frame structure
            mp3_data = (
                b"ID3\x04\x00\x00\x00\x00\x00\x00"  # ID3v2.4 header
                b"\x00" * 100  # Dummy data to simulate MP3 content
            )
            file_path.write_bytes(mp3_data)
            mock_files.append(file_path)
    
    return mock_files


# ============================================================================
# LeaderboardCache Fixtures
# ============================================================================
@pytest.fixture(scope="function")
def cache(tmp_path):
    """Create LeaderboardCache instance with temporary database.
    
    Function-scoped fixture that automatically closes the cache after the test.
    Creates cache in tmp_path to ensure isolation per test.
    
    Returns:
        LeaderboardCache: Cache instance ready for testing.
    
    Example:
        def test_cache(cache):
            cache.update_artists({"Artist A": 10})
            assert len(cache.get_top_artists()) == 1
            # cache.close() is called automatically in finally block
    """
    from musichouse.leaderboard_cache import LeaderboardCache
    
    db_path = tmp_path / "leaderboard.db"
    cache = LeaderboardCache(cache_path=db_path)
    
    yield cache
    
    # Close connection in finally block (project rule: close every sqlite connection)
    try:
        cache.close()
    except Exception as close_error:  # noqa: BLE001 - cleanup best effort
        import logging

        logging.getLogger(__name__).debug(f"cache fixture close failed: {close_error}")


def reset_config_cache():
    """Reset config cache to force re-read from disk.
    
    Nulls _config_cache and _cache_mtime in musichouse.config module.
    Other tests can call this to ensure fresh config reads.
    
    Usage:
        def test_something(reset_config_cache):
            reset_config_cache()  # Force fresh config read
            config.reload()  # Now reads from disk
            ...
    """
    import musichouse.config
    musichouse.config._config_cache = None
    musichouse.config._cache_mtime = None


@pytest.fixture(autouse=True)
def reset_config_cache_fixture():
    """Autouse fixture to reset config cache before each test.
    
    Ensures each test starts with clean config state.
    """
    reset_config_cache()


@pytest.fixture
def leaderboard_cache(cache):
    """Legacy fixture wrapping the cache fixture for backward compatibility.
    
    Creates LeaderboardCache instance with temporary database.
    
    Returns:
        LeaderboardCache: Cache instance using temp file database.
    """
    yield cache


# ============================================================================
# MainWindow Fixture
# ============================================================================
@pytest.fixture
def main_window(qapp):
    """Create MainWindow instance for UI testing.
    
    Returns:
        MainWindow: MainWindow instance.
        
    Usage:
        def test_main_window(main_window):
            assert main_window.isVisible()
    """
    # Hermetic isolation: patch get_last_directory to return tmp dir
    # so UI tests never scan the real home directory (F3 fix).
    import tempfile
    from unittest.mock import patch
    from musichouse.ui.main_window import MainWindow
    # ruff: noqa: I001 (local imports in fixture are constrained by docstring position)

    with patch('musichouse.config.get_last_directory', return_value=tempfile.mkdtemp()):
        window = MainWindow()
        yield window
        # Reset scan state so closeEvent takes the clean path instead of
        # opening a modal "Scan in Progress" QMessageBox that blocks tests.
        window._is_scanning = False
        window._scan_worker = None
        window.close()
