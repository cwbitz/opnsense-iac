#!/usr/bin/env python3
"""Set generated top-level keys in an encrypted host vault without exposing values.

Reads a JSON object from stdin. Keys must be vault_-prefixed; values must be
non-empty strings. Existing non-empty values are preserved unless --overwrite
is passed. The vault is rewritten atomically, sorted by key, and verified by
decrypting it back before replacing the original file.

Usage: set_vault.py <vault.yml> [--overwrite] [--ansible-vault PATH]
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from edit_vault import decrypt, encrypt, fingerprint, VAULT_MARKER  # noqa: E402
from sort_vault_keys import split_blocks  # noqa: E402

KEY_RE = re.compile(r"^vault_[a-z0-9_]+$")
EMPTY_VALUES = {"", '""', "''", "null", "~"}


def is_empty_block(block_lines: list[str]) -> bool:
    first = block_lines[0].split(":", 1)[1].strip() if ":" in block_lines[0] else ""
    return first in EMPTY_VALUES


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("vault", help="encrypted host vault")
    parser.add_argument("--overwrite", action="store_true", help="replace existing non-empty values")
    parser.add_argument("--ansible-vault", help="ansible-vault binary")
    args = parser.parse_args(argv)

    try:
        updates = json.load(sys.stdin)
    except ValueError as error:
        print(f"invalid JSON input: {error}", file=sys.stderr)
        return 2
    if not isinstance(updates, dict) or not updates:
        print("no keys to set", file=sys.stderr)
        return 2
    for key, value in updates.items():
        if not isinstance(key, str) or not KEY_RE.match(key):
            print(f"invalid vault key: {key!r}", file=sys.stderr)
            return 2
        if not isinstance(value, str) or value == "":
            print(f"empty value for {key}", file=sys.stderr)
            return 2

    path = Path(args.vault)
    if not path.is_file():
        print(f"no such vault file: {path}", file=sys.stderr)
        return 2
    if VAULT_MARKER not in path.read_bytes()[:4096]:
        print(f"{path} is not an encrypted vault", file=sys.stderr)
        return 1

    vault_bin = args.ansible_vault or os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
    before = fingerprint(str(path))
    rc, original = decrypt(vault_bin, str(path))
    if rc != 0:
        print(f"could not decrypt {path}", file=sys.stderr)
        return rc
    text = original.decode("utf-8")
    header, blocks = split_blocks(text if text.endswith("\n") else text + "\n")
    by_key = {key: block for key, block in blocks}
    changed: list[str] = []

    for key, value in sorted(updates.items()):
        if key in by_key and not args.overwrite and not is_empty_block(by_key[key]):
            continue
        line = f"{key}: {json.dumps(value, ensure_ascii=False)}\n"
        if key in by_key:
            by_key[key] = [line] + by_key[key][1:]
        else:
            by_key[key] = [line]
        changed.append(key)

    if not changed:
        print("vault already has the requested values; no changes")
        return 0
    ordered = "".join(header + [line for key in sorted(by_key) for line in by_key[key]])
    if fingerprint(str(path)) != before:
        print("refusing to write: the vault changed while it was being updated", file=sys.stderr)
        return 1
    rc, detail = encrypt(vault_bin, ordered, str(path))
    if rc != 0:
        print(f"encryption failed: {detail}", file=sys.stderr)
        return rc
    print("updated vault keys: " + ", ".join(sorted(changed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
