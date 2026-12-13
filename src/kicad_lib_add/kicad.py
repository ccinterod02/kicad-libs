from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from kicad_lib_add.report import Report

FOOTPRINT_DIR_VARIABLES = ("KICAD10_FOOTPRINT_DIR", "KICAD9_FOOTPRINT_DIR", "KICAD_FOOTPRINT_DIR")
SYSTEM_FOOTPRINT_DIRS = (
    "/usr/share/kicad/footprints",
    "/usr/local/share/kicad/footprints",
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints",
    "C:/Program Files/KiCad/share/kicad/footprints",
)
PACKAGE_TOKEN = re.compile(r"[A-Z]{2,}\d{3,}")
DENSITY_SUFFIX = re.compile(r"_[LMN]$")
VERSION_DIR = re.compile(r"\d+(\.\d+)*")
SUGGESTION_LIMIT = 6
KICAD_CLI_TIMEOUT_SECONDS = 120
VALIDATION_REMEDY = "install KiCad or pass --no-validate"
CONVERSION_REMEDY = "install KiCad to convert legacy .lib symbol libraries"


class KicadCliError(RuntimeError):
    pass


def kicad_cli(*args: str, remedy: str) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("kicad-cli")
    if executable is None:
        raise KicadCliError(f"kicad-cli was not found on PATH; {remedy}")
    timeout = KICAD_CLI_TIMEOUT_SECONDS
    try:
        return subprocess.run([executable, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as expired:
        raise KicadCliError(f"kicad-cli did not finish within {timeout} seconds") from expired


def failure_text(result: subprocess.CompletedProcess[str]) -> str | None:
    if result.returncode == 0:
        return None
    return (result.stderr or result.stdout).strip() or f"exit code {result.returncode}"


def convert_legacy_symbols(libraries: list[Path], workdir: Path, report: Report) -> list[Path]:
    converted = []
    for library in libraries:
        target = workdir / f"{library.stem}.kicad_sym"
        result = kicad_cli("sym", "upgrade", str(library), "-o", str(target), remedy=CONVERSION_REMEDY)
        if result.returncode == 0 and target.exists():
            report.info(f"  converted legacy library {library.name}")
            converted.append(target)
        else:
            report.warn(f"could not convert {library.name}: {failure_text(result)}")
    return converted


def symbol_library_error(path: Path) -> str | None:
    with tempfile.TemporaryDirectory() as scratch:
        checked = Path(scratch) / "check.kicad_sym"
        return failure_text(kicad_cli("sym", "upgrade", str(path), "-o", str(checked), remedy=VALIDATION_REMEDY))


def footprint_library_error(path: Path) -> str | None:
    if not any(path.glob("*.kicad_mod")):
        return None
    with tempfile.TemporaryDirectory() as scratch:
        checked = Path(scratch) / "check.pretty"
        return failure_text(kicad_cli("fp", "upgrade", str(path), "-o", str(checked), remedy=VALIDATION_REMEDY))


def footprint_dirs() -> list[Path]:
    configured = [Path(value) for name in FOOTPRINT_DIR_VARIABLES if (value := os.environ.get(name))]
    existing = [path for path in configured if path.is_dir()]
    if existing:
        return existing
    return [Path(path) for path in SYSTEM_FOOTPRINT_DIRS if Path(path).is_dir()]


def package_tokens(footprint_names: list[str]) -> set[str]:
    return {
        token
        for name in footprint_names
        for token in PACKAGE_TOKEN.findall(DENSITY_SUFFIX.sub("", name).upper())
    }


def official_footprints(footprint_names: list[str]) -> list[str]:
    tokens = package_tokens(footprint_names)
    if not tokens:
        return []
    hits = []
    for directory in footprint_dirs():
        for library in sorted(directory.glob("*.pretty")):
            for footprint in sorted(library.glob("*.kicad_mod")):
                name = footprint.stem.upper()
                score = max((len(token) for token in tokens if token in name), default=0)
                if score:
                    hits.append((score, f"{library.stem}:{footprint.stem}"))
    hits.sort(key=lambda hit: (-hit[0], hit[1]))
    return [reference for _, reference in hits[:SUGGESTION_LIMIT]]


def config_roots() -> list[Path]:
    override = os.environ.get("KICAD_CONFIG_HOME")
    if override:
        return [Path(override)]
    if sys.platform == "darwin":
        return [Path.home() / "Library" / "Preferences" / "kicad"]
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        return [Path(appdata) / "kicad"] if appdata else []
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return [Path(xdg) / "kicad" if xdg else Path.home() / ".config" / "kicad"]


def version_key(directory: Path) -> tuple[int, ...]:
    return tuple(int(part) for part in directory.name.split("."))


def kicad_common_files() -> list[Path]:
    files = []
    for root in config_roots():
        if not root.is_dir():
            continue
        versions = [path for path in root.iterdir() if path.is_dir() and VERSION_DIR.fullmatch(path.name)]
        files += [path / "kicad_common.json" for path in sorted(versions, key=version_key, reverse=True)]
        files.append(root / "kicad_common.json")
    return [file for file in files if file.is_file()]


def kicad_path_variable(name: str) -> str | None:
    for file in kicad_common_files():
        try:
            settings = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        variables = (settings.get("environment") or {}).get("vars") or {}
        if variables.get(name):
            return variables[name]
    return None
