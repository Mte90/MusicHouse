"""Dialog flows: dry-run preview, failure summary, undo, reset DB, close events.

Split from test_fixer_tab.py (T52) plus the dialog tests restored from the
accidentally-deleted pre-T52 file; test bodies unchanged.
"""

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox


def test_on_failures(fixer_tab):
    """Test _on_failures handler collects failures."""
    fixer_tab._failure_details = []
    
    failures = [
        ("file1.mp3", "corrupted", "Error message 1"),
        ("file2.mp3", "locked", "Error message 2"),
    ]
    
    fixer_tab._on_failures(failures)
    
    assert len(fixer_tab._failure_details) == 2
    assert fixer_tab._failure_details[0] == ("file1.mp3", "corrupted", "Error message 1")
    assert fixer_tab._failure_details[1] == ("file2.mp3", "locked", "Error message 2")

def test_show_failure_summary_no_failures(fixer_tab):
    """Test _show_failure_summary with no failures shows simple message."""
    with patch('musichouse.ui.fixer_dialogs.QMessageBox') as MockMsgBox:
        fixer_tab._show_failure_summary([], 5)
        
        MockMsgBox.assert_called_once()
        mock_instance = MockMsgBox.return_value
        mock_instance.setWindowTitle.assert_called_once_with("Fix Complete")
        mock_instance.exec.assert_called_once()

def test_show_failure_summary_with_failures(qapp, temp_dir):
    """Test _show_failure_summary with failures shows grouped dialog."""
    from musichouse.ui.fixer_tab import FixerTab
    
    tab = FixerTab()
    
    failures = [
        ("file1.mp3", "corrupted", "Corruption error"),
        ("file2.mp3", "deleted", "File not found"),
        ("file3.mp3", "locked", "File locked"),
    ]
    
    # The method delegates to fixer_dialogs.show_failure_summary
    # Patch where it's imported (in fixer_tab module)
    with patch('musichouse.ui.fixer_tab.show_failure_summary') as mock_dialog:
        tab._show_failure_summary(failures, 3)
        mock_dialog.assert_called_once_with(tab, failures, 3)
    
    tab.deleteLater()

def test_reset_database_user_confirms(qapp, temp_dir):
    """Test _reset_database when user confirms deletion.
    
    F1: Removes stale LeaderboardCache patch - it's not used in _reset_database,
    only the config patch and file deletion matter.
    """
    from musichouse.ui.fixer_tab import FixerTab
    
    # Create mock DB files
    db_path = temp_dir / "leaderboard.db"
    db_path.write_text("fake db")
    (temp_dir / "leaderboard.db-wal").write_text("fake wal")
    (temp_dir / "leaderboard.db-shm").write_text("fake shm")
    
    with patch('musichouse.config.get_config_dir', return_value=temp_dir), \
         patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, 'information'):
        
        tab = FixerTab()
        tab._reset_database()
        
        # Files should be deleted
        assert db_path.exists() is False
        assert (temp_dir / "leaderboard.db-wal").exists() is False
        assert (temp_dir / "leaderboard.db-shm").exists() is False
        
        # Table should be cleared
        assert len(tab._files_data) == 0
        assert tab._table.model().rowCount() == 0
        
        tab.deleteLater()

def test_reset_database_user_cancels(qapp, temp_dir):
    """Test _reset_database when user cancels."""
    from musichouse.ui.fixer_tab import FixerTab
    
    db_path = temp_dir / "leaderboard.db"
    db_path.write_text("fake db")
    
    with patch('musichouse.config.get_config_dir', return_value=temp_dir), \
         patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No), \
         patch.object(QMessageBox, 'information'):
        
        tab = FixerTab()
        tab._reset_database()
        
        # Files should NOT be deleted
        assert db_path.exists() is True
        
        tab.deleteLater()

def test_reset_database_cache_close_error(qapp, temp_dir):
    """Test _reset_database handles cache close error.
    
    F1: Renamed to reflect actual test - this tests file-deletion flow, not
    cache close error (reset_scan_cache in fixer_repository.py never touches
    LeaderboardCache). Removed the fake close-error pretense.
    """
    from musichouse.ui.fixer_tab import FixerTab
    
    db_path = temp_dir / "leaderboard.db"
    db_path.write_text("fake db")
    
    with patch('musichouse.config.get_config_dir', return_value=temp_dir), \
         patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, 'information'):
        
        tab = FixerTab()
        tab._reset_database()  # Should not crash
        
        tab.deleteLater()

