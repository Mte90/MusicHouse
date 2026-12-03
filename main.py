#!/usr/bin/env python3
"""MusicHouse application entry point - shim for ./main.py launch."""

import os
import sys
from pathlib import Path

# Add src to path for imports (allows running without prior install)
src_path = Path(__file__).parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))


def _ensure_project_venv():
    """Re-exec with the project venv when the ambient python lacks PyQt6.

    ./main.py relies on `env python3`, which can resolve to an unrelated
    project's virtualenv depending on the caller's PATH.
    """
    try:
        import PyQt6  # noqa: F401
    except ModuleNotFoundError:
        venv_python = Path(__file__).parent / ".venv" / "bin" / "python"
        if venv_python.exists():
            os.execv(venv_python, [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]])
        raise


def main():
    """Delegate to the canonical entry point in musichouse.main."""
    _ensure_project_venv()

    import musichouse.log_setup
    from musichouse.main import main as canonical_main

    # Configure loggers early (required before any imports that use them)
    musichouse.log_setup.configure_third_party_loggers()

    return canonical_main()


if __name__ == "__main__":
    sys.exit(main())
