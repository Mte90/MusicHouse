"""FixerTab construction, load-from-DB and compat-wrapper tests."""

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import Qt


def test_fixer_tab_creation(qapp):
    """Test that FixerTab can be created without crashes."""
    from musichouse.ui.fixer_tab import FixerTab
    
    tab = FixerTab()
    assert tab is not None
    assert tab.layout() is not None
    tab.deleteLater()

def test_fixer_tab_has_required_components(fixer_tab):
    """Test that FixerTab has all required UI components."""
    assert fixer_tab._table is not None
    assert fixer_tab._files_data == []
    assert fixer_tab._fix_selected_btn is not None
    assert fixer_tab._fix_all_btn is not None
    assert fixer_tab._filter_combo is not None
    assert fixer_tab._search_input is not None
    assert fixer_tab._progress_bar is not None

def test_fixer_tab_initial_table_state(fixer_tab):
    """Test that table starts empty with correct structure."""
    table = fixer_tab._table
    
    assert table.model().rowCount() == 0
    assert table.model().columnCount() == 4

def test_fixer_tab_column_headers(fixer_tab):
    """Test that table has correct column headers."""
    table = fixer_tab._table
    
    expected_headers = ["", "File", "Artist", "Title"]
    actual_headers = [table.model().headerData(i, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
                      for i in range(table.model().columnCount())]
    
    assert actual_headers == expected_headers

def test_fixer_tab_sorting_disabled(fixer_tab):
    """Test that sorting is explicitly disabled to prevent row index mismatch bug."""
    table = fixer_tab._table
    # Sorting must be disabled - visual row indices must match _files_data indices
    assert table.isSortingEnabled() is False

def test_load_from_scan_only_loads_needs_fixing_rows(leaderboard_cache, qapp, temp_dir):
    """Test that load_from_scan loads only rows with needs_fixing=1 and missing data."""
    from unittest.mock import MagicMock, patch

    from musichouse.ui.fixer_tab import FixerTab
    
    # Seed database with mixed needs_fixing values
    # Note: load_from_scan also filters for (missing_artist=1 OR missing_title=1)
    files_info = [
        {
            'path': str(temp_dir / "file1.mp3"),
            'size': 1000,
            'mtime': 1000.0,
            'artist': None,  # Missing artist
            'title': "Existing Title",
            'needs_fixing': 1,
            'missing_artist': 1,
            'missing_title': 0,
            'suggested_artist': "Suggested Artist",
            'suggested_title': "Suggested Title",
            'tag_data': None
        },
        {
            'path': str(temp_dir / "file2.mp3"),
            'size': 1000,
            'mtime': 1000.0,
            'artist': "Existing Artist",
            'title': None,  # Missing title
            'needs_fixing': 1,
            'missing_artist': 0,
            'missing_title': 1,
            'suggested_artist': "Suggested Artist",
            'suggested_title': "Suggested Title",
            'tag_data': None
        },
        {
            'path': str(temp_dir / "file3.mp3"),
            'size': 1000,
            'mtime': 1000.0,
            'artist': "Existing Artist",
            'title': "Existing Title",
            'needs_fixing': 0,  # Should NOT be loaded
            'missing_artist': 0,
            'missing_title': 0,
            'suggested_artist': "Suggested Artist",
            'suggested_title': "Suggested Title",
            'tag_data': None
        },
    ]
    leaderboard_cache.update_scan_cache(files_info)
    
    # Create FixerTab with mocked _load_saved_files to prevent loading real data
    with patch.object(FixerTab, '_load_saved_files'), \
         patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        # Set up mock to return our seeded database
        mock_cache_instance = MagicMock()
        mock_cache_instance._get_connection.return_value = leaderboard_cache._get_connection()
        mock_cache_instance.close = MagicMock()
        MockCache.return_value = mock_cache_instance
        
        tab = FixerTab()
        
        # Call load_from_scan with all three files
        files = [temp_dir / "file1.mp3", temp_dir / "file2.mp3", temp_dir / "file3.mp3"]
        artist_counts = {}
        tab.load_from_scan(files, artist_counts)
        
        # Should only have 2 entries (needs_fixing=1 AND has missing data)
        assert len(tab._files_data) == 2
        
        # Verify file3 (needs_fixing=0) was not loaded
        paths = [entry["path"].name for entry in tab._files_data]
        assert "file1.mp3" in paths
        assert "file2.mp3" in paths
        assert "file3.mp3" not in paths
        
        tab.deleteLater()

def test_load_from_scan_empty_result(leaderboard_cache, fixer_tab, temp_dir):
    """Test load_from_scan with no files needing fixing."""
    # Seed database with all needs_fixing=0
    files_info = [
        {
            'path': str(temp_dir / "file1.mp3"),
            'size': 1000,
            'mtime': 1000.0,
            'artist': "Artist",
            'title': "Title",
            'needs_fixing': 0,
            'missing_artist': 0,
            'missing_title': 0,
            'suggested_artist': None,
            'suggested_title': None,
            'tag_data': None
        },
    ]
    leaderboard_cache.update_scan_cache(files_info)
    
    files = [temp_dir / "file1.mp3"]
    fixer_tab.load_from_scan(files, {})
    
    assert len(fixer_tab._files_data) == 0
    assert fixer_tab._table.model().rowCount() == 0

def test_load_from_scan_db_error_fallback(fixer_tab, temp_dir):
    """Test load_from_scan handles database errors gracefully."""
    files = [temp_dir / "file1.mp3"]
    
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        MockCache.side_effect = Exception("DB connection failed")
        
        fixer_tab.load_from_scan(files, {})
        
        assert len(fixer_tab._files_data) == 0
        assert fixer_tab._table.model().rowCount() == 0

def test_load_from_scan_no_paths_early_return(fixer_tab):
    """Test load_from_scan returns early when no paths provided."""
    # No LeaderboardCache should be called since we return early
    fixer_tab.load_from_scan([], {})
    
    assert len(fixer_tab._files_data) == 0

def test_load_from_scan_populates_table(leaderboard_cache, qapp, temp_dir):
    """Test load_from_scan populates table with correct data."""
    from musichouse.ui.fixer_tab import FixerTab
    
    files_info = [
        {
            'path': str(temp_dir / "file1.mp3"),
            'size': 1000,
            'mtime': 1000.0,
            'artist': "Artist1",
            'title': "Title1",
            'needs_fixing': 1,
            'missing_artist': 0,
            'missing_title': 1,
            'suggested_artist': "Suggested Artist",
            'suggested_title': "Suggested Title",
            'tag_data': None
        },
    ]
    leaderboard_cache.update_scan_cache(files_info)
    
    with patch.object(FixerTab, '_load_saved_files'), \
         patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        mock_cache_instance = MagicMock()
        mock_cache_instance._get_connection.return_value = leaderboard_cache._get_connection()
        mock_cache_instance.close = MagicMock()
        MockCache.return_value = mock_cache_instance
        
        tab = FixerTab()
        files = [temp_dir / "file1.mp3"]
        tab.load_from_scan(files, {})
        
        assert len(tab._files_data) == 1
        entry = tab._files_data[0]
        assert entry['existing_artist'] == "Artist1"
        assert entry['existing_title'] == "Title1"
        assert entry['suggested_artist'] == "Suggested Artist"
        assert entry['suggested_title'] == "Suggested Title"
        
        tab.deleteLater()

def test_set_buttons_enabled(fixer_tab):
    """Test _set_buttons_enabled method."""
    assert fixer_tab._fix_selected_btn.isEnabled() is True
    assert fixer_tab._fix_all_btn.isEnabled() is True
    
    fixer_tab._set_buttons_enabled(False)
    
    assert fixer_tab._fix_selected_btn.isEnabled() is False
    assert fixer_tab._fix_all_btn.isEnabled() is False
    
    fixer_tab._set_buttons_enabled(True)
    
    assert fixer_tab._fix_selected_btn.isEnabled() is True
    assert fixer_tab._fix_all_btn.isEnabled() is True

def test_load_saved_files_populates_from_db(qapp):
    """Test _load_saved_files loads files from database on startup."""
    from musichouse.ui.fixer_tab import FixerTab
    
    # Create FixerTab with mocked database
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        mock_cache_instance = MagicMock()
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [
            {"path": "/test/file1.mp3", "artist": "Artist1", "title": "",
             "missing_artist": 0, "missing_title": 1,
             "suggested_artist": "Suggested Artist", "suggested_title": "Suggested Title"}
        ]
        mock_conn.execute.return_value = mock_cursor
        mock_cache_instance._get_connection.return_value = mock_conn
        mock_cache_instance.close = MagicMock()
        MockCache.return_value = mock_cache_instance
        
        tab = FixerTab()
        
        # Should have loaded the file
        assert len(tab._files_data) == 1
        assert tab._files_data[0]["filename"] == "file1.mp3"
        
        tab.deleteLater()

def test_load_saved_files_empty_result(qapp):
    """Test _load_saved_files with no files in database."""
    from musichouse.ui.fixer_tab import FixerTab
    
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        mock_cache_instance = MagicMock()
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []  # Empty result
        mock_conn.execute.return_value = mock_cursor
        mock_cache_instance._get_connection.return_value = mock_conn
        mock_cache_instance.close = MagicMock()
        MockCache.return_value = mock_cache_instance
        
        tab = FixerTab()
        tab.show()  # Need to show for visibility to work properly
        
        assert len(tab._files_data) == 0
        # Empty state should be visible when no data
        tab._update_empty_state(len(tab._files_data) > 0)
        assert tab._empty_label.isVisible() is True
        
        tab.deleteLater()

def test_load_saved_files_db_error(qapp):
    """Test _load_saved_files handles database errors gracefully.
    
    F1: Repoints to the correct patch target. The fixer_tab module imports
    LeaderboardCache directly from musichouse.fixer_repository (line 16), so
    we patch there to make the mock load-bearing.
    """
    from musichouse.ui.fixer_tab import FixerTab
    
    # Patch where it's USED (fixer_repository imports the class directly)
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        MockCache.side_effect = Exception("DB connection failed")
        
        tab = FixerTab()
        
        # Should not crash, just log error
        assert len(tab._files_data) == 0
        
        tab.deleteLater()

def test_load_file_entry_success(temp_dir):
    """Test _load_file_entry successfully loads file metadata."""
    from musichouse.ui.fixer_tab import FixerTab
    
    # Create a mock MP3 file
    mp3_file = temp_dir / "test.mp3"
    mp3_file.write_bytes(
        b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100
    )
    
    with patch('musichouse.fixer_repository.load_mp3_safely') as mock_load, \
         patch('musichouse.fixer_repository.parse_filename', return_value=("Suggested Artist", "Suggested Title")):
        
        mock_audio = MagicMock()
        mock_audio.tag.artist = "Test Artist"
        mock_audio.tag.title = "Test Title"
        mock_load.return_value = mock_audio
        
        tab = FixerTab()
        result = tab._load_file_entry(mp3_file, {})
        
        assert result is not None
        assert result["existing_artist"] == "Test Artist"
        assert result["existing_title"] == "Test Title"
        assert result["suggested_artist"] == "Suggested Artist"
        
        tab.deleteLater()

def test_load_file_entry_suggested_artist_is_digit(temp_dir):
    """Test _load_file_entry uses folder name when suggested artist is a digit."""
    from musichouse.ui.fixer_tab import FixerTab
    
    mp3_file = temp_dir / "123 - Song.mp3"
    mp3_file.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    with patch('musichouse.fixer_repository.load_mp3_safely') as mock_load, \
         patch('musichouse.fixer_repository.parse_filename', return_value=("123", "Song")), \
         patch('musichouse.fixer_repository.get_artist_from_folder', return_value="Folder Artist"):
        
        mock_audio = MagicMock()
        mock_audio.tag.artist = ""
        mock_audio.tag.title = ""
        mock_load.return_value = mock_audio
        
        tab = FixerTab()
        result = tab._load_file_entry(mp3_file, {})
        
        # Should use folder name instead of digit
        assert result["suggested_artist"] == "Folder Artist"
        
        tab.deleteLater()

def test_load_file_entry_corrupted_file(temp_dir):
    """Test _load_file_entry returns None for corrupted file."""
    from musichouse.ui.fixer_tab import FixerTab
    
    mp3_file = temp_dir / "corrupted.mp3"
    mp3_file.write_bytes(b"not valid mp3 data")
    
    with patch('musichouse.fixer_repository.load_mp3_safely', return_value=None):
        tab = FixerTab()
        result = tab._load_file_entry(mp3_file, {})
        
        assert result is None
        
        tab.deleteLater()

def test_load_file_entry_no_tag(temp_dir):
    """Test _load_file_entry returns None when file has no tag."""
    from musichouse.ui.fixer_tab import FixerTab
    
    mp3_file = temp_dir / "no_tag.mp3"
    mp3_file.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 100)
    
    with patch('musichouse.fixer_repository.load_mp3_safely') as mock_load:
        mock_audio = MagicMock()
        mock_audio.tag = None
        mock_load.return_value = mock_audio
        
        tab = FixerTab()
        result = tab._load_file_entry(mp3_file, {})
        
        assert result is None
        
        tab.deleteLater()

