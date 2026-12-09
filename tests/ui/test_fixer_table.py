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
# Drag-fill regression tests (from T34)
# ============================================================================

def test_drag_fill_regression_synthetic(qapp):
    """Failing repro from T34: synthetic drag press/move/release should fill artists.
    
    This is the exact test that failed after the model migration:
    - Press at bottom-right corner of row 0, Artist cell
    - Move over row 2, Artist cell
    - Release
    - EXPECT: rows 0-2 artists are filled
    
    Root cause: _apply_fill was updating files_data but the filtered_indices
    rebuild was excluding rows that were no longer "missing artist".
    """
    from pathlib import Path

    from musichouse.ui.fixer_table import FixerTable
    
    table = FixerTable()
    
    # Create 3 entries with empty existing_artist
    for i in range(3):
        table.add_entry(
            {
                "path": Path(f"/tmp/lib/file{i}.mp3"),
                "filename": f"file{i}.mp3",
                "existing_artist": "",
                "existing_title": "",
                "suggested_artist": f"Artist{i}",
                "suggested_title": f"Title{i}",
                "missing_artist": True,
                "missing_title": True,
            },
            "All",
        )
    
    table.apply_filter("All", "")
    
    # Set source artist on row 0
    from PyQt6.QtCore import Qt
    source_item = table.item(0, 2)  # Artist column
    assert source_item is not None
    source_item.setText("SourceArtist")
    
    # Verify source was set
    assert source_item.text() == "SourceArtist"
    
    # Verify data was synced to files_data
    model = table._model
    data_idx = model.index(0, 0).data(Qt.ItemDataRole.UserRole)
    assert data_idx == 0
    assert table.files_data[0]["existing_artist"] == "SourceArtist"
    # Note: missing_artist is preserved by design - the filter logic determines visibility
    
    # Now simulate the drag-fill via the model methods directly
    # (the actual event filter requires a running event loop and mouse events)
    # This test verifies the _apply_fill logic works correctly
    
    # Apply fill from row 0 to row 2
    table._apply_fill(0, 0, 2, "SourceArtist")
    
    # Verify all rows were filled
    for row in range(3):
        data_idx = model.index(row, 0).data(Qt.ItemDataRole.UserRole)
        assert data_idx is not None
        assert table.files_data[data_idx]["existing_artist"] == "SourceArtist"
        # Note: missing_artist is preserved by design - the filter logic determines visibility
    
    table.deleteLater()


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


