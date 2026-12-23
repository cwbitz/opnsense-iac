#!/usr/local/bin/python3
"""Fail when the selected Suricata rule files contain duplicate GID:SID keys."""

from __future__ import annotations

import json
import os
import re
import sys

RULE_RE = re.compile(r"^\s*(?:alert|drop|pass|reject|rejectsrc|rejectdst|rejectboth)\b", re.I)
SID_RE = re.compile(r"\bsid\s*:\s*(\d+)\s*;", re.I)
GID_RE = re.compile(r"\bgid\s*:\s*(\d+)\s*;", re.I)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (OSError, ValueError) as exc:
        print(f"duplicate SID gate: invalid payload: {exc}", file=sys.stderr)
        return 1
    rules_dir = str(payload.get("rules_dir", "/usr/local/etc/suricata/rules"))
    files = payload.get("files", [])
    if not isinstance(files, list):
        print("duplicate SID gate: files must be a list", file=sys.stderr)
        return 1

    occurrences = {}
    checked = []
    skipped = []
    for raw_name in files:
        name = str(raw_name)
        if not name or os.path.basename(name) != name or name in (".", ".."):
            print(f"duplicate SID gate: invalid ruleset filename {name!r}", file=sys.stderr)
            return 1
        path = os.path.join(rules_dir, name)
        if not os.path.isfile(path):
            skipped.append(name)
            continue
        checked.append(name)
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line_no, line in enumerate(handle, 1):
                    if not RULE_RE.match(line):
                        continue
                    sid_match = SID_RE.search(line)
                    if not sid_match:
                        continue
                    gid_match = GID_RE.search(line)
                    gid = int(gid_match.group(1)) if gid_match else 1
                    key = (gid, int(sid_match.group(1)))
                    occurrences.setdefault(key, []).append(f"{name}:{line_no}")
        except OSError as exc:
            print(f"duplicate SID gate: cannot read {name}: {exc}", file=sys.stderr)
            return 1

    duplicates = {key: places for key, places in occurrences.items() if len(places) > 1}
    if duplicates:
        details = []
        for key in sorted(duplicates)[:12]:
            gid, sid = key
            details.append(f"  GID {gid} SID {sid}: {', '.join(duplicates[key][:4])}")
        extra = len(duplicates) - len(details)
        print(
            f"duplicate SID gate failed: {len(duplicates)} duplicate GID:SID signature(s) "
            f"across {len(checked)} rule file(s)",
            file=sys.stderr,
        )
        print("\n".join(details), file=sys.stderr)
        if extra > 0:
            print(f"  ... and {extra} more duplicate SID(s)", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": "ok",
                "checked_files": len(checked),
                "skipped_files": sorted(skipped),
                "signatures": len(occurrences),
                "duplicate_sids": 0,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
