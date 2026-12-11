"""Tests for get_all_artist_genres method in suggestions repository and cache."""


import pytest

from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.repositories import SuggestionsRepository


@pytest.fixture
def cache(tmp_path):
    """Create a temporary LeaderboardCache for testing using tmp_path."""
    db_path = tmp_path / "leaderboard.db"
    cache = LeaderboardCache(cache_path=db_path)
    yield cache
    cache.close()


def test_cache_get_all_artist_genres_empty(cache):
    """Test cache.get_all_artist_genres returns empty dict when no data."""
    result = cache.get_all_artist_genres()
    
    assert result == {}


def test_cache_get_all_artist_genres_with_data(cache):
    """Test cache.get_all_artist_genres returns all artist-genre pairs."""
    
    repo = SuggestionsRepository(cache._provider)
    test_data = [
        ("Artist A", ["rock", "pop"]),
        ("Artist B", ["jazz"]),
    ]
    
    for artist, genres in test_data:
        repo.set_artist_genres(artist, genres)
    
    result = cache.get_all_artist_genres()
    
    assert len(result) == 2
    assert result["Artist A"] == ["rock", "pop"]
    assert result["Artist B"] == ["jazz"]


def test_cache_get_all_artist_genres_mixed(cache):
    """Test cache.get_all_artist_genres with some artists having no genres."""
    
    repo = SuggestionsRepository(cache._provider)
    
    # Set genres for some artists
    repo.set_artist_genres("Artist A", ["rock"])
    repo.set_artist_genres("Artist B", ["pop"])
    
    # Artist C and D have no genres (never called set_artist_genres)
    
    result = cache.get_all_artist_genres()
    
    # Only artists with genres should be in result
    assert len(result) == 2
    assert "Artist A" in result
    assert "Artist B" in result
    assert "Artist C" not in result
    assert "Artist D" not in result


def test_cache_get_all_artist_genres_large_dataset(cache):
    """Test get_all_artist_genres with many artists (performance check)."""
    
    repo = SuggestionsRepository(cache._provider)
    
    # Insert 100 artists with genres
    genres_list = ["rock", "pop", "jazz", "electronic", "classical"]
    for i in range(100):
        artist = f"Artist {i}"
        repo.set_artist_genres(artist, genres_list[:3])  # 3 genres each
    
    import time
    start = time.time()
    result = cache.get_all_artist_genres()
    elapsed = time.time() - start
    
    # Should return all 100 artists
    assert len(result) == 100
    
    # Should be reasonably fast (< 1 second for 100 artists)
    assert elapsed < 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
