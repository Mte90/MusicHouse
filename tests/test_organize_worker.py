

class TestGenreCircuitBreaker:
    """T44: after 5 consecutive MusicBrainz failures, stop hitting the
    service for the rest of the run and say so once."""

    def _make_worker(self, tmp_path, artists_folders):
        from unittest.mock import MagicMock

        from musichouse.ui.organize_worker import OrganizeWorker
        ai = MagicMock()
        ai.analyze_folder_organization.return_value = {"moves": [], "renames": [], "folders": []}
        worker = OrganizeWorker(ai, MagicMock(), tmp_path)
        return worker, ai

    def test_breaker_trips_after_five_failures(self, tmp_path, monkeypatch, caplog):
        import logging
        from unittest.mock import MagicMock, patch

        from musichouse.musicbrainz_client import MusicBrainzError
        from musichouse.organizer import FolderType
        from musichouse.ui.organize_worker import OrganizeWorker
        from musichouse.ui.worker_base import BaseWorker

        worker = OrganizeWorker.__new__(OrganizeWorker)
        BaseWorker.__init__(worker)
        worker._ai_client = MagicMock()
        worker._ai_client.analyze_folder_organization.return_value = {"moves": [], "renames": [], "folders": []}
        worker._cache = MagicMock()
        worker._base_path = tmp_path

        artists = [f"Artist {i}" for i in range(9)]
        folders = [MagicMock(folder_type=FolderType.MISNAMED_ARTIST, artists=set(artists), path=str(tmp_path))]

        skipped = []
        worker.genres_skipped.connect(skipped.append)

        with patch("musichouse.ui.organize_worker.analyze_folder_structure", return_value=folders), \
             patch("musichouse.ui.organize_worker.MusicBrainzClient") as MC, \
             patch.object(worker, "_build_folder_structure", return_value={}), \
             caplog.at_level(logging.WARNING, logger="musichouse.ui.organize_worker"):
            MC.return_value.get_artist_genres.side_effect = MusicBrainzError("HTTP error 503: down")
            worker.run_impl()

        assert skipped == [5]  # 5th failure trips: 4 remaining artists skipped
        assert MC.return_value.get_artist_genres.call_count == 5
        trips = [r for r in caplog.records if "consecutive failures" in r.message]
        assert len(trips) == 1
        singles = [r for r in caplog.records if "MusicBrainz error for" in r.message]
        assert len(singles) == 4  # only the first four failures are per-artist
