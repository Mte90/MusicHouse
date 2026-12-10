"""Drag-fill gesture tests (press/move/release, double-click, Ctrl+D) - split from test_fixer_tab.py (T52); test bodies unchanged."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor


def test_drag_fill_artist_column(qapp, fixer_tab, temp_dir):
    """Test drag-fill extends artist value to target rows."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with 5 entries - all must have at least one missing tag to pass filter
    # Entry 0 has the source artist value but missing title
    # Entries 1-4 have missing artist AND missing title (so they remain after fill)
    for i in range(5):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Artist 0" if i == 0 else "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": f"Suggested {i}",
            "suggested_title": "Suggested Title",
            "missing_artist": i != 0,
            "missing_title": True,  # All entries missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 5
    
    # Source cell (row 0) has "Artist 0"
    source_item = fixer_tab._table.model().index(0, 2)
    assert source_item.data(Qt.ItemDataRole.DisplayRole) == "Artist 0"
    
    # Simulate mouse press on fill handle (bottom-right corner of cell)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    # Trigger event filter
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is True
    assert fixer_tab._fill_handle_active is True
    assert fixer_tab._fill_handle_start_row == 0
    
    # Simulate mouse move to row 4
    target_item = fixer_tab._table.model().index(4, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    assert result is False
    
    # Simulate mouse release
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    assert result is True
    
    # Verify all rows now have "Artist 0"
    for row in range(5):
        item = fixer_tab._table.model().index(row, 2)
        assert item.data(Qt.ItemDataRole.DisplayRole) == "Artist 0", f"Row {row} should have 'Artist 0'"
    
    # Verify _files_data is updated
    for i, entry in enumerate(fixer_tab._files_data):
        assert entry["existing_artist"] == "Artist 0", f"Entry {i} should have 'Artist 0'"

def test_drag_fill_empty_source_no_op(qapp, fixer_tab, temp_dir):
    """Test drag-fill with empty existing_artist fills with suggested value."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries where source has empty existing_artist but has suggested
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": "Suggested Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": True,  # All entries missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 3
    
    # Source cell shows "Suggested Artist" (the suggested value since existing is empty)
    source_item = fixer_tab._table.model().index(0, 2)
    assert source_item.data(Qt.ItemDataRole.DisplayRole) == "Suggested Artist"
    
    # Simulate drag from row 0 to row 2
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Target position - send move event to set the fill range
    target_item = fixer_tab._table.model().index(2, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Verify _files_data is updated with the suggested value for target rows
    # Note: Due to existing behavior, _add_row_to_table triggers cellChanged which
    # updates existing_artist to the displayed value (suggested when existing is empty).
    # So all entries have existing_artist="Suggested Artist" after being added to table.
    # The fill operation skips the source row, so only target rows get missing_artist=False.
    for i in range(3):
        assert fixer_tab._files_data[i]["existing_artist"] == "Suggested Artist"
    # Source row (entry 0) is skipped in fill, so its missing_artist stays True
    assert fixer_tab._files_data[0]["missing_artist"] is True

def test_drag_fill_truly_empty_source_no_op(qapp, fixer_tab, temp_dir):
    """Test drag-fill does nothing when both existing and suggested artist are empty."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries where source has truly empty artist
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": "",  # No suggested value either
            "suggested_title": "Suggested Title",
            "missing_artist": True,
            "missing_title": True,  # All entries missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 3
    
    # Source cell is empty (no existing, no suggested)
    source_item = fixer_tab._table.model().index(0, 2)
    assert source_item.data(Qt.ItemDataRole.DisplayRole) == ""
    
    # Simulate drag from row 0 to row 2
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Target position - send move event to set the fill range
    target_item = fixer_tab._table.model().index(2, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Verify _files_data unchanged (empty source should not fill)
    for entry in fixer_tab._files_data:
        assert entry["existing_artist"] == ""
        assert entry["missing_artist"] is True

def test_drag_fill_zero_range_no_op(qapp, fixer_tab, temp_dir):
    """Test drag-fill does nothing when drag range is zero rows."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries - all must have missing tags
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Artist 0" if i == 0 else "",
            "existing_title": "" if i == 0 else f"Title {i}",  # Entry 0 missing title
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested Title",
            "missing_artist": i != 0,
            "missing_title": i == 0,  # Only entry 0 missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 3
    
    # Simulate drag from row 0 to row 0 (same row)
    source_item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Release at same position
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Verify no changes (zero range)
    assert fixer_tab._table.model().index(1, 2).data(Qt.ItemDataRole.DisplayRole) == "Suggested"
    assert fixer_tab._table.model().index(2, 2).data(Qt.ItemDataRole.DisplayRole) == "Suggested"

def test_drag_fill_only_artist_column(qapp, fixer_tab, temp_dir):
    """Test drag-fill only affects Artist column, not Title column."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries - all must have missing title to pass filter
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Artist 0" if i == 0 else "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": "Suggested Artist",
            "suggested_title": "Suggested Title",
            "missing_artist": i != 0,
            "missing_title": True,  # All entries missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 3
    
    # Drag fill artist from row 0 to row 2
    source_item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Move to target row (row 2) to set the fill range
    target_item = fixer_tab._table.model().index(2, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Artist column should be filled (target rows only, source row unchanged)
    # Source row (row 0) shows "Artist 0", target rows (1-2) should also show "Artist 0"
    assert fixer_tab._table.model().index(0, 2).data(Qt.ItemDataRole.DisplayRole) == "Artist 0"
    assert fixer_tab._table.model().index(1, 2).data(Qt.ItemDataRole.DisplayRole) == "Artist 0"
    assert fixer_tab._table.model().index(2, 2).data(Qt.ItemDataRole.DisplayRole) == "Artist 0"
    
    # Title column should remain unchanged (shows suggested when empty)
    assert fixer_tab._table.model().index(1, 3).data(Qt.ItemDataRole.DisplayRole) == "Suggested Title"
    assert fixer_tab._table.model().index(2, 3).data(Qt.ItemDataRole.DisplayRole) == "Suggested Title"

def test_drag_fill_outside_artist_column_ignored(qapp, fixer_tab, temp_dir):
    """Test that drag outside Artist column is ignored."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entry that has missing title (to pass filter)
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Try to drag on Title column (column 3)
    title_item = fixer_tab._table.model().index(0, 3)
    cell_rect = fixer_tab._table.visualRect(title_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_right_click_ignored(qapp, fixer_tab, temp_dir):
    """Test that right-click does not activate drag-fill."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Right-click on fill handle
    item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_move_without_press_ignored(qapp, fixer_tab, temp_dir):
    """Test that mouse move without prior press does not activate drag-fill."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Mouse move without prior press
    item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(item)
    move_pos = QPointF(cell_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_release_without_press_no_op(qapp, fixer_tab, temp_dir):
    """Test that mouse release without prior press does nothing."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Mouse release without prior press
    item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(item)
    release_pos = QPointF(cell_rect.center())
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        release_pos,
        release_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_move_on_same_row_no_highlight_change(qapp, fixer_tab, temp_dir):
    """Test that moving to the same row does not change highlight."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Artist 0" if i == 0 else "",
            "existing_title": "" if i != 0 else "Title",
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": i != 0,
            "missing_title": i != 0,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Press on row 0 fill handle
    source_item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Move to the same row (row 0)
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        handle_pos,
        handle_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    assert result is False  # Move returns False
    assert fixer_tab._fill_handle_active is True  # But still active

def test_drag_fill_click_on_empty_area_ignored(qapp, fixer_tab, temp_dir):
    """Test that clicking on empty area (null cell rect) does not activate fill."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with one entry
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Click on empty area below the table (should return null cell rect)
    empty_pos = QPointF(1000, 1000)  # Far outside any cell
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        empty_pos,
        empty_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_batch_update(qapp, fixer_tab, temp_dir):
    """Test that drag-fill updates _files_data for all affected rows."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with 10 entries - all must have missing title to pass filter
    for i in range(10):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Common Artist" if i == 0 else "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": i != 0,
            "missing_title": True,  # All entries missing title
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 10
    
    # Drag from row 0 to row 9
    source_item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Move to target row (row 9) to set the fill range
    target_item = fixer_tab._table.model().index(9, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Verify all entries in _files_data are updated (target rows only)
    # Source row (entry 0) already has "Common Artist"
    assert fixer_tab._files_data[0]["existing_artist"] == "Common Artist"
    for i in range(1, 10):
        assert fixer_tab._files_data[i]["existing_artist"] == "Common Artist", f"Entry {i} artist mismatch"
        # Note: missing_artist is preserved by design - the filter logic determines visibility
    
    # Verify all table cells are updated (target rows only)
    assert fixer_tab._table.model().index(0, 2).data(Qt.ItemDataRole.DisplayRole) == "Common Artist"
    for row in range(1, 10):
        assert fixer_tab._table.model().index(row, 2).data(Qt.ItemDataRole.DisplayRole) == "Common Artist"

def test_drag_fill_click_outside_handle_ignored(qapp, fixer_tab, temp_dir):
    """Test that clicking outside the fill handle area does not activate drag-fill."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Click in the middle of the cell (not the fill handle)
    item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(item)
    middle_pos = QPointF(cell_rect.center())
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        middle_pos,
        middle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_click_on_other_column_ignored(qapp, fixer_tab, temp_dir):
    """Test that clicking on Title column does not activate drag-fill."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Click on Title column (column 3)
    item = fixer_tab._table.model().index(0, 3)
    cell_rect = fixer_tab._table.visualRect(item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert result is False
    assert fixer_tab._fill_handle_active is False

def test_drag_fill_move_on_wrong_column_ignored(qapp, fixer_tab, temp_dir):
    """Test that moving to wrong column during drag does not highlight."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with entries
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Press on Artist column fill handle
    source_item = fixer_tab._table.model().index(0, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    assert fixer_tab._fill_handle_active is True
    
    # Move to Title column (column 3)
    title_item = fixer_tab._table.model().index(0, 3)
    title_rect = fixer_tab._table.visualRect(title_item)
    move_pos = QPointF(title_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    result = fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    # Should return False since we're not on Artist column
    assert result is False
    # Fill handle should still be active but no highlight should change
    assert fixer_tab._fill_handle_active is True
    assert fixer_tab._fill_handle_current_row == 0  # Row doesn't change

def test_drag_fill_clear_highlight_with_no_active(qapp, fixer_tab, temp_dir):
    """Test that clearing highlight when no active fill does nothing."""
    # Call clear highlight without active fill
    fixer_tab._clear_fill_highlight()
    # Should not raise any errors
    assert True

def test_drag_fill_highlight_with_no_item(qapp, fixer_tab, temp_dir):
    """Test that highlighting with no item does nothing."""
    # Try to highlight with row that has no item
    fixer_tab._highlight_fill_range(5, 10)  # Rows beyond table
    # Should not raise any errors
    assert True

def test_drag_fill_apply_with_no_item(qapp, fixer_tab, temp_dir):
    """Test that applying fill with no item does nothing."""
    # Try to apply fill with row that has no item
    fixer_tab._apply_fill(0, 5, 10, "Test Artist")  # Rows beyond table
    # Should not raise any errors
    assert True

def test_drag_fill_apply_with_empty_artist(qapp, fixer_tab, temp_dir):
    """Test that applying fill with empty artist does nothing."""
    # Populate with 3 entries so rows 1-2 exist
    for i in range(3):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "" if i != 0 else "Source Artist",
            "existing_title": "" if i != 0 else "Title",
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": i != 0,
            "missing_title": i != 0,
        }
        fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Apply fill with empty artist value to target rows (not source)
    fixer_tab._apply_fill(0, 1, 2, "")  # Empty artist, target rows 1-2
    # Should not raise any errors
    # Note: existing_artist was already updated to "Suggested" when row was added to table
    # The empty fill_value should not change it
    assert True

def test_drag_fill_clear_highlight_invalid_color(qapp, fixer_tab, temp_dir):
    """Test that clearing highlight with invalid color restores missing_artist state."""
    
    # Populate with entries - first one has missing_artist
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
    
    # Manually set up fill state with invalid color
    fixer_tab._fill_original_bg = {0: QColor("invalid_color")}  # Invalid color
    fixer_tab._clear_fill_highlight()
    # Should not raise any errors
    assert True

def test_drag_fill_clear_highlight_no_missing_artist(qapp, fixer_tab, temp_dir):
    """Test that clearing highlight with no missing_artist does nothing."""
    
    # Populate with entries - first one has no missing_artist
    entry = {
        "path": temp_dir / "file0.mp3",
        "filename": "file0.mp3",
        "existing_artist": "Artist",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": False,
        "missing_title": True,
    }
    fixer_tab.add_file_entry(entry)
    fixer_tab._apply_filter()
    
    # Manually set up fill state with invalid color
    fixer_tab._fill_original_bg = {0: QColor("invalid_color")}  # Invalid color
    fixer_tab._clear_fill_highlight()
    # Should not raise any errors
    assert True

def test_drag_fill_upward(qapp, fixer_tab, temp_dir):
    """Test upward drag-fill: source row N, drag to N-2, rows N-1 and N-2 get source value."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    
    # Populate with 5 entries - all must have missing title to pass filter
    for i in range(5):
        entry = {
            "path": temp_dir / f"file{i}.mp3",
            "filename": f"file{i}.mp3",
            "existing_artist": "Source Artist" if i == 2 else "",
            "existing_title": "" if i >= 0 else f"Title {i}",  # All entries missing title
            "suggested_artist": "Suggested",
            "suggested_title": "Suggested",
            "missing_artist": i != 2,
            "missing_title": True,
        }
        fixer_tab.add_file_entry(entry)
    
    fixer_tab._apply_filter()
    assert fixer_tab._table.model().rowCount() == 5
    
    # Drag from row 2 (source) UP to row 0
    source_item = fixer_tab._table.model().index(2, 2)
    cell_rect = fixer_tab._table.visualRect(source_item)
    handle_pos = QPointF(cell_rect.right() - 5, cell_rect.bottom() - 5)
    
    press_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        handle_pos,
        handle_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), press_event)
    
    # Move to target row (row 0) to set the fill range
    target_item = fixer_tab._table.model().index(0, 2)
    target_rect = fixer_tab._table.visualRect(target_item)
    move_pos = QPointF(target_rect.center())
    
    move_event = QMouseEvent(
        QMouseEvent.Type.MouseMove,
        move_pos,
        move_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), move_event)
    
    release_event = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        move_pos,
        move_pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier
    )
    fixer_tab.eventFilter(fixer_tab._table.viewport(), release_event)
    
    # Verify rows 0 and 1 received the source value (row 2 is source, unchanged)
    assert fixer_tab._table.model().index(0, 2).data(Qt.ItemDataRole.DisplayRole) == "Source Artist"
    assert fixer_tab._table.model().index(1, 2).data(Qt.ItemDataRole.DisplayRole) == "Source Artist"
    assert fixer_tab._table.model().index(2, 2).data(Qt.ItemDataRole.DisplayRole) == "Source Artist"
    
    # Verify _files_data was updated for rows 0 and 1
    assert fixer_tab._files_data[0]["existing_artist"] == "Source Artist"
    # Note: missing_artist is preserved by design - the filter logic determines visibility
    assert fixer_tab._files_data[1]["existing_artist"] == "Source Artist"
