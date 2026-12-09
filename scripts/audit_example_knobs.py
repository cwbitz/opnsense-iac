#!/usr/bin/env python3
"""Audit that inventory/host_vars/example/main.yml and knob_schema.yml agree."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "inventory" / "host_vars" / "example" / "main.yml"
SCHEMA = ROOT / "inventory" / "knob_schema.yml"
SHARED = ROOT / "inventory" / "group_vars" / "all" / "main.yml"

TOP_KEY = re.compile(r"^([a-z_][a-z0-9_]*):")
SCHEMA_KEY = re.compile(r"^  ([a-z_][a-z0-9_]*):")


def top_level_keys(path: Path) -> set[str]:
    return {
        match.group(1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if (match := TOP_KEY.match(line))
    }


def schema_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    inside = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("operator_knob_schema:"):
            inside = True
            continue
        if inside and line and not line.startswith(" "):
            inside = False
        if inside and (match := SCHEMA_KEY.match(line)):
            keys.add(match.group(1))
    return keys


def main() -> int:
    example = top_level_keys(EXAMPLE)
    schema = schema_keys(SCHEMA)
    shared = top_level_keys(SHARED)
    expected = example | (shared & schema)
    missing = schema - expected
    extra = example - schema
    if missing or extra:
        print("knob schema mismatch", file=sys.stderr)
        if missing:
            print(f"  schema keys not in the example or shared defaults: {sorted(missing)}", file=sys.stderr)
        if extra:
            print(f"  example keys not in the schema: {sorted(extra)}", file=sys.stderr)
        return 1
    print(f"knob schema OK: {len(schema)} keys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
