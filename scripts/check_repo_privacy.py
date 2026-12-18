#!/usr/bin/env python3
"""Reject real addresses and operator-specific domains in committed files."""

from __future__ import annotations

import ipaddress
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "collections", ".cache", ".ansible", "__pycache__", ".pytest_cache", "backups", ".venv"}
SKIP_FILES = {ROOT / "inventory" / "hosts.yml"}
SKIP_PREFIXES = (ROOT / "inventory" / "host_vars",)
ALLOWED_NETWORKS = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("0.0.0.0/32"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("255.255.255.255/32"),
    ipaddress.ip_network("2001:db8::/32"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("1.1.1.1/32"),
    ipaddress.ip_network("1.0.0.1/32"),
    ipaddress.ip_network("8.8.8.8/32"),
    ipaddress.ip_network("8.8.4.4/32"),
    ipaddress.ip_network("9.9.9.9/32"),
]
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
DENIED_DOMAINS = re.compile(r"\b(?:lan\.de5\.net|de5\.net)\b", re.IGNORECASE)
ALLOWED_DOMAIN = re.compile(r"\bexample\.(?:com|net|org)\b", re.IGNORECASE)


def allowed_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return True
    return any(address in network for network in ALLOWED_NETWORKS)


def committed_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path in SKIP_FILES:
            continue
        if any(prefix in path.parents for prefix in SKIP_PREFIXES) and "example" not in path.parts:
            continue
        files.append(path)
    return files


def main() -> int:
    violations: list[str] = []
    for path in committed_files():
        relative = path.relative_to(ROOT)
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if DENIED_DOMAINS.search(line):
                violations.append(f"{relative}:{number}: operator-specific domain")
            for value in IPV4.findall(line):
                if not allowed_ip(value):
                    violations.append(f"{relative}:{number}: non-placeholder address {value}")
    if violations:
        print("privacy check failed:", file=sys.stderr)
        for violation in violations:
            print(f"  {violation}", file=sys.stderr)
        return 1
    print("privacy check OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