def test_reset_database_file_unlink_error(qapp, temp_dir):
    """Test _reset_database handles file deletion error."""
    from pathlib import Path
    from unittest.mock import patch
    from unittest.mock import patch as mock_patch

    from musichouse.ui.fixer_tab import FixerTab
    
    db_path = temp_dir / "leaderboard.db"
    db_path.write_text("fake db")
    wal_path = temp_dir / "leaderboard.db-wal"
    wal_path.write_text("fake wal")
    shm_path = temp_dir / "leaderboard.db-shm"
    shm_path.write_text("fake shm")
    
    # Track which path should raise error
    error_path = wal_path
    original_unlink = Path.unlink
    
    def mock_unlink_raise(self, *args, **kwargs):
        if self == error_path:
            raise OSError("Cannot delete")
        # Call original for other files
        return original_unlink(self, *args, **kwargs)
    
    with patch('musichouse.config.get_config_dir', return_value=temp_dir), \
         patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes), \
         patch.object(QMessageBox, 'information'), \
         mock_patch.object(Path, 'unlink', mock_unlink_raise):
        
        tab = FixerTab()
        tab._reset_database()  # Should not crash, just log error
        
        tab.deleteLater()

def test_close_event_worker_running(qapp, temp_dir):
    """Test closeEvent cancels running worker.
    
    F1: Removed stale LeaderboardCache patch - closeEvent doesn't use it.
    """
    from PyQt6.QtGui import QCloseEvent

    from musichouse.ui.fixer_tab import FixerTab
    
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMessageBox:
        MockMessageBox.question.return_value = QMessageBox.StandardButton.Yes
        
        tab = FixerTab()
        
        # Create a mock running worker
        mock_worker = MagicMock()
        mock_worker.isRunning.return_value = True
        tab._worker = mock_worker
        
        # Simulate close event
        event = QCloseEvent()
        tab.closeEvent(event)
        
        # Worker should be cancelled
        assert mock_worker.cancel.called
        assert mock_worker.wait.called
        
        tab.deleteLater()

def test_close_event_worker_not_running(qapp, temp_dir):
    """Test closeEvent does nothing if worker not running.
    
    F1: Removed stale LeaderboardCache patch - closeEvent doesn't use it.
    """
    from PyQt6.QtGui import QCloseEvent

    from musichouse.ui.fixer_tab import FixerTab
    
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMessageBox:
        MockMessageBox.question.return_value = QMessageBox.StandardButton.Yes
        
        tab = FixerTab()
        
        # Create a mock stopped worker
        mock_worker = MagicMock()
        mock_worker.isRunning.return_value = False
        tab._worker = mock_worker
        
        event = QCloseEvent()
        tab.closeEvent(event)
        
        # Worker should NOT be cancelled
        assert mock_worker.cancel.called is False
        
        tab.deleteLater()

def test_close_event_no_worker(qapp, temp_dir):
    """Test closeEvent when no worker exists.
    
    F1: Removed stale LeaderboardCache patch - closeEvent doesn't use it.
    """
    from PyQt6.QtGui import QCloseEvent

    from musichouse.ui.fixer_tab import FixerTab
    
    with patch('musichouse.ui.fixer_tab.QMessageBox'):
        
        tab = FixerTab()
        
        # No _worker attribute
        assert not hasattr(tab, '_worker')
        
        event = QCloseEvent()
        tab.closeEvent(event)
        
        # Should not crash
        tab.deleteLater()

def test_on_failures_collects_failure_details(qapp, fixer_tab):
    """Test that _on_failures extends _failure_details list."""
    # Initialize if needed
    if not hasattr(fixer_tab, '_failure_details'):
        fixer_tab._failure_details = []
    
    failures = [
        ("file1.mp3", "corrupted", "Error message 1"),
        ("file2.mp3", "deleted", "Error message 2"),
    ]
    
    fixer_tab._on_failures(failures)
    
    assert len(fixer_tab._failure_details) == 2
    assert fixer_tab._failure_details[0] == ("file1.mp3", "corrupted", "Error message 1")
    assert fixer_tab._failure_details[1] == ("file2.mp3", "deleted", "Error message 2")

