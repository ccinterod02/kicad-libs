from __future__ import annotations

import contextlib
import io
import unittest

from kicad_lib_add.cli import main
from support import ImportTestCase, footprint, symbol, symbol_library


class FootprintAssociationTests(ImportTestCase):
    def two_footprint_package(self, declared: str | None = None) -> object:
        return self.package("two.zip", {
            "TWO.kicad_sym": symbol_library(symbol("TWO", footprint=declared)),
            "TWO_A.kicad_mod": footprint("TWO_A"),
            "TWO_B.kicad_mod": footprint("TWO_B"),
        })

    def test_ambiguous_footprints_warn_and_assign_nothing(self) -> None:
        result = self.run_ok(self.two_footprint_package())
        self.assertIn("warning: the package has 2 footprints and none is clearly for TWO", result.out)
        self.assertIn("--footprint <name>", result.out)
        self.assertIsNone(self.symbol_property("TWO"))

    def test_footprint_option_picks_the_named_one(self) -> None:
        self.run_ok(self.two_footprint_package(), "--footprint", "TWO_B")
        self.assertEqual(self.symbol_property("TWO"), "CC:TWO_B")

    def test_footprint_and_use_footprint_cannot_be_combined(self) -> None:
        package = self.two_footprint_package()
        before = self.library_snapshot()
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as raised:
            main([str(package), "--repo", str(self.root), "--footprint", "TWO_A", "--use-footprint", "Lib:X"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("argument --use-footprint: not allowed with argument --footprint", errors.getvalue())
        self.assertEqual(self.library_snapshot(), before)

    def test_footprint_option_with_an_unknown_name_fails(self) -> None:
        result = self.run_tool(self.two_footprint_package(), "--footprint", "NOPE")
        self.assertEqual(result.code, 1)
        self.assertIn("no footprint named 'NOPE'; it has: TWO_A, TWO_B", result.err)

    def test_declared_footprint_is_respected(self) -> None:
        result = self.run_ok(self.two_footprint_package(declared="TWO_B"))
        self.assertEqual(self.symbol_property("TWO"), "CC:TWO_B")
        self.assertNotIn("warning", result.out)

    def test_each_symbol_gets_its_own_footprint(self) -> None:
        package = self.package("multi.zip", {
            "MULTI.kicad_sym": symbol_library(symbol("S1", footprint="FA"), symbol("S2")),
            "FA.kicad_mod": footprint("FA"),
            "FB.kicad_mod": footprint("FB"),
        })
        result = self.run_ok(package)
        self.assertEqual(self.symbol_property("S1"), "CC:FA")
        self.assertIsNone(self.symbol_property("S2"))
        self.assertIn("none is clearly for S2", result.out)

    def test_symbols_matching_footprint_names_get_their_own(self) -> None:
        package = self.package("pair.zip", {
            "PAIR.kicad_sym": symbol_library(symbol("FIRST"), symbol("SECOND")),
            "FIRST.kicad_mod": footprint("FIRST"),
            "SECOND.kicad_mod": footprint("SECOND"),
        })
        self.run_ok(package)
        self.assertEqual(self.symbol_property("FIRST"), "CC:FIRST")
        self.assertEqual(self.symbol_property("SECOND"), "CC:SECOND")

    def test_external_footprint_reassigns_an_existing_symbol(self) -> None:
        package = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
        })
        self.run_ok(package)
        self.assertEqual(self.symbol_property("BASIC"), "CC:BASIC")
        result = self.run_ok(package, "--use-footprint", "Other_Lib:EXTERNAL")
        self.assertEqual(self.symbol_property("BASIC"), "Other_Lib:EXTERNAL")
        self.assertIn("reassigning the footprint of BASIC", result.out)

    def test_external_footprint_skips_package_footprints_unless_kept(self) -> None:
        package = self.package("ext.zip", {
            "EXT.kicad_sym": symbol_library(symbol("EXT")),
            "EXT.kicad_mod": footprint("EXT"),
            "EXT.step": b"step",
        })
        self.run_ok(package, "--use-footprint", "Lib:FP")
        self.assertFalse((self.footprints_dir / "EXT.kicad_mod").exists())
        self.assertFalse((self.models_dir / "EXT.step").exists())
        self.run_ok(package, "--use-footprint", "Lib:FP", "--keep-package-footprints")
        self.assertTrue((self.footprints_dir / "EXT.kicad_mod").exists())
        self.assertTrue((self.models_dir / "EXT.step").exists())

    def test_external_footprint_needs_a_library_prefix(self) -> None:
        package = self.package("basic.zip", {"BASIC.kicad_sym": symbol_library(symbol("BASIC"))})
        result = self.run_tool(package, "--use-footprint=NOPREFIX")
        self.assertEqual(result.code, 1)
        self.assertIn("LIB:NAME format, got 'NOPREFIX'", result.err)

    def test_automatic_external_footprint_uses_the_kicad_one(self) -> None:
        official = self.official / "Package_Test.pretty"
        official.mkdir()
        (official / "HTSSOP-28_ZZQ9999.kicad_mod").write_text(footprint("HTSSOP-28_ZZQ9999"), encoding="utf-8")
        package = self.package("auto.zip", {
            "AUTO.kicad_sym": symbol_library(symbol("AUTO")),
            "ZZQ9999C_N.kicad_mod": footprint("ZZQ9999C_N"),
        })
        result = self.run_ok(package, "--use-footprint")
        self.assertEqual(self.symbol_property("AUTO"), "Package_Test:HTSSOP-28_ZZQ9999")
        self.assertIn("KiCad footprint chosen: Package_Test:HTSSOP-28_ZZQ9999", result.out)
        self.assertFalse((self.footprints_dir / "ZZQ9999C_N.kicad_mod").exists())

    def test_automatic_external_footprint_fails_without_a_match(self) -> None:
        package = self.package("auto.zip", {
            "AUTO.kicad_sym": symbol_library(symbol("AUTO")),
            "ZZQ9999C_N.kicad_mod": footprint("ZZQ9999C_N"),
        })
        result = self.run_tool(package, "--use-footprint")
        self.assertEqual(result.code, 1)
        self.assertIn("no KiCad footprint matches this package", result.err)

    def test_official_footprints_are_suggested_after_an_import(self) -> None:
        official = self.official / "Package_Test.pretty"
        official.mkdir()
        (official / "HTSSOP-28_ZZQ9999.kicad_mod").write_text(footprint("HTSSOP-28_ZZQ9999"), encoding="utf-8")
        package = self.package("suggest.zip", {
            "SUGGEST.kicad_sym": symbol_library(symbol("SUGGEST")),
            "ZZQ9999C_N.kicad_mod": footprint("ZZQ9999C_N"),
        })
        result = self.run_ok(package)
        self.assertIn("KiCad already ships footprints for this package:\n  Package_Test:HTSSOP-28_ZZQ9999", result.out)


