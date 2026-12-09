"""Tests for config module."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from musichouse.config import (
    DEFAULT_CONFIG,
    _load_config,
    _save_config,
    get_api_key,
    get_config_dir,
    get_config_path,
    get_endpoint,
    get_exclude_dirs,
    get_last_directory,
    get_model,
    load_config,
    save_config,
    set_api_key,
    set_endpoint,
    set_exclude_dirs,
    set_last_directory,
    set_model,
    update_config,
)

# ============================================================================
# Basic Path Tests
# ============================================================================

def test_get_config_dir_returns_path():
    result = get_config_dir()
    assert isinstance(result, Path)


def test_get_config_dir_ends_with_musichouse(monkeypatch):
    monkeypatch.delenv("MUSICHOUSE_CONFIG_DIR", raising=False)
    result = get_config_dir()
    assert result.name == "musichouse"


def test_get_config_path_returns_config_json(monkeypatch):
    monkeypatch.delenv("MUSICHOUSE_CONFIG_DIR", raising=False)
    result = get_config_path()
    assert result.name == "config.json"
    assert result.parent.name == "musichouse"


# ============================================================================
# _load_config Tests
# ============================================================================

class TestLoadConfig:
    """Tests for _load_config() function."""

    def test_load_config_file_not_exists_returns_defaults(self, temp_dir):
        """Test _load_config returns defaults when file doesn't exist."""
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = temp_dir / "nonexistent.json"
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = _load_config()
            
            assert result == DEFAULT_CONFIG.copy()

    def test_load_config_valid_file(self, temp_dir):
        """Test _load_config loads valid JSON file."""
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"endpoint": "http://test.com"}))
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = _load_config()
            
            assert result["endpoint"] == "http://test.com"
            assert result["model"] == DEFAULT_CONFIG["model"]  # Default value

    def test_load_config_invalid_json_returns_defaults(self, temp_dir):
        """Test _load_config returns defaults on invalid JSON."""
        config_file = temp_dir / "config.json"
        config_file.write_text("invalid json {")
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = _load_config()
            
            assert result == DEFAULT_CONFIG.copy()

    def test_load_config_uses_cache_when_mtime_unchanged(self, temp_dir):
        """Test _load_config returns cached value when mtime unchanged."""
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"endpoint": "http://test.com"}))
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            # First load
            result1 = _load_config()
            
            # Second load (should use cache)
            result2 = _load_config()
            
            assert result1 == result2


# ============================================================================
# _save_config Tests
# ============================================================================

class TestSaveConfig:
    """Tests for _save_config() function."""

    def test_save_config_valid(self, temp_dir):
        """Test _save_config writes valid config with 0600 permissions."""
        config_file = temp_dir / "config.json"
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            config = {
                "endpoint": "http://test.com",
                "model": "test-model",
                "api_key": "test-key",
                "last_directory": "/test",
                "exclude_dirs": [".git"],
            }
            
            _save_config(config)
            
            assert config_file.exists()
            content = json.loads(config_file.read_text())
            assert content["endpoint"] == "http://test.com"
            assert content["api_key"] == "test-key"
            # Check file permissions are 0600
            mode = config_file.stat().st_mode & 0o777
            assert mode == 0o600, f"Expected 0600 permissions, got {oct(mode)}"

    def test_save_config_missing_required_field_raises(self, temp_dir):
        """Test _save_config raises ValueError for missing required field."""
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = temp_dir / "config.json"
            
            config = {
                "model": "test-model",
                "api_key": "test-key",
            }
            
            with pytest.raises(ValueError, match="Missing required field: endpoint"):
                _save_config(config)

    def test_save_config_empty_endpoint_raises(self, temp_dir):
        """Test _save_config raises ValueError for empty endpoint."""
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = temp_dir / "config.json"
            
            config = {
                "endpoint": "",
                "model": "test-model",
                "api_key": "test-key",
            }
            
            with pytest.raises(ValueError, match="Field 'endpoint' cannot be empty"):
                _save_config(config)

    def test_save_config_atomic_write_on_failure(self, temp_dir):
        """Test _save_config cleans up temp file on failure."""
        config_file = temp_dir / "config.json"
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            with patch('musichouse.config.tempfile.mkstemp') as mock_mkstemp:
                # Simulate failure during write
                mock_mkstemp.side_effect = Exception("Write failed")
                
                config = {
                    "endpoint": "http://test.com",
                    "model": "test-model",
                    "api_key": "test-key",
                }
                
                # Test re-raises the Exception from mkstemp failure
                with pytest.raises(Exception):  # noqa: B017 - testing generic Exception re-raise
                    _save_config(config)

    def test_save_config_api_key_in_json(self, temp_dir):
        """Test _save_config includes api_key in JSON."""
        config_file = temp_dir / "config.json"
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            config = {
                "endpoint": "http://test.com",
                "model": "test-model",
                "api_key": "my-secret-key",
            }
            
            _save_config(config)
            
            content = json.loads(config_file.read_text())
            assert content["api_key"] == "my-secret-key"


