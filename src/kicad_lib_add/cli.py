from __future__ import annotations

import argparse
import os
import zipfile
from pathlib import Path

from kicad_lib_add.importer import AUTO, ImportAborted, Options, run_import
from kicad_lib_add.kicad import KicadCliError, kicad_path_variable
from kicad_lib_add.package import latest_download
from kicad_lib_add.report import Report

DEFAULT_LIBRARY = "CC"
DEFAULT_VARIABLE = "KICAD_CC_LIBS"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kicad-lib-add",
        description="Import a vendor part package (symbol, footprint and 3D model) into a KiCad library.",
    )
    parser.add_argument(
        "package",
        type=Path,
        nargs="?",
        help="vendor zip or folder; defaults to the latest part package in your downloads folder",
    )
    parser.add_argument("--lib", default=DEFAULT_LIBRARY, help=f"library name (default: {DEFAULT_LIBRARY})")
    parser.add_argument(
        "--env-var",
        default=os.environ.get("KICAD_LIB_ENV_VAR", DEFAULT_VARIABLE),
        help=f"KiCad path variable that points at the library root (default: {DEFAULT_VARIABLE})",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        help="library root; defaults to the --env-var variable, from the environment or from KiCad's path settings",
    )
    footprint_choice = parser.add_mutually_exclusive_group()
    footprint_choice.add_argument("--footprint", help="package footprint to assign when the package has several")
    footprint_choice.add_argument(
        "--use-footprint",
        nargs="?",
        const=AUTO,
        metavar="LIB:NAME",
        help="assign an external footprint instead of the package's; without a value, the one KiCad ships for "
        "this package. The package footprints and 3D models are then not copied, unless "
        "--keep-package-footprints is given",
    )
    parser.add_argument(
        "--keep-package-footprints",
        action="store_true",
        help="also copy the package footprints and 3D models when using --use-footprint",
    )
    parser.add_argument(
        "--force", action="store_true", help="replace symbols, footprints and 3D models that already exist"
    )
    parser.add_argument("--dry-run", action="store_true", help="show what would change without writing anything")
    parser.add_argument("--no-validate", action="store_true", help="do not check the result with kicad-cli")
    return parser


def resolve_package(package: Path | None, report: Report) -> Path:
    if package is None:
        package = latest_download(Path.home())
        if package is None:
            raise ImportAborted("no recent part package found in your downloads; pass one: kicad-lib-add <file.zip>")
        report.info(f"Taking the latest download: {package.name}")
    if not package.exists():
        raise ImportAborted(f"{package} does not exist")
    return package


def resolve_root(explicit: Path | None, variable: str) -> Path:
    value = explicit or os.environ.get(variable) or kicad_path_variable(variable)
    if not value:
        raise ImportAborted(
            f"no library root: pass --repo, or define the {variable} path variable in KiCad "
            "(Preferences > Configure Paths) or in the environment"
        )
    root = Path(value).expanduser().resolve()
    if not root.is_dir():
        raise ImportAborted(f"{root} is not a directory")
    return root


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = Report()
    try:
        options = Options(
            package=resolve_package(args.package, report),
            root=resolve_root(args.repo, args.env_var),
            library=args.lib,
            variable=args.env_var,
            footprint=args.footprint,
            use_footprint=args.use_footprint,
            keep_package_footprints=args.keep_package_footprints,
            force=args.force,
            dry_run=args.dry_run,
            validate=not args.no_validate,
        )
        return run_import(options, report)
    except ImportAborted as failure:
        report.flush()
        report.error(str(failure))
        return failure.code
    except (KicadCliError, ValueError, zipfile.BadZipFile, OSError) as failure:
        report.flush()
        report.error(str(failure))
        return 1
