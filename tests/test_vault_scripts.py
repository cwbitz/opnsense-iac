"""Unit tests for the vault credential-presence helper."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vault_has_keys  # noqa: E402


class VaultHasKeysTest(unittest.TestCase):
    def test_missing_keys_are_reported(self) -> None:
        text = 'vault_api_key: "abc"\nvault_api_secret: ""\n'
        self.assertEqual(
            vault_has_keys.missing_keys(text, ["vault_api_key", "vault_api_secret", "vault_other"]),
            ["vault_api_secret", "vault_other"],
        )

    def test_present_non_empty_keys_pass(self) -> None:
        text = 'vault_api_key: "abc"\nvault_api_secret: "def"\n'
        self.assertEqual(vault_has_keys.missing_keys(text, ["vault_api_key", "vault_api_secret"]), [])

    def test_empty_markers_are_reported(self) -> None:
        text = 'vault_a: ""\nvault_b: null\nvault_c: ~\nvault_d: \'\'\n'
        self.assertEqual(
            vault_has_keys.missing_keys(text, ["vault_a", "vault_b", "vault_c", "vault_d"]),
            ["vault_a", "vault_b", "vault_c", "vault_d"],
        )


if __name__ == "__main__":
    unittest.main()
