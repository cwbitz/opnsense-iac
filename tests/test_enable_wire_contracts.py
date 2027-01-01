from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class EnableWireContractsTest(unittest.TestCase):
    def test_system_transport_payload_keys_match_apply_system_php(self) -> None:
        transport = (ROOT / "roles" / "system" / "tasks" / "transport.yml").read_text(encoding="utf-8")
        php = (ROOT / "roles" / "system" / "files" / "apply_system.php").read_text(encoding="utf-8")

        block = re.search(
            r"system_settings_payload_b64:.*?\{\{(.*?)\}\}",
            transport,
            re.DOTALL,
        )
        self.assertIsNotNone(block, "system_settings_payload_b64 block not found")
        sent_keys = set(re.findall(r"'([A-Za-z0-9_]+)'\s*:", block.group(1)))
        read_keys = set(re.findall(r'\$payload\["([A-Za-z0-9_]+)"\]', php))

        self.assertIn("ssh_enabled", sent_keys)
        self.assertEqual(sent_keys, read_keys)

    def test_captiveportal_existing_zone_checks_wire_enabled_field(self) -> None:
        tasks = (ROOT / "roles" / "captiveportal" / "tasks" / "main.yml").read_text(encoding="utf-8")
        self.assertIn("captiveportal_zone_existing.enabled", tasks)
        self.assertNotIn("captiveportal_zone_existing.enable ", tasks)
        self.assertNotIn("captiveportal_zone_existing.enable|", tasks)


if __name__ == "__main__":
    unittest.main()
