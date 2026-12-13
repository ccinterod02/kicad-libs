from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import NamedTuple
from unittest import mock

from kicad_lib_add.cli import main

FONT = "(effects (font (size 1.27 1.27)))"
HIDDEN = "(effects (font (size 1.27 1.27)) (hide yes))"
EMPTY_LIBRARY = (
    "(kicad_symbol_lib\n"
    "\t(version 20251024)\n"
    '\t(generator "kicad_symbol_editor")\n'
    '\t(generator_version "10.0")\n'
    ")\n"
)
LEGACY_LIBRARY = (
    "EESchema-LIBRARY Version 2.4\n"
    "DEF LEGACY U 0 40 Y Y 1 F N\n"
    'F0 "U" 0 100 50 H V C CNN\n'
    'F1 "LEGACY" 0 -100 50 H V C CNN\n'
    "DRAW\n"
    "X VS 1 -300 0 100 R 50 50 1 1 W\n"
    "ENDDRAW\n"
    "ENDDEF\n"
)
ISOLATED_VARIABLES = (
    "KICAD_CC_LIBS",
    "KICAD_LIB_ENV_VAR",
    "KICAD9_FOOTPRINT_DIR",
    "KICAD_FOOTPRINT_DIR",
    "XDG_CONFIG_HOME",
)


def symbol(name: str, footprint: str | None = None, parent: str | None = None, value: str | None = None) -> str:
    lines = [f'\t(symbol "{name}"']
    if parent:
        lines.append(f'\t\t(extends "{parent}")')
    else:
        lines += ["\t\t(exclude_from_sim no)", "\t\t(in_bom yes)", "\t\t(on_board yes)"]
        lines.append(f'\t\t(property "Reference" "U" (at 0 2.54 0) {FONT})')
    lines.append(f'\t\t(property "Value" "{value or name}" (at 0 0 0) {FONT})')
    if footprint is not None:
        lines.append(f'\t\t(property "Footprint" "{footprint}" (at 0 -2.54 0) {HIDDEN})')
    if not parent:
        lines.append(f'\t\t(symbol "{name}_1_1"')
        lines.append(
            f'\t\t\t(pin power_in line (at -7.62 2.54 0) (length 2.54) (name "VS" {FONT}) (number "1" {FONT}))'
        )
        lines.append("\t\t)")
    lines.append("\t)")
    return "\n".join(lines)


def symbol_library(*symbols: str, header: str = "") -> str:
    return (
        "(kicad_symbol_lib\n"
        "\t(version 20241209)\n"
        '\t(generator "kicad_symbol_editor")\n'
        '\t(generator_version "9.0")\n'
        + header
        + "".join(f"{block}\n" for block in symbols)
        + ")\n"
    )


def footprint(name: str, model: str | None = None) -> str:
    lines = [
        f'(footprint "{name}"',
        "\t(version 20240108)",
        '\t(generator "pcbnew")',
        '\t(layer "F.Cu")',
        '\t(pad "1" smd rect (at -1 0) (size 1 0.5) (layers "F.Cu" "F.Paste" "F.Mask"))',
    ]
    if model:
        lines += [
            f'\t(model "{model}"',
            "\t\t(offset (xyz 0 0 0))",
            "\t\t(scale (xyz 1 1 1))",
            "\t\t(rotate (xyz 0 0 0))",
            "\t)",
        ]
    lines.append(")")
    return "\n".join(lines) + "\n"


def legacy_footprint(name: str, model: str) -> str:
    return (
        f"(module {name} (layer F.Cu) (tedit 5A02FF57)\n"
        f"  (fp_text reference REF** (at 0 0) (layer F.SilkS) (effects (font (size 1 1) (thickness 0.15))))\n"
        f"  (fp_text value {name} (at 0 1) (layer F.Fab) (effects (font (size 1 1) (thickness 0.15))))\n"
        "  (pad 1 smd rect (at -1 0) (size 1 0.5) (layers F.Cu F.Paste F.Mask))\n"
        f"  (model {model}\n"
        "    (at (xyz 0 0 0))\n"
        "    (scale (xyz 1 1 1))\n"
        "    (rotate (xyz 0 0 0))\n"
        "  )\n"
        ")\n"
    )


def zip_bytes(files: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


class Result(NamedTuple):
    code: int
    out: str
    err: str

    @property
    def text(self) -> str:
        return self.out + self.err


@unittest.skipUnless(shutil.which("kicad-cli"), "kicad-cli is not installed")
class ImportTestCase(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.root = self.scratch / "library"
        for folder in ("symbols", "footprints", "3dmodels"):
            (self.root / folder).mkdir(parents=True)
        self.symbols_file.write_text(EMPTY_LIBRARY, encoding="utf-8")
        self.home = self.scratch / "home"
        self.home.mkdir()
        self.official = self.scratch / "official"
        self.official.mkdir()
        self.packages = self.scratch / "packages"
        self.packages.mkdir()
        environment = mock.patch.dict(
            os.environ,
            {
                "HOME": str(self.home),
                "KICAD10_FOOTPRINT_DIR": str(self.official),
                "KICAD_CONFIG_HOME": str(self.scratch / "kicad-config"),
            },
        )
        environment.start()
        self.addCleanup(environment.stop)
        for variable in ISOLATED_VARIABLES:
            os.environ.pop(variable, None)

    @property
    def symbols_file(self) -> Path:
        return self.root / "symbols" / "CC.kicad_sym"

    @property
    def footprints_dir(self) -> Path:
        return self.root / "footprints" / "CC.pretty"

    @property
    def models_dir(self) -> Path:
        return self.root / "3dmodels" / "CC.3dshapes"

    def package(self, name: str, files: dict[str, str | bytes]) -> Path:
        path = self.packages / name
        path.write_bytes(zip_bytes(files))
        return path

    def run_tool(self, *args: str | Path, with_root: bool = True) -> Result:
        argv = [str(arg) for arg in args]
        if with_root:
            argv += ["--repo", str(self.root)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return Result(code, out.getvalue(), err.getvalue())

    def run_ok(self, *args: str | Path, with_root: bool = True) -> Result:
        result = self.run_tool(*args, with_root=with_root)
        self.assertEqual(result.code, 0, result.text)
        return result

    def library_text(self) -> str:
        return self.symbols_file.read_text(encoding="utf-8")

    def symbol_property(self, name: str, prop: str = "Footprint") -> str | None:
        text = self.library_text()
        start = text.find(f'(symbol "{name}"')
        if start < 0:
            raise AssertionError(f"{name} is not in the library")
        end = text.find('\n\t(symbol "', start + 1)
        match = re.search(rf'\(property "{prop}" "([^"]*)"', text[start : end if end > 0 else len(text)])
        return match.group(1) if match else None

    def footprint_text(self, name: str) -> str:
        return (self.footprints_dir / f"{name}.kicad_mod").read_text(encoding="utf-8")

    def library_snapshot(self) -> dict[str, bytes]:
        return {str(path.relative_to(self.root)): path.read_bytes() for path in sorted(self.root.rglob("*")) if path.is_file()}
