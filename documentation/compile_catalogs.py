"""Compile these project catalogs without an external gettext binary."""
import json
import struct
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for source in root.glob("locale/*/LC_MESSAGES/django.po"):
    catalog = {}
    for entry in source.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = entry.splitlines()
        key = json.loads(lines[0][6:])
        value = json.loads(lines[1][7:]) + "".join(json.loads(line) for line in lines[2:])
        catalog[key.encode()] = value.encode()
    keys = sorted(catalog)
    count = len(keys)
    start = 28 + 16 * count
    originals = b""
    translated = b""
    source_table, target_table = [], []
    for key in keys:
        source_table.extend((len(key), start + len(originals)))
        target_table.extend((len(catalog[key]), len(translated)))
        originals += key + b"\0"
        translated += catalog[key] + b"\0"
    target_table[1::2] = [n + start + len(originals) for n in target_table[1::2]]
    header = [0x950412DE, 0, count, 28, 28 + 8 * count, 0, 0]
    entries = header + source_table + target_table
    source.with_suffix(".mo").write_bytes(struct.pack("<" + "I" * len(entries), *entries) + originals + translated)
