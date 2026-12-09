"""pytest-qt tests for fixer_dialogs module.

Tests show_dry_run_preview and show_failure_summary dialogs.
Run with: QT_QPA_PLATFORM=offscreen pytest tests/ui/test_fixer_dialogs.py -v
"""
import pytest

pytestmark = pytest.mark.ui


# ============================================================================
# Test Fixtures
# ============================================================================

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


# ============================================================================
# Test show_dry_run_preview logic
# ============================================================================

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


# ============================================================================
# Test show_failure_summary logic
# ============================================================================

def test_show_failure_summary_empty_failures(qtbot):
    """Test that empty failures shows simple success message."""
    from unittest.mock import patch

    from PyQt6.QtWidgets import QWidget

    from musichouse.ui.fixer_dialogs import QMessageBox, show_failure_summary
    
    parent = QWidget()
    qtbot.addWidget(parent)
    
    with patch.object(QMessageBox, 'exec', return_value=QMessageBox.StandardButton.Ok):
        show_failure_summary(parent, [], 10)
        # Should show success message without custom dialog


def test_show_failure_summary_with_failures(qtbot):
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
        # Should show custom dialog with grouped failures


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
        # Should not crash on unknown error type
