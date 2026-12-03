#!/usr/bin/env python3
"""Translate musichouse_it.ts to Italian."""

import xml.etree.ElementTree as ET

# Translation dictionary
TRANSLATIONS = {
    # FixerTab
    "Filter:": "Filtro:",
    "All": "Tutti",
    "Missing Artist": "Artista mancante",
    "Missing Title": "Titolo mancante",
    "Both": "Entrambi",
    "Folder:": "Cartella:",
    "Search files...": "Cerca file...",
    "No files to fix. Click 'Scan' to find problematic files.": "Nessun file da correggere. Clicca 'Scansiona' per trovare file problematici.",
    "Fix Selected": "Correggi selezionati",
    "Fix only the files you've selected with checkboxes. Use when you want to review and fix specific files.": "Correggi solo i file selezionati con le caselle. Usa quando vuoi revisionare e correggere file specifici.",
    "Fix && Next": "Correggi e Avanti",
    "Fix the current file and automatically move to the next one. Disabled when no file is selected.": "Correggi il file corrente e passa automaticamente al successivo. Disabilitato quando nessun file è selezionato.",
    "Auto-Fix All": "Correggi tutto automaticamente",
    "Automatically fix ALL files without review. Uses suggested values from filename parsing for all missing tags.": "Correggi automaticamente TUTTI i file senza revisione. Usa i valori suggeriti dal parsing del nome file per tutti i tag mancanti.",
    "Undo Last Fix": "Annulla ultima correzione",
    "Restore the last undone tag change from the undo journal.": "Ripristina l'ultima modifica al tag annullata dal journal di annullamento.",
    "Reset DB": "Ripristina DB",
    "Delete the scan cache database and reload. All scanned file data will be lost; the next scan will rebuild it from scratch.": "Elimina il database della cache di scansione e ricarica. Tutti i dati dei file scansionati andranno persi; la prossima scansione lo ricostruirà da zero.",
    "Reset Database": "Ripristina database",
    "This will permanently delete the scan cache at:\n{path}\n\nAll scanned file data will be lost. The next scan will rebuild it.\n\nContinue?": "Questo eliminerà permanentemente la cache di scansione in:\n{path}\n\nTutti i dati dei file scansionati andranno persi. La prossima scansione li ricostruirà.\n\nContinuare?",
    "Database Reset": "Database ripristinato",
    "The scan cache database has been deleted.\nRun a scan to rebuild it.": "Il database della cache di scansione è stato eliminato.\nEsegui una scansione per ricostruirlo.",
    "Nothing to Undo": "Niente da annullare",
    "No undo entries available.": "Nessuna voce di annullamento disponibile.",
    "Undo Failed": "Annullamento fallito",
    "Failed to restore tags for {path}\nAn unexpected error occurred.": "Ripristino dei tag per {path} fallito.\nSi è verificato un errore imprevisto.",
    "Failed to restore tags for {path}\nThe file may no longer exist or could not be written.": "Ripristino dei tag per {path} fallito.\nIl file potrebbe non esistere più o non essere scrivibile.",
    "Undo Successful": "Annullamento riuscito",
    "Restored: {filename}\nOld values: Artist='{artist}', Title='{title}'": "Ripristinato: {filename}\nVecchi valori: Artista='{artist}', Titolo='{title}'",
    
    # MainWindow
    "MusicHouse": "MusicHouse",
    "&File": "&File",
    "&Scan": "&Scansiona",
    "Scan a directory for MP3 files": "Scansiona una cartella per file MP3",
    "&Settings": "&Impostazioni",
    "Open settings dialog": "Apri dialogo impostazioni",
    "E&xit": "&Esci",
    "Exit application": "Esci dall'applicazione",
    "&Edit": "&Modifica",
    "&Stop": "&Ferma",
    "Stop current scan": "Ferma scansione corrente",
    "&Help": "&Aiuto",
    "&About": "&Informazioni",
    "Show about dialog": "Mostra dialogo informazioni",
    "About MusicHouse": "Informazioni su MusicHouse",
    "<b>MusicHouse</b><br/>MP3 Tag Correction Tool<br/><br/>Version 1.0<br/>A tool for fixing missing MP3 metadata.": "<b>MusicHouse</b><br/>Strumento di correzione tag MP3<br/><br/>Versione 1.0<br/>Uno strumento per correggere i metadati MP3 mancanti.",
    "Scan": "Scansiona",
    "Scan a directory for MP3 files (Ctrl+O)": "Scansiona una cartella per file MP3 (Ctrl+O)",
    "Settings": "Impostazioni",
    "Open settings dialog (Ctrl+,)": "Apri dialogo impostazioni (Ctrl+,)",
    "Pause": "Pausa",
    "Pause the current scan": "Metti in pausa la scansione corrente",
    "Stop": "Ferma",
    "Stop the current scan (Esc)": "Ferma la scansione corrente (Esc)",
    "Ready": "Pronto",
    "Fixer": "Correttore",
    "Leaderboard": "Classifica",
    "AI Suggestions": "Suggerimenti AI",
    "Duplicates": "Duplicati",
    "Organize": "Organizza",
    "Select directory to scan": "Seleziona cartella da scansionare",
    "Scanning filesystem... (0 files found)": "Scansione filesystem... (0 file trovati)",
    "Scanning (resumed)": "Scansione (ripresa)",
    "Resume": "Riprendi",
    "Scan stopped": "Scansione fermata",
    "Scan complete: {total} files processed ({new} new, {modified} modified, {skipped} skipped)": "Scansione completata: {total} file elaborati ({new} nuovi, {modified} modificati, {skipped} saltati)",
    "Scan complete: {total} files found ({new} new, {modified} modified)": "Scansione completata: {total} file trovati ({new} nuovi, {modified} modificati)",
    "Scan complete: {total} files found": "Scansione completata: {total} file trovati",
    "Error": "Errore",
    "Scan Error": "Errore di scansione",
    "Scan in Progress": "Scansione in corso",
    "Scan is still running. Stop and exit?": "La scansione è ancora in esecuzione. Fermare ed uscire?",
    "Stopping…": "Arresto…",
    "Incremental: {new} new, {modified} modified, {skipped} skipped": "Incrementale: {new} nuovi, {modified} modificati, {skipped} saltati",
    "Found {total} files to process": "Trovati {total} file da elaborare",
    
    # SettingsDialog
    "Language": "Lingua",
    "Language:": "Lingua:",
    "System": "Sistema",
    "English": "Inglese",
    "Italiano": "Italiano",
    "Language preference. Change takes effect on restart.": "Preferenza linguistica. La modifica avrà effetto al riavvio.",
    "API Endpoint": "Endpoint API",
    "API Endpoint:": "Endpoint API:",
    "The URL of the AI API endpoint (e.g., http://localhost:8080)": "L'URL dell'endpoint API AI (es. http://localhost:8080)",
    "Test": "Test",
    "Model": "Modello",
    "Model:": "Modello:",
    "The AI model name to use for suggestions (e.g., gpt-4, llama2)": "Il nome del modello AI da usare per i suggerimenti (es. gpt-4, llama2)",
    "Exclude Directories (one per line)": "Escludi cartelle (una per riga)",
    "Exclude Directories (one per line):": "Escludi cartelle (una per riga):",
    "API Key": "Chiave API",
    "API Key:": "Chiave API:",
    "Your API key for authentication (leave empty if not required)": "La tua chiave API per l'autenticazione (lascia vuoto se non richiesta)",
    "Save": "Salva",
    "Cancel": "Annulla",
    "Validation Error": "Errore di convalida",
    "API Endpoint cannot be empty.": "L'endpoint API non può essere vuoto.",
    "API Endpoint must be a valid URL (e.g., http://localhost:8080)": "L'endpoint API deve essere un URL valido (es. http://localhost:8080)",
    "Model cannot be empty.": "Il modello non può essere vuoto.",
    "Failed to save settings.": "Salvataggio delle impostazioni fallito.",
    "Testing...": "Test in corso...",
}


def translate_ts(input_path: str, output_path: str):
    """Translate a .ts file to Italian."""
    tree = ET.parse(input_path)
    root = tree.getroot()
    
    # Find all message elements
    for context in root.findall('context'):
        for message in context.findall('message'):
            source = message.find('source')
            translation = message.find('translation')
            
            if source is not None and translation is not None:
                source_text = source.text or ""
                
                if source_text in TRANSLATIONS:
                    translation.text = TRANSLATIONS[source_text]
                    translation.set('type', 'translated')
                else:
                    # Keep as unfinished if not in dictionary
                    translation.set('type', 'unfinished')
    
    # Write output
    tree.write(output_path, encoding='unicode', xml_declaration=True)
    print(f"Translated {input_path} -> {output_path}")


if __name__ == '__main__':
    translate_ts('translations/musichouse_it.ts', 'translations/musichouse_it.ts')