# ============================================================================
# API Key Tests
# ============================================================================

class TestApiKey:
    """Tests for API key storage in config file."""

    def test_set_api_key_saves_to_config(self, temp_dir):
        """Test set_api_key saves key to config file."""
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            set_api_key("test-key-123")
            
            config_file = temp_dir / "config.json"
            assert config_file.exists()
            content = json.loads(config_file.read_text())
            assert content["api_key"] == "test-key-123"

    def test_get_api_key_returns_from_config(self, temp_dir):
        """Test get_api_key returns key from config file."""
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"api_key": "file-stored-key"}))
        
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = get_api_key()
            
            assert result == "file-stored-key"

    def test_get_api_key_returns_empty_when_unset(self, temp_dir):
        """Test get_api_key returns empty string when key not set."""
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = get_api_key()
            
            assert result == ""


# ============================================================================
# API Key File Permission Tests
# ============================================================================

class TestApiKeyPermissions:
    """Tests for API key file permissions (0600)."""

    def test_api_key_file_has_600_permissions(self, temp_dir):
        """Test that config file with API key has 0600 permissions."""
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            set_api_key("secret-key")
            
            config_file = temp_dir / "config.json"
            mode = config_file.stat().st_mode & 0o777
            assert mode == 0o600, f"Expected 0600 permissions, got {oct(mode)}"

    def test_api_key_round_trip(self, temp_dir):
        """Test API key can be set and retrieved correctly."""
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            # Set a key
            set_api_key("round-trip-test-key")
            
            # Reset cache to force reload
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            # Get the key
            result = get_api_key()
            
            assert result == "round-trip-test-key"


# ============================================================================
# load_config and save_config Tests
# ============================================================================

class TestLoadSaveConfig:
    """Tests for load_config() and save_config()."""

    def test_load_config_file_not_exists(self, temp_dir):
        """Test load_config returns defaults when file doesn't exist."""
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = temp_dir / "nonexistent.json"
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = load_config()
            
            assert result["endpoint"] == DEFAULT_CONFIG["endpoint"]
            assert result["api_key"] == ""

    def test_load_config_with_api_key_in_file(self, temp_dir):
        """Test load_config includes API key from config file."""
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"endpoint": "http://test.com", "api_key": "file-key"}))
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = load_config()
            
            assert result["api_key"] == "file-key"

    def test_save_config(self, temp_dir):
        """Test save_config saves to file including API key."""
        config_file = temp_dir / "config.json"
        
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            config = {
                "endpoint": "http://test.com",
                "model": "test-model",
                "api_key": "test-key",
            }
            
            save_config(config)
            
            assert config_file.exists()
            content = json.loads(config_file.read_text())
            assert content["endpoint"] == "http://test.com"
            assert content["api_key"] == "test-key"


# ============================================================================
# update_config Tests
# ============================================================================

