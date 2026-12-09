"""Configuration management for MusicHouse."""

import json
import logging
import os
import platform
import re
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Module-level config cache with mtime tracking
_config_cache: dict | None = None
_cache_mtime: float | None = None

# Default configuration values
DEFAULT_CONFIG = {
    "endpoint": "http://localhost:8080",
    "model": "default",
    "api_key": "",
    "last_directory": "",
    "exclude_dirs": [".git", "node_modules", ".Trash", "__pycache__"],
    "language": "system",  # "system" | "en" | "it"
}


def get_config_dir() -> Path:
    """Get the application configuration directory without PyQt6 dependency.
    
    MUSICHOUSE_CONFIG_DIR overrides everything (absolute path) — used by the
    test suite to guarantee tests can never touch the real user config.
    
    Returns:
        Path to config directory:
        - Linux: ~/.config/musichouse
        - macOS: ~/Library/Application Support/musichouse
        - Windows: ~/AppData/Roaming/musichouse
    """
    override = os.environ.get("MUSICHOUSE_CONFIG_DIR")
    if override:
        config_dir = Path(override)
        config_dir.mkdir(parents=True, exist_ok=True)
        return config_dir

    system = platform.system()
    
    if system == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif system == "Darwin":  # macOS
        base = Path.home() / "Library" / "Application Support"
    else:  # Linux and others
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    
    config_dir = base / "musichouse"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_config_path() -> Path:
    """Get the full path to config.json."""
    return get_config_dir() / "config.json"


def _load_config() -> dict:
    """Load config with mtime check.
    
    Returns cached config if file hasn't changed since last load.
    Merges with defaults. API key is NOT included — call get_api_key() separately.
    """
    global _config_cache, _cache_mtime
    
    config_path = get_config_path()
    
    # File doesn't exist - return defaults (no API key)
    if not config_path.exists():
        _config_cache = DEFAULT_CONFIG.copy()
        _cache_mtime = None
        return _config_cache
    
    current_mtime = config_path.stat().st_mtime
    
    if _config_cache is None or _cache_mtime != current_mtime:
        # File changed or first load
        try:
            with open(config_path) as f:
                file_config = json.load(f)
            # Merge with defaults
            _config_cache = DEFAULT_CONFIG.copy()
            _config_cache.update(file_config)
            _cache_mtime = current_mtime
        except (OSError, json.JSONDecodeError):
            # Invalid JSON or IO error - return defaults
            _config_cache = DEFAULT_CONFIG.copy()
            _cache_mtime = current_mtime
    
    return _config_cache


def update_config(partial: dict) -> None:
    """Update config with multiple fields atomically.
    
    Args:
        partial: Dict of field names to values.
    """
    config = _load_config()
    for key, value in partial.items():
        config[key] = value
    _save_config(config)


def load_config() -> dict[str, Any]:
    """Load configuration from config.json.
    
    Returns:
        Config dict with default values for missing keys.
    """
    config_path = get_config_path()

    if not config_path.exists():
        config = DEFAULT_CONFIG.copy()
    else:
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)

            # Merge with defaults for missing keys
            merged = DEFAULT_CONFIG.copy()
            merged.update(config)
            config = merged
        except (OSError, json.JSONDecodeError):
            config = DEFAULT_CONFIG.copy()

    return config


def _save_config(config: dict) -> None:
    """Internal save function used by update_config.
    
    Saves config atomically with 0600 permissions for the API key file.
    """
    # Validate required fields
    required_fields = ["endpoint", "model", "api_key"]
    for field in required_fields:
        if field not in config:
            raise ValueError(f"Missing required field: {field}")
        if not config[field] and field != "api_key":
            # api_key can be empty, endpoint and model cannot
            raise ValueError(f"Field '{field}' cannot be empty")

    # Ensure config directory exists
    config_path = get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)

    # Create config dict for JSON storage (includes api_key now)
    config_for_json = {
        "endpoint": config["endpoint"],
        "model": config["model"],
        "api_key": config["api_key"],
        "last_directory": config.get("last_directory", ""),
        "exclude_dirs": config.get("exclude_dirs", [".git", "node_modules", ".Trash", "__pycache__"]),
        "language": config.get("language", "system"),
    }

    # Atomic write: write to temp file, then rename
    config_dir = config_path.parent
    temp_fd, temp_path = tempfile.mkstemp(
        suffix=".tmp", prefix="config_", dir=config_dir
    )
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(config_for_json, f, indent=2)
        # Set secure permissions (0600) before atomic rename
        os.chmod(temp_path, 0o600)
        # Atomic rename on most filesystems
        os.replace(temp_path, config_path)
    except Exception:
        # Clean up temp file on failure
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def save_config(config: dict[str, Any]) -> None:
    """Save configuration to config.json.
    
    All config values including api_key are saved to config.json with 0600 permissions.
    
    Args:
        config: Configuration dict with endpoint, model, api_key.
        
    Raises:
        ValueError: If required fields are missing.
    """
    _save_config(config)


# Convenience functions
def get_endpoint() -> str:
    config = _load_config()
    return config.get("endpoint", DEFAULT_CONFIG["endpoint"])


def get_model() -> str:
    config = _load_config()
    return config.get("model", DEFAULT_CONFIG["model"])


def get_api_key() -> str:
    """Get the AI API key with layered resolution.

    Precedence: MUSICHOUSE_API_KEY env var > config value. A config value
    of the exact form "${VAR_NAME}" is an environment reference and is
    resolved at read time (docker-compose style), so the key never has to
    live in the file; an unresolvable reference logs a warning and yields
    an empty key (the no-key path raises a clear APIKeyError downstream).

    Returns:
        API key string or empty string if not set anywhere.
    """
    env_key = os.environ.get("MUSICHOUSE_API_KEY", "").strip()
    if env_key:
        return env_key
    config = _load_config()
    stored = config.get("api_key", "")
    match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", stored.strip())
    if match:
        referenced = os.environ.get(match.group(1), "").strip()
        if not referenced:
            logger.warning(
                f"api_key references environment variable '{match.group(1)}' which is not set"
            )
        return referenced
    return stored


def get_last_directory() -> str:
    config = _load_config()
    return config.get("last_directory", "")


def set_endpoint(endpoint: str) -> None:
    update_config({"endpoint": endpoint})


def set_model(model: str) -> None:
    update_config({"model": model})


def set_api_key(api_key: str) -> None:
    """Set API key in config.
    
    Args:
        api_key: API key to store.
    """
    update_config({"api_key": api_key})


def set_last_directory(directory: str) -> None:
    update_config({"last_directory": directory})


def get_exclude_dirs() -> list:
    config = _load_config()
    return config.get("exclude_dirs", [".git", "node_modules", ".Trash", "__pycache__"])


def set_exclude_dirs(exclude_dirs: list) -> None:
    update_config({"exclude_dirs": exclude_dirs})


def get_language() -> str:
    """Get preferred language setting.
    
    Returns:
        Language code: "system" (default), "en", or "it"
    """
    config = _load_config()
    return config.get("language", "system")


def set_language(language: str) -> None:
    """Set preferred language.
    
    Args:
        language: Language code ("system", "en", or "it")
    """
    update_config({"language": language})
