#!/usr/bin/env bash
# Banco de regresión de tools/kicad-lib-add.
#
# Cada caso reproduce algo que los paquetes reales traen de verdad. Los
# paquetes de prueba se generan aquí mismo, así que no hay binarios en el
# repositorio, y todo ocurre en un directorio temporal: este script NUNCA
# escribe en las librerías del repositorio.
#
#   ./tests/run_tests.sh
#
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
TOOL="${TOOL:-$REPO/tools/kicad-lib-add}"

SANDBOX="$(mktemp -d)"
trap 'rm -rf "$SANDBOX"' EXIT
PKG="$SANDBOX/paquetes"
LIBDIR="$SANDBOX/lib"
mkdir -p "$PKG"

PASS=0; FAIL=0

reset_lib() {
  rm -rf "$LIBDIR"
  mkdir -p "$LIBDIR"/{symbols,footprints,3dmodels}
  printf '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n)\n' \
    > "$LIBDIR/symbols/CC.kicad_sym"
}

check() { # nombre, esperado, obtenido
  if [ "$2" = "$3" ]; then
    printf '  \033[32mPASA\033[0m  %s\n' "$1"; PASS=$((PASS+1))
  else
    printf '  \033[31mFALLA\033[0m %s\n        esperado: %s\n        obtenido: %s\n' "$1" "$2" "$3"
    FAIL=$((FAIL+1))
  fi
}

run() { python3 "$TOOL" "$@" --repo "$LIBDIR" --lib CC 2>&1; }

prop() { # fichero, símbolo, propiedad  -> valor, o SIN si no existe
  python3 - "$1" "$2" "$3" <<'PY'
import re, sys
t = open(sys.argv[1]).read()
i = t.find(f'(symbol "{sys.argv[2]}"')
if i < 0:
    print("NO-EXISTE"); raise SystemExit
m = re.search(rf'\(property "{sys.argv[3]}" "([^"]*)"', t[i:i+2000])
print(m.group(1) if m else "SIN")
PY
}

count_files() { # patrón glob
  set -- $1
  [ -e "$1" ] && echo $# || echo 0
}

# ---------------------------------------------------------------- fixtures ---

mk_symbol() { # ruta, nombre, [footprint declarado]
  local out="$1" name="$2" fp="${3-}"
  {
    printf '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "9.0")\n'
    printf '\t(symbol "%s"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n' "$name"
    printf '\t\t(property "Reference" "U" (at 0 2.54 0) (effects (font (size 1.27 1.27))))\n'
    printf '\t\t(property "Value" "%s" (at 0 0 0) (effects (font (size 1.27 1.27))))\n' "$name"
    if [ -n "$fp" ]; then
      printf '\t\t(property "Footprint" "%s" (at 0 -2.54 0) (effects (font (size 1.27 1.27)) (hide yes)))\n' "$fp"
    fi
    printf '\t\t(symbol "%s_1_1"\n' "$name"
    printf '\t\t\t(pin power_in line (at -7.62 2.54 0) (length 2.54) (name "VS" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))\n'
    printf '\t\t)\n\t)\n)\n'
  } > "$out"
}

mk_footprint() { # ruta, nombre, [ruta 3D del proveedor]
  local out="$1" name="$2" model="${3-}"
  {
    printf '(footprint "%s"\n\t(version 20240108)\n\t(generator "pcbnew")\n\t(layer "F.Cu")\n' "$name"
    printf '\t(pad "1" smd rect (at -1 0) (size 1 0.5) (layers "F.Cu" "F.Paste" "F.Mask"))\n'
    [ -n "$model" ] && printf '\t(model "%s"\n\t\t(offset (xyz 0 0 0))\n\t\t(scale (xyz 1 1 1))\n\t\t(rotate (xyz 0 0 0))\n\t)\n' "$model"
    printf ')\n'
  } > "$out"
}

zip_pkg() { # nombre del zip, directorio origen
  (cd "$2" && zip -qr "$PKG/$1" .)
}

echo "generando paquetes de prueba..."

# 1: símbolo + footprint + .step y .wrl con el mismo nombre base
d="$SANDBOX/src/basico/KiCad"; mkdir -p "$d" "$SANDBOX/src/basico/3D"
mk_symbol "$d/TPSTEST.kicad_sym" TPSTEST
mk_footprint "$d/TPSTEST.kicad_mod" TPSTEST 'C:\Users\ultralib\3D\SOT-23.stp'
echo "ISO-10303-21; dummy" > "$SANDBOX/src/basico/3D/TPSTEST.step"
echo "#VRML V2.0 utf8 dummy" > "$SANDBOX/src/basico/3D/TPSTEST.wrl"
zip_pkg basico.zip "$SANDBOX/src/basico"

