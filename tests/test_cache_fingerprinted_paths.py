"""Tests for LeaderboardCache.get_fingerprinted_paths (T46).

Single-query done-set used by the fingerprint worker for O(1) resume skips.
"""

import pytest

from musichouse.leaderboard_cache import LeaderboardCache


@pytest.fixture
def cache(tmp_path):
    cache = LeaderboardCache(tmp_path / "db.sqlite3")
    yield cache
    cache.close()


def _add(cache, path, size=100, artist="A", title="T"):
    cache.update_scan_cache([
        {"path": path, "size": size, "mtime": 1.0, "artist": artist, "title": title}
    ])


class TestGetFingerprintedPaths:
    def test_empty_on_fresh_cache(self, cache):
        assert cache.get_fingerprinted_paths() == set()

    def test_returns_only_fingerprinted_paths(self, cache, tmp_path):
        done = str(tmp_path / "done.mp3")
        pending = str(tmp_path / "pending.mp3")
        _add(cache, done)
        _add(cache, pending)
        cache.set_fingerprint(done, b"\x01" * 8, 1.0)

        assert cache.get_fingerprinted_paths() == {done}

    def test_multiple_paths(self, cache, tmp_path):
        paths = [str(tmp_path / f"f{i}.mp3") for i in range(3)]
        for p in paths:
            _add(cache, p)
            cache.set_fingerprint(p, b"\x01" * 8, 1.0)

        assert cache.get_fingerprinted_paths() == set(paths)

    def test_is_a_set_type(self, cache):
        assert isinstance(cache.get_fingerprinted_paths(), set)

    def test_no_per_path_queries_needed_for_resume(self, tmp_path):
        """The worker must be able to skip without get_fingerprint roundtrips."""
        from unittest.mock import MagicMock

        from musichouse.ui.fingerprint_worker import FingerprintWorker

        cache = MagicMock()
        cache.get_all_scanned_paths.return_value = []
        cache.get_fingerprinted_paths.return_value = {"x.mp3"}

        worker = FingerprintWorker(cache)
        worker.run()

        # resume info came from the set, not from per-path lookups
        cache.get_fingerprint.assert_not_called()
