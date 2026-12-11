"""Tests for the 'My tastes' genre flow in AITab.

Drives the real widget paths (button clicks, checkbox toggles) with the
cache mocked at its call-time import site and the workers/AIClient mocked
in the owning module.
"""

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtWidgets import QApplication, QCheckBox

from musichouse.ui.ai_tab import AITab


@pytest.fixture
def app(qtbot):
    """Provide a QApplication instance."""
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ai_tab(app, qtbot):
    """Create AITab instance for testing."""
    tab = AITab()
    qtbot.addWidget(tab)
    return tab


def _mock_cache(mock_cls, artists_with_counts, genres):
    cache = mock_cls.return_value
    cache.get_all_artists.return_value = artists_with_counts
    cache.get_all_artist_genres.return_value = genres
    return cache


def _checkbox_labels(ai_tab):
    """Genre checkbox texts currently in the scroll layout (spacer excluded)."""
    layout = ai_tab._genre_checkboxes_layout
    labels = []
    for i in range(layout.count()):
        widget = layout.itemAt(i).widget()
        if isinstance(widget, QCheckBox):
            labels.append(widget.text())
    return labels


@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_load_populates_checkboxes_status_and_buttons(mock_cls, ai_tab):
    cache = _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist B", 80), ("Artist C", 5)],
        {"Artist A": ["rock"], "Artist B": ["rock", "jazz"]},
    )

    ai_tab._load_genres_button.click()

    labels = _checkbox_labels(ai_tab)
    assert "rock (2)" in labels
    assert "jazz (1)" in labels
    assert ai_tab._load_genres_status.text() == "2 genres · 3 artists (1 without a genre)"
    assert ai_tab._categorize_missing_button.isEnabled()  # Artist C uncategorized
    assert not ai_tab._find_similar_from_genres_button.isEnabled()
    cache.close.assert_called_once()


@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_toggle_enables_and_disables_find_similar(mock_cls, ai_tab):
    _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist B", 80)],
        {"Artist A": ["rock"], "Artist B": ["rock"]},
    )
    ai_tab._load_genres_button.click()

    rock = ai_tab._genre_checkboxes_layout.itemAt(0).widget()
    rock.setChecked(True)
    assert ai_tab._find_similar_from_genres_button.isEnabled()
    rock.setChecked(False)
    assert not ai_tab._find_similar_from_genres_button.isEnabled()


@patch("musichouse.ui.ai_tab.SuggestWorker")
@patch("musichouse.ui.ai_tab.AIClient")
@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_find_similar_disables_buttons_and_sets_flow_state(mock_cls, mock_client_cls, mock_worker_cls, ai_tab):
    cache = _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist B", 80)],
        {"Artist A": ["rock"], "Artist B": ["rock"]},
    )
    ai_tab._load_genres_button.click()
    ai_tab._genre_checkboxes_layout.itemAt(0).widget().setChecked(True)

    ai_tab._find_similar_from_genres_button.click()

    # Buttons disabled while the search runs
    assert not ai_tab._load_genres_button.isEnabled()
    assert not ai_tab._categorize_missing_button.isEnabled()
    assert not ai_tab._find_similar_from_genres_button.isEnabled()
    # T45 semantics: prompt-specific run, cache present for filtering, no writes
    assert ai_tab._custom_run is True
    assert ai_tab._current_suggestions == {}
    assert ai_tab._suggestion_cache is cache
    # Seeds: artists of the selected genre, count desc; genres_map from bulk data
    args, kwargs = mock_worker_cls.call_args
    assert args[0] == ["Artist A", "Artist B"]
    assert kwargs["genres_map"] == {"Artist A": ["rock"], "Artist B": ["rock"]}
    assert kwargs["extra_context"] is None  # empty guidance line

    # Completion restores the buttons and closes the cache
    ai_tab._on_suggest_finished()
    assert ai_tab._load_genres_button.isEnabled()
    assert ai_tab._find_similar_from_genres_button.isEnabled()
    assert cache.close.called


