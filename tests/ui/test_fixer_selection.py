"""Selection, checkbox and fix-flow tests - split from test_fixer_tab.py (T52); test bodies unchanged."""

from unittest.mock import MagicMock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor


def test_auto_fix_all_passes_current_artist_not_suggested(fixer_tab, temp_dir):
    """Test that auto_fix_all passes current_artist values, not suggested_artist.
    
    Entries should use current values from table (may have been edited) rather than
    suggested values from filename parsing.
    """
    # Populate with entries where current_artist differs from suggested
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",  # Missing - will show suggested in table
        "existing_title": "Title",
        "suggested_artist": "Suggested Artist From Filename",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    
    # Simulate user editing the table to set a different artist
    fixer_tab._apply_filter()  # Build the table
    assert fixer_tab._table.model().rowCount() == 1
    
    # Edit the artist cell to a custom value
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 2), "Custom Edited Artist", Qt.ItemDataRole.EditRole)
    
    # Trigger the cell change handler to update _files_data
    fixer_tab._on_data_changed(0, 2, None)
    
    # Verify _files_data was updated with edited value
    assert fixer_tab._files_data[0]["existing_artist"] == "Custom Edited Artist"
    
    # Mock TagFixWorker to capture the data passed to it
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        # Call auto_fix_all
        fixer_tab.auto_fix_all()
        
        # Verify TagFixWorker was created
        assert MockWorker.called
        
        # Get the files_data passed to the constructor
        call_args = MockWorker.call_args
        files_to_fix = call_args[0][0]  # First positional argument
        
        # CRITICAL: Should contain current_artist from table, not suggested_artist
        assert len(files_to_fix) == 1
        assert files_to_fix[0]["current_artist"] == "Custom Edited Artist"
        # Should NOT be the suggested value
        assert files_to_fix[0]["current_artist"] != "Suggested Artist From Filename"