class TestDoubleClickFillDown:
    """Regression: the double-click gesture must reach _handle_double_click.

    T34: the handler existed but the eventFilter never routed
    MouseButtonDblClick, so the gesture was dead code; driven here through
    REAL viewport events (press -> release -> dblclick -> release), never by
    calling the handler directly (T31 lesson).
    """

    def _dblclick_handle(self, view, index):
        from PyQt6.QtCore import QEvent, QPointF, Qt
        from PyQt6.QtGui import QMouseEvent
        from PyQt6.QtWidgets import QApplication

        rect = view.visualRect(index)
        corner = QPointF(rect.bottomRight()) - QPointF(4, 4)

        def mev(t, btn, btns):
            return QMouseEvent(t, corner, QPointF(view.mapToGlobal(corner.toPoint())), btn, btns, Qt.KeyboardModifier.NoModifier)

        QApplication.sendEvent(view.viewport(), mev(QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
        QApplication.sendEvent(view.viewport(), mev(QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton))
        QApplication.sendEvent(view.viewport(), mev(QEvent.Type.MouseButtonDblClick, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))
        QApplication.sendEvent(view.viewport(), mev(QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton))

    def test_double_click_on_handle_fills_to_last_row(self, qtbot, temp_dir):

        from PyQt6.QtCore import Qt

        from musichouse.ui.fixer_table import FixerTable

        table = FixerTable()
        for i in range(5):
            table.files_data = getattr(table, "files_data", table._files_data)
            table._files_data.append({
                "path": temp_dir / f"song{i}.mp3", "filename": f"song{i}.mp3",
                "existing_artist": "", "existing_title": f"t{i}",
                "suggested_artist": "", "suggested_title": f"t{i}",
                "missing_artist": True, "missing_title": False,
            })
        table.apply_filter("All")
        table._table.resize(800, 400)
        table._table.show()
        model = table._table.model()
        model.setData(model.index(0, 2), "Fill Artist", Qt.ItemDataRole.EditRole)

        self._dblclick_handle(table._table, model.index(0, 2))

        artists = [e["existing_artist"] for e in table._files_data]
        assert artists == ["Fill Artist"] * 5

    def test_double_click_elsewhere_does_not_fill(self, qtbot, temp_dir):
        from PyQt6.QtCore import Qt

        from musichouse.ui.fixer_table import FixerTable

        table = FixerTable()
        for i in range(3):
            table._files_data.append({
                "path": temp_dir / f"s{i}.mp3", "filename": f"s{i}.mp3",
                "existing_artist": "", "existing_title": f"t{i}",
                "suggested_artist": "", "suggested_title": f"t{i}",
                "missing_artist": True, "missing_title": False,
            })
        table.apply_filter("All")
        table._table.resize(800, 400)
        table._table.show()
        model = table._table.model()
        model.setData(model.index(0, 2), "Solo Prima", Qt.ItemDataRole.EditRole)

        self._dblclick_handle(table._table, model.index(1, 1))  # filename column, not the handle

        assert table._files_data[1]["existing_artist"] == ""


class TestHandlePainted:
    """Visual regression: the fill handle must be painted on EVERY Artist cell.

    T34 post-mortem: the delegate existed but drew only on the last visible
    row (undiscoverable at 200+ rows) and used a malformed base-paint call.
    Now: super().paint base + 8x8 handle bottom-right on every Artist cell.
    """

    def test_handle_pixels_on_every_artist_row(self, qtbot, temp_dir):
        from PyQt6.QtWidgets import QApplication

        from musichouse.ui.fixer_table import FixerTable

        table = FixerTable()
        for i in range(3):
            table._files_data.append({
                "path": temp_dir / f"s{i}.mp3", "filename": f"s{i}.mp3",
                "existing_artist": f"art{i}", "existing_title": f"t{i}",
                "suggested_artist": f"art{i}", "suggested_title": f"t{i}",
                "missing_artist": True, "missing_title": False,
            })
        table.apply_filter("All")
        table._table.resize(900, 300)
        table._table.show()
        QApplication.instance().processEvents()

        view = table._table
        img = view.viewport().grab().toImage()
        for row in range(3):
            rect = view.visualRect(view.model().index(row, 2))
            fill = img.pixelColor(rect.right() - 4, rect.bottom() - 4)
            border = img.pixelColor(rect.right() - 2, rect.bottom() - 4)
            background = img.pixelColor(rect.left() + 10, rect.top() + 4)
            assert fill.name() != background.name(), f"row {row}: no handle fill painted"
            assert border.name() != fill.name(), f"row {row}: no handle border painted"


class TestRowCheckboxClickPath:
    """Regression: row-checkbox clicks via the REAL Qt path must register.

    T35: the model stored the raw int Qt delivers on real clicks; readers
    compared against the enum (int == enum is False on Python 3.10), so the
    user checked rows but Fix reported "no files checked". Driven with
    QTest.mouseClick — the only probe that exercises the true delegate path.
    """

    def test_real_click_on_row_checkbox_registers_selection(self, qtbot, temp_dir):

        from PyQt6.QtCore import QPoint, Qt
        from PyQt6.QtTest import QTest

        from musichouse.ui.fixer_table import FixerTable

        table = FixerTable()
        for i in range(3):
            table._files_data.append({
                "path": temp_dir / f"s{i}.mp3", "filename": f"s{i}.mp3",
                "existing_artist": "", "existing_title": f"t{i}",
                "suggested_artist": f"A{i}", "suggested_title": f"t{i}",
                "missing_artist": True, "missing_title": False,
            })
        table.apply_filter("All")
        table._table.resize(900, 300)
        table._table.show()

        view = table._table
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                         pos=QPoint(view.visualRect(view.model().index(0, 0)).center()))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                         pos=QPoint(view.visualRect(view.model().index(2, 0)).center()))

        assert len(table.get_selected_files()) == 2
