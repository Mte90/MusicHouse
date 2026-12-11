"""Tests for CategorizeWorker: chunking, persistence, error and stop paths."""

from unittest.mock import MagicMock

from musichouse.ui.categorize_worker import CategorizeWorker


def _make_worker(artists, client_results=None):
    """Build a worker with a mocked client and an in-memory cache recorder."""
    client = MagicMock()
    if client_results is not None:
        client.categorize_artists.side_effect = client_results
    cache = MagicMock()
    cache.get_all_artist_genres.return_value = {}
    worker = CategorizeWorker(artists, client, cache)
    return worker, client, cache


def _record(worker):
    """Connect all worker signals to lists and return them."""
    events = {"progress": [], "error": [], "finished": []}
    worker.progress.connect(events["progress"].append)
    worker.error.connect(events["error"].append)
    worker.categorization_finished.connect(events["finished"].append)
    return events


def test_persists_per_chunk_and_emits_merged_result():
    artists = [f"Artist {i}" for i in range(45)]  # 2 chunks: 40 + 5
    chunk1 = {a: ["rock"] for a in artists[:40]}
    chunk2 = {a: ["pop"] for a in artists[40:]}
    worker, client, cache = _make_worker(artists, client_results=[chunk1, chunk2])
    cache.get_all_artist_genres.return_value = {**chunk1, **chunk2}
    events = _record(worker)

    worker.run_impl()

    # Every artist persisted exactly once, two chunked API calls
    persisted = sorted(call.args[0] for call in cache.set_artist_genres.call_args_list)
    assert persisted == sorted(artists)
    assert client.categorize_artists.call_count == 2
    # Merged result emitted once, no error
    assert len(events["finished"]) == 1
    assert len(events["finished"][0]) == 45
    assert not events["error"]


def test_chunk_failure_emits_error_with_count_so_far():
    artists = [f"Artist {i}" for i in range(45)]
    chunk1 = {a: ["rock"] for a in artists[:40]}
    worker, _client, cache = _make_worker(artists, client_results=[chunk1, ValueError("boom")])
    events = _record(worker)

    worker.run_impl()

    # Exactly one error naming the progress count (catches the len(int) bug)
    assert len(events["error"]) == 1
    assert "40 categorized so far" in events["error"][0]
    # Partial results stay persisted
    assert cache.set_artist_genres.call_count == 40
    # No completion signal after an error: the error message owns the UI
    assert not events["finished"]


def test_empty_artist_list_makes_no_calls():
    worker, client, cache = _make_worker([])
    events = _record(worker)

    worker.run_impl()

    client.categorize_artists.assert_not_called()
    cache.set_artist_genres.assert_not_called()
    assert not events["finished"]
    assert not events["error"]


def test_stop_flag_halts_before_first_chunk():
    artists = [f"Artist {i}" for i in range(80)]
    worker, _client, _cache = _make_worker(artists, client_results=[{}])
    events = _record(worker)
    worker.stop()

    worker.run_impl()

    _client.categorize_artists.assert_not_called()
    assert not events["finished"]
    assert not events["error"]