def test_auto_fix_all_uses_suggested_when_not_edited(fixer_tab, temp_dir):
    """Test that auto_fix_all uses suggested values when table wasn't edited."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Don't edit the table - use default suggested values
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        fixer_tab.auto_fix_all()
        
        call_args = MockWorker.call_args
        files_to_fix = call_args[0][0]
        
        # Should fallback to suggested values when not edited
        assert files_to_fix[0]["current_artist"] == "Suggested Artist"
        assert files_to_fix[0]["current_title"] == "Suggested Title"

def test_mark_failed_row_corrupted_color(fixer_tab, temp_dir):
    """Test that _mark_failed_row applies correct color for corrupted files."""
    # Add a file entry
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
    
    # Mark as failed with corrupted error type
    fixer_tab._mark_failed_row(temp_dir / "file1.mp3", error_type="corrupted")
    
    # Check that the row has the correct color (QColor(255, 100, 100))
    expected_color = QColor(255, 100, 100)
    for col in range(fixer_tab._table.model().columnCount()):
        item = fixer_tab._table.model().index(0, col)
        assert item is not None
        assert item.data(Qt.ItemDataRole.BackgroundRole).red() == expected_color.red()
        assert item.data(Qt.ItemDataRole.BackgroundRole).green() == expected_color.green()
        assert item.data(Qt.ItemDataRole.BackgroundRole).blue() == expected_color.blue()

def test_mark_failed_row_deleted_color(fixer_tab, temp_dir):
    """Test that _mark_failed_row applies correct color for deleted files."""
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
    
    fixer_tab._mark_failed_row(temp_dir / "file1.mp3", error_type="deleted")
    
    expected_color = QColor(200, 200, 200)  # Gray
    for col in range(fixer_tab._table.model().columnCount()):
        item = fixer_tab._table.model().index(0, col)
        assert item.data(Qt.ItemDataRole.BackgroundRole).red() == expected_color.red()
        assert item.data(Qt.ItemDataRole.BackgroundRole).green() == expected_color.green()
        assert item.data(Qt.ItemDataRole.BackgroundRole).blue() == expected_color.blue()

def test_mark_failed_row_locked_color(fixer_tab, temp_dir):
    """Test that _mark_failed_row applies correct color for locked files."""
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
    
    fixer_tab._mark_failed_row(temp_dir / "file1.mp3", error_type="locked")
    
    expected_color = QColor(255, 200, 0)  # Orange
    for col in range(fixer_tab._table.model().columnCount()):
        item = fixer_tab._table.model().index(0, col)
        assert item.data(Qt.ItemDataRole.BackgroundRole).red() == expected_color.red()
        assert item.data(Qt.ItemDataRole.BackgroundRole).green() == expected_color.green()
        assert item.data(Qt.ItemDataRole.BackgroundRole).blue() == expected_color.blue()

def test_mark_failed_row_readonly_color(fixer_tab, temp_dir):
    """Test that _mark_failed_row applies correct color for readonly files."""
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
    
    fixer_tab._mark_failed_row(temp_dir / "file1.mp3", error_type="readonly")
    
    expected_color = QColor(200, 100, 255)  # Purple
    for col in range(fixer_tab._table.model().columnCount()):
        item = fixer_tab._table.model().index(0, col)
        assert item.data(Qt.ItemDataRole.BackgroundRole).red() == expected_color.red()
        assert item.data(Qt.ItemDataRole.BackgroundRole).green() == expected_color.green()
        assert item.data(Qt.ItemDataRole.BackgroundRole).blue() == expected_color.blue()

def test_mark_failed_row_unknown_error_default_color(fixer_tab, temp_dir):
    """Test that _mark_failed_row applies default color for unknown error types."""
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
    
    fixer_tab._mark_failed_row(temp_dir / "file1.mp3", error_type="unknown_error")
    
    expected_color = QColor(255, 200, 200)  # Default light red
    for col in range(fixer_tab._table.model().columnCount()):
        item = fixer_tab._table.model().index(0, col)
        assert item.data(Qt.ItemDataRole.BackgroundRole).red() == expected_color.red()
        assert item.data(Qt.ItemDataRole.BackgroundRole).green() == expected_color.green()
        assert item.data(Qt.ItemDataRole.BackgroundRole).blue() == expected_color.blue()

def test_fix_selected_empty_files_data_early_return(fixer_tab):
    """Test that fix_selected returns early when _files_data is empty."""
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker, \
         patch("musichouse.ui.fixer_tab.QMessageBox"):
        # Ensure no files are loaded (fixture already mocks _load_saved_files)
        assert len(fixer_tab._files_data) == 0
        assert fixer_tab._table.model().rowCount() == 0
        
        # Call fix_selected
        fixer_tab.fix_selected()
        
        # Should not create a worker
        MockWorker.assert_not_called()
        
        # Progress bar should remain hidden
        assert fixer_tab._progress_bar.isVisible() is False

def test_auto_fix_all_empty_files_data_early_return(fixer_tab):
    """Test that auto_fix_all returns early when _files_data is empty."""
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker, \
         patch("musichouse.ui.fixer_tab.QMessageBox"):
        assert len(fixer_tab._files_data) == 0
        
        fixer_tab.auto_fix_all()
        
        MockWorker.assert_not_called()
        assert fixer_tab._progress_bar.isVisible() is False

def test_fix_selected_no_checked_rows_early_return(fixer_tab, temp_dir):
    """Test that fix_selected returns early when no rows are checked."""
    # Add a file entry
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
    
    # Don't check any checkboxes
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker, \
         patch("musichouse.ui.fixer_tab.QMessageBox"):
        fixer_tab.fix_selected()
        
        MockWorker.assert_not_called()

def test_fix_selected_with_invalid_data_idx(fixer_tab, temp_dir):
    """Test that fix_selected skips rows with invalid data_idx."""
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
    
    # Set data_idx to None to trigger the continue statement
    checkbox = fixer_tab._table.model().index(0, 0)
    fixer_tab._table.model().setData(checkbox, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    fixer_tab._table.model().setData(checkbox, None, Qt.ItemDataRole.UserRole)  # Invalid data_idx
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        # Should not crash - will create worker with empty list
        fixer_tab.fix_selected()
        
        # Worker should be created but with empty files_to_fix list
        # because the only checked row has invalid data_idx
        assert MockWorker.called
        call_args = MockWorker.call_args
        assert call_args[0][0] == []  # files_to_fix is empty
        assert call_args[1]["auto_fix"] is False  # auto_fix=False

def test_checkbox_stores_data_index_in_userrole(fixer_tab, temp_dir):
    """Test that checkboxes store the correct data index in UserRole."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    # Check that each checkbox stores the correct data index
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        data_idx = checkbox.data(Qt.ItemDataRole.UserRole)
        assert data_idx == row  # Should match the data index

