"""Regression tests for the managed captive portal template."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "roles" / "captiveportal" / "files" / "voucher-index.html"


class PortalTemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = TEMPLATE.read_text(encoding="utf-8")

    def test_direct_portal_open_uses_normal_landing_fallback(self) -> None:
        self.assertIn("function defaultLandingUrl()", self.html)
        self.assertIn("/iPhone|iPad|iPod|Macintosh|Mac OS X/i", self.html)
        self.assertIn("https://www.apple.com/", self.html)
        self.assertIn("https://www.microsoft.com/", self.html)
        self.assertIn("https://cn.bing.com/", self.html)
        self.assertNotIn("https://www.google.com/", self.html)
        self.assertNotIn("https://www.mozilla.org/", self.html)
        self.assertNotIn("captive.apple.com/hotspot-detect.html", self.html)
        self.assertNotIn("connectivitycheck.gstatic.com/generate_204", self.html)
        self.assertNotIn("msftconnecttest.com/connecttest.txt", self.html)
        self.assertNotIn("detectportal.firefox.com/success.txt", self.html)

    def test_connected_view_always_shows_browse_and_countdown(self) -> None:
        start = self.html.index("function showConnected()")
        end = self.html.index("function showForm()", start)
        block = self.html[start:end]
        self.assertIn("startBrowsing.href = redirectTarget;", block)
        self.assertIn("startBrowsing.hidden = false;", block)
        self.assertIn("startCountdown();", block)
        self.assertNotIn("startBrowsing.hidden = true", block)


if __name__ == "__main__":
    unittest.main()
