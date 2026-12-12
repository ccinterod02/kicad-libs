# kicad-libs

The `CC` KiCad library, and kicad-lib-add, the command that imports vendor part packages into it.

Vendors such as UltraLibrarian, SnapEDA or LCSC ship a part as a zip with a symbol, a footprint and a 3D model. kicad-lib-add puts each one in its place, links the symbol to its footprint and the footprint to its 3D model, checks the result with kicad-cli, and leaves the library untouched if anything fails.

## Install

```
pipx install git+https://github.com/ccinterod02/kicad-libs
```

It needs Python 3.9 or later and KiCad, with `kicad-cli` on the PATH.

## Library layout

```
<root>/symbols/CC.kicad_sym
<root>/footprints/CC.pretty/
<root>/3dmodels/CC.3dshapes/
```

This repository has that layout, so a clone of it is a valid `<root>`. Define the path variable `KICAD_CC_LIBS` in KiCad (Preferences > Configure Paths) pointing at `<root>`. kicad-lib-add reads the library root from there, and writes 3D model paths as `${KICAD_CC_LIBS}/3dmodels/CC.3dshapes/...`, so they resolve on any machine. The library name and the variable can be changed with `--lib` and `--env-var`.

## Usage

Import a package:

```
kicad-lib-add part.zip
```

Import the latest part package from your downloads folder:

```
kicad-lib-add
```

Preview the changes without writing anything:

```
kicad-lib-add part.zip --dry-run
```

Choose the footprint when the package has several:

```
kicad-lib-add part.zip --footprint NAME
```

Use the footprint KiCad already ships for the package instead of the vendor's, or a specific one:

```
kicad-lib-add part.zip --use-footprint
kicad-lib-add part.zip --use-footprint Package_SO:SOIC-8_3.9x4.9mm_P1.27mm
```

Existing symbols, footprints and 3D models are never replaced unless `--force` is given. Run `kicad-lib-add --help` for every option.

## Tests

```
PYTHONPATH=src python3 -m unittest discover -s tests
```
