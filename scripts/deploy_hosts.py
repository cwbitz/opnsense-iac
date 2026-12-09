#!/usr/bin/env python3
"""Print the deployable host names, skipping is_test_host entries."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", help="inventory file")
    parser.add_argument("--include-test", action="store_true", help="include is_test_host hosts")
    args = parser.parse_args()
    result = subprocess.run(
        ["ansible-inventory", "-i", args.inventory, "--list"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        return result.returncode
    hostvars = json.loads(result.stdout).get("_meta", {}).get("hostvars", {})
    names = [
        name
        for name, values in sorted(hostvars.items())
        if args.include_test or not values.get("is_test_host", False)
    ]
    print(",".join(names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
