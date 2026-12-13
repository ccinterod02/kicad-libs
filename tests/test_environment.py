from __future__ import annotations

import shutil
import unittest


class EnvironmentTests(unittest.TestCase):
    def test_kicad_cli_is_installed(self) -> None:
        self.assertIsNotNone(
            shutil.which("kicad-cli"),
            "kicad-cli is required to run the test suite; install KiCad and put kicad-cli on PATH",
        )


if __name__ == "__main__":
    unittest.main()
