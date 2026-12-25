#!/usr/bin/env python3
"""Rotate the OPNsense iac API key/secret pair through the OPNsense PHP API.

Invoked by ``scripts/rotate_vault.py`` for policy entries with
``rotate: api-handler`` and ``handler: scripts/rotate_opnsense_pair.py``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--vault", required=True, help="encrypted host vault")
    parser.add_argument("--host", required=True, help="managed OPNsense host")
    parser.add_argument("--keys", default="", help="selected policy keys")
    args = parser.parse_args(argv)

    inventory = Path(os.environ.get("INV", "inventory/hosts.yml"))
    if not inventory.is_absolute():
        inventory = ROOT / inventory
    playbook = ROOT / "playbooks/rotate.yml"
    command = [
        os.environ.get("ANS_PLAY", "ansible-playbook"),
        "-i",
        str(inventory),
        str(playbook),
        "--limit",
        args.host,
        "-e",
        f"rotate_secrets={args.keys.replace(',', ' ')}",
    ]
    return subprocess.run(command, cwd=str(ROOT)).returncode


if __name__ == "__main__":
    sys.exit(main())
