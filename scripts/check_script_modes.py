#!/usr/bin/env python3
"""Ensure every shell script in the repository is executable."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    failures = []
    for path in ROOT.rglob("*.sh"):
        if any(part in {".git", "collections", ".cache", ".ansible"} for part in path.parts):
            continue
        if not os.access(path, os.X_OK):
            failures.append(str(path.relative_to(ROOT)))
    if failures:
        print("script mode check failed:", file=sys.stderr)
        for failure in failures:
            print(f"  chmod +x {failure}", file=sys.stderr)
        return 1
    print("script mode check OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
