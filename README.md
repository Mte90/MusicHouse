# musichouse
[![License](https://img.shields.io/badge/License-GPL%20v3-blue.svg)](http://www.gnu.org/licenses/gpl-3.0)   

MP3 metadata fixer and AI artist suggestions tool.

## Features

- Scan MP3 files recursively in a directory
- Fix missing ID3 tags using filename pattern "artist - title"
- Artist inference from parent folder name
- AI suggestions for similar artists (OpenAI-compatible API)
- Artist leaderboard with caching
- Duplicate MP3 detection (fingerprint-based with metadata fallback)
- AI folder organization analysis (MusicBrainz-assisted)

<img width="815" height="639" alt="Image" src="https://github.com/user-attachments/assets/d8e76e40-c708-498e-b34e-4f0a20d8b249" />
<img width="815" height="639" alt="Image" src="https://github.com/user-attachments/assets/c5c43262-beac-4a38-8446-3e6b873c3f1a" />
<img width="815" height="639" alt="Image" src="https://github.com/user-attachments/assets/4059afa4-6526-4dc1-8a27-651538b73444" />

## Requirements

- Python 3.10+
- PyQt6
- eyed3

### Optional: Chromaprint for Duplicate Detection

For fingerprint-based duplicate detection (more accurate than metadata-only mode), install `fpcalc`:

- **Linux (Debian/Ubuntu)**: `sudo apt install chromaprint-tools`
- **macOS**: `brew install chromaprint`
- **Windows**: Download from the [Chromaprint releases page](https://github.com/acoustid/chromaprint/releases)

The app automatically detects `fpcalc` on startup and uses it if available.

## Usage

### Setup

```bash
uv sync --extra test

Optionally set `MUSICHOUSE_CONFIG_DIR` to an absolute path to relocate the configuration directory (config.json, scan database, undo journal) — primarily used by the test suite to guarantee isolation from your real configuration. The AI API key can come from three places, in this order of precedence: the `MUSICHOUSE_API_KEY` environment variable; an environment reference stored in config.json such as `"api_key": "${MY_SECRET_KEY}"` (resolved at read time, so the key itself never has to live in the file; docker-compose syntax); or a literal key string stored in config.json.
```

### Running the application

Three ways to launch MusicHouse:

**1. Installed entry point** (recommended after setup):
```bash
uv run musichouse
```

**2. Direct shim launch** (no install required, preserves daily habit):
```bash
./main.py
```

**3. Python module** (alternative):
```bash
uv run python -m musichouse.main
```

The configuration (API endpoint, model, key) is set via the Settings dialog in the app.

The API key is stored in plaintext in the local config file (`~/.config/musichouse/config.json` on Linux) with file permissions 0600 for basic security.

The scan directory selection remembers the last used directory.

## Command line

MusicHouse provides a headless CLI for batch operations. Run commands with:

```bash
uv run musichouse <command> [options]
```

Or via the Python module:

```bash
uv run python -m musichouse.cli <command> [options]
```

### scan

Recursively scan a directory for MP3 files and update the cache.

```bash
musichouse scan /path/to/music
```

Output example:
```
Scanning: /path/to/music
Files scanned: 150
Artists found: 23
Elapsed: 2.34s
```

### dedupe

Find duplicate MP3 files using fingerprint mode (if `fpcalc` is available) or metadata mode.

```bash
musichouse dedupe /path/to/music [--report duplicates.csv]
```

Options:
- `--report PATH`: Write a CSV report with columns: group_id, path, similarity_percent, duration

Output example:
```
Using fingerprint mode for duplicate detection (stderr)

Group 1:
  - /music/Artist1/Song.mp3 (Artist1 - Song, 100.0% similar, 180.0s)
  - /music/Backup/Song.mp3 (Artist1 - Song, 100.0% similar, 180.0s)

Total duplicate groups: 1
Elapsed: 0.45s
```

### organize

Analyze folder structure and print classification suggestions (dry-run only, no file operations).

```bash
musichouse organize /path/to/music [--dry-run]
```

The `--dry-run` flag is the default and only mode. This command prints:
- Folder type counts (GENRE_CONTAINER, CORRECT_ARTIST, MISNAMED_ARTIST, MIXED, EMPTY)
- Suggested renames for misnamed artist folders
- Mixed artist folder warnings
- Cached MusicBrainz genres for artists

Output example:
```
Analyzing: /path/to/music
(Dry run - no file operations will be performed)

Folder classifications:
  GENRE_CONTAINER: 2
  CORRECT_ARTIST: 15
  MISNAMED_ARTIST: 3
  MIXED: 1
  EMPTY: 0

Suggested renames:
  Misc → The Beatles
  Rock → Metallica
  Pop → Queen

Mixed artist folders (split recommended):
  Compilation: Artist1, Artist2, Artist3
```

### version

Print the version:

```bash
musichouse --version
# musichouse 0.1.0
```

### Exit codes

- `0`: Success
- `1`: Runtime error (prints error message to stderr)
- `2`: Argparse/usage error (argparse default)

## Duplicate Detection

The Duplicates tab finds identical or near-identical MP3 files using two modes:

**Fingerprint mode** (requires `fpcalc`):
- Computes audio fingerprints using Chromaprint
- Groups files by duration (±2s tolerance), then compares fingerprints
- Uses ≥85% similarity threshold to identify duplicates
- Detects duplicates even when metadata differs (e.g., different tags, renamed files)

**Metadata-only mode** (default, no dependencies):
- Groups files by normalized artist + title
- Useful when `fpcalc` is not installed
- Less accurate — relies on tag consistency

### How to use

1. Navigate to the **Duplicates** tab
2. Click **Find Duplicates**
3. If `fpcalc` is available, fingerprinting runs first (status bar shows progress)
4. Duplicate groups are displayed in a table, with similarity percentages and durations
5. Checkboxes pre-select all but the first file in each group (the reference copy)
6. Review the selected files, adjust checkboxes if needed
7. Click **Delete Selected** — files are sent to trash (via `send2trash`) first, falling back to permanent deletion
8. Confirm deletion in the dialog

Example duplicate group:
```
Group 1:
  - /music/Artist1/Song.mp3 (Reference, 100% similarity)
  - /music/Backup/Song (1).mp3 (98.5% similarity, 3:42 duration)
  - /music/Old/Song.mp3 (97.2% similarity, 3:41 duration)
```

## AI Folder Organization

The Organize tab analyzes your folder structure and suggests improvements using AI and MusicBrainz genre data.

### How it works

1. **Folder classification**: Scans the directory tree, classifying each folder:
   - **GENRE_CONTAINER**: Has subfolders, no direct MP3s (already organized — skipped)
   - **CORRECT_ARTIST**: Single artist, folder name matches artist (no action needed)
   - **MISNAMED_ARTIST**: Single artist, folder name doesn't match (suggested rename)
   - **MIXED**: Multiple artists in one folder (flagged for splitting)
   - **EMPTY**: No files, no subfolders

2. **MusicBrainz integration**:
   - Fetches artist genres from the free MusicBrainz API
   - No authentication required, rate-limited to 1 request/second
   - Requires `User-Agent` header (set to `MusicHouse/1.0.0`)
   - Genres are cached in SQLite to avoid redundant API calls

3. **AI suggestions**:
   - Uses the configured LLM backend (local or remote, set in Settings)
   - Analyzes genre distribution and folder structure
   - Suggests file moves to appropriate artist/genre folders
   - Suggests folder renames for misnamed artist folders

### How to use

1. Navigate to the **Organize** tab
2. Click **Analyze**
3. Wait for the analysis to complete (progress shown in status bar)
4. Review suggestions in the table:
   - **Move** suggestions: File should be moved to a different folder
   - **Rename** suggestions: Folder name should be updated to match artist
5. Each suggestion includes a reason (e.g., "Artist 'The Beatles' belongs in folder 'The Beatles'")
6. Check the actions you want to apply
7. Click **Apply Selected** — confirm in the dialog
8. Changes are applied one by one (move/rename operations)

All actions require explicit user confirmation — nothing is auto-applied.

### Example suggestions

```
Move: /music/Misc/Abbey Road.mp3 → /music/The Beatles/Abbey Road.mp3
Reason: Artist 'The Beatles' detected from metadata; folder 'The Beatles' exists.

Rename: /music/Beatles, The → /music/The Beatles
Reason: Folder name 'Beatles, The' doesn't match artist 'The Beatles'.
```

## Development

```bash
pip3.12 install pytest pytest-qt
pytest3.12 -v
```

## Translations

MusicHouse supports Italian (it) translations. To change the language:

1. Open Settings (gear icon in the top-right)
2. Go to the "General" tab
3. Select "Italiano" from the Language dropdown
4. Restart the application

To add or update translations, see `translations/README.md`.