def test_get_selected_files_returns_correct_paths(fixer_tab, temp_dir):
    """Test that get_selected_files returns paths for checked rows only."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Check only rows 0 and 2
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    fixer_tab._table.model().setData(fixer_tab._table.model().index(2, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    selected = fixer_tab.get_selected_files()
    assert len(selected) == 2
    assert str(selected[0]) == str(temp_dir / "file0.mp3")
    assert str(selected[1]) == str(temp_dir / "file2.mp3")

def test_fix_selected_creates_tagfix_worker_with_correct_data(fixer_tab, temp_dir):
    """Integration test: fix_selected creates TagFixWorker with correct file data."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "Title",
        "suggested_artist": "Suggested Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Check the checkbox
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        fixer_tab.fix_selected()
        
        assert MockWorker.called
        call_args = MockWorker.call_args
        files_to_fix = call_args[0][0]
        
        assert len(files_to_fix) == 1
        assert files_to_fix[0]["path"] == temp_dir / "file1.mp3"
        # Should use suggested as current when not edited
        assert files_to_fix[0]["current_artist"] == "Suggested Artist"

def test_fix_selected_disables_buttons_and_creates_worker(fixer_tab, temp_dir):
    """Test that fix_selected disables buttons and creates TagFixWorker."""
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
    
    # Verify table has row
    assert fixer_tab._table.model().rowCount() >= 1
    
    # Find and check our file's checkbox
    found = False
    for row in range(fixer_tab._table.model().rowCount()):
        filename = fixer_tab._table.model().index(row, 1).data(Qt.ItemDataRole.DisplayRole) if fixer_tab._table.model().index(row, 1) else ""
        if filename == "file1.mp3":
            checkbox = fixer_tab._table.model().index(row, 0)
            if checkbox:
                fixer_tab._table.model().setData(checkbox, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
                found = True
                break
    
    assert found, "Test file not found in table"
    
    # Verify buttons are enabled before fix
    assert fixer_tab._fix_selected_btn.isEnabled() is True
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        fixer_tab.fix_selected()
        
        # Buttons should be disabled
        assert fixer_tab._fix_selected_btn.isEnabled() is False
        assert fixer_tab._fix_all_btn.isEnabled() is False
        
        # TagFixWorker should have been created
        assert MockWorker.called

def test_worker_finished_reenables_buttons(fixer_tab, temp_dir):
    """Test that worker finished signal re-enables buttons."""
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
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        # Simulate fix_selected
        fixer_tab.fix_selected()
        assert fixer_tab._fix_selected_btn.isEnabled() is False
        
        # Simulate worker finished
        finished_handler = MockWorker.return_value.finished.connect.call_args[0][0]
        finished_handler(1, 0)  # 1 success, 0 failures
        
        # Buttons should be re-enabled
        assert fixer_tab._fix_selected_btn.isEnabled() is True
        assert fixer_tab._fix_all_btn.isEnabled() is True

def test_header_checkbox_toggle_all(fixer_tab, temp_dir):
    """Test that header checkbox toggles all rows."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    assert fixer_tab._table.model().rowCount() == 3
    
    # Click header to select all
    fixer_tab._on_header_clicked(0)
    
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        assert checkbox.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked

def test_toggle_all_rows(fixer_tab, temp_dir):
    """Test _toggle_all_rows method directly."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    # Uncheck all
    fixer_tab._toggle_all_rows(Qt.CheckState.Unchecked)
    
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        assert checkbox.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked

def test_update_header_checkbox_state_all_checked(fixer_tab, temp_dir):
    """Test header checkbox shows checked when all rows are checked."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    # Check all rows
    for row in range(3):
        fixer_tab._table.model().setData(fixer_tab._table.model().index(row, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    fixer_tab._update_header_checkbox_state()
    
    assert fixer_tab._select_all_cb.checkState() == Qt.CheckState.Checked

def test_update_header_checkbox_state_partial(fixer_tab, temp_dir):
    """Test header checkbox shows unchecked when some rows are checked."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    # Check only first row
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    fixer_tab._update_header_checkbox_state()
    
    assert fixer_tab._select_all_cb.checkState() == Qt.CheckState.Unchecked

def test_update_header_checkbox_state_none(fixer_tab, temp_dir):
    """Test header checkbox shows unchecked when no rows are checked."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    
    fixer_tab._update_header_checkbox_state()
    
    assert fixer_tab._select_all_cb.checkState() == Qt.CheckState.Unchecked

def test_on_fix_progress(fixer_tab):
    """Test progress handler updates progress bar."""
    fixer_tab._progress_bar.setMaximum(10)
    fixer_tab._progress_bar.setValue(0)
    
    fixer_tab._on_fix_progress(5, "test.mp3")
    
    assert fixer_tab._progress_bar.value() == 6

def test_on_file_fixed_success(fixer_tab, temp_dir):
    """Test _on_file_fixed handler for successful fixes."""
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
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = []
    
    fixer_tab._on_file_fixed(str(temp_dir / "file1.mp3"), True, "file1.mp3")
    
    assert len(fixer_tab._fixed_paths) == 1
    assert fixer_tab._fixed_paths[0] == temp_dir / "file1.mp3"
    assert len(fixer_tab._failed_paths) == 0

def test_on_file_fixed_failure(fixer_tab, temp_dir):
    """Test _on_file_fixed handler for failed fixes."""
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
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = []
    
    fixer_tab._on_file_fixed(str(temp_dir / "file1.mp3"), False, "file1.mp3")
    
    assert len(fixer_tab._failed_paths) == 1
    assert fixer_tab._failed_paths[0] == temp_dir / "file1.mp3"
    assert len(fixer_tab._fixed_paths) == 0

def test_on_file_fixed_success_with_path_match(fixer_tab, temp_dir):
    """Test _on_file_fixed tracks fixed path when path matches."""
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
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = []
    
    # Call _on_file_fixed with success=True
    fixer_tab._on_file_fixed(str(temp_dir / "file1.mp3"), True, "file1.mp3")
    
    assert len(fixer_tab._fixed_paths) == 1
    assert fixer_tab._fixed_paths[0] == temp_dir / "file1.mp3"

def test_on_file_fixed_failure_path(fixer_tab, temp_dir):
    """Test _on_file_fixed tracks failed path when success=False."""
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
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = []
    
    # Call _on_file_fixed with success=False
    fixer_tab._on_file_fixed(str(temp_dir / "file1.mp3"), False, "file1.mp3")
    
    assert len(fixer_tab._failed_paths) == 1
    assert fixer_tab._failed_paths[0] == temp_dir / "file1.mp3"
    assert len(fixer_tab._fixed_paths) == 0

def test_on_fix_finished_updates_db_and_removes_rows(fixer_tab, temp_dir):
    """Test _on_fix_finished updates DB and removes fixed rows."""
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
    
    fixer_tab._fixed_paths = [temp_dir / "file1.mp3"]
    fixer_tab._failed_paths = []
    fixer_tab._failure_details = []
    
    mock_worker = MagicMock()
    mock_worker._auto_fix = False
    fixer_tab._worker = mock_worker
    
    with patch.object(fixer_tab, '_update_db_after_fix'), \
         patch.object(fixer_tab, '_remove_fixed_rows'):
        fixer_tab._on_fix_finished(1, 0)
    
    assert fixer_tab._progress_bar.isVisible() is False
    assert fixer_tab._fix_selected_btn.isEnabled() is True

def test_on_fix_finished_auto_fix_all_clears_data(fixer_tab, temp_dir):
    """Test _on_fix_finished with auto_fix clears all data."""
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
    
    initial_count = len(fixer_tab._files_data)
    assert initial_count == 1
    
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = []
    fixer_tab._failure_details = []
    
    mock_worker = MagicMock()
    mock_worker._auto_fix = True
    fixer_tab._worker = mock_worker
    
    fixer_tab._on_fix_finished(1, 0)
    
    assert len(fixer_tab._files_data) == 0
    assert fixer_tab._table.model().rowCount() == 0

def test_on_fix_finished_with_failures_logs_warning(fixer_tab, temp_dir):
    """Test _on_fix_finished logs warning when there are failures."""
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
    
    fixer_tab._fixed_paths = []
    fixer_tab._failed_paths = [temp_dir / "file1.mp3"]
    fixer_tab._failure_details = [("file1.mp3", "corrupted", "Error")]
    
    mock_worker = MagicMock()
    mock_worker._auto_fix = False
    fixer_tab._worker = mock_worker
    
    from PyQt6.QtWidgets import QDialog

    with patch.object(fixer_tab, '_mark_failed_row'), \
         patch.object(QDialog, 'exec'):
        fixer_tab._on_fix_finished(0, 1)
    
    assert fixer_tab._progress_bar.isVisible() is False

def test_update_db_after_fix_success(fixer_tab, temp_dir):
    """Test _update_db_after_fix updates database correctly."""
    
    fixed_paths = [temp_dir / "file1.mp3", temp_dir / "file2.mp3"]
    
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        mock_cache = MagicMock()
        mock_conn = MagicMock()
        mock_cache._get_connection.return_value = mock_conn
        MockCache.return_value = mock_cache
        
        fixer_tab._update_db_after_fix(fixed_paths)
        
        assert mock_conn.execute.call_count >= 1
        mock_cache.close.assert_called_once()

def test_update_db_after_fix_error(fixer_tab):
    """Test _update_db_after_fix handles errors gracefully."""
    from pathlib import Path
    
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache:
        MockCache.side_effect = Exception("DB error")
        
        fixer_tab._update_db_after_fix([Path("file1.mp3")])
        
        MockCache.assert_called_once()

def test_set_all_checkboxes_checked(fixer_tab, temp_dir):
    """Test _set_all_checkboxes sets all to checked."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    fixer_tab._set_all_checkboxes(True)
    
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        assert checkbox.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked

def test_set_all_checkboxes_unchecked(fixer_tab, temp_dir):
    """Test _set_all_checkboxes sets all to unchecked."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # First check all
    fixer_tab._set_all_checkboxes(True)
    
    # Then uncheck all
    fixer_tab._set_all_checkboxes(False)
    
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        assert checkbox.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked

def test_remove_fixed_rows_single_file(fixer_tab, temp_dir):
    """Test _remove_fixed_rows removes a single fixed file."""
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    assert len(fixer_tab._files_data) == 3
    
    # Remove file1
    fixer_tab._remove_fixed_rows([temp_dir / "file1.mp3"])
    
    assert len(fixer_tab._files_data) == 2
    paths = [e["filename"] for e in fixer_tab._files_data]
    assert "file1.mp3" not in paths
    assert fixer_tab._table.model().rowCount() == 2

def test_remove_fixed_rows_multiple_files(fixer_tab, temp_dir):
    """Test _remove_fixed_rows removes multiple files."""
    for i in range(5):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Remove files 1 and 3
    fixer_tab._remove_fixed_rows([temp_dir / "file1.mp3", temp_dir / "file3.mp3"])
    
    assert len(fixer_tab._files_data) == 3
    paths = [e["filename"] for e in fixer_tab._files_data]
    assert "file1.mp3" not in paths
    assert "file3.mp3" not in paths

def test_remove_fixed_rows_empty_list(fixer_tab, temp_dir):
    """Test _remove_fixed_rows with empty list does nothing."""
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
    
    initial_count = len(fixer_tab._files_data)
    
    fixer_tab._remove_fixed_rows([])
    
    assert len(fixer_tab._files_data) == initial_count


def test_on_fix_finished_unchecks_all_remaining_rows(fixer_tab, temp_dir):
    """Test that _on_fix_finished unchecks ALL remaining rows after fix run.
    
    User report: when I select an mp3 in Fixer and press Fix Selected, a different mp3
    remains checked; they should ALL be unchecked.
    This test verifies the checkbox uncheck-all behavior happens after row removal
    and failure marking (before the final UI reset).
    """
    # Populate with 3 entries
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "Title",
            "suggested_artist": "Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": False,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Check all rows initially and set them to Checked
    for row in range(3):
        checkbox = fixer_tab._table.model().index(row, 0)
        state = checkbox.data(Qt.ItemDataRole.CheckStateRole)
        # If not already Checked, set it
        if state != Qt.CheckState.Checked:
            fixer_tab._table.model().setData(checkbox, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Simulate fix: fix file 0 and file 1
    fixer_tab._fixed_paths = [temp_dir / "file0.mp3", temp_dir / "file1.mp3"]
    fixer_tab._failed_paths = []
    fixer_tab._failure_details = []
    
    # Mock worker with auto_fix=False
    mock_worker = MagicMock()
    mock_worker._auto_fix = False
    fixer_tab._worker = mock_worker
    
    # Mock only the methods that shouldn't be called
    with patch.object(fixer_tab, '_update_db_after_fix'), \
         patch.object(fixer_tab, '_select_and_scroll_to_file'):
        # Call _on_fix_finished
        fixer_tab._on_fix_finished(2, 0)
    
    # After fix, ONLY file 2 should remain
    assert len(fixer_tab._files_data) == 1
    assert fixer_tab._table.model().rowCount() == 1

    # User requirement: after Fix Selected every remaining checkbox is unchecked,
    # the surviving row is readable (blank-row regression guard), header follows.
    remaining_check = fixer_tab._table.model().index(0, 0)
    assert remaining_check.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked
    assert fixer_tab._table.model().index(0, 1).data(Qt.ItemDataRole.DisplayRole) == "file2.mp3"
    assert fixer_tab._select_all_cb.checkState() == Qt.CheckState.Unchecked

def test_select_all_cb_none(qapp):
    """Test _update_header_checkbox_state early return when _select_all_cb is None.
    
    F1: Removed stale LeaderboardCache patch - not used in this test.
    """
    from musichouse.ui.fixer_tab import FixerTab
    
    tab = FixerTab()
    tab.show()
    
    # Set _select_all_cb to None
    tab._select_all_cb = None
    
    # Should not crash
    tab._update_header_checkbox_state()
    
    tab.deleteLater()

def test_auto_fix_all_with_invalid_data_idx(fixer_tab, temp_dir):
    """Test that auto_fix_all skips rows with invalid data_idx."""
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
    
    # Set data_idx to None to trigger the continue statement
    checkbox = fixer_tab._table.model().index(0, 0)
    fixer_tab._table.model().setData(checkbox, None, Qt.ItemDataRole.UserRole)  # Invalid data_idx
    
    with patch("musichouse.ui.fixer_tab.TagFixWorker") as MockWorker:
        mock_instance = MagicMock()
        MockWorker.return_value = mock_instance
        
        # Should not crash - will create worker with empty list
        fixer_tab.auto_fix_all()
        
        # Worker should be created but with empty files_to_fix list
        # because the only row has invalid data_idx
        assert MockWorker.called
        call_args = MockWorker.call_args
        assert call_args[0][0] == []  # files_to_fix is empty
        assert call_args[1]["auto_fix"] is True  # auto_fix=True

def test_select_and_scroll_to_file(qapp, fixer_tab, temp_dir):
    """Test that _select_and_scroll_to_file selects and scrolls to a file row (T11)."""
    # Populate with 5 entries
    for i in range(5):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Artist" if i == 0 else "",
            "existing_title": "" if i >= 0 else f"Title {i}",
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": i != 0,
            "missing_title": True,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 5
    
    # Call _select_and_scroll_to_file for file2.mp3 (at row 2)
    fixer_tab._select_and_scroll_to_file(temp_dir / "file2.mp3")

    # Table is NoSelection by design: current cell marks the row
    assert fixer_tab._table.currentIndex().row() == 2
    assert fixer_tab._table.currentIndex() == fixer_tab._table.model().index(2, 1)

    # Unknown path: current cell stays where it is
    fixer_tab._select_and_scroll_to_file(temp_dir / "missing.mp3")
    assert fixer_tab._table.currentIndex().row() == 2

def test_fix_selected_sets_first_fixed_path(qapp, fixer_tab, temp_dir):
    """Test that fix_selected sets _first_fixed_path on first success (T11)."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Check the checkbox for the row
    checkbox_item = fixer_tab._table.model().index(0, 0)
    fixer_tab._table.model().setData(checkbox_item, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Initialize _fixed_paths if not exists (normally done in fix_selected)
    if not hasattr(fixer_tab, '_fixed_paths'):
        fixer_tab._fixed_paths = []
    
    # Verify _first_fixed_path is None before fix
    assert getattr(fixer_tab, '_first_fixed_path', None) is None
    
    # Simulate _on_file_fixed being called with success
    fixer_tab._on_file_fixed(str(temp_dir / "file0.mp3"), True, "file0.mp3")
    
    # Verify _first_fixed_path was set
    assert fixer_tab._first_fixed_path == temp_dir / "file0.mp3"

def test_on_file_fixed_tracks_failed_path(qapp, fixer_tab, temp_dir):
    """Test that _on_file_fixed tracks failed paths."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Initialize _failed_paths if not exists
    if not hasattr(fixer_tab, '_failed_paths'):
        fixer_tab._failed_paths = []
    
    # Simulate _on_file_fixed being called with failure
    fixer_tab._on_file_fixed(str(temp_dir / "file0.mp3"), False, "file0.mp3")
    
    # Verify path was added to _failed_paths
    assert temp_dir / "file0.mp3" in fixer_tab._failed_paths

def test_mark_failed_row_with_error_types(qapp, fixer_tab, temp_dir):
    """Test _mark_failed_row applies correct colors for different error types."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Test corrupted error type (should have red foreground)
    fixer_tab._mark_failed_row(temp_dir / "file0.mp3", "corrupted")
    
    # Verify the row was marked (check tooltip was set)
    filename_item = fixer_tab._table.model().index(0, 1)
    assert filename_item is not None
    assert "Corrupted" in filename_item.data(Qt.ItemDataRole.ToolTipRole)

def test_on_fix_finished_calls_select_and_scroll(qapp, fixer_tab, temp_dir, qtbot):
    """Test that _on_fix_finished calls _select_and_scroll_to_file for first fixed file (T11, line 772)."""
    from unittest.mock import patch
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Initialize required attributes
    fixer_tab._fixed_paths = [temp_dir / "file0.mp3"]
    fixer_tab._failed_paths = []
    fixer_tab._failure_details = []
    fixer_tab._first_fixed_path = temp_dir / "file0.mp3"
    
    # Mock the worker to indicate auto_fix is False
    mock_worker = MagicMock()
    mock_worker._auto_fix = False
    fixer_tab._worker = mock_worker
    
    # Mock _select_and_scroll_to_file to verify it's called
    with patch.object(fixer_tab, '_select_and_scroll_to_file') as mock_select:
        # Call _on_fix_finished
        fixer_tab._on_fix_finished(success_count=1, failure_count=0)
        
        # Verify _select_and_scroll_to_file was called with the first fixed path
        mock_select.assert_called_once_with(temp_dir / "file0.mp3")

def test_on_header_clicked_toggles_select_all(qapp, fixer_tab, temp_dir):
    """Test _on_header_clicked toggles select all when column 0 is clicked."""
    # Populate with entries
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "",
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": True,
            "missing_title": True,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Ensure _select_all_cb exists
    fixer_tab._setup_select_all_header()
    
    # Get initial state
    initial_state = fixer_tab._select_all_cb.checkState()
    
    # Click column 0 header - should toggle
    fixer_tab._on_header_clicked(0)
    new_state = fixer_tab._select_all_cb.checkState()
    
    # State should have changed
    assert initial_state != new_state

def test_on_header_clicked_ignores_other_columns(qapp, fixer_tab):
    """Test _on_header_clicked does nothing for non-column-0 clicks."""
    # Click column 1 header - should do nothing
    fixer_tab._on_header_clicked(1)
    # No error should occur
    assert True

def test_toggle_all_rows_partial_state(qapp, fixer_tab, temp_dir):
    """Test _update_header_checkbox_state shows partial state (some checked)."""
    # Populate with entries
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "",
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": True,
            "missing_title": True,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Ensure _select_all_cb exists
    fixer_tab._setup_select_all_header()
    
    # Check only first row
    checkbox_item = fixer_tab._table.model().index(0, 0)
    fixer_tab._table.model().setData(checkbox_item, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Update header state - should show partial (Unchecked)
    fixer_tab._update_header_checkbox_state()
    # Header should be Unchecked because not all are checked
    assert fixer_tab._select_all_cb.checkState() == Qt.CheckState.Unchecked

def test_mark_failed_row_deleted_error_type(qapp, fixer_tab, temp_dir):
    """Test _mark_failed_row with deleted error type."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Test deleted error type
    fixer_tab._mark_failed_row(temp_dir / "file0.mp3", "deleted")
    
    # Verify tooltip was set
    filename_item = fixer_tab._table.model().index(0, 1)
    assert filename_item is not None
    assert "File no longer exists" in filename_item.data(Qt.ItemDataRole.ToolTipRole)

def test_mark_failed_row_locked_error_type(qapp, fixer_tab, temp_dir):
    """Test _mark_failed_row with locked error type."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Test locked error type
    fixer_tab._mark_failed_row(temp_dir / "file0.mp3", "locked")
    
    # Verify tooltip was set
    filename_item = fixer_tab._table.model().index(0, 1)
    assert filename_item is not None
    assert "File is locked" in filename_item.data(Qt.ItemDataRole.ToolTipRole)

def test_mark_failed_row_readonly_error_type(qapp, fixer_tab, temp_dir):
    """Test _mark_failed_row with readonly error type."""
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": True,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Test readonly error type
    fixer_tab._mark_failed_row(temp_dir / "file0.mp3", "readonly")
    
    # Verify tooltip was set
    filename_item = fixer_tab._table.model().index(0, 1)
    assert filename_item is not None
    assert "File is read-only" in filename_item.data(Qt.ItemDataRole.ToolTipRole)

def test_fix_and_next_with_current_row(fixer_tab, temp_dir, qtbot):
    """Test fix_and_next builds single-file job from current row and starts worker."""
    from unittest.mock import patch

    from musichouse.ui.tag_fix_worker import TagFixWorker
    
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
    assert fixer_tab._table.currentIndex().row() == 0
    
    # Mock TagFixWorker
    with patch.object(fixer_tab, '_set_buttons_enabled'), \
         patch.object(fixer_tab, '_on_fix_progress'), \
         patch.object(fixer_tab, '_on_file_fixed'), \
         patch.object(fixer_tab, '_on_failures'), \
         patch.object(fixer_tab, '_on_fix_finished'), \
         patch.object(fixer_tab, '_select_and_scroll_to_file'), \
         patch.object(TagFixWorker, 'progress'), \
         patch.object(TagFixWorker, 'file_fixed'), \
         patch.object(TagFixWorker, 'failures'), \
         patch.object(TagFixWorker, 'finished'):
        
        # Call fix_and_next
        fixer_tab.fix_and_next()
        
        # Worker should have been created
        assert fixer_tab._worker is not None
        assert isinstance(fixer_tab._worker, TagFixWorker)
        # Should have exactly one file to fix
        assert len(fixer_tab._worker._files_data) == 1

def test_fix_and_next_no_current_row(fixer_tab, temp_dir):
    """Test fix_and_next does nothing when no current row."""
    # No entries added, no current row
    assert fixer_tab._table.currentIndex().row() == -1
    
    # Should not crash
    fixer_tab.fix_and_next()
    
    # Worker should not be created (check using hasattr since attribute may not exist)
    assert not hasattr(fixer_tab, '_worker') or fixer_tab._worker is None

def test_fix_and_next_with_invalid_data_idx(fixer_tab, temp_dir):
    """Test fix_and_next handles invalid data_idx gracefully."""
    # Add an entry
    from pathlib import Path
    entry = {
        "path": Path(temp_dir / "file1.mp3"),
        "filename": "file1.mp3",
        "existing_artist": "",
        "existing_title": "",
        "suggested_artist": "Artist",
        "suggested_title": "Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Set current row
    fixer_tab._table.setCurrentIndex(fixer_tab._table.model().index(0, 0))
    
    # Mock the model to return invalid data_idx
    from unittest.mock import MagicMock
    mock_index = MagicMock()
    mock_index.data.return_value = None
    fixer_tab._table.model().index = MagicMock(return_value=mock_index)
    
    # Should not crash
    fixer_tab.fix_and_next()
    
    # Worker should not be created
    assert not hasattr(fixer_tab, '_worker') or fixer_tab._worker is None

class TestSelectAllSignalPath:
    """Regression tests: the header checkbox driven through the REAL signal path.

    T31: stateChanged delivers an int; comparing it to Qt.CheckState.Checked
    (enum) is always False on Python 3.10, so Select All could only uncheck.
    """

    def test_header_select_all_checks_rows_via_real_signal(self, fixer_tab, temp_dir):
        """The user gesture: setting the header checkbox must check all rows."""
        from PyQt6.QtCore import Qt

        for i in range(3):
            fixer_tab.add_file_entry({
                "path": temp_dir / f"a{i}.mp3", "filename": f"a{i}.mp3",
                "existing_artist": "", "existing_title": f"t{i}",
                "suggested_artist": f"A{i}", "suggested_title": f"t{i}",
                "missing_artist": True, "missing_title": False,
            })
        fixer_tab._apply_filter()

        fixer_tab._select_all_cb.setCheckState(Qt.CheckState.Checked)

        assert len(fixer_tab.get_selected_files()) == 3

        fixer_tab._select_all_cb.setCheckState(Qt.CheckState.Unchecked)
        assert len(fixer_tab.get_selected_files()) == 0

    def test_fix_selected_with_nothing_checked_shows_feedback(self, fixer_tab, temp_dir):
        """Pressing Fix with zero checked rows must tell the user, not stay silent."""
        from unittest.mock import patch

        fixer_tab.add_file_entry({
            "path": temp_dir / "a.mp3", "filename": "a.mp3",
            "existing_artist": "", "existing_title": "t",
            "suggested_artist": "A", "suggested_title": "t",
            "missing_artist": True, "missing_title": False,
        })
        fixer_tab._apply_filter()

        with patch("musichouse.ui.fixer_tab.QMessageBox") as MB:
            fixer_tab.fix_selected()

        MB.information.assert_called_once()
