# kicad-libs

The `CC` KiCad library, and `kicad-lib-add`, a command that imports vendor part packages (UltraLibrarian, SnapEDA, LCSC) into it.

## Use the library

1. Clone this repository.
2. In KiCad, set the path variable `KICAD_CC_LIBS` to the clone (Preferences > Configure Paths).
3. Add `${KICAD_CC_LIBS}/symbols/CC.kicad_sym` and `${KICAD_CC_LIBS}/footprints/CC.pretty` to the symbol and footprint library tables.

## Import a part

Requires Python 3.9+ and `kicad-cli` on the PATH.

```
pipx install git+https://github.com/ccinterod02/kicad-libs
kicad-lib-add part.zip
```

The symbol, footprint and 3D model are copied and linked to each other. If validation or writing fails, the library is left as it was. `kicad-lib-add --help` lists every option.
