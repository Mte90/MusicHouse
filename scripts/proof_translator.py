"""Proof that translator is installed and working."""

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from musichouse import config
from musichouse.translator import ItalianTranslator, get_translator


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    
    # Set config to Italian
    config.set_language("it")
    
    # Get translator
    translator = get_translator()
    
    if translator:
        print("✓ Translator installed successfully")
        
        # Install the translator
        app.installTranslator(translator)
        print("  Translator installed in QApplication")
        
        # Test ItalianTranslator directly
        ts_path = Path(__file__).parent.parent / "translations" / "musichouse_it.ts"
        it_translator = None
        if ts_path.exists():
            it_translator = ItalianTranslator(ts_path)
            source = "Filter:"
            result = it_translator.translate("FixerTab", source)
            print(f"  Source: '{source}'")
            print(f"  Translated: '{result}'")
            
            if result == "Filtro:":
                print(f"✓ Translation working: '{source}' → '{result}'")
            else:
                print(f"✗ Expected 'Filtro:', got '{result}'")
        else:
            print(f"  TS file not found at {ts_path}")
        
        if it_translator:
            # Test another string
            source2 = "MusicHouse"
            result2 = it_translator.translate("MainWindow", source2)
            print(f"  Source: '{source2}'")
            print(f"  Translated: '{result2}'")
            if result2 == "MusicHouse":
                print(f"✓ Proper noun unchanged: '{source2}'")
            
            # Test a settings string
            source3 = "Language:"
            result3 = it_translator.translate("SettingsDialog", source3)
            print(f"  Source: '{source3}'")
            print(f"  Translated: '{result3}'")
            if result3 == "Lingua:":
                print(f"✓ Settings translation working: '{source3}' → '{result3}'")
    else:
        print("✗ No translator available")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
