#!/usr/bin/env python3
"""Report whether required top-level vault keys are present and non-empty.

Prints missing key names to stdout (never values) and exits 1 when any are
missing. Used by the Makefile to decide whether the deploy bootstrap must run.

Usage: vault_has_keys.py <vault.yml> KEY [KEY ...]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from edit_vault import decrypt, VAULT_MARKER  # noqa: E402
from sort_vault_keys import split_blocks  # noqa: E402

EMPTY_VALUES = {"", '""', "''", "null", "~"}


def missing_keys(text: str, wanted: list[str]) -> list[str]:
    _, blocks = split_blocks(text if text.endswith("\n") else text + "\n")
    values = {}
    for key, block in blocks:
        value = block[0].split(":", 1)[1].strip() if ":" in block[0] else ""
        values[key] = value
    return [key for key in wanted if key not in values or values[key] in EMPTY_VALUES]


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        print("usage: vault_has_keys.py <vault.yml> KEY [KEY ...]", file=sys.stderr)
        return 2
    path = Path(args[0])
    wanted = args[1:]
    if not path.is_file() or VAULT_MARKER not in path.read_bytes()[:4096]:
        print("vault file missing or not encrypted", file=sys.stderr)
        return 1
    vault_bin = os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
    rc, original = decrypt(vault_bin, str(path))
    if rc != 0:
        print(f"could not decrypt {path}", file=sys.stderr)
        return 1
    missing = missing_keys(original.decode("utf-8"), wanted)
    if missing:
        print("missing vault keys: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
