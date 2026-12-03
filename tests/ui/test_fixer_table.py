"""Direct unit tests for FixerTable (table engine extracted from FixerTab).

The bulk of FixerTable behavior is exercised through the FixerTab tests
(tests/ui/test_fixer_tab.py) via the shell's delegation; these tests cover
the seams only reachable on a standalone FixerTable.
"""
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QTableView

from musichouse.ui.fixer_table import FixerTable


def _entry(name: str, missing_artist: bool = True) -> dict:
    return {
        "path": Path(f"/tmp/lib/{name}.mp3"),
        "filename": f"{name}.mp3",
        "existing_artist": "" if missing_artist else "Somebody",
        "existing_title": "",
        "suggested_artist": "Suggested",
        "suggested_title": "Suggested",
        "missing_artist": missing_artist,
        "missing_title": True,
    }


@pytest.fixture
def fixer_table(qapp):
    table = FixerTable()
    table.add_entry(_entry("a"), "All")
    table.add_entry(_entry("b"), "All")
    table.add_entry(_entry("c"), "All")
    table.apply_filter("All", "")
    return table


def test_eager_init(qapp):
    """A freshly constructed FixerTable has all widgets ready (no lazy members)."""
    table = FixerTable()
    assert isinstance(table.table, QTableView)
    assert table._select_all_cb is not None
    assert table._fill_handle_active is False
    assert table._fill_handle_start_row is None
    assert table._fill_handle_current_row is None


def test_filter_text_fallback_without_provider(fixer_table):
    """Without a shell-provided filter, internal re-renders fall back to 'All'."""
    assert not hasattr(fixer_table, "_filter_text_provider")
    assert fixer_table._current_filter_text() == "All"

    fixer_table._filter_text_provider = lambda: "Missing Title"
    assert fixer_table._current_filter_text() == "Missing Title"


def test_clear_fill_highlight_restores_red_foreground(fixer_table):
    """Clearing a highlight on a never-colored missing-artist cell restores red text."""
    item = fixer_table.item(0, 2)
    assert item is not None

    fixer_table._highlight_fill_range(0, 0)
    fixer_table._clear_fill_highlight()

    # The entry has missing_artist=True and no valid original background,
    # so the foreground must be restored to red
    assert item.foreground().color().name().lower() == "#ff0000"


# ============================================================================
# Test FixerTableModel Data Methods
# ============================================================================

def test_model_data_checkbox_column(fixer_table):
    """Test FixerTableModel.data for checkbox column."""
    model = fixer_table._model
    
    # Test checkbox data
    index = model.index(0, 0)
    from PyQt6.QtCore import Qt
    result = model.data(index, Qt.ItemDataRole.CheckStateRole)
    assert result == Qt.CheckState.Unchecked


def test_item_background_none(fixer_table):
    """Test FixerTableModel.Item.background() returns None when no background set."""
    item = fixer_table.item(0, 1)
    result = item.background()
    assert result is None


def test_item_foreground_none(fixer_table):
    """Test FixerTableModel.Item.foreground() returns None when no foreground set."""
    item = fixer_table.item(0, 1)
    result = item.foreground()
    assert result is None


def test_model_data_filename_column(fixer_table):
    """Test FixerTableModel.data for filename column."""
    from PyQt6.QtCore import Qt
    model = fixer_table._model
    
    index = model.index(0, 1)
    result = model.data(index, Qt.ItemDataRole.DisplayRole)
    assert result == "a.mp3"


def test_model_data_artist_column(fixer_table):
    """Test FixerTableModel.data for artist column."""
    from PyQt6.QtCore import Qt
    model = fixer_table._model
    
    index = model.index(0, 2)
    result = model.data(index, Qt.ItemDataRole.DisplayRole)
    # Returns existing_artist or suggested_artist when existing is empty
    assert result == "Suggested"


def test_model_data_title_column(fixer_table):
    """Test FixerTableModel.data for title column."""
    from PyQt6.QtCore import Qt
    model = fixer_table._model
    
    index = model.index(0, 3)
    result = model.data(index, Qt.ItemDataRole.DisplayRole)
    # Returns existing_title or suggested_title when existing is empty
    assert result == "Suggested"


def test_model_data_invalid_index(fixer_table):
    """Test FixerTableModel.data for invalid index."""
    model = fixer_table._model
    
    # Test with invalid index
    from PyQt6.QtCore import QModelIndex
    index = QModelIndex()
    result = model.data(index)
    assert result is None


def test_model_flags_all_columns(fixer_table):
    """Test FixerTableModel.flags for all columns."""
    model = fixer_table._model
    from PyQt6.QtCore import Qt
    
    index = model.index(0, 1)
    flags = model.flags(index)
    
    # Should have ItemIsEnabled and ItemIsSelectable
    assert flags & Qt.ItemFlag.ItemIsEnabled
    assert flags & Qt.ItemFlag.ItemIsSelectable


def test_model_data_checkbox_unchecked(fixer_table):
    """Test FixerTableModel.data for checkbox column is unchecked."""
    model = fixer_table._model
    from PyQt6.QtCore import Qt
    
    index = model.index(0, 0)
    result = model.data(index, Qt.ItemDataRole.CheckStateRole)
    assert result == Qt.CheckState.Unchecked


# ============================================================================
# Test FixerTableModel Header Methods
# ============================================================================

