import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAKEFILE = ROOT / "Makefile"


class MakefileContractsTest(unittest.TestCase):
    def test_install_ensures_httpx_for_opnsense_collection(self) -> None:
        text = MAKEFILE.read_text()
        install_block = text.split("install:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("ensure-httpx", install_block)
        self.assertIn("ensure-httpx:", text)
        self.assertIn("httpx[http2]", text)

    def test_hostkeys_strips_crlf_before_comm(self) -> None:
        text = MAKEFILE.read_text()
        hostkeys_block = text.split("hostkeys: vault-init", 1)[1].split("\n\n", 1)[0]
        self.assertIn("tr -d '\\r'", hostkeys_block)
        self.assertIn("sort -u", hostkeys_block)


if __name__ == "__main__":
    unittest.main()
