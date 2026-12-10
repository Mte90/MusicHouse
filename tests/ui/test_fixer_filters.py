"""Filter, search and folder-filter tests - split from test_fixer_tab.py (T52); test bodies unchanged."""

from PyQt6.QtCore import Qt


def test_userrole_index_mapping_with_filter_active(fixer_tab, temp_dir):
    """Test that _get_checked_rows returns correct UserRole data-index when filter is active.
    
    CRITICAL REGRESSION TEST: The old bug was that visual row indices didn't match
    _files_data indices when a filter was active, causing tags to be written to WRONG files.
    """
    # Populate with 5 entries - 3 missing artist, 2 missing title
    for i, (missing_artist, missing_title) in enumerate([
        (True, False),   # index 0 - Missing Artist
        (False, True),   # index 1 - Missing Title
        (True, False),   # index 2 - Missing Artist
        (False, True),   # index 3 - Missing Title
        (True, False),   # index 4 - Missing Artist
    ]):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "" if missing_artist else f"Artist {i}",
            "existing_title": "" if missing_title else f"Title {i}",
            "suggested_artist": f"Suggested Artist {i}",
            "suggested_title": f"Suggested Title {i}",
            "missing_artist": missing_artist,
            "missing_title": missing_title,
        }
        fixer_tab.add_file_entry(entry)
    
    # Verify all 5 entries are loaded
    assert len(fixer_tab._files_data) == 5
    
    # Apply "Missing Artist" filter - should show only indices 0, 2, 4
    fixer_tab._filter_combo.setCurrentText("Missing Artist")
    fixer_tab._apply_filter()
    
    # Table should now have 3 rows (visual rows 0, 1, 2)
    assert fixer_tab._table.model().rowCount() == 3
    
    # Check checkboxes for visual rows 0, 1, 2
    for row in range(fixer_tab._table.model().rowCount()):
        checkbox = fixer_tab._table.model().index(row, 0)
        assert checkbox is not None
        fixer_tab._table.model().setData(checkbox, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Get checked rows - verifies the call doesn't crash
    fixer_tab._get_checked_rows()
    
    # CRITICAL: Should return data indices {0, 2, 4}, not visual row indices {0, 1, 2}
    # The _get_checked_rows method returns visual row indices, but when used with
    # get_selected_files, it should correctly map to data indices via UserRole
    # Let's verify the UserRole data is correct
    for row in range(fixer_tab._table.model().rowCount()):
        checkbox = fixer_tab._table.model().index(row, 0)
        data_idx = checkbox.data(Qt.ItemDataRole.UserRole)
        # Visual row 0 -> data index 0
        # Visual row 1 -> data index 2
        # Visual row 2 -> data index 4
        assert data_idx in {0, 2, 4}
    
    # Verify get_selected_files returns the correct paths
    selected_paths = fixer_tab.get_selected_files()
    assert len(selected_paths) == 3
    expected_paths = {
        str(temp_dir / "file0.mp3"),
        str(temp_dir / "file2.mp3"),
        str(temp_dir / "file4.mp3"),
    }
    actual_paths = {str(p) for p in selected_paths}
    assert actual_paths == expected_paths

def test_userrole_index_mapping_with_search_filter(fixer_tab, temp_dir):
    """Test that data-index mapping works correctly with search filter."""
    # Populate with entries that have distinct filenames
    for i in range(4):
        entry = {
            "path": temp_dir / f"alpha_{i}.mp3",
            "filename": f"alpha_{i}.mp3",
            "existing_artist": "" if i % 2 == 0 else f"Artist {i}",
            "existing_title": f"Title {i}",
            "suggested_artist": f"Suggested Artist {i}",
            "suggested_title": f"Suggested Title {i}",
            "missing_artist": i % 2 == 0,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    assert len(fixer_tab._files_data) == 4
    
    # Apply search filter for "alpha_0" and "alpha_2"
    fixer_tab._search_input.setText("alpha_0")
    fixer_tab._apply_filter()
    
    # Should show only file0
    assert fixer_tab._table.model().rowCount() == 1
    
    # Check the checkbox
    checkbox = fixer_tab._table.model().index(0, 0)
    fixer_tab._table.model().setData(checkbox, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Verify UserRole points to correct data index
    data_idx = checkbox.data(Qt.ItemDataRole.UserRole)
    assert data_idx == 0  # Should point to first entry in _files_data
    
    selected = fixer_tab.get_selected_files()
    assert len(selected) == 1
    assert str(selected[0]) == str(temp_dir / "alpha_0.mp3")

def test_filter_missing_artist_shows_only_missing_artist(fixer_tab, temp_dir):
    """Test that 'Missing Artist' filter shows only entries missing artist."""
    entries = [
        {"missing_artist": True, "missing_title": False, "filename": "file1.mp3"},
        {"missing_artist": False, "missing_title": True, "filename": "file2.mp3"},
        {"missing_artist": True, "missing_title": True, "filename": "file3.mp3"},
        {"missing_artist": False, "missing_title": False, "filename": "file4.mp3"},  # Should never show
    ]
    
    for i, e in enumerate(entries):
        entry = {
            "path": temp_dir / e["filename"],
            "filename": e["filename"],
            "existing_artist": "" if e["missing_artist"] else f"Artist {i}",
            "existing_title": "" if e["missing_title"] else f"Title {i}",
            "suggested_artist": "Suggested Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": e["missing_artist"],
            "missing_title": e["missing_title"],
        }
        fixer_tab.add_file_entry(entry)
    
    # Apply "Missing Artist" filter
    fixer_tab._filter_combo.setCurrentText("Missing Artist")
    fixer_tab._apply_filter()
    
    # Should show file1, file3 (both have missing_artist=True)
    assert fixer_tab._table.model().rowCount() == 2
    
    filenames = [fixer_tab._table.model().index(r, 1).data(Qt.ItemDataRole.DisplayRole) for r in range(2)]
    assert "file1.mp3" in filenames
    assert "file3.mp3" in filenames
    assert "file2.mp3" not in filenames
    assert "file4.mp3" not in filenames

def test_filter_missing_title_shows_only_missing_title(fixer_tab, temp_dir):
    """Test that 'Missing Title' filter works correctly."""
    for i, (ma, mt) in enumerate([(True, False), (False, True), (True, True), (False, False)]):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "" if ma else f"Artist {i}",
            "existing_title": "" if mt else f"Title {i}",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": ma,
            "missing_title": mt,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._filter_combo.setCurrentText("Missing Title")
    fixer_tab._apply_filter()
    
    # Should show file1, file2 (both have missing_title=True)
    assert fixer_tab._table.model().rowCount() == 2

def test_filter_both_shows_only_both_missing(fixer_tab, temp_dir):
    """Test that 'Both' filter shows only entries missing both artist and title."""
    for i, (ma, mt) in enumerate([(True, False), (False, True), (True, True), (False, False)]):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "" if ma else f"Artist {i}",
            "existing_title": "" if mt else f"Title {i}",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": ma,
            "missing_title": mt,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._filter_combo.setCurrentText("Both")
    fixer_tab._apply_filter()
    
    # Should show only file2 (both missing)
    assert fixer_tab._table.model().rowCount() == 1
    assert fixer_tab._table.model().index(0, 1).data(Qt.ItemDataRole.DisplayRole) == "file2.mp3"

def test_should_show_entry_both_missing(fixer_tab, temp_dir):
    """Test _should_show_entry with 'Both' filter and both missing."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": True,
    }
    
    # Both missing should match "Both" filter
    result = fixer_tab._should_show_entry(entry, "Both")
    assert result is True

def test_should_show_entry_both_not_missing(fixer_tab, temp_dir):
    """Test _should_show_entry with 'Both' filter when not both missing."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": False,
        "missing_title": True,
    }
    
    # Only title missing should NOT match "Both" filter
    result = fixer_tab._should_show_entry(entry, "Both")
    assert result is False

def test_should_show_entry_unknown_filter(fixer_tab, temp_dir):
    """Test _should_show_entry with unknown filter text returns True."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": True,
    }
    
    # Unknown filter text should return True (default case)
    result = fixer_tab._should_show_entry(entry, "Unknown Filter")
    assert result is True

def test_search_filter_by_filename(fixer_tab, temp_dir):
    """Test that search filters by filename pattern."""
    for i in range(4):
        entry = {
            "path": temp_dir / f"song_{i}.mp3",
            "filename": f"song_{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()  # Show all
    
    assert fixer_tab._table.model().rowCount() == 4
    
    # Search for "song_1"
    fixer_tab._search_input.setText("song_1")
    fixer_tab._apply_filter()
    
    assert fixer_tab._table.model().rowCount() == 1
    assert fixer_tab._table.model().index(0, 1).data(Qt.ItemDataRole.DisplayRole) == "song_1.mp3"

def test_on_search_changed_debounce(fixer_tab):
    """Test search input uses debounced timer."""
    fixer_tab._search_input.setText("test")
    
    # Timer should be started
    assert fixer_tab._search_timer.isActive()

def test_update_empty_state_shows_label(fixer_tab):
    """Test _update_empty_state shows label when no data."""
    fixer_tab.show()  # Need to show for visibility to work properly
    # When has_data=False, label should be visible
    fixer_tab._update_empty_state(False)
    assert fixer_tab._empty_label.isVisible() is True

def test_update_empty_state_hides_label(fixer_tab):
    """Test _update_empty_state hides label when has data."""
    fixer_tab.show()
    fixer_tab._update_empty_state(True)
    assert fixer_tab._empty_label.isVisible() is False

def test_update_empty_state(qapp, fixer_tab):
    """Test _update_empty_state shows/hides empty label."""
    # Verify the empty label exists
    assert fixer_tab._empty_label is not None
    # Just verify the method can be called without error
    fixer_tab._update_empty_state(has_data=False)
    fixer_tab._update_empty_state(has_data=True)

def test_folder_filter_populates_unique_folders(qtbot, mocker, fixer_tab, temp_dir):
    """Test that folder combo is populated with unique parent directories."""
    # Add entries from different folders
    folders = [temp_dir / "folder1", temp_dir / "folder2", temp_dir / "folder1"]
    for i, folder in enumerate(folders):
        folder.mkdir(parents=True, exist_ok=True)
        entry = {
            "path": folder / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    # Populate folder combo directly
    fixer_tab._populate_folder_filter()
    
    # Folder combo should have "All folders" plus unique folders
    assert fixer_tab._folder_combo.count() >= 2  # All folders + at least 1 folder

def test_folder_filter_selection_narrows_rows(qtbot, mocker, fixer_tab, temp_dir):
    """Test that selecting a folder filters to only that folder's entries."""
    # Add entries from different folders
    folder1 = temp_dir / "folder1"
    folder2 = temp_dir / "folder2"
    folder1.mkdir(parents=True, exist_ok=True)
    folder2.mkdir(parents=True, exist_ok=True)
    
    for i in range(3):
        entry = {
            "path": folder1 / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    for i in range(2):
        entry = {
            "path": folder2 / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    # Apply initial filter to show all entries
    fixer_tab._apply_filter()
    
    # Populate folder combo
    fixer_tab._populate_folder_filter()
    
    # Initially should show all 5 entries (All folders selected)
    assert fixer_tab._table.model().rowCount() == 5
    
    # Select folder1 from combo (use folder name, not full path)
    folder1_name = folder1.name
    for i in range(fixer_tab._folder_combo.count()):
        if fixer_tab._folder_combo.itemText(i) == folder1_name:
            fixer_tab._folder_combo.setCurrentIndex(i)
            break
    
    # Apply filter with folder
    fixer_tab._apply_filter()
    
    # Should now show only 3 entries from folder1
    assert fixer_tab._table.model().rowCount() == 3

def test_folder_filter_combines_with_search(qtbot, mocker, fixer_tab, temp_dir):
    """Test that folder filter combines with search text."""
    # Add entries from folder1 with different filenames
    folder1 = temp_dir / "folder1"
    folder1.mkdir(parents=True, exist_ok=True)
    
    for i, name in enumerate(["track_a.mp3", "track_b.mp3", "other_c.mp3"]):
        entry = {
            "path": folder1 / name,
            "filename": name,
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    # Mock folder combo to select folder1
    mocker.patch.object(fixer_tab._folder_combo, 'currentText', return_value=str(folder1))
    
    # Apply filter with folder
    fixer_tab._apply_filter()
    
    # Should show all 3 entries from folder1
    assert fixer_tab._table.model().rowCount() == 3
    
    # Set search text to "track"
    fixer_tab._search_input.setText("track")
    fixer_tab._search_timer.timeout.emit()
    
    # Should now show only 2 entries matching "track"
    assert fixer_tab._table.model().rowCount() == 2

def test_folder_filter_restores_selection(qtbot, mocker, fixer_tab, temp_dir):
    """Test folder filter restores previous selection when valid."""
    # Add entries from folder1
    folder1 = temp_dir / "folder1"
    folder1.mkdir(parents=True, exist_ok=True)
    
    entry = {
        "path": folder1 / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._populate_folder_filter()
    
    # The first populate should have added folder1 at index 1
    assert fixer_tab._folder_combo.count() == 2  # All Folders + folder1
    
    # Now mock currentText to return a valid folder and repopulate
    mocker.patch.object(fixer_tab._folder_combo, 'currentText', return_value="folder1")
    
    # Populate folder filter again (this should restore the selection)
    fixer_tab._populate_folder_filter()
    
    # The selection should be set to the valid folder (index 1)
    assert fixer_tab._folder_combo.currentIndex() == 1

def test_folder_filter_invalid_selection_defaults_to_all(qtbot, mocker, fixer_tab, temp_dir):
    """Test folder filter defaults to All Folders when selection is invalid."""
    # Add entries from folder1
    folder1 = temp_dir / "folder1"
    folder1.mkdir(parents=True, exist_ok=True)
    
    entry = {
        "path": folder1 / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._populate_folder_filter()
    
    # Now mock currentText to return an invalid folder name and repopulate
    mocker.patch.object(fixer_tab._folder_combo, 'currentText', return_value="invalid_folder")
    
    # Populate folder filter again (this should default to All Folders)
    fixer_tab._populate_folder_filter()
    
    # The selection should be set to All Folders (index 0)
    assert fixer_tab._folder_combo.currentIndex() == 0