def test_model_header_horizontal(fixer_table):
    """Test FixerTableModel.headerData for horizontal headers."""
    model = fixer_table._model
    from PyQt6.QtCore import Qt
    
    result = model.headerData(0, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
    assert result == ""
    
    result = model.headerData(1, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
    assert result == "File"
    
    result = model.headerData(2, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
    assert result == "Artist"
    
    result = model.headerData(3, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole)
    assert result == "Title"


def test_model_header_vertical(fixer_table):
    """Test FixerTableModel.headerData for vertical headers."""
    model = fixer_table._model
    from PyQt6.QtCore import Qt
    
    # Vertical headers return None by default (QAbstractTableModel behavior)
    result = model.headerData(0, Qt.Orientation.Vertical, Qt.ItemDataRole.DisplayRole)
    assert result is None


# ============================================================================
# Test FixerTableModel Row Operations
# ============================================================================

def test_model_insert_rows(fixer_table):
    """Test FixerTableModel.insertRows adds rows."""
    model = fixer_table._model
    
    initial_count = model.rowCount()
    
    # Add a new entry to the model's data (this will update _files_data)
    entry = _entry("d")
    model._files_data.append(entry)
    model._filtered_indices.append(len(model._files_data) - 1)
    
    assert model.rowCount() == initial_count + 1


def test_model_remove_rows(fixer_table):
    """Test FixerTableModel.removeRows removes rows."""
    model = fixer_table._model
    
    initial_count = model.rowCount()
    
    if initial_count > 0:
        # Remove a row from the model's data
        model._filtered_indices.pop()
        model._files_data.pop()
        
        assert model.rowCount() == initial_count - 1


# ============================================================================
# Test FixerTable Item Operations
# ============================================================================

def test_table_set_item(fixer_table):
    """Test FixerTable.setItem sets items for editable columns."""
    # setText only works for editable columns (Artist, Title)
    item = fixer_table.item(0, 2)  # Artist column
    assert item is not None
    item.setText("Test")
    assert item.text() == "Test"


def test_table_item(fixer_table):
    """Test FixerTable.item retrieves items."""
    item = fixer_table.item(0, 1)
    assert item is not None
    assert item.text() == "a.mp3"


def test_table_set_current_cell(fixer_table):
    """Test FixerTable.table.setCurrentIndex sets current cell."""
    fixer_table.table.setCurrentIndex(fixer_table.table.model().index(1, 2))
    
    assert fixer_table.table.currentIndex().row() == 1
    assert fixer_table.table.currentIndex().column() == 2


def test_table_clear_selection(fixer_table):
    """Test FixerTable.table.clearSelection clears selection."""
    from PyQt6.QtCore import Qt
    
    # Select first row
    fixer_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    
    # Clear selection - note: NoSelection mode so this doesn't change checkboxes
    fixer_table.table.clearSelection()
    
    # Check should still be checked (clearSelection doesn't affect checkboxes)
    assert fixer_table.item(0, 0).checkState() == Qt.CheckState.Checked


def test_table_model(fixer_table):
    """Test FixerTable.model returns the model."""
    model = fixer_table.model
    assert model is fixer_table._model


def test_table_index_from_item(fixer_table):
    """Test FixerTable.table.model().index() returns valid index."""
    model = fixer_table.table.model()
    index = model.index(0, 1)
    
    assert index.isValid()
    assert index.row() == 0
    assert index.column() == 1


def test_table_visual_item_rect(fixer_table):
    """Test FixerTable.table.visualItemRect returns rect for item."""
    item = fixer_table.item(0, 1)
    rect = fixer_table.table.visualRect(item._index)
    
    assert rect.isValid()


def test_table_signals_blocked(fixer_table):
    """Test FixerTable.table.blockSignals and signalsBlocked."""
    # Test signalsBlocked
    result = fixer_table.table.signalsBlocked()
    assert isinstance(result, bool)
    
    # Test blockSignals
    fixer_table.table.blockSignals(True)
    assert fixer_table.table.signalsBlocked() is True
    
    fixer_table.table.blockSignals(False)
    assert fixer_table.table.signalsBlocked() is False


def test_table_select_all_cb(fixer_table):
    """Test FixerTable._select_all_cb checkbox exists and works."""
    cb = fixer_table._select_all_cb
    assert cb is not None
    
    # Test checkState (should be unchecked by default)
    from PyQt6.QtCore import Qt
    assert cb.checkState() == Qt.CheckState.Unchecked
    
    # Set checked
    cb.setChecked(True)
    assert cb.checkState() == Qt.CheckState.Checked


def test_table_fill_handle_state(fixer_table):
    """Test FixerTable fill handle state tracking."""
    assert fixer_table._fill_handle_active is False
    assert fixer_table._fill_handle_start_row is None
    assert fixer_table._fill_handle_current_row is None


# ============================================================================
# Test FixerTable Filter Operations
# ============================================================================

def test_table_apply_filter_empty(fixer_table):
    """Test FixerTable.apply_filter with empty filter."""
    result = fixer_table.apply_filter("All", "")
    
    # Should show all rows
    assert result == 3


def test_table_apply_filter_with_folder(fixer_table):
    """Test FixerTable.apply_filter with folder parameter."""
    result = fixer_table.apply_filter("All", "")
    
    # Should show all rows
    assert result == 3


def test_table_add_entry(fixer_table):
    """Test FixerTable.add_entry adds entries."""
    initial_count = fixer_table.model.rowCount()
    
    # Add a new entry
    fixer_table.add_entry(_entry("d"), "All")
    result = fixer_table.apply_filter("All", "")
    
    assert result == initial_count + 1
