#!/usr/bin/env python3
"""Scaffold a host: inventory entry, host_vars and an encrypted vault."""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "inventory"
DEFAULT_PASSWORD_FILE = Path.home() / ".config/projects/opnsense-iac/ansible_vault_password"


def ensure_password_file(path: Path) -> None:
    if path.exists() and path.stat().st_size >= 44:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(secrets.token_urlsafe(32) + "\n", encoding="utf-8")
    path.chmod(0o600)
    print(f"vault password generated: {path} (back it up)")


def ensure_hosts_file(address: str, host: str) -> None:
    target = INVENTORY / "hosts.yml"
    if not target.exists():
        text = (INVENTORY / "hosts.yml.example").read_text(encoding="utf-8")
        text = text.replace("192.0.2.1", address).replace("is_test_host: true", "is_test_host: false")
        target.write_text(text, encoding="utf-8")
        print(f"created {target}")
        return
    if f"    {host}:" in target.read_text(encoding="utf-8"):
        print(f"{target} already contains {host}")
        return
    with target.open("a", encoding="utf-8") as handle:
        handle.write(f"    {host}:\n      ansible_host: {address}\n      is_test_host: false\n")
    print(f"appended {host} to {target}")


def ensure_host_vars(host: str, force: bool) -> Path:
    target = INVENTORY / "host_vars" / host
    target.mkdir(parents=True, exist_ok=True)
    main = target / "main.yml"
    if force or not main.exists():
        text = (INVENTORY / "host_vars" / "example" / "main.yml").read_text(encoding="utf-8")
        text = text.replace("is_test_host: true", "is_test_host: false")
        main.write_text(text, encoding="utf-8")
        print(f"wrote {main}")
    else:
        print(f"kept {main}")

    vault = target / "vault.yml"
    if force or not vault.exists():
        shutil.copyfile(INVENTORY / "host_vars" / "example" / "vault.yml.example", vault)
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sort_vault.py"), str(vault)],
            check=True,
            env={**os.environ},
        )
        subprocess.run(
            ["ansible-vault", "encrypt", str(vault)],
            check=True,
            env={**os.environ},
        )
        print(f"wrote encrypted {vault}")
    else:
        print(f"kept {vault}")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="inventory host name")
    parser.add_argument("--address", required=True, help="management address")
    parser.add_argument("--force", action="store_true", help="overwrite host_vars and vault")
    parser.add_argument(
        "--vault-password-file",
        default=str(DEFAULT_PASSWORD_FILE),
        help="vault password file (created when missing)",
    )
    args = parser.parse_args()

    if not (INVENTORY / "host_vars" / "example" / "main.yml").exists():
        print("run this from a checkout of the opnsense-iac repository", file=sys.stderr)
        return 2

    ensure_password_file(Path(args.vault_password_file))
    os.environ["ANSIBLE_VAULT_PASSWORD_FILE"] = args.vault_password_file
    ensure_hosts_file(args.address, args.host)
    ensure_host_vars(args.host, args.force)
    print("next: make edit HOST=" + args.host)
    print("      make print HOST=" + args.host)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
