#!/usr/bin/env python3
"""Fill unfinished translations in a Qt .ts file from a JSON mapping.

Usage:
    scripts/ts_fill.py translations/musichouse_it.ts --json map.json
    cat map.json | scripts/ts_fill.py translations/musichouse_it.ts --json -
    scripts/ts_fill.py translations/musichouse_it.ts --json map.json --strict

The JSON maps source text to the Italian translation:
    {"Find Duplicates": "Trova duplicati", ...}

ElementTree is used instead of regex because pylupdate6 emits both
`<translation>...</translation>` and self-closing `<translation/>` forms.
After filling, run `lrelease <file> -qm <file>.qm` to recompile.
Exit codes: 0 ok; 1 unfinished entries remain (only with --strict); 2 usage error.
"""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def fill_translations(ts_path: Path, mapping: dict[str, str]) -> tuple[int, int]:
    """Fill unfinished <translation> elements from mapping.

    Returns:
        (filled, still_unfinished) counts.
    """
    tree = ET.parse(ts_path)
    filled = 0
    unfinished = 0
    for message in tree.iter("message"):
        source_el = message.find("source")
        translation_el = message.find("translation")
        if source_el is None or translation_el is None:
            continue
        if translation_el.get("type") != "unfinished":
            continue
        translation = mapping.get(source_el.text)
        if translation is None:
            unfinished += 1
            continue
        translation_el.text = translation
        del translation_el.attrib["type"]
        filled += 1
    tree.write(ts_path, encoding="utf-8", xml_declaration=True)
    return filled, unfinished


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    ts_path = Path(argv[1])
    json_arg = None
    strict = False
    it = iter(argv[2:])
    for flag in it:
        if flag == "--json":
            json_arg = next(it, None)
        elif flag == "--strict":
            strict = True
        else:
            print(f"unknown argument: {flag}", file=sys.stderr)
            return 2
    if json_arg is None:
        print("--json is required (path or '-' for stdin)", file=sys.stderr)
        return 2

    raw = sys.stdin.read() if json_arg == "-" else Path(json_arg).read_text()
    mapping = json.loads(raw)

    filled, unfinished = fill_translations(ts_path, mapping)
    print(f"filled: {filled}, still unfinished: {unfinished}")
    if strict and unfinished:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
