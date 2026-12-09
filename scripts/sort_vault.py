#!/usr/bin/env python3
"""Sort the top-level keys of an Ansible vault file.

The vault holds one flat mapping of vault_* credentials. Sorting the top-level
blocks makes every rewrite reviewable; comments directly above a key travel
with it. The rewrite is refused when the line multiset would change.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):")


def read_plaintext(path: Path, encrypted: bool) -> str:
    if not encrypted:
        return path.read_text(encoding="utf-8")
    result = subprocess.run(
        ["ansible-vault", "view", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def split_blocks(text: str) -> tuple[list[str], list[list[str]]]:
    header: list[str] = []
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if TOP_KEY.match(line):
            if current is not None:
                blocks.append(current)
            current = [line]
        elif current is None:
            header.append(line)
        else:
            current.append(line)
    if current is not None:
        blocks.append(current)

    for index in range(len(blocks) - 1):
        tail: list[str] = []
        while blocks[index] and (
            not blocks[index][-1].strip() or blocks[index][-1].lstrip().startswith("#")
        ):
            tail.insert(0, blocks[index].pop())
        blocks[index + 1][0:0] = tail
    return header, blocks


def _block_key(block: list[str]) -> str:
    for line in block:
        match = TOP_KEY.match(line)
        if match:
            return match.group(1).lower()
    return ""


def sorted_text(text: str) -> str:
    header, blocks = split_blocks(text)
    blocks.sort(key=_block_key)
    lines = list(header)
    for block in blocks:
        lines.extend(block)
    result = "\n".join(lines).rstrip() + "\n"
    before = Counter(line for line in text.splitlines() if line.strip())
    after = Counter(line for line in result.splitlines() if line.strip())
    if before != after:
        raise SystemExit("refusing to sort: the line content would change")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault", help="vault file")
    parser.add_argument("--encrypted", action="store_true", help="read and rewrite an encrypted vault")
    args = parser.parse_args()
    path = Path(args.vault)
    plaintext = read_plaintext(path, args.encrypted)
    ordered = sorted_text(plaintext)
    if not args.encrypted:
        path.write_text(ordered, encoding="utf-8")
        print(f"sorted {path}")
        return 0
    with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8") as handle:
        handle.write(ordered)
        temporary = handle.name
    try:
        subprocess.run(
            ["ansible-vault", "encrypt", "--output", str(path), temporary],
            check=True,
            env={**os.environ},
        )
    finally:
        os.unlink(temporary)
    print(f"sorted and re-encrypted {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
