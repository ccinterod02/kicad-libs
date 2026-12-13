from __future__ import annotations

import json
import os
import unittest

from support import LEGACY_LIBRARY, ImportTestCase, footprint, symbol, symbol_library, zip_bytes


class PackageSourceTests(ImportTestCase):
    def test_nested_zips_are_unpacked(self) -> None:
        inner = zip_bytes({
            "NESTED.kicad_sym": symbol_library(symbol("NESTED")),
            "NESTED.kicad_mod": footprint("NESTED"),
        })
        self.run_ok(self.package("outer.zip", {"vendor/KiCad.zip": inner}))
        self.assertEqual(self.symbol_property("NESTED"), "CC:NESTED")

    def test_folder_packages_are_accepted(self) -> None:
        folder = self.packages / "folder"
        folder.mkdir()
        (folder / "DIR.kicad_sym").write_text(symbol_library(symbol("DIR")), encoding="utf-8")
        (folder / "DIR.kicad_mod").write_text(footprint("DIR"), encoding="utf-8")
        self.run_ok(folder)
        self.assertEqual(self.symbol_property("DIR"), "CC:DIR")

    def test_legacy_symbol_library_is_converted(self) -> None:
        package = self.package("legacy.zip", {
            "lib/LEGACY.lib": LEGACY_LIBRARY,
            "lib/LEGACY.kicad_mod": footprint("LEGACY"),
        })
        result = self.run_ok(package)
        self.assertIn("converted legacy library LEGACY.lib", result.out)
        self.assertEqual(self.symbol_property("LEGACY"), "CC:LEGACY")

    def test_empty_package_is_rejected(self) -> None:
        result = self.run_tool(self.package("empty.zip", {"readme.txt": "nothing here"}))
        self.assertEqual(result.code, 1)
        self.assertIn("the package contains nothing KiCad can use", result.err)

    def test_missing_package_is_rejected(self) -> None:
        result = self.run_tool(self.packages / "absent.zip")
        self.assertEqual(result.code, 1)
        self.assertIn("absent.zip does not exist", result.err)

    def test_dry_run_writes_nothing(self) -> None:
        before = self.library_snapshot()
        package = self.package("basic.zip", {
            "DRY.kicad_sym": symbol_library(symbol("DRY")),
            "DRY.kicad_mod": footprint("DRY"),
            "DRY.step": b"step",
        })
        result = self.run_ok(package, "--dry-run")
        self.assertEqual(self.library_snapshot(), before)
        self.assertIn("Dry run, nothing was written. It would add:", result.out)
        self.assertIn("symbol    + DRY", result.out)
        self.assertIn("footprint + DRY.kicad_mod", result.out)
        self.assertIn("3D model  + DRY.step", result.out)


class LatestDownloadTests(ImportTestCase):
    def test_latest_part_package_in_downloads_is_used(self) -> None:
        downloads = self.home / "Downloads"
        downloads.mkdir()
        part = downloads / "part.zip"
        part.write_bytes(zip_bytes({
            "LATEST.kicad_sym": symbol_library(symbol("LATEST")),
            "LATEST.kicad_mod": footprint("LATEST"),
        }))
        photos = downloads / "photos.zip"
        photos.write_bytes(zip_bytes({"photo.jpg": b"jpeg"}))
        os.utime(part, (1_000_000, 1_000_000))
        os.utime(photos, (2_000_000, 2_000_000))
        result = self.run_ok()
        self.assertIn("Taking the latest download: part.zip", result.out)
        self.assertEqual(self.symbol_property("LATEST"), "CC:LATEST")

    def test_no_downloads_is_an_error(self) -> None:
        result = self.run_tool()
        self.assertEqual(result.code, 1)
        self.assertIn("no recent part package found", result.err)


class LibraryRootTests(ImportTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.basic = self.package("basic.zip", {
            "ROOT.kicad_sym": symbol_library(symbol("ROOT")),
            "ROOT.kicad_mod": footprint("ROOT"),
        })

    def test_root_comes_from_the_environment(self) -> None:
        os.environ["KICAD_CC_LIBS"] = str(self.root)
        self.run_ok(self.basic, with_root=False)
        self.assertEqual(self.symbol_property("ROOT"), "CC:ROOT")

    def test_root_comes_from_kicad_path_settings(self) -> None:
        settings = self.scratch / "kicad-config" / "10.0" / "kicad_common.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"environment": {"vars": {"KICAD_CC_LIBS": str(self.root)}}}), encoding="utf-8")
        self.run_ok(self.basic, with_root=False)
        self.assertEqual(self.symbol_property("ROOT"), "CC:ROOT")

    def test_newest_kicad_version_wins(self) -> None:
        for version, root in (("9.0", self.scratch / "old"), ("10.0", self.root)):
            settings = self.scratch / "kicad-config" / version / "kicad_common.json"
            settings.parent.mkdir(parents=True)
            settings.write_text(json.dumps({"environment": {"vars": {"KICAD_CC_LIBS": str(root)}}}), encoding="utf-8")
        self.run_ok(self.basic, with_root=False)
        self.assertEqual(self.symbol_property("ROOT"), "CC:ROOT")

    def test_missing_root_is_an_error(self) -> None:
        result = self.run_tool(self.basic, with_root=False)
        self.assertEqual(result.code, 1)
        self.assertIn("no library root: pass --repo, or define the KICAD_CC_LIBS path variable", result.err)


if __name__ == "__main__":
    unittest.main()