def test_add_file_entry_with_string_path(fixer_tab, temp_dir):
    """Test add_file_entry converts string path to Path object."""
    entry = {
        "path": str(temp_dir / "file1.mp3"),  # String path
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "Title",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    
    # Path should be converted to Path object
    from pathlib import Path
    assert isinstance(fixer_tab._files_data[0]["path"], Path)

def test_fixer_tab_direct_indexFromItem(fixer_tab):
    """Test that _TableModelItem._index is accessible."""
    from musichouse.ui.fixer_table import _TableModelItem
    
    # Create a mock item with _index
    mock_index = fixer_tab._table.model().index(0, 0)
    mock_item = _TableModelItem(mock_index, fixer_tab._table.model())
    
    # Test _index attribute
    assert mock_item._index == mock_index

def test_fixer_tab_direct_visualItemRect(fixer_tab, temp_dir):
    """Test that visualRect works with model indices."""
    
    # Add an entry to make the item visible
    from pathlib import Path
    entry = {
        "path": Path(temp_dir / "file1.mp3"),
        "current_artist": "OldArtist",
        "suggested_artist": "NewArtist",
        "filename": "file1.mp3",
        "missing_artist": False,
        "missing_title": False,
    }
    fixer_tab._files_data = [entry]
    fixer_tab._populate_folder_filter()
    fixer_tab._apply_filter()
    
    # Get the item from the table
    item = fixer_tab._table.model().index(0, 0)
    if item is None:
        pytest.skip("No items in table after adding entry")
    
    # Test visualRect
    # The item might not be visible if the table has no size
    # In this case, we just check that the method doesn't crash
    fixer_tab._table.visualRect(item)

def test_fixer_tab_direct_currentRow(fixer_tab, temp_dir):
    """Test that currentIndex().row() returns correct row."""
    # Add an entry
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "Title",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Set current row
    fixer_tab._table.setCurrentIndex(fixer_tab._table.model().index(0, 0))
    
    # Test currentRow
    assert fixer_tab._table.currentIndex().row() == 0

def test_fixer_tab_direct_currentIndex(fixer_tab, temp_dir):
    """Test that currentIndex returns correct index."""
    # Add an entry
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "Title",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Set current row
    fixer_tab._table.setCurrentIndex(fixer_tab._table.model().index(0, 0))
    
    # Test currentIndex
    result = fixer_tab._table.currentIndex()
    assert result.isValid()
    assert result.row() == 0

def test_fixer_tab_direct_model(fixer_tab):
    """Test that model() returns the table model."""
    result = fixer_tab._table.model()
    assert result is not None
    assert isinstance(result, fixer_tab._fixer_table._model.__class__)

def test_fixer_tab_direct_header_item_invalid_column(fixer_tab):
    """Test that invalid column header returns None."""
    # Access invalid column (column 100 doesn't exist)
    # Use horizontalHeader().model().headerData() for invalid columns
    header = fixer_tab._table.horizontalHeader()
    assert header.model().headerData(100, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) is None

def test_fixer_tab_direct_signalsBlocked(fixer_tab):
    """Test that QTableView signalsBlocked and blockSignals work."""
    # Test signalsBlocked
    result = fixer_tab._table.signalsBlocked()
    assert isinstance(result, bool)
    
    # Test blockSignals
    fixer_tab._table.blockSignals(True)
    assert fixer_tab._table.signalsBlocked() is True
    
    fixer_tab._table.blockSignals(False)
    assert fixer_tab._table.signalsBlocked() is False

def test_fixer_tab_on_current_row_changed(qtbot, fixer_tab, temp_dir):
    """Test _on_current_row_changed updates Fix && Next button state."""
    # Add an entry
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "Title",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Verify Fix && Next button exists
    assert hasattr(fixer_tab, '_fix_next_btn')
    
    # Initially disabled when no current row
    assert fixer_tab._fix_next_btn.isEnabled() is False
    
    # Set current row
    fixer_tab._table.setCurrentIndex(fixer_tab._table.model().index(0, 0))
    
    # Should be enabled now
    assert fixer_tab._fix_next_btn.isEnabled() is True
