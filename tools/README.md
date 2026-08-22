# kicad-lib-add

Mete un componente descargado de SnapEDA, UltraLibrarian o Samacsys en la librería `CC`,
dejándolo listo para usar: símbolo, huella y modelo 3D, con las asociaciones ya hechas.

```bash
./tools/kicad-lib-add ~/Downloads/ul_TPS4H160BQPWPRQ1.zip
```

Le das el zip tal cual, sin descomprimir. Y si acabas de bajarlo, ni eso:

```bash
./tools/kicad-lib-add
```

Coge el último paquete CAD de tu carpeta de descargas. Mira dentro de cada zip
para no confundirse con lo demás que tengas ahí.

## Qué hace

1. Descomprime el paquete, incluidos los zips anidados que mete UltraLibrarian.
2. Convierte los símbolos en formato antiguo `.lib` con `kicad-cli sym upgrade`.
3. Fusiona los símbolos en `symbols/CC.kicad_sym`, copiándolos **byte a byte**: no
   reinterpreta lo que no entiende, así que no puede degradarlo.
4. Copia las huellas a `footprints/CC.pretty/` y los modelos a `3dmodels/CC.3dshapes/`.
5. Reescribe la ruta `(model ...)` de cada huella a `${KICAD_CC_LIBS}/...`, para que el
   3D siga funcionando en cualquier máquina donde clones el repositorio.
6. Rellena la propiedad `Footprint` del símbolo con `CC:<huella>`. Si el símbolo no
   tiene esa propiedad, se la añade.
7. Valida el resultado con `kicad-cli` **antes** de tocar nada.

## Nada se escribe hasta que KiCad da el visto bueno

El trabajo se prepara aparte y se valida con `kicad-cli`, que detecta desde un paréntesis
sin cerrar hasta un `(extends ...)` cuyo padre falta. Si no valida, el repositorio queda
exactamente como estaba:

```
ERROR de validación en la librería de símbolos: Unable to load library
No he tocado nada. El repositorio queda como estaba.
```

## Cómo elige la huella cuando el paquete trae varias

Por orden, y se detiene en la primera que resuelva:

1. Lo que le digas con `--footprint <nombre>`.
2. Lo que **el propio símbolo declara** en su propiedad `Footprint`. Los proveedores la
   rellenan con el nombre desnudo, sin prefijo de librería, que es justo por lo que KiCad
   no la resuelve; aquí se aprovecha como pista y se completa con el prefijo.
3. Si el paquete trae una sola huella, esa.
4. Una huella que se llame igual que el símbolo.
5. Si nada de lo anterior decide, avisa y deja el símbolo sin asociar. No adivina.

## STEP frente a WRL

Los paquetes suelen traer `CHIP.step` y `CHIP.wrl`. Se copian los dos, pero la huella
apunta al **`.step`**: es el que lleva geometría sólida y el que se usa al exportar a
mecánica. El `.wrl` solo sirve para que el visor 3D pinte algo.

## Opciones

| Opción | Para qué |
|---|---|
| `--lib NOMBRE` | librería destino (por defecto `CC`) |
| `--footprint NOMBRE` | elegir huella del paquete cuando trae varias |
| `--use-footprint` | usar la huella que KiCad ya trae para este encapsulado |
| `--use-footprint LIB:NOMBRE` | usar una huella concreta, la que tú digas |
| `--keep-package-footprints` | copiar además las del proveedor |
| `--force` | sustituir símbolos que ya existan |
| `--dry-run` | enseñar qué haría, sin escribir |
| `--repo RUTA` | otra raíz de librerías (por defecto, la carpeta que contiene a `tools/`) |
| `--env-var NOMBRE` | variable de KiCad para las rutas 3D (por defecto `KICAD_CC_LIBS`) |
| `--no-validate` | saltarse la comprobación con `kicad-cli` |

## Después de importar

```bash
git diff --stat
```

El repositorio es la red de seguridad: si algo no te convence, `git checkout` y a empezar
de nuevo. Revisa siempre el pinout contra la hoja de datos antes de fiarte de un símbolo
descargado.

## Pruebas

```bash
./tests/run_tests.sh
```

Genera sus propios paquetes de prueba y trabaja en un directorio temporal: nunca escribe
en las librerías del repositorio. Cada caso reproduce algo que los paquetes reales traen
de verdad.

## Requisitos

Python 3.9 o superior y `kicad-cli` en el `PATH`. Nada más: sin dependencias externas.
