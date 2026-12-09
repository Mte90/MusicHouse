"""Duplicate MP3 file detection using audio fingerprints or metadata."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import eyed3

from musichouse.fingerprint import (
    durations_match,
    is_fpcalc_available,
    similarity_percent,
)
from musichouse.leaderboard_cache import LeaderboardCache

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 85.0  # percent
DURATION_TOLERANCE = 2.0     # seconds


def _get_bitrate(path: str) -> tuple[int, int]:
    """Get (bitrate_kbps, sample_rate_khz) for an MP3 file.
    
    Returns (0, 0) if bitrate is unreadable (treated as lowest quality).
    Lazy import: eyed3 loaded inside this function.
    """
    try:
        audio: Any = eyed3.load(path)
        if audio and audio.audio_properties:
            # bitrate is in kbps, sample_rate in Hz
            bitrate = audio.audio_properties.bit_rate // 1000  # Convert to kbps
            sample_rate = audio.audio_properties.sample_rate // 1000  # Convert to kHz
            return (bitrate, sample_rate)
    except (OSError, AttributeError, TypeError) as e:
        # Any error reading -> treat as lowest quality
        logger.debug(f"Could not read bitrate for {path}: {e}")
    return (0, 0)


def pick_reference(paths: list[str], bitrate_reader: Callable[[str], tuple[int, int]] | None = None) -> str:
    """Pick the best reference copy from a list of duplicate paths.
    
    Ranking (highest quality first):
    1. Higher bitrate (kbps)
    2. Higher sample rate (kHz) - tie-breaker
    3. Shallower path (fewer directory levels - less "backup/old" nesting)
    4. Path string (deterministic tie-breaker)
    
    Args:
        paths: List of file paths to rank
        bitrate_reader: Optional callable for testing; defaults to _get_bitrate
    
    Returns:
        The path with highest quality audio
    """
    if not paths:
        raise ValueError("paths list cannot be empty")
    
    if bitrate_reader is None:
        bitrate_reader = _get_bitrate
    
    def sort_key(path: str) -> tuple[int, int, int, str]:
        """Sort key: higher is better for first 3 fields, so we negate them."""
        bitrate, sample_rate = bitrate_reader(path)
        depth = path.count('/')
        # Negate bitrate and sample_rate so higher values sort first
        # Negate depth so shallower paths sort first
        return (-bitrate, -sample_rate, depth, path)
    
    # Sort and return the best (first) path
    sorted_paths = sorted(paths, key=sort_key)
    return sorted_paths[0]


def _normalize_metadata(value: str) -> str:
    """Lowercase, strip, collapse internal whitespace."""
    if not value:
        return ""
    return " ".join(value.lower().strip().split())


def _get_all_scan_rows(cache: LeaderboardCache) -> list[dict]:
    """Get all rows from scan_cache with all fields."""
    conn = cache._get_connection()
    cursor = conn.execute(
        """SELECT path, size, mtime, artist, title, scan_time, needs_fixing, 
                  missing_artist, missing_title, suggested_artist, suggested_title,
                  tag_data, fingerprint, duration
           FROM scan_cache"""
    )
    rows = []
    for row in cursor.fetchall():
        rows.append({
            'path': row['path'],
            'size': row['size'],
            'mtime': row['mtime'],
            'artist': row['artist'],
            'title': row['title'],
            'scan_time': row['scan_time'],
            'needs_fixing': row['needs_fixing'],
            'missing_artist': row['missing_artist'],
            'missing_title': row['missing_title'],
            'suggested_artist': row['suggested_artist'],
            'suggested_title': row['suggested_title'],
            'tag_data': row['tag_data'],
            'fingerprint': row['fingerprint'],
            'duration': row['duration'],
        })
    return rows


class _UnionFind:
    """Simple union-find data structure for grouping duplicates."""
    
    def __init__(self):
        self.parent: dict[int, int] = {}
        self.rank: dict[int, int] = {}
    
    def _find(self, x: int) -> int:
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
        if self.parent[x] != x:
            self.parent[x] = self._find(self.parent[x])
        return self.parent[x]
    
    def union(self, x: int, y: int) -> None:
        root_x = self._find(x)
        root_y = self._find(y)
        if root_x == root_y:
            return
        if self.rank[root_x] < self.rank[root_y]:
            root_x, root_y = root_y, root_x
        self.parent[root_y] = root_x
        if self.rank[root_x] == self.rank[root_y]:
            self.rank[root_x] += 1
    
    def get_groups(self) -> list[list[int]]:
        groups: dict[int, list[int]] = {}
        for item in self.parent:
            root = self._find(item)
            if root not in groups:
                groups[root] = []
            groups[root].append(item)
        return list(groups.values())


def find_duplicates_fingerprint(cache: LeaderboardCache) -> list[list[dict]]:
    """
    Find duplicates using audio fingerprints.
    
    Bucket files by duration (±2s), compare fingerprints within each bucket,
    group files with similarity ≥85%.
    
    Returns list of duplicate groups, each group is a list of dicts:
    {"path": str, "artist": str, "title": str, "size": int, "duration": float, "similarity": float}
    Only returns groups with 2+ files.
    
    Skips pairs involving malformed fingerprints (non-empty but len % 4 != 0).
    Logs a summary warning of corrupt fingerprints found.
    """
    rows = _get_all_scan_rows(cache)
    
    # Track malformed fingerprints for logging
    malformed_paths: list[str] = []
    
    files_with_fp = []
    for r in rows:
        fp = r['fingerprint']
        if fp is None or r['duration'] is None:
            continue
        # Check for malformed fingerprint (non-empty but not multiple of 4)
        if len(fp) > 0 and len(fp) % 4 != 0:
            malformed_paths.append(r['path'])
            continue
        files_with_fp.append(r)
    
    duration_buckets: dict[int, list[dict]] = {}
    for f in files_with_fp:
        bucket_key = round(f['duration'])
        if bucket_key not in duration_buckets:
            duration_buckets[bucket_key] = []
        duration_buckets[bucket_key].append(f)
    
    uf = _UnionFind()
    file_by_path: dict[str, dict] = {}
    
    # Log malformed fingerprints if any were found
    if malformed_paths:
        logger.warning(f"Found {len(malformed_paths)} corrupt fingerprint(s): {malformed_paths}")
    
    for bucket_key, files in duration_buckets.items():
        for i, f1 in enumerate(files):
            path_i = f1['path']
            file_by_path[path_i] = f1
            for j in range(i + 1, len(files)):
                f2 = files[j]
                if not durations_match(f1['duration'], f2['duration'], DURATION_TOLERANCE):
                    continue
                # Skip pairs with malformed fingerprints (already filtered, but double-check)
                fp1, fp2 = f1['fingerprint'], f2['fingerprint']
                if (len(fp1) > 0 and len(fp1) % 4 != 0) or (len(fp2) > 0 and len(fp2) % 4 != 0):
                    continue
                sim = similarity_percent(fp1, fp2)
                if sim >= SIMILARITY_THRESHOLD:
                    idx_i = path_i
                    idx_j = f2['path']
                    file_by_path[idx_j] = f2
                    uf.union(idx_i, idx_j)
    
    groups = uf.get_groups()
    result = []
    
    # Cache for bitrate reads within this run
    _bitrate_cache: dict[str, tuple[int, int]] = {}
    
    def _cached_bitrate_reader(path: str) -> tuple[int, int]:
        if path not in _bitrate_cache:
            _bitrate_cache[path] = _get_bitrate(path)
        return _bitrate_cache[path]
    
    for group in groups:
        if len(group) < 2:
            continue
        paths = sorted(group)
        group_files = [file_by_path[p] for p in paths]
        
        # Pick reference using quality ranking
        ref_path = pick_reference(paths, _cached_bitrate_reader)
        ref = next(f for f in group_files if f['path'] == ref_path)
        ref_fp = ref['fingerprint']
        
        group_result = []
        for f in group_files:
            if f['path'] == ref['path']:
                sim = 100.0
            else:
                fp = f['fingerprint']
                # Skip if reference or target fingerprint is malformed
                if (len(ref_fp) > 0 and len(ref_fp) % 4 != 0) or (len(fp) > 0 and len(fp) % 4 != 0):
                    sim = 0.0
                else:
                    sim = similarity_percent(ref_fp, fp)
            
            group_result.append({
                'path': f['path'],
                'artist': f['artist'] or '',
                'title': f['title'] or '',
                'size': f['size'],
                'duration': f['duration'],
                'similarity': sim,
            })
        
        result.append(group_result)
    
    return result


def find_duplicates_metadata(cache: LeaderboardCache) -> list[list[dict]]:
    """
    Find duplicates using metadata.
    
    Group by normalized (lowercased, stripped) artist + title.
    Tiebreak with quality ranking (bitrate, sample rate, path depth).
    
    Returns same structure as fingerprint version (duration and similarity will be None).
    Only returns groups with 2+ files.
    """
    rows = _get_all_scan_rows(cache)
    
    metadata_groups: dict[str, list[dict]] = {}
    
    for r in rows:
        artist = _normalize_metadata(r['artist'] or '')
        title = _normalize_metadata(r['title'] or '')
        if not artist or not title:
            continue
        key = f"{artist}||{title}"
        if key not in metadata_groups:
            metadata_groups[key] = []
        metadata_groups[key].append(r)
    
    # Cache for bitrate reads within this run
    _bitrate_cache: dict[str, tuple[int, int]] = {}
    
    def _cached_bitrate_reader(path: str) -> tuple[int, int]:
        if path not in _bitrate_cache:
            _bitrate_cache[path] = _get_bitrate(path)
        return _bitrate_cache[path]
    
    result = []
    for files in metadata_groups.values():
        if len(files) < 2:
            continue
        # Sort by quality ranking (best first)
        paths = [f['path'] for f in files]
        ref_path = pick_reference(paths, _cached_bitrate_reader)
        # Reorder files so reference is first
        files_sorted = sorted(files, key=lambda f: 0 if f['path'] == ref_path else 1)
        group_result = []
        for f in files_sorted:
            group_result.append({
                'path': f['path'],
                'artist': f['artist'] or '',
                'title': f['title'] or '',
                'size': f['size'],
                'duration': None,
                'similarity': None,
            })
        result.append(group_result)
    
    return result


def find_duplicates(cache: LeaderboardCache) -> list[list[dict]]:
    """
    Auto-select: use fingerprint mode if fpcalc available, else metadata mode.
    """
    if is_fpcalc_available():
        return find_duplicates_fingerprint(cache)
    else:
        return find_duplicates_metadata(cache)