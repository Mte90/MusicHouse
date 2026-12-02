#!/usr/bin/env python3
"""MusicHouse application entry point - shim for ./main.py launch."""

import sys
from pathlib import Path

# Add src to path for imports (allows running without prior install)
src_path = Path(__file__).parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))


def main():
    """Delegate to the canonical entry point in musichouse.main."""
    import musichouse.log_setup
    from musichouse.main import main as canonical_main
    
    # Configure loggers early (required before any imports that use them)
    musichouse.log_setup.configure_third_party_loggers()
    
    return canonical_main()


if __name__ == "__main__":
    sys.exit(main())