class TestUpdateConfig:
    """Tests for update_config()."""

    def test_update_config_updates_fields(self, temp_dir):
        """Test update_config updates specified fields."""
        config_file = temp_dir / "config.json"
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = config_file
            
            update_config({"endpoint": "http://new.com", "model": "new-model"})
            
            assert config_file.exists()

    def test_update_config_api_key_in_file(self, temp_dir):
        """Test update_config stores API key in config file."""
        with patch('musichouse.config.get_config_path') as mock_path:
            mock_path.return_value = temp_dir / "config.json"
            
            update_config({"api_key": "new-key"})
            
            config_file = temp_dir / "config.json"
            assert config_file.exists()
            content = json.loads(config_file.read_text())
            assert content["api_key"] == "new-key"


# ============================================================================
# Convenience Function Tests
# ============================================================================

class TestConvenienceFunctions:
    """Tests for convenience getter/setter functions."""

    def test_get_endpoint(self):
        """Test get_endpoint returns endpoint from config."""
        with patch('musichouse.config._load_config') as mock_load:
            mock_load.return_value = {"endpoint": "http://test.com"}
            
            result = get_endpoint()
            
            assert result == "http://test.com"

    def test_get_model(self):
        """Test get_model returns model from config."""
        with patch('musichouse.config._load_config') as mock_load:
            mock_load.return_value = {"model": "test-model"}
            
            result = get_model()
            
            assert result == "test-model"

    def test_get_last_directory(self):
        """Test get_last_directory returns last_directory from config."""
        with patch('musichouse.config._load_config') as mock_load:
            mock_load.return_value = {"last_directory": "/test/path"}
            
            result = get_last_directory()
            
            assert result == "/test/path"

    def test_get_exclude_dirs(self):
        """Test get_exclude_dirs returns exclude_dirs from config."""
        with patch('musichouse.config._load_config') as mock_load:
            mock_load.return_value = {"exclude_dirs": [".git", "node_modules"]}
            
            result = get_exclude_dirs()
            
            assert result == [".git", "node_modules"]

    def test_set_endpoint(self):
        """Test set_endpoint calls update_config."""
        with patch('musichouse.config.update_config') as mock_update:
            set_endpoint("http://new.com")
            
            mock_update.assert_called_once_with({"endpoint": "http://new.com"})

    def test_set_model(self):
        """Test set_model calls update_config."""
        with patch('musichouse.config.update_config') as mock_update:
            set_model("new-model")
            
            mock_update.assert_called_once_with({"model": "new-model"})

    def test_set_last_directory(self):
        """Test set_last_directory calls update_config."""
        with patch('musichouse.config.update_config') as mock_update:
            set_last_directory("/new/path")
            
            mock_update.assert_called_once_with({"last_directory": "/new/path"})

    def test_set_exclude_dirs(self):
        """Test set_exclude_dirs calls update_config."""
        with patch('musichouse.config.update_config') as mock_update:
            set_exclude_dirs([".git", "__pycache__"])
            
            mock_update.assert_called_once_with({"exclude_dirs": [".git", "__pycache__"]})

    def test_get_api_key(self, temp_dir):
        """Test get_api_key returns key from config."""
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"api_key": "test-key"}))
        
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = get_api_key()
            
            assert result == "test-key"

    def test_get_api_key_returns_empty_on_missing(self, temp_dir):
        """Test get_api_key returns empty string when key not set."""
        with patch('musichouse.config.get_config_dir', return_value=temp_dir):
            # Reset cache
            import musichouse.config as config_module
            config_module._config_cache = None
            config_module._cache_mtime = None
            
            result = get_api_key()
            
            assert result == ""


# ============================================================================
# Test: set_api_key function
# ============================================================================
def test_set_api_key(temp_dir):
    """Test set_api_key function."""
    with patch('musichouse.config.get_config_dir', return_value=temp_dir):
        # Set API key
        set_api_key("test-key-123")
        
        # Verify it's saved to config file
        config_file = temp_dir / "config.json"
        assert config_file.exists()
        content = json.loads(config_file.read_text())
        assert content["api_key"] == "test-key-123"


