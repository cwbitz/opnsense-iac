#!/usr/bin/env python3
"""Check that real host_vars keep secrets out and never reference vault_*."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST_VARS = ROOT / "inventory" / "host_vars"
SECRET_KEY = re.compile(
    r"^\s*(password|passwd|secret|token|api_key|api_secret|private_key|psk|oinkcode)\s*:\s*(.+)$",
    re.IGNORECASE,
)
VAULT_REF = re.compile(r"\bvault_[a-z0-9_]+\b")
KEY_PATH = re.compile(r"""^\s*['"]?(/|~|[A-Za-z]:[\\/]|\.{1,2}[\\/])""")


def is_plaintext_secret(name: str, value: str) -> bool:
    """A secret-key entry is a violation unless it names a key file."""
    text = value.strip()
    if text in ('""', "''", ""):
        return False
    if name.lower() == "private_key" and KEY_PATH.match(text):
        return False
    return True


def main() -> int:
    violations: list[str] = []
    if not HOST_VARS.exists():
        print("host key check OK: no host_vars")
        return 0
    for path in sorted(HOST_VARS.glob("*/main.yml")):
        if path.parent.name == "example":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if VAULT_REF.search(line):
                violations.append(f"{path}:{number}: host_vars must not reference vault_* values")
            match = SECRET_KEY.match(line)
            if match and is_plaintext_secret(match.group(1), match.group(2)):
                violations.append(f"{path}:{number}: plaintext secret key {match.group(1)}")
    if violations:
        print("host key check failed:", file=sys.stderr)
        for violation in violations:
            print(f"  {violation}", file=sys.stderr)
        return 1
    print("host key check OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
