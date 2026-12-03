"""Command-line interface for MusicHouse batch operations."""

import argparse
import csv
import logging
import sys
import time
from pathlib import Path

import eyed3

from musichouse import __version__

logger = logging.getLogger(__name__)
from musichouse.duplicates import (
    find_duplicates,
    is_fpcalc_available,
)
from musichouse.leaderboard_cache import LeaderboardCache
from musichouse.organizer import analyze_folder_structure
from musichouse.scanner import MP3Scanner
from musichouse.undo import restore_entry


def cmd_scan(args: argparse.Namespace) -> int:
    """Execute the scan command.
    
    Recursively scan a directory for MP3 files and update the cache.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    scan_dir = Path(args.directory)
    if not scan_dir.is_dir():
        print(f"Error: '{scan_dir}' is not a directory", file=sys.stderr)
        return 1
    
    cache = LeaderboardCache()
    scanner = MP3Scanner(scan_dir)
    
    print(f"Scanning: {scan_dir}")
    start_time = time.time()
    
    # Phase 1: Find files
    files = scanner.scan()
    print(f"Files found: {len(files)}")
    
    # Phase 2: Read tags and populate cache
    print("Reading tags...")
    files_info = []
    artists = set()
    
    for i, file_path in enumerate(files, 1):
        if i % 100 == 0:
            print(f"  Processing: {i}/{len(files)} files")
        
        try:
            audio_file = eyed3.load(str(file_path))
            artist = getattr(audio_file.tag, 'artist', None) if audio_file and audio_file.tag else None
            title = getattr(audio_file.tag, 'title', None) if audio_file and audio_file.tag else None
            stat = file_path.stat() if file_path.exists() else None
            
            if artist and isinstance(artist, str) and artist.strip():
                artists.add(artist)
            
            files_info.append({
                'path': str(file_path),
                'size': stat.st_size if stat else 0,
                'mtime': stat.st_mtime if stat else 0,
                'artist': artist,
                'title': title,
            })
        except eyed3.EncodingError as e:
            stat = file_path.stat() if file_path.exists() else None
            files_info.append({
                'path': str(file_path),
                'size': stat.st_size if stat else 0,
                'mtime': stat.st_mtime if stat else 0,
                'artist': None,
                'title': None,
            })
            logger.debug(f"Failed to read tags for {file_path}: {e}")
    
    # Update cache
    conn = cache._get_connection()
    for info in files_info:
        conn.execute(
            """INSERT OR REPLACE INTO scan_cache (path, size, mtime, artist, title, scan_time)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (info['path'], info['size'], info['mtime'], info['artist'], info['title'], time.time())
        )
    conn.commit()
    
    elapsed = time.time() - start_time
    
    print(f"Files scanned: {len(files)}")
    print(f"Artists found: {len(artists)}")
    print(f"Elapsed: {elapsed:.2f}s")
    
    return 0


