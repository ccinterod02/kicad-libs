from __future__ import annotations

import re
from pathlib import Path

from kicad_lib_add.sexpr import quote

MODEL_SUFFIXES = (".step", ".stp", ".wrl")
MODEL_TOKEN = re.compile(r'(\(model\s+)(?:"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def suffix_rank(path: Path) -> int:
    return MODEL_SUFFIXES.index(path.suffix.lower())


def preferred_models(paths: list[Path]) -> dict[str, Path]:
    best: dict[str, Path] = {}
    for path in paths:
        stem = path.stem.lower()
        current = best.get(stem)
        if current is None or suffix_rank(path) < suffix_rank(current):
            best[stem] = path
    return best


def pick_model(footprint_stem: str, hint: str | None, models: dict[str, Path]) -> Path | None:
    if hint:
        hinted = models.get(Path(hint.replace("\\", "/")).stem.lower())
        if hinted:
            return hinted
    stem = footprint_stem.lower()
    if stem in models:
        return models[stem]
    for model_stem, model in models.items():
        if stem.startswith(model_stem + "_"):
            return model
    if len(models) == 1:
        return next(iter(models.values()))
    return None


def model_path(variable: str, library: str, model: Path) -> str:
    return f"${{{variable}}}/3dmodels/{library}.3dshapes/{model.name}"


def add_model_token(text: str, path: str) -> str:
    body = text.rstrip()
    end = body.rfind(")")
    if end < 0:
        raise ValueError("footprint has no closing parenthesis")
    token = (
        f"\t(model {quote(path)}\n"
        "\t\t(offset (xyz 0 0 0))\n"
        "\t\t(scale (xyz 1 1 1))\n"
        "\t\t(rotate (xyz 0 0 0))\n"
        "\t)\n"
    )
    return body[:end] + token + ")\n"


def link_model(footprint: Path, library: str, variable: str, models: dict[str, Path]) -> str | None:
    if not models:
        return None
    text = footprint.read_text(encoding="utf-8")
    linked: list[str] = []

    def relink(match: re.Match[str]) -> str:
        hint = match.group(2) if match.group(2) is not None else match.group(3)
        model = pick_model(footprint.stem, hint, models)
        if model is None:
            return match.group(0)
        linked.append(model.name)
        return match.group(1) + quote(model_path(variable, library, model))

    updated = MODEL_TOKEN.sub(relink, text)
    if not linked:
        model = pick_model(footprint.stem, None, models)
        if model is None:
            return None
        updated = add_model_token(updated, model_path(variable, library, model))
        linked.append(f"{model.name} (model token added)")
    if updated != text:
        footprint.write_text(updated, encoding="utf-8")
    return ", ".join(linked)
