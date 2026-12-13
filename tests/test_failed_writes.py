from __future__ import annotations

import errno
import unittest
from pathlib import Path
from unittest import mock

from kicad_lib_add.transaction import write_atomically
from support import ImportTestCase, Result, footprint, symbol, symbol_library

DISK_FULL = OSError(errno.ENOSPC, "No space left on device")


class FailedWriteTests(ImportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.basic = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
            "BASIC.step": b"vendor model",
        })

    def library_tree(self) -> dict[str, bytes | None]:
        return {
            str(path.relative_to(self.root)): path.read_bytes() if path.is_file() else None
            for path in sorted(self.root.rglob("*"))
        }

    def run_with_a_full_disk(self, *args: str | Path) -> Result:
        with mock.patch("kicad_lib_add.transaction.write_atomically", side_effect=DISK_FULL):
            return self.run_tool(*args)

    def test_failed_write_removes_the_new_files_and_folders(self) -> None:
        before = self.library_tree()
        result = self.run_with_a_full_disk(self.basic)
        self.assertEqual(result.code, 1, result.text)
        self.assertEqual(self.library_tree(), before)
        self.assertIn("writing the library failed: [Errno 28] No space left on device", result.err)
        self.assertIn("Nothing was changed.", result.err)
        self.assertNotIn("+ BASIC", result.out)

    def test_interrupted_write_is_undone(self) -> None:
        before = self.library_tree()
        with mock.patch("kicad_lib_add.transaction.write_atomically", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_tool(self.basic)
        self.assertEqual(self.library_tree(), before)

    def test_symlinked_symbol_library_stays_a_link(self) -> None:
        shared = self.scratch / "shared.kicad_sym"
        self.symbols_file.replace(shared)
        self.symbols_file.symlink_to(shared)
        self.run_ok(self.basic)
        self.assertTrue(self.symbols_file.is_symlink())
        self.assertIn('(symbol "BASIC"', shared.read_text(encoding="utf-8"))

    def test_symlinked_symbol_library_survives_a_failure_after_its_write(self) -> None:
        shared = self.scratch / "shared.kicad_sym"
        self.symbols_file.replace(shared)
        self.symbols_file.symlink_to(shared)
        original = shared.read_bytes()

        def write_then_fail(path: Path, text: str) -> None:
            write_atomically(path, text)
            raise DISK_FULL

        with mock.patch("kicad_lib_add.transaction.write_atomically", side_effect=write_then_fail):
            result = self.run_tool(self.basic)
        self.assertEqual(result.code, 1, result.text)
        self.assertTrue(self.symbols_file.is_symlink())
        self.assertEqual(shared.read_bytes(), original)
        self.assertIn("Nothing was changed.", result.err)

    def test_failed_write_keeps_a_dangling_link(self) -> None:
        missing = self.scratch / "missing.step"
        self.models_dir.mkdir(parents=True)
        (self.models_dir / "BASIC.step").symlink_to(missing)
        result = self.run_with_a_full_disk(self.basic)
        self.assertEqual(result.code, 1, result.text)
        self.assertTrue((self.models_dir / "BASIC.step").is_symlink())
        self.assertFalse(missing.exists())
        self.assertIn("Nothing was changed.", result.err)

    def test_failed_write_restores_the_replaced_files(self) -> None:
        original = footprint("BASIC")
        edited = original.replace("(size 1 0.5)", "(size 1.2 0.6)")
        self.assertNotEqual(edited, original)
        self.footprints_dir.mkdir(parents=True)
        (self.footprints_dir / "BASIC.kicad_mod").write_text(edited, encoding="utf-8")
        before = self.library_tree()
        result = self.run_with_a_full_disk(self.basic, "--force")
        self.assertEqual(result.code, 1, result.text)
        self.assertEqual(self.library_tree(), before)
        self.assertEqual(self.footprint_text("BASIC"), edited)
        self.assertIn("Nothing was changed.", result.err)


if __name__ == "__main__":
    unittest.main()