# 2: símbolo SIN la propiedad Footprint
d="$SANDBOX/src/sinfp/KiCad"; mkdir -p "$d"
mk_symbol "$d/SINFP.kicad_sym" SINFP
mk_footprint "$d/SINFP.kicad_mod" SINFP
zip_pkg sinfp.zip "$SANDBOX/src/sinfp"

# 3: un símbolo y DOS footprints, sin pista de cuál toca
d="$SANDBOX/src/dosfp/KiCad"; mkdir -p "$d"
mk_symbol "$d/DOSFP.kicad_sym" DOSFP
mk_footprint "$d/DOSFP_A.kicad_mod" DOSFP_A
mk_footprint "$d/DOSFP_B.kicad_mod" DOSFP_B
zip_pkg dosfp.zip "$SANDBOX/src/dosfp"

# 4: dos footprints, pero el símbolo declara cuál quiere (como UltraLibrarian)
d="$SANDBOX/src/declara/KiCad"; mkdir -p "$d"
mk_symbol "$d/DECLARA.kicad_sym" DECLARA DECL_B
mk_footprint "$d/DECL_A.kicad_mod" DECL_A
mk_footprint "$d/DECL_B.kicad_mod" DECL_B
zip_pkg declara.zip "$SANDBOX/src/declara"

# 5: símbolo derivado que hereda de otro del mismo paquete
d="$SANDBOX/src/familia/KiCad"; mkdir -p "$d"
python3 - "$d/FAMILIA.kicad_sym" <<'PY'
import sys
base = '''(kicad_symbol_lib
\t(version 20241209)
\t(generator "kicad_symbol_editor")
\t(generator_version "9.0")
\t(symbol "BASE_GEN"
\t\t(property "Reference" "U" (at 0 2.54 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "BASE_GEN" (at 0 0 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "" (at 0 -2.54 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(symbol "BASE_GEN_1_1"
\t\t\t(pin power_in line (at -7.62 0 0) (length 2.54) (name "VS" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
\t\t)
\t)
\t(symbol "HIJO_VARIANTE"
\t\t(extends "BASE_GEN")
\t\t(property "Value" "HIJO_VARIANTE" (at 0 0 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "" (at 0 -2.54 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t)
)
'''
open(sys.argv[1], "w").write(base)
PY
mk_footprint "$d/HIJO_VARIANTE.kicad_mod" HIJO_VARIANTE
zip_pkg familia.zip "$SANDBOX/src/familia"

# 6: como los paquetes de UltraLibrarian de verdad: tres huellas con sufijo de
#    densidad IPC, ninguna con token (model ...), y un único modelo 3D suelto
d="$SANDBOX/src/densidades/KiCad"; mkdir -p "$d" "$SANDBOX/src/densidades/3D"
mk_symbol "$d/PWPTEST.kicad_sym" PWPTEST PWPTEST_N
for suf in L M N; do mk_footprint "$d/PWPTEST_$suf.kicad_mod" "PWPTEST_$suf"; done
echo "ISO-10303-21; dummy" > "$SANDBOX/src/densidades/3D/PWPTEST.stp"
zip_pkg densidades.zip "$SANDBOX/src/densidades"

# 7: símbolo huérfano, hereda de un padre que no viene en el paquete
d="$SANDBOX/src/roto/KiCad"; mkdir -p "$d"
cat > "$d/HUERFANO.kicad_sym" <<'EOF'
(kicad_symbol_lib
	(version 20251024)
	(generator "x")
	(generator_version "10.0")
	(symbol "HUERFANO"
		(extends "PADRE_INEXISTENTE")
		(property "Reference" "U" (at 0 0 0) (effects (font (size 1.27 1.27))))
	)
)
EOF
zip_pkg roto.zip "$SANDBOX/src/roto"

echo

# ------------------------------------------------------------------ casos ---

echo "════ 1. step frente a wrl: debe referenciar el .step ════"
reset_lib; run "$PKG/basico.zip" >/dev/null
check "el footprint apunta al .step" "3dshapes/TPSTEST.step" \
  "$(grep -o '3dshapes/[^"]*' "$LIBDIR/footprints/CC.pretty/TPSTEST.kicad_mod" | head -1)"
check "el .wrl también se copia" "sí" \
  "$([ -f "$LIBDIR/3dmodels/CC.3dshapes/TPSTEST.wrl" ] && echo sí || echo no)"
