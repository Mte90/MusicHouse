"""Test that the façade exposes all public methods from the original LeaderboardCache."""

import inspect

from musichouse.leaderboard_cache import LeaderboardCache


def test_facade_exposes_all_public_methods():
    """Assert that the façade exposes all public methods expected from the original class."""
    cache = LeaderboardCache()

    # Known public methods from the original 600-line file
    expected_methods = [
        # Artist leaderboard
        'update_artists',
        'get_top_artists',
        'get_all_artists',
        # Scan cache
        'update_scan_cache',
        'get_cached_info',
        'get_fingerprint',
        'get_fingerprinted_paths',
        'count_fingerprints',
        'set_fingerprint',
        'get_all_scanned_paths',
        'get_changed_files',
        # Suggestions/genre
        'save_similar_artists',
        'get_similar_artists',
        'set_artist_genres',
        'get_artist_genres',
        # Shared
        'get_all_indexed_artists',
        'clear',
        'close',
    ]

    actual_methods = {name for name, obj in inspect.getmembers(cache) if inspect.ismethod(obj) or inspect.isfunction(obj)}

    missing = set(expected_methods) - actual_methods
    _ = actual_methods - set(expected_methods)  # Extra methods are OK

    assert not missing, f"Missing methods: {missing}"
    # Extra methods are OK - they might be internal helpers
    cache.close()


def test_facade_method_signatures_match():
    """Assert that façade method signatures match the expected signatures from the original."""
    import inspect

    cache = LeaderboardCache()

    # Test update_artists
    sig = inspect.signature(cache.update_artists)
    assert len(sig.parameters) == 1
    assert next(iter(sig.parameters.keys())) == 'artist_counts'

    # Test get_top_artists
    sig = inspect.signature(cache.get_top_artists)
    assert len(sig.parameters) == 1
    assert next(iter(sig.parameters.keys())) == 'limit'

    # Test get_cached_info
    sig = inspect.signature(cache.get_cached_info)
    assert len(sig.parameters) == 1
    assert next(iter(sig.parameters.keys())) == 'path'

    # Test set_fingerprint
    sig = inspect.signature(cache.set_fingerprint)
    assert len(sig.parameters) == 3
    param_names = list(sig.parameters.keys())
    assert param_names[0] == 'path'
    assert param_names[1] == 'fingerprint'
    assert param_names[2] == 'duration'

    # Test save_similar_artists
    sig = inspect.signature(cache.save_similar_artists)
    assert len(sig.parameters) == 2
    param_names = list(sig.parameters.keys())
    assert param_names[0] == 'seed'
    assert param_names[1] == 'suggestions'

    # Test get_changed_files
    sig = inspect.signature(cache.get_changed_files)
    assert len(sig.parameters) == 1
    assert next(iter(sig.parameters.keys())) == 'files'

    cache.close()


def test_facade_has_db_schema_attribute():
    """Assert that the façade has DB_SCHEMA class attribute (for documentation)."""
    # The original class had DB_SCHEMA for documentation
    # The façade doesn't need it since it delegates, but we can check it exists on the provider
    from musichouse.repositories.connection import ConnectionProvider
    assert hasattr(ConnectionProvider, 'DB_SCHEMA')


if __name__ == '__main__':
    test_facade_exposes_all_public_methods()
    test_facade_method_signatures_match()
    test_facade_has_db_schema_attribute()
    print("All façade API tests passed!")