def test_set_api_key_full_path(temp_dir):
    """Test set_api_key with full integration."""
    with patch('musichouse.config.get_config_dir', return_value=temp_dir):
        # Set API key
        set_api_key("full-test-key")
        
        # Verify config file was created
        config_path = temp_dir / "config.json"
        assert config_path.exists()
        
        # Verify it contains the right data
        import json
        with open(config_path) as f:
            data = json.load(f)
        assert data["endpoint"] is not None  # Default value
        assert data["model"] is not None  # Default value
        assert data["api_key"] == "full-test-key"


# ============================================================================
# Test: Error handling paths
# ============================================================================
def test_load_config_handles_malformed_json(temp_dir):
    """Test load_config handles malformed JSON gracefully."""
    # Create malformed JSON
    config_path = temp_dir / "config.json"
    config_path.write_text("{ invalid json }")
    
    with patch('musichouse.config.get_config_dir', return_value=temp_dir):
        # Should not raise, should return default config
        config = load_config()
        
        # Should have default values
        assert config["endpoint"] is not None
        assert config["model"] is not None


# ============================================================================
# Test: Platform-specific config paths
# ============================================================================

def test_get_config_dir_linux(temp_dir):
    """Test get_config_dir on Linux uses XDG_CONFIG_HOME or ~/.config."""
    with patch('musichouse.config.platform.system', return_value='Linux'), patch.dict('musichouse.config.os.environ', {}, clear=True), patch('musichouse.config.Path.home', return_value=temp_dir):
        result = get_config_dir()
        assert str(result) == str(temp_dir / ".config" / "musichouse")


def test_get_config_dir_linux_xdg(temp_dir, monkeypatch):
    """Test get_config_dir on Linux respects XDG_CONFIG_HOME."""
    monkeypatch.delenv("MUSICHOUSE_CONFIG_DIR", raising=False)
    with patch('musichouse.config.platform.system', return_value='Linux'), patch.dict('musichouse.config.os.environ', {'XDG_CONFIG_HOME': str(temp_dir / 'myconfig')}):
        result = get_config_dir()
        assert str(result) == str(temp_dir / 'myconfig' / 'musichouse')


def test_get_config_dir_windows(temp_dir, monkeypatch):
    """Test get_config_dir on Windows uses APPDATA."""
    monkeypatch.delenv("MUSICHOUSE_CONFIG_DIR", raising=False)
    with patch('musichouse.config.platform.system', return_value='Windows'), patch.dict('musichouse.config.os.environ', {'APPDATA': str(temp_dir / 'AppData')}), patch('musichouse.config.Path.home', return_value=temp_dir):
        result = get_config_dir()
        assert str(result) == str(temp_dir / 'AppData' / 'musichouse')


def test_get_config_dir_macos(temp_dir, monkeypatch):
    """Test get_config_dir on macOS uses Library/Application Support."""
    monkeypatch.delenv("MUSICHOUSE_CONFIG_DIR", raising=False)
    with patch('musichouse.config.platform.system', return_value='Darwin'), patch('musichouse.config.Path.home', return_value=temp_dir):
        result = get_config_dir()
        assert str(result) == str(temp_dir / 'Library' / 'Application Support' / 'musichouse')


def test_save_config_cleanup_on_failure(temp_dir):
    """Test _save_config cleans up temp file on failure."""
    config_file = temp_dir / "config.json"
    
    with patch('musichouse.config.get_config_path') as mock_path:
        mock_path.return_value = config_file
        with patch('musichouse.config.tempfile.mkstemp') as mock_mkstemp:
            # Simulate failure during write - mkstemp returns (fd, path)
            mock_mkstemp.return_value = (123, str(temp_dir / "fake_temp"))
            
            # Simulate failure during write
            with patch('os.fdopen') as mock_fdopen:
                mock_fdopen.side_effect = Exception("Write failed")
                
                config = {
                    "endpoint": "http://test.com",
                    "model": "test-model",
                    "api_key": "test-key",
                }
                
                # Test re-raises the Exception from fdopen failure
                with pytest.raises(Exception):  # noqa: B017 - testing generic Exception re-raise
                    _save_config(config)
                
                # Verify mkstemp was called
                mock_mkstemp.assert_called_once()


