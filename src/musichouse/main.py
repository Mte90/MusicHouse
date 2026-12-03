"""MusicHouse application entry point."""

import sys

from musichouse import log_setup

# Configure third-party loggers early to suppress noise
log_setup.configure_third_party_loggers()


def main() -> int:
    """Launch the MusicHouse application.
    
    If CLI arguments are provided, run the CLI. Otherwise launch the GUI.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    # CLI path: any arguments → run CLI (no PyQt6 import)
    if len(sys.argv) > 1:
        from musichouse import cli
        return cli.main(sys.argv[1:])
    
    # GUI path: no arguments → launch Qt app
    from PyQt6.QtWidgets import QApplication

    from musichouse.translator import get_translator
    from musichouse.ui.main_window import MainWindow
    from musichouse.utils.lock import SingleInstanceLock
    
    # Acquire single-instance lock
    try:
        SingleInstanceLock()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1
    
    app = QApplication(sys.argv)
    
    # Install translator based on language config
    translator = get_translator()
    if translator:
        app.installTranslator(translator)
    
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
