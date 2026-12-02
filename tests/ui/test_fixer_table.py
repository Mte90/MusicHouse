"""Direct unit tests for FixerTable (table engine extracted from FixerTab).

The bulk of FixerTable behavior is exercised through the FixerTab tests
(tests/ui/test_fixer_tab.py) via the shell's delegation; these tests cover
the seams only reachable on a standalone FixerTable.
"""
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QTableWidget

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
    return table


def test_eager_init(qapp):
    """A freshly constructed FixerTable has all widgets ready (no lazy members)."""
    table = FixerTable()
    assert isinstance(table.table, QTableWidget)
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
    item = fixer_table.table.item(0, 2)
    assert item is not None

    fixer_table._highlight_fill_range(0, 0)
    fixer_table._clear_fill_highlight()

    # The entry has missing_artist=True and no valid original background,
    # so the foreground must be restored to red
    assert item.foreground().color().name().lower() == "#ff0000"
