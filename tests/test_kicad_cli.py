from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from support import LEGACY_LIBRARY, ImportTestCase, footprint, symbol, symbol_library


class KicadCliTests(ImportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.fake_bin = self.scratch / "bin"
        self.fake_bin.mkdir()
        self.basic = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
        })

    def use_only(self, directory: Path) -> None:
        environment = mock.patch.dict(os.environ, {"PATH": str(directory)})
        environment.start()
        self.addCleanup(environment.stop)

    def fake_kicad_cli(self, script: str) -> None:
        executable = self.fake_bin / "kicad-cli"
        executable.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        executable.chmod(0o755)
        self.use_only(self.fake_bin)

    def test_missing_kicad_cli_suggests_skipping_validation(self) -> None:
        self.use_only(self.fake_bin)
        before = self.library_snapshot()
        result = self.run_tool(self.basic)
        self.assertEqual(result.code, 1, result.text)
        self.assertIn("kicad-cli was not found on PATH; install KiCad or pass --no-validate", result.err)
        self.assertEqual(self.library_snapshot(), before)

    def test_import_without_validation_does_not_need_kicad_cli(self) -> None:
        self.use_only(self.fake_bin)
        self.run_ok(self.basic, "--no-validate")
        self.assertEqual(self.symbol_property("BASIC"), "CC:BASIC")

    def test_missing_kicad_cli_for_a_legacy_library_asks_only_for_kicad(self) -> None:
        self.use_only(self.fake_bin)
        package = self.package("legacy.zip", {
            "lib/LEGACY.lib": LEGACY_LIBRARY,
            "lib/LEGACY.kicad_mod": footprint("LEGACY"),
        })
        result = self.run_tool(package, "--no-validate")
        self.assertEqual(result.code, 1, result.text)
        self.assertIn(
            "kicad-cli was not found on PATH; install KiCad to convert legacy .lib symbol libraries", result.err
        )
        self.assertNotIn("--no-validate", result.err)

    def test_hanging_kicad_cli_times_out_without_touching_the_library(self) -> None:
        self.fake_kicad_cli(f"exec {shutil.which('sleep')} 30")
        before = self.library_snapshot()
        with mock.patch("kicad_lib_add.kicad.KICAD_CLI_TIMEOUT_SECONDS", 1):
            result = self.run_tool(self.basic)
        self.assertEqual(result.code, 1, result.text)
        self.assertIn("error: kicad-cli did not finish within 1 seconds", result.err)
        self.assertEqual(self.library_snapshot(), before)

    def test_kicad_cli_errors_are_shown_whole(self) -> None:
        detail = ("unexpected token at line 42 " * 12).strip()
        self.assertGreater(len(detail), 200)
        self.fake_kicad_cli(f"echo '{detail}' >&2\nexit 3")
        result = self.run_tool(self.basic)
        self.assertEqual(result.code, 2, result.text)
        self.assertIn(f"the symbol library does not validate: {detail}", result.err)


if __name__ == "__main__":
    unittest.main()