class FootprintOverwriteTests(ImportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.basic = self.package("basic.zip", {
            "BASIC.kicad_sym": symbol_library(symbol("BASIC")),
            "BASIC.kicad_mod": footprint("BASIC"),
            "BASIC.step": b"vendor model",
        })
        self.run_ok(self.basic)

    def test_hand_edited_footprint_is_kept_without_force(self) -> None:
        edited = self.footprint_text("BASIC").replace("(size 1 0.5)", "(size 1.2 0.6)")
        (self.footprints_dir / "BASIC.kicad_mod").write_text(edited, encoding="utf-8")
        result = self.run_ok(self.basic)
        self.assertEqual(self.footprint_text("BASIC"), edited)
        self.assertIn("warning: footprint BASIC.kicad_mod already exists with different content", result.out)

    def test_hand_edited_footprint_is_replaced_with_force(self) -> None:
        edited = self.footprint_text("BASIC").replace("(size 1 0.5)", "(size 1.2 0.6)")
        (self.footprints_dir / "BASIC.kicad_mod").write_text(edited, encoding="utf-8")
        result = self.run_ok(self.basic, "--force")
        self.assertIn("(size 1 0.5)", self.footprint_text("BASIC"))
        self.assertIn("replacing footprint BASIC.kicad_mod", result.out)

    def test_changed_model_is_kept_without_force(self) -> None:
        (self.models_dir / "BASIC.step").write_bytes(b"better model")
        result = self.run_ok(self.basic)
        self.assertEqual((self.models_dir / "BASIC.step").read_bytes(), b"better model")
        self.assertIn("warning: 3D model BASIC.step already exists with different content", result.out)

    def test_reimport_with_a_model_reports_no_difference(self) -> None:
        before = self.library_snapshot()
        result = self.run_ok(self.basic)
        self.assertEqual(self.library_snapshot(), before)
        self.assertNotIn("different content", result.out)


if __name__ == "__main__":
    unittest.main()
