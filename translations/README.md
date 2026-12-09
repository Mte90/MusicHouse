# MusicHouse Translations

This directory contains translation files for the MusicHouse application.

## Adding/Updating Translations

1. **Extract strings**: Run `pylupdate6` to scan source files and update the `.ts` file:
   ```bash
   pylupdate6 -ts translations/musichouse_it.ts src/musichouse/ui/main_window.py src/musichouse/ui/fixer_tab.py ...
   ```

2. **Translate**: Edit the `.ts` file to add Italian translations. Each `<message>` has:
   - `<source>`: The original English string
   - `<translation>`: The Italian translation (add `type="unfinished"` if incomplete)

3. **Compile**: Convert `.ts` to `.qm` (binary format) using `lrelease`:
   ```bash
   lrelease translations/musichouse_it.ts -qm translations/musichouse_it.qm
   ```

## How Translations Load

At startup, `main.py` checks the `language` config setting:
- `"system"`: Use the system locale (Italian if detected)
- `"en"`: English (no translator)
- `"it"`: Italian (loads `musichouse_it.qm`)

The translator is installed before `MainWindow` is shown. Changing the language requires a restart to take effect.

## File Formats

- `.ts`: XML source file (human-editable, contains all strings)
- `.qm`: Binary compiled file (used at runtime, faster lookup)

Always commit both `.ts` and `.qm` files.