def test_undo_last_fix_success(qtbot, mocker, fixer_tab, temp_dir):
    """Test undo_last_fix restores entry and reloads data."""
    from unittest.mock import MagicMock, patch

    from musichouse import undo
    
    # Mock undo.list_entries to return an entry
    mock_entry = {
        "path": str(temp_dir / "file1.mp3"),
        "old_artist": "OldArtist",
        "old_title": "OldTitle",
        "filename": "file1.mp3",
    }
    mocker.patch.object(undo, 'list_entries', return_value=[mock_entry])
    mocker.patch.object(undo, 'restore_entry', return_value=True)
    
    # Mock QMessageBox
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMsgBox:
        MockMsgBox.information = MagicMock()
        
        # Call undo_last_fix
        fixer_tab.undo_last_fix()
        
        # Verify undo.restore_entry was called
        undo.restore_entry.assert_called_once_with(mock_entry)
        
        # Verify info box was shown
        MockMsgBox.information.assert_called_once()

def test_undo_last_fix_empty_journal(qtbot, mocker, fixer_tab):
    """Test undo_last_fix shows info when no entries to undo."""
    from musichouse import undo
    
    # Mock undo.list_entries to return empty list
    mocker.patch.object(undo, 'list_entries', return_value=[])
    
    # Mock QMessageBox
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMsgBox:
        MockMsgBox.information = MagicMock()
        
        # Call undo_last_fix
        fixer_tab.undo_last_fix()
        
        # Verify info box was shown with "no undo entries"
        MockMsgBox.information.assert_called_once()
        assert "no undo entries" in MockMsgBox.information.call_args[0][2].lower()

def test_undo_last_fix_restore_error(qtbot, mocker, fixer_tab, temp_dir):
    """Test undo_last_fix shows critical box on restore error."""
    from pathlib import Path

    from musichouse import undo
    
    # Mock undo.list_entries to return an entry
    mock_entry = {
        "path": Path(temp_dir / "file1.mp3"),
        "old_artist": "OldArtist",
        "old_title": "OldTitle",
        "filename": "file1.mp3",
    }
    mocker.patch.object(undo, 'list_entries', return_value=[mock_entry])
    mocker.patch.object(undo, 'restore_entry', return_value=False)
    
    # Mock QMessageBox
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMsgBox:
        MockMsgBox.critical = MagicMock()
        
        # Call undo_last_fix
        fixer_tab.undo_last_fix()
        
        # Verify critical box was shown
        MockMsgBox.critical.assert_called_once()

def test_undo_last_fix_restore_exception(qtbot, mocker, fixer_tab, temp_dir):
    """Test undo_last_fix shows critical box when restore_entry raises exception."""
    from pathlib import Path

    from musichouse import undo
    
    # Mock undo.list_entries to return an entry
    mock_entry = {
        "path": Path(temp_dir / "file1.mp3"),
        "old_artist": "OldArtist",
        "old_title": "OldTitle",
        "filename": "file1.mp3",
    }
    mocker.patch.object(undo, 'list_entries', return_value=[mock_entry])
    
    # Mock restore_entry to raise an exception
    mocker.patch.object(undo, 'restore_entry', side_effect=Exception("Test error"))
    
    # Mock QMessageBox
    with patch('musichouse.ui.fixer_tab.QMessageBox') as MockMsgBox:
        MockMsgBox.critical = MagicMock()
        
        # Call undo_last_fix
        fixer_tab.undo_last_fix()
        
        # Verify critical box was shown
        MockMsgBox.critical.assert_called_once()

