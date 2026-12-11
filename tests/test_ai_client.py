"""Tests for AIClient.categorize_artists()."""

from unittest.mock import patch

import pytest

from musichouse.ai_client import AIClient
from musichouse.error_handling import APIConnectionError


@pytest.fixture
def ai_client_with_key():
    """Create AIClient with fake API key."""
    return AIClient(
        endpoint='http://localhost:8080',
        model='test-model',
        api_key='fake-key-for-testing'
    )


def test_categorize_artists_empty_list(ai_client_with_key):
    """Test empty artist list returns empty dict."""
    result = ai_client_with_key.categorize_artists([])
    
    assert result == {}


@patch.object(AIClient, '_call_api')
def test_categorize_artists_valid_json(mock_call_api, ai_client_with_key):
    """Test valid JSON response accumulates across chunks."""
    # Mock response for categorization (already parsed JSON)
    mock_call_api.return_value = {
        "The Beatles": ["rock", "pop"],
        "Daft Punk": ["electronic", "disco"],
    }
    
    # 90 artists = 3 chunks
    artists = [f"Artist {i}" for i in range(90)]
    
    result = ai_client_with_key.categorize_artists(artists)
    
    # Should make 3 calls (90 / 40 = 2.25 -> 3 chunks)
    assert mock_call_api.call_count == 3
    
    # Verify result structure - each chunk returns the same 2 artists,
    # so the final result has 2 artists (duplicates are deduplicated by dict)
    assert isinstance(result, dict)
    assert len(result) == 2  # Same artists in each chunk
    assert "The Beatles" in result
    assert "Daft Punk" in result


@patch.object(AIClient, '_call_api')
def test_categorize_artists_malformed_json_chunk(mock_call_api, ai_client_with_key):
    """Test malformed JSON on a chunk raises ValueError with chunk index."""
    # First chunk succeeds, second fails
    mock_call_api.side_effect = [
        {"Artist 0": ["rock"]},  # First chunk
        Exception("Invalid JSON")  # Second chunk
    ]
    
    artists = [f"Artist {i}" for i in range(90)]
    
    with pytest.raises(ValueError, match="Failed to categorize chunk 40"):
        ai_client_with_key.categorize_artists(artists)


@patch.object(AIClient, '_call_api')
def test_categorize_artists_normalization(mock_call_api, ai_client_with_key):
    """Test genre normalization: lowercase, strip, dedup, coerce non-strings."""
    mock_call_api.return_value = {
        "Artist A": ["ROCK", "Pop", "house", "rock"],  # Mixed case, duplicates
        "Artist B": ["Jazz"],
        "Artist C": ["123"],  # String number
    }
    
    result = ai_client_with_key.categorize_artists(["Artist A", "Artist B", "Artist C"])
    
    # Verify normalization
    assert result["Artist A"] == ["rock", "pop", "house"]  # Lowercase, deduplicated
    assert result["Artist B"] == ["jazz"]
    assert result["Artist C"] == ["123"]  # String number


@patch.object(AIClient, '_call_api')
def test_categorize_artists_api_error(mock_call_api, ai_client_with_key):
    """Test API error propagates correctly."""
    mock_call_api.side_effect = APIConnectionError("Test error")
    
    with pytest.raises(APIConnectionError):
        ai_client_with_key.categorize_artists(["Artist A"])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
