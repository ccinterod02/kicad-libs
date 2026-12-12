from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from kicad_lib_add.report import Report
from kicad_lib_add.sexpr import list_end, quote, top_level_lists

QUOTED = r'"((?:[^"\\]|\\.)*)"'

DEFAULT_HEADER = (
    "(version 20251024)",
    '(generator "kicad_symbol_editor")',
    '(generator_version "10.0")',
)


class FootprintChange(Enum):
    UNCHANGED = "unchanged"
    UPDATED = "updated"
    INSERTED = "inserted"
    IMPOSSIBLE = "impossible"


def symbol_name(block: str) -> str | None:
    match = re.match(rf"\(symbol\s+{QUOTED}", block)
    return match.group(1) if match else None


def parent_name(block: str) -> str | None:
    match = re.search(rf"\(extends\s+{QUOTED}", block)
    return match.group(1) if match else None


def property_span(block: str, name: str) -> tuple[int, int] | None:
    match = re.search(rf'\(property\s+"{re.escape(name)}"', block)
    if not match:
        return None
    return match.start(), list_end(block, match.start())


def declared_footprint(block: str) -> str | None:
    span = property_span(block, "Footprint")
    if not span:
        return None
    match = re.match(rf'\(property\s+"Footprint"\s+{QUOTED}', block[span[0] : span[1]])
    if not match or not match.group(1):
        return None
    return match.group(1).split(":")[-1]


def with_footprint(block: str, reference: str) -> tuple[str, FootprintChange]:
    span = property_span(block, "Footprint")
    if span:
        return replace_footprint(block, span, reference)
    return insert_footprint(block, reference)


def replace_footprint(block: str, span: tuple[int, int], reference: str) -> tuple[str, FootprintChange]:
    start, end = span
    current = block[start:end]
    updated = re.sub(
        rf'^(\(property\s+"Footprint"\s+){QUOTED}',
        lambda match: match.group(1) + quote(reference),
        current,
        count=1,
    )
    if updated == current:
        return block, FootprintChange.UNCHANGED
    return block[:start] + updated + block[end:], FootprintChange.UPDATED


def insert_footprint(block: str, reference: str) -> tuple[str, FootprintChange]:
    anchor = property_span(block, "Value") or property_span(block, "Reference")
    if not anchor:
        return block, FootprintChange.IMPOSSIBLE
    start, end = anchor
    line_start = block.rfind("\n", 0, start) + 1
    indent = block[line_start:start]
    addition = footprint_property(reference, None if indent.strip() else indent)
    return block[:end] + addition + block[end:], FootprintChange.INSERTED


def footprint_property(reference: str, indent: str | None) -> str:
    if indent is None:
        return f' (property "Footprint" {quote(reference)} (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))'
    return (
        f'\n{indent}(property "Footprint" {quote(reference)}'
        f"\n{indent}\t(at 0 0 0)"
        f"\n{indent}\t(effects (font (size 1.27 1.27)) (hide yes))"
        f"\n{indent})"
    )


def read_symbols(files: list[Path], report: Report) -> dict[str, str]:
    symbols: dict[str, str] = {}
    for file in files:
        for block in top_level_lists(file.read_text(encoding="utf-8")):
            name = symbol_name(block)
            if name is None:
                continue
            if name in symbols:
                report.warn(f"'{name}' appears in more than one package file; keeping the one from {file.name}")
            symbols[name] = block
    return symbols


@dataclass
class MergeResult:
    added: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    missing_parents: list[str] = field(default_factory=list)


@dataclass
class SymbolLibrary:
    header: list[str]
    symbols: dict[str, str]

    @classmethod
    def load(cls, path: Path) -> SymbolLibrary:
        if not path.exists():
            return cls(list(DEFAULT_HEADER), {})
        header: list[str] = []
        symbols: dict[str, str] = {}
        for block in top_level_lists(path.read_text(encoding="utf-8")):
            name = symbol_name(block)
            if name is None:
                header.append(block)
            else:
                symbols[name] = block
        return cls(header or list(DEFAULT_HEADER), symbols)

    def render(self) -> str:
        blocks = [*self.header, *self.symbols.values()]
        return "(kicad_symbol_lib\n" + "".join(f"\t{block}\n" for block in blocks) + ")\n"

    def merge(self, incoming: dict[str, str], force: bool) -> MergeResult:
        result = MergeResult()
        for name, block in incoming.items():
            if name in self.symbols and not force:
                result.kept.append(name)
                continue
            self.symbols[name] = block
            result.added.append(name)
        for name in result.added:
            parent = parent_name(self.symbols[name])
            if parent and parent not in self.symbols and parent not in result.missing_parents:
                result.missing_parents.append(parent)
        return result

    def parents_of(self, names: list[str]) -> set[str]:
        return {parent for name in names if (parent := parent_name(self.symbols[name]))}