check "la ruta usa la variable de entorno" "sí" \
  "$(grep -q 'KICAD_CC_LIBS' "$LIBDIR/footprints/CC.pretty/TPSTEST.kicad_mod" && echo sí || echo no)"

echo
echo "════ 2. símbolo sin propiedad Footprint: debe insertarla ════"
reset_lib; out=$(run "$PKG/sinfp.zip")
check "la propiedad queda escrita" "CC:SINFP" "$(prop "$LIBDIR/symbols/CC.kicad_sym" SINFP Footprint)"
check "el log no miente y dice que la insertó" "sí" \
  "$(echo "$out" | grep -q 'Footprint insertada' && echo sí || echo no)"

echo
echo "════ 3. varios footprints sin pista: avisa y no adivina ════"
reset_lib; out=$(run "$PKG/dosfp.zip")
check "avisa de la ambigüedad" "sí" "$(echo "$out" | grep -qi 'AVISO.*footprints' && echo sí || echo no)"
check "dice cómo resolverlo" "sí" "$(echo "$out" | grep -q '\-\-footprint' && echo sí || echo no)"
# el símbolo de este paquete no trae la propiedad, y como no hay footprint que
# asignar el script hace bien en no inventársela: SIN es el resultado correcto
check "no inventa la asociación" "SIN" "$(prop "$LIBDIR/symbols/CC.kicad_sym" DOSFP Footprint)"

echo
echo "════ 3b. ...y con --footprint asocia el indicado ════"
reset_lib; run "$PKG/dosfp.zip" --footprint DOSFP_B >/dev/null
check "asocia el que se le dice" "CC:DOSFP_B" "$(prop "$LIBDIR/symbols/CC.kicad_sym" DOSFP Footprint)"

echo
echo "════ 4. varios footprints, pero el símbolo declara cuál quiere ════"
reset_lib; out=$(run "$PKG/declara.zip")
check "respeta lo que declara el símbolo" "CC:DECL_B" "$(prop "$LIBDIR/symbols/CC.kicad_sym" DECLARA Footprint)"
check "no pide --footprint sin necesidad" "no" \
  "$(echo "$out" | grep -qi 'AVISO.*footprints' && echo sí || echo no)"

echo
echo "════ 4b. huellas sin token (model ...): hay que añadírselo ════"
reset_lib; out=$(run "$PKG/densidades.zip")
for suf in L M N; do
  check "PWPTEST_$suf queda enlazada al modelo 3D" "sí" \
    "$(grep -q '3dshapes/PWPTEST.stp' "$LIBDIR/footprints/CC.pretty/PWPTEST_$suf.kicad_mod" && echo sí || echo no)"
done
check "el modelo 3D se copia" "sí" \
  "$([ -f "$LIBDIR/3dmodels/CC.3dshapes/PWPTEST.stp" ] && echo sí || echo no)"
check "no queda ningún aviso de modelo sin enlazar" "no" \
  "$(echo "$out" | grep -qi 'no supe qué modelo' && echo sí || echo no)"
check "las huellas con token añadido siguen siendo válidas" "0" \
  "$(kicad-cli fp upgrade "$LIBDIR/footprints/CC.pretty" -o "$SANDBOX/chk4b.pretty" >/dev/null 2>&1; echo $?)"

echo
echo "════ 5. tokens desconocidos del encabezado: deben sobrevivir ════"
reset_lib
python3 - "$LIBDIR/symbols/CC.kicad_sym" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text()
p.write_text(t.replace('(generator_version "10.0")',
                       '(generator_version "10.0")\n\t(some_future_token "no lo pierdas")'))
PY
run "$PKG/basico.zip" >/dev/null
check "el token del encabezado sigue ahí" "sí" \
  "$(grep -q 'some_future_token' "$LIBDIR/symbols/CC.kicad_sym" && echo sí || echo no)"

echo
echo "════ 6. herencia: arrastra el padre y no le da footprint ════"
reset_lib; run "$PKG/familia.zip" >/dev/null
check "arrastra el símbolo padre" "sí" \
  "$(grep -q '(symbol "BASE_GEN"' "$LIBDIR/symbols/CC.kicad_sym" && echo sí || echo no)"
check "el padre genérico NO recibe footprint" "" "$(prop "$LIBDIR/symbols/CC.kicad_sym" BASE_GEN Footprint)"
check "el hijo SÍ recibe footprint" "CC:HIJO_VARIANTE" \
  "$(prop "$LIBDIR/symbols/CC.kicad_sym" HIJO_VARIANTE Footprint)"

