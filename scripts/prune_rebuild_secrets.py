#!/usr/bin/env python3
"""Remove declared host-returned secrets from an encrypted host vault.

`FORCE=1` means the router was reinstalled, so host-returned credentials such
as the iac API key/secret no longer exist on the new install. The prune backs
up the encrypted vault first, removes only the declared top-level keys, sorts
the remaining keys, and verifies the encrypted round-trip. Values are never
printed.

Usage:
  prune_rebuild_secrets.py <vault.yml> [--key KEY]... [--keys-file FILE]
                            [--backup-dir DIR] [--dry-run]
"""

from __future__ import annotations

import os
import shutil
import sys
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from edit_vault import decrypt, encrypt, fingerprint, VAULT_MARKER  # noqa: E402
from sort_vault_keys import line_bag, split_blocks  # noqa: E402


def read_keys(path: str) -> list[str]:
    keys = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.split("#", 1)[0].strip()
            if line:
                keys.append(line)
    return keys


def backup(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"vault-{stamp}.yml"
    suffix = 1
    while target.exists():
        target = backup_dir / f"vault-{stamp}-{suffix}.yml"
        suffix += 1
    shutil.copyfile(path, target)
    os.chmod(target, 0o600)
    return target


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("vault", help="encrypted host vault")
    parser.add_argument("--key", action="append", default=[], help="top-level key to remove (repeatable)")
    parser.add_argument("--keys-file", help="file with one key per line")
    parser.add_argument("--backup-dir", help="directory for the encrypted vault backup")
    parser.add_argument("--dry-run", action="store_true", help="report what would be removed")
    args = parser.parse_args(argv)

    keys = list(args.key)
    if args.keys_file:
        keys += read_keys(args.keys_file)
    keys = list(dict.fromkeys(keys))
    if not keys:
        print("no host-returned secrets declared; nothing to prune")
        return 0

    path = Path(args.vault)
    if not path.is_file():
        print(f"no vault at {path}; nothing to prune")
        return 0
    if VAULT_MARKER not in path.read_bytes()[:4096]:
        print(f"{path} is not an encrypted vault", file=sys.stderr)
        return 1

    vault_bin = os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
    before = fingerprint(str(path))
    rc, original = decrypt(vault_bin, str(path))
    if rc != 0:
        print(f"could not decrypt {path}", file=sys.stderr)
        return rc
    text = original.decode("utf-8")
    content = text if text.endswith("\n") else text + "\n"
    header, blocks = split_blocks(content)
    present = [key for key in keys if any(key == name for name, _ in blocks)]
    if not present:
        print(f"nothing to prune in {path}")
        return 0
    if args.dry_run:
        print("would prune: " + ", ".join(present))
        return 0
    if not args.backup_dir:
        print("--backup-dir is required unless --dry-run is used", file=sys.stderr)
        return 2
    if fingerprint(str(path)) != before:
        print(f"refusing to prune {path}: it changed while being read", file=sys.stderr)
        return 1

    kept = [(name, block) for name, block in blocks if name not in present]
    pruned_text = "".join(header + [line for _, block in sorted(kept, key=lambda item: item[0]) for line in block])
    removed_text = "".join(line for name, block in blocks if name in present for line in block)
    if sorted(line_bag(pruned_text) + line_bag(removed_text)) != line_bag(content):
        print("refusing to prune: the remaining text does not round-trip", file=sys.stderr)
        return 1

    backup_path = backup(path, Path(args.backup_dir))
    rc, detail = encrypt(vault_bin, pruned_text, str(path))
    if rc != 0:
        print(f"refusing to write the vault: encryption failed ({detail})", file=sys.stderr)
        return rc
    print("pruned: " + ", ".join(present))
    print(f"backup: {backup_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
