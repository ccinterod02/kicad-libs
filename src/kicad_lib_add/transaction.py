from __future__ import annotations

import contextlib
import os
import shutil
from pathlib import Path


def write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handoff = path.with_name(path.name + ".tmp")
    try:
        handoff.write_text(text, encoding="utf-8")
        os.replace(handoff, path)
    finally:
        handoff.unlink(missing_ok=True)


class LibraryTransaction:
    def __init__(self, backups: Path) -> None:
        self.backups = backups
        self.originals: list[tuple[Path, Path | None]] = []
        self.created_folders: list[Path] = []

    def ensure_folder(self, folder: Path) -> None:
        self.created_folders += [path for path in (folder, *folder.parents) if not path.exists()]
        folder.mkdir(parents=True, exist_ok=True)

    def copy(self, source: Path, target: Path) -> None:
        real_target = Path(os.path.realpath(target))
        self.remember(real_target)
        shutil.copy2(source, real_target)

    def write_text(self, target: Path, text: str) -> None:
        self.ensure_folder(target.parent)
        real_target = Path(os.path.realpath(target))
        self.remember(real_target)
        write_atomically(real_target, text)

    def remember(self, target: Path) -> None:
        if not target.exists():
            self.originals.append((target, None))
            return
        self.backups.mkdir(parents=True, exist_ok=True)
        backup = self.backups / str(len(self.originals))
        shutil.copy2(target, backup)
        self.originals.append((target, backup))

    def roll_back(self) -> list[Path]:
        unrestored = []
        for target, backup in reversed(self.originals):
            try:
                if backup is None:
                    target.unlink(missing_ok=True)
                else:
                    shutil.copy2(backup, target)
            except OSError:
                unrestored.append(target)
        for folder in sorted(self.created_folders, key=lambda path: len(path.parts), reverse=True):
            with contextlib.suppress(OSError):
                folder.rmdir()
        return unrestored
