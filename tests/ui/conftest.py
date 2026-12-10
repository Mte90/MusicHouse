"""Shared fixtures for the split fixer test files (T52)."""

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtWidgets import QMessageBox

pytestmark = pytest.mark.ui


@pytest.fixture
def fixer_tab(qapp):
    """Create FixerTab instance for testing.
    
    Mocks database access to prevent loading real data.
    Mocks QMessageBox to prevent blocking dialogs.
    
    Yields:
        FixerTab: FixerTab instance with empty _files_data.
    """

    from musichouse.ui.fixer_tab import FixerTab
    
    # Mock the DB where it is USED (fixer_repository imports the class
    # directly, so patching the defining module would be a no-op — the stale
    # target below silently loaded the real user DB until 2026-12-07)
    with patch('musichouse.fixer_repository.LeaderboardCache') as MockCache, \
         patch('musichouse.ui.fixer_tab.QMessageBox') as MockMessageBox, \
         patch('musichouse.ui.fixer_dialogs.show_dry_run_preview') as MockDryRunPreview:
        mock_cache_instance = MagicMock()
        mock_conn = MagicMock()
        mock_cache_instance._get_connection.return_value = mock_conn
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []  # Empty results
        mock_conn.execute.return_value = mock_cursor
        MockCache.return_value = mock_cache_instance
        
        # Mock QMessageBox to prevent blocking
        MockMessageBox.question.return_value = QMessageBox.StandardButton.Yes
        MockMessageBox.warning.return_value = None
        MockMessageBox.critical.return_value = None
        
        # Mock show_dry_run_preview to return True (apply) by default
        MockDryRunPreview.return_value = True
        
        tab = FixerTab()
        yield tab
        tab.deleteLater()
