"""Coverage for the pre-deployment Suricata duplicate SID gate."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "roles/suricata/files/check_rule_duplicates.py"


def _run(payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
    )


class SuricataDuplicateGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_duplicate_sid_across_enabled_rule_files_fails(self) -> None:
        (self.tmp_path / "et_open.a.rules").write_text(
            'alert tcp any any -> any any (msg:"a"; sid:2000001; rev:1;)\n',
            encoding="utf-8",
        )
        (self.tmp_path / "telemetry.b.rules").write_text(
            'drop udp any any -> any any (msg:"b"; sid:2000001; rev:2;)\n',
            encoding="utf-8",
        )

        result = _run(
            {
                "rules_dir": str(self.tmp_path),
                "files": ["et_open.a.rules", "telemetry.b.rules"],
            }
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate SID gate failed", result.stderr)
        self.assertIn("SID 2000001", result.stderr)
        self.assertIn("et_open.a.rules", result.stderr)
        self.assertIn("telemetry.b.rules", result.stderr)

    def test_comments_and_other_gids_do_not_trigger_duplicates(self) -> None:
        (self.tmp_path / "a.rules").write_text(
            "# alert tcp any any -> any any (sid:2000001;)\n"
            "alert tcp any any -> any any (sid:2000001; gid:1;)\n",
            encoding="utf-8",
        )
        (self.tmp_path / "b.rules").write_text(
            "alert tcp any any -> any any (sid:2000001; gid:2;)\n",
            encoding="utf-8",
        )

        result = _run(
            {
                "rules_dir": str(self.tmp_path),
                "files": ["a.rules", "b.rules", "missing.rules"],
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["duplicate_sids"], 0)
        self.assertEqual(summary["checked_files"], 2)
        self.assertEqual(summary["skipped_files"], ["missing.rules"])

    def test_duplicate_inside_one_file_fails(self) -> None:
        (self.tmp_path / "same.rules").write_text(
            "alert tcp any any -> any any (sid:42;)\n"
            "alert udp any any -> any any (sid:42;)\n",
            encoding="utf-8",
        )

        result = _run({"rules_dir": str(self.tmp_path), "files": ["same.rules"]})

        self.assertEqual(result.returncode, 1)
        self.assertIn("SID 42", result.stderr)

    def test_path_components_are_rejected(self) -> None:
        result = _run({"rules_dir": str(self.tmp_path), "files": ["../escape.rules"]})

        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid ruleset filename", result.stderr)


if __name__ == "__main__":
    unittest.main()
