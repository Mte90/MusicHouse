"""Inline edit and data-changed tests - split from test_fixer_tab.py (T52); test bodies unchanged."""

from PyQt6.QtCore import Qt


def test_cell_edit_updates_files_data(fixer_tab, temp_dir):
    """Test that editing a cell updates _files_data correctly."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "Original Artist",
        "existing_title": "",
        "suggested_artist": "Suggested Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": False,
        "missing_title": True,  # Must be True to pass filter
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Verify table has row
    assert fixer_tab._table.model().rowCount() == 1
    
    # Edit artist cell
    artist_item = fixer_tab._table.model().index(0, 2)
    assert artist_item is not None
    fixer_tab._table.model().setData(artist_item, "Edited Artist", Qt.ItemDataRole.EditRole)
    fixer_tab._on_data_changed(0, 2, None)
    
    assert fixer_tab._files_data[0]["existing_artist"] == "Edited Artist"
    
    # Edit title cell
    title_item = fixer_tab._table.model().index(0, 3)
    assert title_item is not None
    fixer_tab._table.model().setData(title_item, "Edited Title", Qt.ItemDataRole.EditRole)
    fixer_tab._on_data_changed(0, 3, None)
    
    assert fixer_tab._files_data[0]["existing_title"] == "Edited Title"

def test_on_item_changed(fixer_tab):
    """Test _on_item_changed handler."""
    # This is a no-op handler currently, just verify it doesn't crash
    from PyQt6.QtWidgets import QTableWidgetItem
    
    item = QTableWidgetItem()
    fixer_tab._on_item_changed(item)

def test_on_data_changed_invalid_data_idx(fixer_tab, temp_dir):
    """Test _on_data_changed returns early when data_idx is None."""
    entry = {
        "path": temp_dir / "file1.mp3",
        "filename": "file1.mp3",
        "existing_artist": "Original Artist",
        "existing_title": "Title",
        "suggested_artist": "Artist",
        "suggested_title": "Suggested Title",
        "missing_artist": True,
        "missing_title": False,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Manually set data to None to trigger the early return
    fixer_tab._table.model().setData(fixer_tab._table.model().index(0, 0), Qt.ItemDataRole.UserRole, None)
    
    # Should not crash
    fixer_tab._on_data_changed(0, 2, None)
    
    # Data should remain unchanged (early return)
    assert fixer_tab._files_data[0]["existing_artist"] == "Original Artist"
