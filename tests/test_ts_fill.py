"""Tests for scripts/ts_fill.py — generic .ts translation filler (T51)."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ts_fill.py"

TS_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="it_IT">
<context>
    <name>Test</name>
    <message>
        <source>Find Duplicates</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <source>Stop</source>
        <translation type="unfinished"/>
    </message>
    <message>
        <source>Already Done</source>
        <translation>Già fatto</translation>
    </message>
    <message>
        <source>Not In Map</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>
"""

MAPPING = {"Find Duplicates": "Trova duplicati", "Stop": "Ferma"}


def _run(ts_path, mapping, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(ts_path), "--json", "-", *extra],
        input=json.dumps(mapping), capture_output=True, text=True, check=False,
    )


def test_fills_both_translation_forms(tmp_path):
    ts = tmp_path / "it.ts"
    ts.write_text(TS_TEMPLATE)
    result = _run(ts, MAPPING)
    assert result.returncode == 0
    content = ts.read_text()
    assert "Trova duplicati" in content
    assert "Ferma" in content
    assert content.count('type="unfinished"') == 1  # only Not In Map remains
    assert "Già fatto" in content  # existing translations untouched


def test_strict_exit_code_when_unfinished_remain(tmp_path):
    ts = tmp_path / "it.ts"
    ts.write_text(TS_TEMPLATE)
    result = _run(ts, MAPPING, "--strict")
    assert result.returncode == 1
    assert "still unfinished: 1" in result.stdout


def test_json_file_argument(tmp_path):
    ts = tmp_path / "it.ts"
    ts.write_text(TS_TEMPLATE)
    map_file = tmp_path / "map.json"
    map_file.write_text(json.dumps(MAPPING))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(ts), "--json", str(map_file)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "filled: 2" in result.stdout


def test_missing_json_flag_is_usage_error(tmp_path):
    ts = tmp_path / "it.ts"
    ts.write_text(TS_TEMPLATE)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(ts)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2


def test_fill_translations_function_counts(tmp_path):
    ts = tmp_path / "it.ts"
    ts.write_text(TS_TEMPLATE)
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        import ts_fill

        filled, unfinished = ts_fill.fill_translations(ts, MAPPING)
        assert (filled, unfinished) == (2, 1)
    finally:
        sys.path.pop(0)
