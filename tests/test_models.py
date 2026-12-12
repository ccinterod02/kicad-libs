from __future__ import annotations

import unittest

from support import ImportTestCase, footprint, legacy_footprint, symbol, symbol_library

LINKED = '(model "${KICAD_CC_LIBS}/3dmodels/CC.3dshapes/%s"'


class ModelTests(ImportTestCase):
    def test_step_is_preferred_over_wrl_and_both_are_copied(self) -> None:
        package = self.package("basic.zip", {
            "KiCad/TPSTEST.kicad_sym": symbol_library(symbol("TPSTEST")),
            "KiCad/TPSTEST.kicad_mod": footprint("TPSTEST", model="C:\\\\Users\\\\ultralib\\\\3D\\\\SOT-23.stp"),
            "3D/TPSTEST.step": b"step",
            "3D/TPSTEST.wrl": b"wrl",
        })
        result = self.run_ok(package)
        self.assertIn(LINKED % "TPSTEST.step", self.footprint_text("TPSTEST"))
        self.assertTrue((self.models_dir / "TPSTEST.step").exists())
        self.assertTrue((self.models_dir / "TPSTEST.wrl").exists())
        self.assertIn("preferred 3D model for 'tpstest': TPSTEST.step (also copying TPSTEST.wrl)", result.out)

    def test_footprints_without_a_model_token_get_one(self) -> None:
        package = self.package("densities.zip", {
            "KiCad/PWPTEST.kicad_sym": symbol_library(symbol("PWPTEST", footprint="PWPTEST_N")),
            **{f"KiCad/PWPTEST_{suffix}.kicad_mod": footprint(f"PWPTEST_{suffix}") for suffix in "LMN"},
            "3D/PWPTEST.stp": b"step",
        })
        result = self.run_ok(package)
        for suffix in "LMN":
            self.assertEqual(self.footprint_text(f"PWPTEST_{suffix}").count(LINKED % "PWPTEST.stp"), 1)
        self.assertTrue((self.models_dir / "PWPTEST.stp").exists())
        self.assertNotIn("could not tell which 3D model", result.out)
        self.assertEqual(self.symbol_property("PWPTEST"), "CC:PWPTEST_N")

    def test_unquoted_legacy_model_path_is_replaced_not_duplicated(self) -> None:
        package = self.package("legacyfp.zip", {
            "OLD.kicad_sym": symbol_library(symbol("OLD")),
            "OLD.kicad_mod": legacy_footprint("OLD", "${KISYS3DMOD}/Package_SO.3dshapes/SOIC-8.wrl"),
            "OLD.step": b"step",
        })
        self.run_ok(package)
        text = self.footprint_text("OLD")
        self.assertEqual(text.count("(model "), 1)
        self.assertIn(LINKED % "OLD.step", text)

    def test_unmatched_model_is_reported(self) -> None:
        package = self.package("unmatched.zip", {
            "U.kicad_sym": symbol_library(symbol("U1")),
            "U1.kicad_mod": footprint("U1"),
            "OTHER_A.step": b"a",
            "OTHER_B.step": b"b",
        })
        result = self.run_ok(package)
        self.assertIn("warning: could not tell which 3D model belongs to U1.kicad_mod", result.out)

    def test_variable_option_changes_the_model_path(self) -> None:
        package = self.package("basic.zip", {
            "B.kicad_sym": symbol_library(symbol("B")),
            "B.kicad_mod": footprint("B"),
            "B.step": b"step",
        })
        self.run_ok(package, "--env-var", "MY_LIBS")
        self.assertIn('(model "${MY_LIBS}/3dmodels/CC.3dshapes/B.step"', self.footprint_text("B"))


if __name__ == "__main__":
    unittest.main()