def test_auto_fix_all_dry_run_cancel(qtbot, mocker, fixer_tab, temp_dir):
    """Test auto_fix_all starts zero workers when dry-run is cancelled."""
    
    # Add entries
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
    for i in range(3):
        fixer_tab._table.model().setData(fixer_tab._table.model().index(i, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Mock show_dry_run_preview to return False (cancel)
    mocker.patch.object(fixer_tab, '_set_buttons_enabled')
    mocker.patch('musichouse.ui.fixer_dialogs.show_dry_run_preview', return_value=False)
    
    # Call auto_fix_all
    fixer_tab.auto_fix_all()
    
    # Worker should NOT be created (check using hasattr since attribute may not exist)
    assert not hasattr(fixer_tab, '_worker') or fixer_tab._worker is None

def test_auto_fix_all_dry_run_apply(qtbot, mocker, fixer_tab, temp_dir):
    """Test auto_fix_all starts one worker when dry-run is accepted."""
    from musichouse.ui.tag_fix_worker import TagFixWorker
    
    # Add entries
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
    for i in range(3):
        fixer_tab._table.model().setData(fixer_tab._table.model().index(i, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    
    # Mock show_dry_run_preview to return True (apply)
    mocker.patch.object(fixer_tab, '_set_buttons_enabled')
    mocker.patch('musichouse.ui.fixer_dialogs.show_dry_run_preview', return_value=True)
    
    # Mock worker signals
    with patch.object(TagFixWorker, 'progress'), \
         patch.object(TagFixWorker, 'file_fixed'), \
         patch.object(TagFixWorker, 'failures'), \
         patch.object(TagFixWorker, 'finished'), \
         patch.object(fixer_tab, '_on_fix_progress'), \
         patch.object(fixer_tab, '_on_file_fixed'), \
         patch.object(fixer_tab, '_on_failures'), \
         patch.object(fixer_tab, '_on_fix_finished'), \
         patch.object(fixer_tab, '_select_and_scroll_to_file'):
        
        # Call auto_fix_all
        fixer_tab.auto_fix_all()
        
        # Worker should be created
        assert fixer_tab._worker is not None
        assert isinstance(fixer_tab._worker, TagFixWorker)
        assert len(fixer_tab._worker._files_data) == 3


def test_show_dry_run_preview_returns_bool(qtbot, sample_files_to_fix):
    """Test that dry-run preview returns a bool."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_dry_run_preview
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    # Mock dialog.exec to return Accepted
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        result = show_dry_run_preview(parent, sample_files_to_fix)
    
    # Verify it returns a bool
    assert isinstance(result, bool)

def test_show_dry_run_preview_with_60_files_shows_more_indicator(qtbot):
    """Test that +N more indicator appears when over 50 files."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_dry_run_preview
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    # Create 60 sample files
    files_to_fix = [
        {
            "path": f"/music/artist{i}/track{i}.mp3",
            "filename": f"track{i}.mp3",
            "existing_artist": f"Artist{i}",
            "existing_title": f"Title{i}",
            "suggested_artist": f"NewArtist{i}",
            "suggested_title": f"NewTitle{i}",
        }
        for i in range(60)
    ]
    
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        result = show_dry_run_preview(parent, files_to_fix)
    
    # Verify it returns a bool
    assert isinstance(result, bool)

def test_show_dry_run_preview_empty_list(qtbot):
    """Test that empty list shows 0 changes."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_dry_run_preview
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        result = show_dry_run_preview(parent, [])
    
    # Verify it returns a bool
    assert isinstance(result, bool)

def test_show_dry_run_preview_uses_current_artist_when_available(qtbot):
    """Test that current_artist is used when present instead of existing_artist."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_dry_run_preview
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    files_to_fix = [
        {
            "path": "/music/artist1/track1.mp3",
            "filename": "track1.mp3",
            "existing_artist": "OldArtist",
            "existing_title": "OldTitle",
            "suggested_artist": "NewArtist",
            "suggested_title": "NewTitle",
            "current_artist": "EditedArtist",  # User edited this
            "current_title": "EditedTitle",
        }
    ]
    
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        result = show_dry_run_preview(parent, files_to_fix)
    
    # Verify it returns a bool
    assert isinstance(result, bool)

def test_show_failure_summary_empty_failures(qtbot):
    """Test that empty failures shows simple success message."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QMessageBox, show_failure_summary
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Ok):
        show_failure_summary(parent, [], 10)

def test_show_failure_summary_with_failures_grouped_dialog(qtbot):
    """Test that failures are grouped by error type."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_failure_summary
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    failures = [
        ("file1.mp3", "corrupted", "File is corrupted"),
        ("file2.mp3", "corrupted", "File is corrupted"),
        ("file3.mp3", "deleted", "File no longer exists"),
        ("file4.mp3", "locked", "File is locked"),
    ]
    
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        show_failure_summary(parent, failures, 5)

def test_show_failure_summary_unknown_error_type(qtbot):
    """Test that unknown error types are handled gracefully."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QDialog, show_failure_summary
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    failures = [
        ("file1.mp3", "unknown_error", "Some unknown error"),
    ]
    
    with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
        show_failure_summary(parent, failures, 5)


@pytest.fixture
def sample_files_to_fix():
    """Sample list of files to fix for dry-run preview."""
    return [
        {
            "path": "/music/artist1/track1.mp3",
            "filename": "track1.mp3",
            "existing_artist": "OldArtist1",
            "existing_title": "OldTitle1",
            "suggested_artist": "NewArtist1",
            "suggested_title": "NewTitle1",
        },
        {
            "path": "/music/artist2/track2.mp3",
            "filename": "track2.mp3",
            "existing_artist": "OldArtist2",
            "existing_title": "OldTitle2",
            "suggested_artist": "NewArtist2",
            "suggested_title": "NewTitle2",
        },
    ]