def cmd_dedupe(args: argparse.Namespace) -> int:
    """Execute the dedupe command.
    
    Find duplicate MP3 files using fingerprint or metadata mode.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    scan_dir = Path(args.directory)
    if not scan_dir.is_dir():
        print(f"Error: '{scan_dir}' is not a directory", file=sys.stderr)
        return 1
    
    cache = LeaderboardCache()
    
    # Check which mode we're using
    fpcalc_available = is_fpcalc_available()
    mode = "fingerprint" if fpcalc_available else "metadata"
    print(f"Using {mode} mode for duplicate detection", file=sys.stderr)
    
    # Run duplicate detection
    start_time = time.time()
    groups = find_duplicates(cache)
    elapsed = time.time() - start_time
    
    if not groups:
        print("No duplicates found.")
        return 0
    
    # Print groups to stdout
    for i, group in enumerate(groups, 1):
        print(f"\nGroup {i}:")
        for file_info in group:
            path = file_info['path']
            artist = file_info['artist'] or '(unknown)'
            title = file_info['title'] or '(unknown)'
            similarity = file_info.get('similarity')
            duration = file_info.get('duration')
            
            line = f"  - {path}"
            line += f" ({artist} - {title})"
            if similarity is not None:
                line += f", {similarity:.1f}% similar"
            if duration is not None:
                line += f", {duration:.1f}s"
            print(line)
    
    print(f"\nTotal duplicate groups: {len(groups)}")
    print(f"Elapsed: {elapsed:.2f}s")
    
    # Write CSV report if requested
    if args.report:
        report_path = Path(args.report)
        with open(report_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['group_id', 'path', 'similarity_percent', 'duration'])
            for i, group in enumerate(groups, 1):
                for file_info in group:
                    similarity = file_info.get('similarity')
                    duration = file_info.get('duration')
                    writer.writerow([
                        i,
                        file_info['path'],
                        f"{similarity:.1f}" if similarity is not None else '',
                        f"{duration:.1f}" if duration is not None else '',
                    ])
        print(f"Report written to: {report_path}")
    
    return 0


def cmd_organize(args: argparse.Namespace) -> int:
    """Execute the organize command (PLAN-ONLY).
    
    Analyze folder structure and print classification suggestions.
    No file operations are performed.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    scan_dir = Path(args.directory)
    if not scan_dir.is_dir():
        print(f"Error: '{scan_dir}' is not a directory", file=sys.stderr)
        return 1
    
    cache = LeaderboardCache()
    
    print(f"Analyzing: {scan_dir}")
    print("(Dry run - no file operations will be performed)")
    print()
    
    results = analyze_folder_structure(scan_dir, cache)
    
    # Print classifications
    genre_containers = [r for r in results if r.folder_type.name == 'GENRE_CONTAINER']
    correct_artist = [r for r in results if r.folder_type.name == 'CORRECT_ARTIST']
    misnamed_artist = [r for r in results if r.folder_type.name == 'MISNAMED_ARTIST']
    mixed = [r for r in results if r.folder_type.name == 'MIXED']
    empty = [r for r in results if r.folder_type.name == 'EMPTY']
    
    print("Folder classifications:")
    print(f"  GENRE_CONTAINER: {len(genre_containers)}")
    print(f"  CORRECT_ARTIST: {len(correct_artist)}")
    print(f"  MISNAMED_ARTIST: {len(misnamed_artist)}")
    print(f"  MIXED: {len(mixed)}")
    print(f"  EMPTY: {len(empty)}")
    print()
    
    # Print detailed suggestions for actionable items
    if misnamed_artist:
        print("Suggested renames:")
        for info in misnamed_artist:
            print(f"  {info.path.name} → {info.suggested_name}")
        print()
    
    if mixed:
        print("Mixed artist folders (split recommended):")
        for info in mixed:
            artists_str = ', '.join(info.artists)
            print(f"  {info.path.name}: {artists_str}")
        print()
    
    # Show genres from cache where available
    has_genres = False
    for info in correct_artist + misnamed_artist:
        for artist in info.artists:
            genres = cache.get_artist_genres(artist)
            if genres:
                if not has_genres:
                    print("Cached genres from MusicBrainz:")
                    has_genres = True
                print(f"  {artist}: {', '.join(genres)}")
    
    if has_genres:
        print()
    
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    """Execute the undo command.
    
    List or restore undo journal entries.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    # T23: Import here to avoid PyQt6 on CLI path
    from musichouse.undo import list_entries as get_entries
    
    if args.list_paths:
        # List all paths that have entries
        entries = get_entries()
        paths = sorted({e["path"] for e in entries})
        if not paths:
            print("No undo entries found.")
            return 0
        for path in paths:
            print(path)
        return 0
    
    if args.restore:
        # Restore mode
        target = args.restore
        
        if target == "latest":
            # Restore newest entry across all paths
            entries = get_entries(limit=1)
            if not entries:
                print("No undo entries found.", file=sys.stderr)
                return 1
            entry = entries[-1]  # Newest is last
            print(f"Restoring latest entry: {entry['path']}")
            print(f"  {entry['old_artist']} → {entry['new_artist']}")
            print(f"  {entry['old_title']} → {entry['new_title']}")
            if restore_entry(entry):
                print("Restored successfully.")
                return 0
            else:
                print("Restore failed.", file=sys.stderr)
                return 1
        else:
            # Restore latest entry for specific path
            entries = get_entries(path=target, limit=1)
            if not entries:
                print(f"No undo entries found for: {target}", file=sys.stderr)
                return 1
            entry = entries[-1]  # Newest is last
            print(f"Restoring latest entry for {target}")
            print(f"  {entry['old_artist']} → {entry['new_artist']}")
            print(f"  {entry['old_title']} → {entry['new_title']}")
            if restore_entry(entry):
                print("Restored successfully.")
                return 0
            else:
                print("Restore failed.", file=sys.stderr)
                return 1
    else:
        # Default: list last 20 entries
        entries = get_entries(limit=20)
        if not entries:
            print("No undo entries found.")
            return 0
        
        print(f"Last {len(entries)} undo entries (newest last):")
        print()
        for entry in entries:
            # Format timestamp
            ts = entry.get("ts", "?")
            path = entry.get("path", "?")
            old_artist = entry.get("old_artist", "?")
            old_title = entry.get("old_title", "?")
            new_artist = entry.get("new_artist", "?")
            new_title = entry.get("new_title", "?")
            
            print(f"  {ts}")
            print(f"    Path: {path}")
            print(f"    Artist: {old_artist} → {new_artist}")
            print(f"    Title:  {old_title} → {new_title}")
            print()
        
        return 0


def main(argv: list[str] | None = None) -> int:
    """Main entry point for the CLI.
    
    Args:
        argv: Command-line arguments (defaults to sys.argv[1:])
        
    Returns:
        Exit code
    """
    parser = argparse.ArgumentParser(
        prog='musichouse',
        description='MusicHouse - MP3 metadata management CLI',
    )
    parser.add_argument(
        '--version',
        action='store_true',
        help='Print version and exit',
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # scan command
    scan_parser = subparsers.add_parser(
        'scan',
        help='Recursively scan a directory for MP3 files',
    )
    scan_parser.add_argument(
        'directory',
        help='Directory to scan',
    )
    scan_parser.set_defaults(func=cmd_scan)
    
    # dedupe command
    dedupe_parser = subparsers.add_parser(
        'dedupe',
        help='Find duplicate MP3 files',
    )
    dedupe_parser.add_argument(
        'directory',
        help='Directory to scan for duplicates',
    )
    dedupe_parser.add_argument(
        '--report',
        metavar='PATH',
        help='Write CSV report to PATH',
    )
    dedupe_parser.set_defaults(func=cmd_dedupe)
    
    # organize command
    organize_parser = subparsers.add_parser(
        'organize',
        help='Analyze folder structure (dry-run only)',
    )
    organize_parser.add_argument(
        'directory',
        help='Directory to analyze',
    )
    organize_parser.add_argument(
        '--dry-run',
        action='store_true',
        default=True,
        help='Plan-only mode (default, no file operations)',
    )
    organize_parser.set_defaults(func=cmd_organize)
    
    # undo command
    undo_parser = subparsers.add_parser(
        'undo',
        help='List or restore undo journal entries',
    )
    undo_parser.add_argument(
        '--restore',
        metavar='PATH|latest',
        help='Restore latest entry for PATH or "latest" for newest across all paths',
    )
    undo_parser.add_argument(
        '--all-paths',
        action='store_true',
        dest='list_paths',
        help='List all paths that have undo entries',
    )
    undo_parser.set_defaults(func=cmd_undo)
    
    args = parser.parse_args(argv)
    
    if args.version:
        print(f'musichouse {__version__}')
        return 0
    
    if args.command is None:
        parser.print_help()
        return 0
    
    return args.func(args)
