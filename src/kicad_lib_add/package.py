from __future__ import annotations

import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from kicad_lib_add.models import MODEL_SUFFIXES
from kicad_lib_add.report import Report

CAD_SUFFIXES = {".kicad_sym", ".kicad_mod", ".lib", *MODEL_SUFFIXES}
DOWNLOAD_DIRS = ("Downloads", "Descargas", "Descarregues", "Deskargak")
NESTING_LIMIT = 4
DOWNLOAD_CANDIDATES = 40
ZIP_ENTRIES_CHECKED = 400


@dataclass
class PackageContents:
    symbol_files: list[Path]
    legacy_files: list[Path]
    footprints: list[Path]
    models: list[Path]


def unpack(source: Path, workdir: Path, report: Report) -> Path:
    root = workdir / "package"
    if source.is_dir():
        shutil.copytree(source, root)
    else:
        root.mkdir()
        with zipfile.ZipFile(source) as archive:
            archive.extractall(root)
    for _ in range(NESTING_LIMIT):
        nested = sorted(root.rglob("*.zip"))
        if not nested:
            break
        for archive_path in nested:
            target = archive_path.with_suffix("")
            target.mkdir(exist_ok=True)
            try:
                with zipfile.ZipFile(archive_path) as archive:
                    archive.extractall(target)
            except zipfile.BadZipFile:
                report.warn(f"{archive_path.name} is not a valid zip, skipped")
            archive_path.unlink()
    return root


def scan(root: Path) -> PackageContents:
    files = sorted(path for path in root.rglob("*") if path.is_file())
    return PackageContents(
        symbol_files=[path for path in files if path.suffix == ".kicad_sym"],
        legacy_files=[path for path in files if path.suffix == ".lib"],
        footprints=[path for path in files if path.suffix == ".kicad_mod"],
        models=[path for path in files if path.suffix.lower() in MODEL_SUFFIXES],
    )


def looks_like_cad_package(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()[:ZIP_ENTRIES_CHECKED]
    except (zipfile.BadZipFile, OSError):
        return False
    return any(Path(name).suffix.lower() in CAD_SUFFIXES or name.lower().endswith(".zip") for name in names)


def latest_download(home: Path) -> Path | None:
    candidates = [
        path
        for name in DOWNLOAD_DIRS
        if (home / name).is_dir()
        for path in (home / name).glob("*.zip")
        if path.is_file()
    ]
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return next((path for path in candidates[:DOWNLOAD_CANDIDATES] if looks_like_cad_package(path)), None)