echo
echo "════ 7. si el resultado no valida, no toca nada ════"
reset_lib; run "$PKG/basico.zip" >/dev/null
before=$(md5sum "$LIBDIR/symbols/CC.kicad_sym" | awk '{print $1}')
out=$(run "$PKG/roto.zip"); rc=$?
after=$(md5sum "$LIBDIR/symbols/CC.kicad_sym" | awk '{print $1}')
check "aborta con código de error" "2" "$rc"
check "la librería queda intacta" "$before" "$after"
check "lo dice claramente" "sí" "$(echo "$out" | grep -qi 'no he tocado nada' && echo sí || echo no)"

echo
echo "════ 8. reimportar el mismo paquete no duplica ni cambia nada ════"
reset_lib; run "$PKG/basico.zip" >/dev/null
first=$(md5sum "$LIBDIR/symbols/CC.kicad_sym" | awk '{print $1}')
out=$(run "$PKG/basico.zip")
check "no duplica el símbolo" "1" "$(grep -c '(symbol "TPSTEST"' "$LIBDIR/symbols/CC.kicad_sym")"
check "la librería no cambia" "$first" "$(md5sum "$LIBDIR/symbols/CC.kicad_sym" | awk '{print $1}')"
check "avisa de que ya existía" "sí" "$(echo "$out" | grep -q 'ya existía' && echo sí || echo no)"

echo
echo "════ 8b. pedir huella a mano sobre un símbolo que YA existe: reasocia ════"
reset_lib; run "$PKG/basico.zip" >/dev/null
check "primera importación asocia la del paquete" "CC:TPSTEST" \
  "$(prop "$LIBDIR/symbols/CC.kicad_sym" TPSTEST Footprint)"
out=$(run "$PKG/basico.zip" --use-footprint "Otra_Lib:UNA_HUELLA_EXTERNA")
check "la segunda pasada reasocia aunque el símbolo ya estuviera" \
  "Otra_Lib:UNA_HUELLA_EXTERNA" "$(prop "$LIBDIR/symbols/CC.kicad_sym" TPSTEST Footprint)"
check "y lo dice en el log" "sí" "$(echo "$out" | grep -q 'reasocio la huella' && echo sí || echo no)"

echo
echo "════ 9. escritura atómica entre sistemas de ficheros distintos ════"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then
  T=$(mktemp -d -p /dev/shm); mkdir -p "$T"/{symbols,footprints,3dmodels}
  printf '(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "x")\n\t(generator_version "10.0")\n)\n' > "$T/symbols/CC.kicad_sym"
  TMPDIR=/tmp python3 "$TOOL" "$PKG/basico.zip" --repo "$T" --lib CC >/dev/null 2>&1
  check "el símbolo llega a un destino en otro filesystem" "sí" \
    "$(grep -q '(symbol "TPSTEST"' "$T/symbols/CC.kicad_sym" && echo sí || echo no)"
  check "no deja temporales huérfanos" "0" "$(count_files "$T/symbols/*.tmp")"
  rm -rf "$T"
else
  echo "  (omitido: no hay /dev/shm escribible)"
fi

echo
echo "════ 10. la librería final la acepta KiCad ════"
reset_lib
run "$PKG/basico.zip"  >/dev/null
run "$PKG/familia.zip" >/dev/null
run "$PKG/sinfp.zip"   >/dev/null
kicad-cli sym upgrade "$LIBDIR/symbols/CC.kicad_sym" -o "$SANDBOX/check.kicad_sym" >/dev/null 2>&1
check "kicad-cli carga la librería tras 3 importaciones" "0" "$?"
kicad-cli fp upgrade "$LIBDIR/footprints/CC.pretty" -o "$SANDBOX/check.pretty" >/dev/null 2>&1
check "kicad-cli carga las huellas" "0" "$?"

echo
echo "════ 11. paquete real de UltraLibrarian (si está disponible) ════"
REAL="$HOME/Downloads/ul_MPQ6610GS-AEC1-P.zip"
if [ -f "$REAL" ]; then
  reset_lib; out=$(run "$REAL")
  check "extrae el símbolo del fichero con nombre de timestamp" "sí" \
    "$(grep -q '(symbol "MPQ6610GS-AEC1-P"' "$LIBDIR/symbols/CC.kicad_sym" && echo sí || echo no)"
  check "elige el footprint que el símbolo declara" "CC:SOIC-8_MPQ6610_MNP" \
    "$(prop "$LIBDIR/symbols/CC.kicad_sym" MPQ6610GS-AEC1-P Footprint)"
  check "copia las tres variantes de huella" "3" "$(count_files "$LIBDIR/footprints/CC.pretty/*.kicad_mod")"
else
  echo "  (omitido: no está $REAL)"
fi

echo
printf '════ %d pasan, %d fallan ════\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
