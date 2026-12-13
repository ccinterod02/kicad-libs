from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from kicad_lib_add.kicad import (
    convert_legacy_symbols,
    footprint_library_error,
    official_footprints,
    symbol_library_error,
)
from kicad_lib_add.models import link_model, preferred_models
from kicad_lib_add.package import PackageContents, scan, unpack
from kicad_lib_add.report import Report
from kicad_lib_add.symbols import (
    FootprintChange,
    MergeResult,
    SymbolLibrary,
    declared_footprint,
    read_symbols,
    with_footprint,
)
from kicad_lib_add.transaction import LibraryTransaction

AUTO = "auto"


class ImportAborted(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Options:
    package: Path
    root: Path
    library: str
    variable: str
    footprint: str | None = None
    use_footprint: str | None = None
    keep_package_footprints: bool = False
    force: bool = False
    dry_run: bool = False
    validate: bool = True


@dataclass
class LibraryPaths:
    symbols: Path
    footprints: Path
    models: Path

    @classmethod
    def under(cls, root: Path, library: str) -> LibraryPaths:
        return cls(
            symbols=root / "symbols" / f"{library}.kicad_sym",
            footprints=root / "footprints" / f"{library}.pretty",
            models=root / "3dmodels" / f"{library}.3dshapes",
        )


def run_import(options: Options, report: Report) -> int:
    with tempfile.TemporaryDirectory() as scratch:
        return Importer(options, report, Path(scratch)).run()


def write_failure(failure: Exception, unrestored: list[Path], root: Path) -> str:
    message = f"writing the library failed: {failure}"
    if not unrestored:
        return f"{message}\nNothing was changed."
    paths = ", ".join(str(path) for path in unrestored)
    return f"{message}\nThese files could not be restored: {paths}\nReview them with: git -C {root} status --short"


class Importer:
    def __init__(self, options: Options, report: Report, workdir: Path) -> None:
        self.options = options
        self.report = report
        self.workdir = workdir
        self.paths = LibraryPaths.under(options.root, options.library)
        self.staged_symbols = workdir / "stage" / "symbols" / self.paths.symbols.name
        self.staged_footprints = workdir / "stage" / self.paths.footprints.name

    def run(self) -> int:
        contents = scan(unpack(self.options.package, self.workdir, self.report))
        package_footprint_names = [path.stem for path in contents.footprints]
        external = self.external_footprint(package_footprint_names)
        footprints, models = self.files_to_copy(contents, external)
        incoming = read_symbols(self.symbol_files(contents), self.report)
        self.report.info(
            f"Found {len(incoming)} symbol(s), {len(footprints)} footprint(s), {len(models)} 3D model(s)"
        )
        if not (incoming or footprints or models):
            raise ImportAborted("the package contains nothing KiCad can use")

        library = SymbolLibrary.load(self.paths.symbols)
        merge = library.merge(incoming, self.options.force)
        self.report_merge(merge)
        targets = self.footprint_targets(library, merge, external)
        assignments = self.choose_footprints(targets, library, footprints, external)
        symbols_changed = self.assign_footprints(library, assignments) or bool(merge.added)
        if merge.added and not targets:
            self.report.warn("every imported symbol is a generic parent of another one, so none gets a footprint")

        preferred = preferred_models(models)
        self.report_model_choices(models, preferred)
        new_footprints = self.stage_footprints(footprints, preferred)
        new_models = [model for model in models if self.should_write(model, self.paths.models / model.name, "3D model")]
        self.stage_symbols(library)
        if self.options.validate:
            self.validate()
        self.report.flush()

        if self.options.dry_run:
            self.report_dry_run(merge.added, new_footprints, new_models)
            return 0
        self.write(symbols_changed, merge.added, new_footprints, new_models)
        self.suggest_official_footprints(package_footprint_names, external)
        self.report.info(f"\nDone. Review with: git -C {self.options.root} status --short")
        return 0

    def external_footprint(self, package_footprint_names: list[str]) -> str | None:
        requested = self.options.use_footprint
        if requested is None:
            return None
        if requested == AUTO:
            candidates = official_footprints(package_footprint_names)
            if not candidates:
                raise ImportAborted("no KiCad footprint matches this package; pass one with --use-footprint LIB:NAME")
            self.report.info(f"  KiCad footprint chosen: {candidates[0]}")
            if len(candidates) > 1:
                self.report.info(
                    f"  ({len(candidates) - 1} more matched; pass another one with --use-footprint if this is not it)"
                )
            return candidates[0]
        if ":" not in requested:
            raise ImportAborted(f"--use-footprint needs the LIB:NAME format, got '{requested}'")
        return requested

    def files_to_copy(self, contents: PackageContents, external: str | None) -> tuple[list[Path], list[Path]]:
        if not external or self.options.keep_package_footprints:
            return contents.footprints, contents.models
        if contents.footprints or contents.models:
            self.report.info(
                f"  using an external footprint, so the package's {len(contents.footprints)} footprint(s) "
                f"and {len(contents.models)} 3D model(s) are not copied"
            )
        return [], []

    def symbol_files(self, contents: PackageContents) -> list[Path]:
        if contents.symbol_files or not contents.legacy_files:
            return contents.symbol_files
        return convert_legacy_symbols(contents.legacy_files, self.workdir, self.report)

    def report_merge(self, merge: MergeResult) -> None:
        for name in merge.kept:
            self.report.info(f"  {name} already exists, left untouched (use --force to replace it)")
        for parent in merge.missing_parents:
            self.report.warn(f"parent symbol '{parent}' is missing: the library will not load until it is added")

    def footprint_targets(self, library: SymbolLibrary, merge: MergeResult, external: str | None) -> list[str]:
        bases = library.parents_of(merge.added)
        targets = [name for name in merge.added if name not in bases]
        if self.options.footprint or external:
            reassigned = [name for name in merge.kept if name not in bases]
            if reassigned:
                self.report.info(f"  reassigning the footprint of {', '.join(reassigned)}")
            targets += reassigned
        return targets

    def reference(self, stem: str) -> str:
        return f"{self.options.library}:{stem}"

    def choose_footprints(
        self, targets: list[str], library: SymbolLibrary, footprints: list[Path], external: str | None
    ) -> dict[str, str]:
        if external:
            return {name: external for name in targets}
        stems = list(dict.fromkeys(footprint.stem for footprint in footprints))
        requested = self.options.footprint
        if requested:
            if requested not in stems:
                raise ImportAborted(
                    f"the package has no footprint named '{requested}'; it has: {', '.join(stems) or 'none'}"
                )
            return {name: self.reference(requested) for name in targets}
        if len(stems) == 1:
            return {name: self.reference(stems[0]) for name in targets}
        if not stems:
            return {}
        chosen = {}
        for name in targets:
            reference = self.footprint_for(name, library.symbols[name], stems)
            if reference:
                chosen[name] = reference
        return chosen

    def footprint_for(self, name: str, block: str, stems: list[str]) -> str | None:
        declared = declared_footprint(block)
        if declared in stems:
            others = ", ".join(stem for stem in stems if stem != declared)
            self.report.info(f"  {name} declares footprint '{declared}'; assigning it (the package also has {others})")
            return self.reference(declared)
        matching = [stem for stem in stems if stem.lower() == name.lower()]
        if len(matching) == 1:
            self.report.info(f"  several footprints; choosing '{matching[0]}' for {name} because it matches its name")
            return self.reference(matching[0])
        self.report.warn(
            f"the package has {len(stems)} footprints and none is clearly for {name} ({', '.join(stems)}); "
            f"{name} is left without a footprint: run again with --footprint <name>"
        )
        return None

    def assign_footprints(self, library: SymbolLibrary, assignments: dict[str, str]) -> bool:
        outcomes: dict[FootprintChange, list[str]] = {}
        for name, reference in assignments.items():
            library.symbols[name], change = with_footprint(library.symbols[name], reference)
            outcomes.setdefault(change, []).append(f"{name} -> {reference}")
        for change, entries in outcomes.items():
            if change is FootprintChange.IMPOSSIBLE:
                self.report.warn(f"could not add a Footprint property, the symbol has no properties: {', '.join(entries)}")
            else:
                self.report.info(f"  Footprint property {change.value}: {', '.join(entries)}")
        return bool(outcomes.keys() & {FootprintChange.UPDATED, FootprintChange.INSERTED})

    def report_model_choices(self, models: list[Path], preferred: dict[str, Path]) -> None:
        for stem, model in sorted(preferred.items()):
            others = [path.name for path in models if path.stem.lower() == stem and path != model]
            if others:
                self.report.info(f"  preferred 3D model for '{stem}': {model.name} (also copying {', '.join(others)})")

    def should_write(self, candidate: Path, existing: Path, kind: str) -> bool:
        if not existing.exists():
            return True
        if existing.read_bytes() == candidate.read_bytes():
            return False
        if not self.options.force:
            self.report.warn(
                f"{kind} {existing.name} already exists with different content; "
                "keeping the library version (use --force to replace it)"
            )
            return False
        self.report.info(f"  replacing {kind} {existing.name}")
        return True

    def stage_footprints(self, footprints: list[Path], preferred: dict[str, Path]) -> list[tuple[str, str | None]]:
        if self.paths.footprints.exists():
            shutil.copytree(self.paths.footprints, self.staged_footprints)
        else:
            self.staged_footprints.mkdir(parents=True)
        linking = self.workdir / "linked"
        linking.mkdir()
        accepted = []
        for footprint in footprints:
            linked = linking / footprint.name
            shutil.copy2(footprint, linked)
            model_names = link_model(linked, self.options.library, self.options.variable, preferred)
            if model_names is None and preferred:
                self.report.warn(
                    f"could not tell which 3D model belongs to {footprint.name}; link it by hand in the footprint editor"
                )
            if self.should_write(linked, self.paths.footprints / footprint.name, "footprint"):
                shutil.copy2(linked, self.staged_footprints / footprint.name)
                accepted.append((footprint.name, model_names))
        return accepted

    def stage_symbols(self, library: SymbolLibrary) -> None:
        self.staged_symbols.parent.mkdir(parents=True, exist_ok=True)
        self.staged_symbols.write_text(library.render(), encoding="utf-8")

    def validate(self) -> None:
        error = symbol_library_error(self.staged_symbols)
        if error:
            raise ImportAborted(f"the symbol library does not validate: {error}\nNothing was changed.", code=2)
        error = footprint_library_error(self.staged_footprints)
        if error:
            raise ImportAborted(f"the footprint library does not validate: {error}\nNothing was changed.", code=2)

    def report_dry_run(
        self, added: list[str], footprints: list[tuple[str, str | None]], models: list[Path]
    ) -> None:
        self.report.info("\nDry run, nothing was written. It would add:")
        for name in added:
            self.report.info(f"  symbol    + {name}")
        for name, _ in footprints:
            self.report.info(f"  footprint + {name}")
        for model in models:
            self.report.info(f"  3D model  + {model.name}")

    def write(
        self,
        symbols_changed: bool,
        added: list[str],
        footprints: list[tuple[str, str | None]],
        models: list[Path],
    ) -> None:
        if not (symbols_changed or footprints or models):
            self.report.info("Nothing to import: the library already has all of it.")
            return
        transaction = LibraryTransaction(self.workdir / "backups")
        try:
            self.apply(transaction, symbols_changed, footprints, models)
        except BaseException as failure:
            unrestored = transaction.roll_back()
            if isinstance(failure, Exception):
                raise ImportAborted(write_failure(failure, unrestored, self.options.root)) from failure
            raise
        for model in models:
            self.report.info(f"  3D model  + {model.name}")
        for name, model_names in footprints:
            self.report.info(f"  footprint + {name}" + (f"  -> 3D: {model_names}" if model_names else ""))
        if symbols_changed:
            for name in added:
                self.report.info(f"  symbol    + {name}")

    def apply(
        self,
        transaction: LibraryTransaction,
        symbols_changed: bool,
        footprints: list[tuple[str, str | None]],
        models: list[Path],
    ) -> None:
        if models:
            transaction.ensure_folder(self.paths.models)
        for model in models:
            transaction.copy(model, self.paths.models / model.name)
        if footprints:
            transaction.ensure_folder(self.paths.footprints)
        for name, _ in footprints:
            transaction.copy(self.staged_footprints / name, self.paths.footprints / name)
        if symbols_changed:
            transaction.write_text(self.paths.symbols, self.staged_symbols.read_text(encoding="utf-8"))

    def suggest_official_footprints(self, package_footprint_names: list[str], external: str | None) -> None:
        if external or not package_footprint_names:
            return
        alternatives = official_footprints(package_footprint_names)
        if not alternatives:
            return
        self.report.info("\nKiCad already ships footprints for this package:")
        for reference in alternatives:
            self.report.info(f"  {reference}")
        self.report.info(
            "They are usually better made than the vendor's (mask openings and paste split as the manufacturer "
            "specifies). To use one:"
        )
        self.report.info(f"  kicad-lib-add <package> --use-footprint {alternatives[0]}")
