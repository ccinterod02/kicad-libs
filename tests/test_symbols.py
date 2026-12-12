from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import ImportTestCase, footprint, symbol, symbol_library


class SymbolImportTests(ImportTestCase):
    def test_missing_footprint_property_is_inserted(self) -> None:
        package = self.package("nofp.zip", {
            "KiCad/NOFP.kicad_sym": symbol_library(symbol("NOFP")),
            "KiCad/NOFP.kicad_mod": footprint("NOFP"),
        })
        result = self.run_ok(package)
        self.assertEqual(self.symbol_property("NOFP"), "CC:NOFP")
        self.assertIn("Footprint property inserted", result.out)

    def test_symbol_written_on_one_line_gets_its_footprint(self) -> None:
        one_line = " ".join(line.strip() for line in symbol_library(symbol("ONELINE")).splitlines())
        package = self.package("oneline.zip", {
            "ONELINE.kicad_sym": one_line,
            "ONELINE.kicad_mod": footprint("ONELINE"),
        })
        self.run_ok(package)
        self.assertEqual(self.symbol_property("ONELINE"), "CC:ONELINE")

    def test_found_message_counts_symbols_not_files(self) -> None:
        package = self.package("pair.zip", {
            "PAIR.kicad_sym": symbol_library(symbol("FIRST"), symbol("SECOND")),
            "FIRST.kicad_mod": footprint("FIRST"),
            "SECOND.kicad_mod": footprint("SECOND"),
        })
        result = self.run_ok(package)
        self.assertIn("Found 2 symbol(s), 2 footprint(s)", result.out)

    def test_values_with_parentheses_survive(self) -> None:
        package = self.package("paren.zip", {
            "PAREN.kicad_sym": symbol_library(symbol("PAREN", value="Rail (+5V) \\\"main\\\"")),
            "PAREN.kicad_mod": footprint("PAREN"),
        })
        self.run_ok(package)
        self.assertIn('"Rail (+5V) \\"main\\""', self.library_text())
        self.assertEqual(self.symbol_property("PAREN"), "CC:PAREN")

    def test_existing_library_header_is_kept(self) -> None:
        header = '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "my_tool")\n\t(generator_version "9.0")\n'
        self.symbols_file.write_text(header + ")\n", encoding="utf-8")
        package = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
        })
        self.run_ok(package)
        self.assertTrue(self.library_text().startswith(header))

    def test_unknown_header_tokens_are_kept_when_validation_is_off(self) -> None:
        header = (
            '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n'
            '\t(generator_version "10.0")\n\t(some_future_token "keep me")\n'
        )
        self.symbols_file.write_text(header + ")\n", encoding="utf-8")
        package = self.package("future.zip", {
            "FUTURE.kicad_sym": symbol_library(symbol("FUTURE")),
            "FUTURE.kicad_mod": footprint("FUTURE"),
        })
        self.run_ok(package, "--no-validate")
        self.assertIn('(some_future_token "keep me")', self.library_text())
        self.assertEqual(self.symbol_property("FUTURE"), "CC:FUTURE")

    def test_parent_symbol_is_kept_and_only_the_child_gets_a_footprint(self) -> None:
        package = self.package("family.zip", {
            "FAMILY.kicad_sym": symbol_library(
                symbol("BASE_GEN", footprint=""),
                symbol("CHILD_VARIANT", footprint="", parent="BASE_GEN"),
            ),
            "CHILD_VARIANT.kicad_mod": footprint("CHILD_VARIANT"),
        })
        self.run_ok(package)
        self.assertEqual(self.symbol_property("BASE_GEN"), "")
        self.assertEqual(self.symbol_property("CHILD_VARIANT"), "CC:CHILD_VARIANT")

    def test_invalid_result_aborts_and_leaves_the_library_untouched(self) -> None:
        before = self.library_snapshot()
        package = self.package("orphan.zip", {
            "ORPHAN.kicad_sym": symbol_library(symbol("ORPHAN", parent="MISSING_PARENT")),
        })
        result = self.run_tool(package)
        self.assertEqual(result.code, 2, result.text)
        self.assertEqual(self.library_snapshot(), before)
        self.assertIn("Nothing was changed", result.err)
        self.assertIn("parent symbol 'MISSING_PARENT' is missing", result.out)

    def test_reimporting_the_same_package_changes_nothing(self) -> None:
        package = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
        })
        self.run_ok(package)
        before = self.library_snapshot()
        result = self.run_ok(package)
        self.assertEqual(self.library_snapshot(), before)
        self.assertEqual(self.library_text().count('(symbol "BASIC"'), 1)
        self.assertIn("BASIC already exists, left untouched", result.out)
        self.assertIn("Nothing to import", result.out)

    def test_existing_symbol_is_replaced_with_force(self) -> None:
        self.run_ok(self.package("v1.zip", {"V.kicad_sym": symbol_library(symbol("V", value="first"))}))
        self.run_ok(self.package("v2.zip", {"V.kicad_sym": symbol_library(symbol("V", value="second"))}), "--force")
        self.assertEqual(self.symbol_property("V", "Value"), "second")

    def test_library_file_is_created_when_missing(self) -> None:
        self.symbols_file.unlink()
        package = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
        })
        self.run_ok(package)
        self.assertEqual(self.symbol_property("BASIC"), "CC:BASIC")

    def test_library_on_another_filesystem_is_written_without_leftovers(self) -> None:
        shm = Path("/dev/shm")
        if not (shm.is_dir() and os.access(shm, os.W_OK)):
            self.skipTest("no writable /dev/shm")
        with tempfile.TemporaryDirectory(dir=shm) as other:
            root = Path(other)
            (root / "symbols").mkdir()
            (root / "symbols" / "CC.kicad_sym").write_text(self.library_text(), encoding="utf-8")
            package = self.package("basic.zip", {
                "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
                "BASIC.kicad_mod": footprint("BASIC"),
            })
            result = self.run_tool(package, "--repo", root, with_root=False)
            self.assertEqual(result.code, 0, result.text)
            self.assertIn('(symbol "BASIC"', (root / "symbols" / "CC.kicad_sym").read_text(encoding="utf-8"))
            self.assertEqual(list((root / "symbols").glob("*.tmp")), [])

    def test_kicad_loads_the_library_after_several_imports(self) -> None:
        self.run_ok(self.package("a.zip", {"A.kicad_sym": symbol_library(symbol("A")), "A.kicad_mod": footprint("A")}))
        self.run_ok(self.package("b.zip", {"B.kicad_sym": symbol_library(symbol("B")), "B.kicad_mod": footprint("B")}))
        self.run_ok(self.package("family.zip", {
            "F.kicad_sym": symbol_library(symbol("BASE", footprint=""), symbol("KID", parent="BASE")),
        }))
        with tempfile.TemporaryDirectory() as scratch:
            symbols = subprocess.run(
                ["kicad-cli", "sym", "upgrade", str(self.symbols_file), "-o", f"{scratch}/check.kicad_sym"],
                capture_output=True,
            )
            footprints = subprocess.run(
                ["kicad-cli", "fp", "upgrade", str(self.footprints_dir), "-o", f"{scratch}/check.pretty"],
                capture_output=True,
            )
        self.assertEqual(symbols.returncode, 0)
        self.assertEqual(footprints.returncode, 0)


if __name__ == "__main__":
    unittest.main()