@patch("musichouse.ui.ai_tab.QMessageBox")
@patch("musichouse.ui.ai_tab.CategorizeWorker")
@patch("musichouse.ui.ai_tab.AIClient")
@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_categorize_flow_closes_cache_and_restores_ui(mock_cls, mock_client_cls, mock_worker_cls, mock_qmb, ai_tab):
    mock_qmb.question.return_value = mock_qmb.StandardButton.Yes
    cache = _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist C", 5)],
        {"Artist A": ["rock"]},
    )
    ai_tab._load_genres_button.click()
    assert ai_tab._categorize_missing_button.isEnabled()

    ai_tab._categorize_missing_button.click()

    # Buttons disabled while the worker runs; cache tracked for closing
    assert not ai_tab._load_genres_button.isEnabled()
    assert not ai_tab._categorize_missing_button.isEnabled()
    mock_worker_cls.assert_called_once()
    # Crash guard: the worker must be referenced on self, never a local
    # variable - Python would garbage-collect the QThread mid-run
    assert ai_tab._worker is mock_worker_cls.return_value
    assert ai_tab._categorize_cache is cache

    # Error path: cache closed, message shown, buttons restored.
    # close was already called once by the Load step, so the error path makes 2.
    ai_tab._on_categorize_error("boom")
    assert cache.close.call_count == 2
    assert "boom" in ai_tab._load_genres_status.text()
    assert ai_tab._load_genres_button.isEnabled()

    # Finish path: closes the cache and reloads genres from the updated data
    cache.get_all_artist_genres.return_value = {"Artist A": ["rock"], "Artist C": ["pop"]}
    ai_tab._categorize_cache = cache
    ai_tab._on_categorization_finished({"Artist C": ["pop"]})
    assert "2 genres" in ai_tab._load_genres_status.text()
    # No uncategorized artists left: categorize button stays disabled
    assert not ai_tab._categorize_missing_button.isEnabled()
    assert ai_tab._load_genres_button.isEnabled()


@patch("musichouse.ui.ai_tab.QMessageBox")
@patch("musichouse.ui.ai_tab.CategorizeWorker")
@patch("musichouse.ui.ai_tab.AIClient")
@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_categorize_confirmation_declined_does_not_start(mock_cls, mock_client_cls, mock_worker_cls, mock_qmb, ai_tab):
    mock_qmb.question.return_value = mock_qmb.StandardButton.No
    _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist C", 5)],
        {"Artist A": ["rock"]},
    )
    ai_tab._load_genres_button.click()

    ai_tab._categorize_missing_button.click()

    mock_worker_cls.assert_not_called()
    assert ai_tab._categorize_missing_button.isEnabled()


@patch("musichouse.ui.ai_tab.QMessageBox")
@patch("musichouse.ui.ai_tab.CategorizeWorker")
@patch("musichouse.ui.ai_tab.AIClient")
@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_categorize_guard_blocks_while_a_request_runs(mock_cls, mock_client_cls, mock_worker_cls, mock_qmb, ai_tab):
    mock_qmb.question.return_value = mock_qmb.StandardButton.Yes
    _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist C", 5)],
        {"Artist A": ["rock"]},
    )
    ai_tab._load_genres_button.click()

    running = MagicMock()
    running.isRunning.return_value = True
    ai_tab._worker = running

    ai_tab._categorize_missing_button.click()

    mock_worker_cls.assert_not_called()
    assert "already in progress" in ai_tab._load_genres_status.text()


@patch("musichouse.ui.ai_tab.SuggestWorker")
@patch("musichouse.ui.ai_tab.AIClient")
@patch("musichouse.leaderboard_cache.LeaderboardCache")
def test_find_similar_guard_blocks_while_a_request_runs(mock_cls, mock_client_cls, mock_worker_cls, ai_tab):
    _mock_cache(
        mock_cls,
        [("Artist A", 100), ("Artist B", 80)],
        {"Artist A": ["rock"], "Artist B": ["rock"]},
    )
    ai_tab._load_genres_button.click()
    ai_tab._genre_checkboxes_layout.itemAt(0).widget().setChecked(True)

    running = MagicMock()
    running.isRunning.return_value = True
    ai_tab._worker = running

    ai_tab._find_similar_from_genres_button.click()

    mock_worker_cls.assert_not_called()
    assert "already in progress" in ai_tab._load_genres_status.text()


def test_cancel_stops_the_active_worker(ai_tab):
    running = MagicMock()
    ai_tab._worker = running

    ai_tab._cancel_request()

    running.stop.assert_called_once()
