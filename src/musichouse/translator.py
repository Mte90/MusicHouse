"""i18n translator support for MusicHouse.

Provides QTranslator subclass and language loading logic.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

from PyQt6.QtCore import QLocale, QTranslator

from musichouse import config


class ItalianTranslator(QTranslator):
    """Simple Italian translator that parses .ts file at runtime.
    
    Falls back to source text for untranslated entries.
    """
    
    def __init__(self, ts_path: Path):
        super().__init__()
        self._translations: dict[tuple[str, str], str] = {}
        self._load_translations(ts_path)
    
    def _load_translations(self, ts_path: Path) -> None:
        """Load translations from .ts file."""
        if not ts_path.exists():
            return
        
        try:
            tree = ET.parse(ts_path)
            root = tree.getroot()
            
            for context in root.findall('context'):
                context_name = context.find('name')
                if context_name is None:
                    continue
                
                for message in context.findall('message'):
                    source = message.find('source')
                    translation = message.find('translation')
                    
                    if source is not None and translation is not None:
                        source_text = source.text or ""
                        trans_text = translation.text or ""
                        
                        # Only use translation if it's marked as translated
                        if translation.get('type') != 'unfinished' and trans_text:
                            self._translations[(context_name.text, source_text)] = trans_text
        except ET.ParseError as e:
            # If parsing fails, fall back to no translations
            print(f"Warning: Failed to parse translation file {ts_path}: {e}")
    
    def translate(self, context: str, sourceText: str, disambiguation: str | None = None, n: int = -1) -> str:
        """Translate a string, falling back to source text."""
        key = (context, sourceText)
        return self._translations.get(key, sourceText)


def get_translator() -> QTranslator | None:
    """Get translator based on language config.
    
    Returns:
        QTranslator for the configured language, or None if no translation needed.
    """
    lang = config.get_language()
    
    # "system" means use Qt's system locale
    if lang == "system":
        system_lang = QLocale.system().name()
        # Italian locale codes: it, it_IT, it_IT.UTF-8
        if system_lang.startswith('it'):
            lang = "it"
        else:
            lang = "en"  # Default to English for non-Italian systems
    
    # English is the source language - no translator needed
    if lang == "en":
        return None
    
    # Italian translation
    if lang == "it":
        ts_path = Path(__file__).parent.parent.parent / "translations" / "musichouse_it.ts"
        if ts_path.exists():
            return ItalianTranslator(ts_path)
    
    return None