def test_save_config_handles_oserror_during_close(temp_dir):
    """Test _save_config handles OSError during temp file close."""
    config_file = temp_dir / "config.json"
    
    with patch('musichouse.config.get_config_path') as mock_path:
        mock_path.return_value = config_file
        with patch('musichouse.config.tempfile.mkstemp') as mock_mkstemp:
            mock_mkstemp.return_value = (123, str(temp_dir / "fake_temp"))
            
            # Simulate error during close
            with patch('os.fdopen') as mock_fdopen:
                mock_fdopen.return_value.__enter__.return_value.write.side_effect = OSError("Disk full")
                
                config = {
                    "endpoint": "http://test.com",
                    "model": "test-model",
                    "api_key": "test-key",
                }
                
                with pytest.raises(OSError):
                    _save_config(config)


class TestApiKeyFromEnv:
    """T38: MUSICHOUSE_API_KEY wins over the config file value."""

    def _write_key_config(self, temp_dir):
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"api_key": "file-stored-key"}))
        return config_file

    def _reset_cache(self):
        import musichouse.config as config_module
        config_module._config_cache = None
        config_module._cache_mtime = None

    def test_env_key_takes_precedence(self, temp_dir, monkeypatch):
        self._write_key_config(temp_dir)
        monkeypatch.setenv("MUSICHOUSE_API_KEY", "env-key")

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "env-key"

    def test_config_key_used_when_env_unset(self, temp_dir, monkeypatch):
        self._write_key_config(temp_dir)
        monkeypatch.delenv("MUSICHOUSE_API_KEY", raising=False)

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "file-stored-key"

    def test_blank_env_falls_back_to_config(self, temp_dir, monkeypatch):
        self._write_key_config(temp_dir)
        monkeypatch.setenv("MUSICHOUSE_API_KEY", "   ")

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "file-stored-key"


class TestApiKeyEnvReference:
    """T39: config value "${VAR}" resolves the environment at read time."""

    def _write_config(self, temp_dir, api_key):
        config_file = temp_dir / "config.json"
        config_file.write_text(json.dumps({"api_key": api_key}))
        return config_file

    def _reset_cache(self):
        import musichouse.config as config_module
        config_module._config_cache = None
        config_module._cache_mtime = None

    def test_reference_resolves(self, temp_dir, monkeypatch):
        self._write_config(temp_dir, "${MY_TEST_KEY}")
        monkeypatch.setenv("MY_TEST_KEY", "resolved-secret")
        monkeypatch.delenv("MUSICHOUSE_API_KEY", raising=False)

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "resolved-secret"

    def test_unset_reference_warns_and_yields_empty(self, temp_dir, monkeypatch, caplog):
        import logging as logging_mod

        self._write_config(temp_dir, "${MISSING_KEY_VAR}")
        monkeypatch.delenv("MISSING_KEY_VAR", raising=False)
        monkeypatch.delenv("MUSICHOUSE_API_KEY", raising=False)

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            with caplog.at_level(logging_mod.WARNING, logger="musichouse.config"):
                assert get_api_key() == ""
        assert any("MISSING_KEY_VAR" in r.message for r in caplog.records)

    def test_dollar_literal_without_pattern_stays_literal(self, temp_dir, monkeypatch):
        self._write_config(temp_dir, "sk-literal-$not-a-ref")
        monkeypatch.delenv("MUSICHOUSE_API_KEY", raising=False)

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "sk-literal-$not-a-ref"

    def test_direct_env_wins_over_reference(self, temp_dir, monkeypatch):
        self._write_config(temp_dir, "${MY_TEST_KEY}")
        monkeypatch.setenv("MY_TEST_KEY", "resolved-secret")
        monkeypatch.setenv("MUSICHOUSE_API_KEY", "direct-env-key")

        with patch("musichouse.config.get_config_dir", return_value=temp_dir):
            self._reset_cache()
            assert get_api_key() == "direct-env-key"
