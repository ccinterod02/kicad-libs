# JLCPCB 4L 1oz

Placa de cuatro capas en JLCPCB con el stackup **JLC04161H-7628**: 1,6 mm, 1oz en las
capas exteriores y 0,5oz en las interiores.

Deriva de [sivakov512/kicad-templates](https://github.com/sivakov512/kicad-templates),
MIT — ver [NOTICE](./NOTICE). De ahí vienen el stackup y las reglas de fabricación;
las netclases, los anchos de trabajo, los pares diferenciales y las librerías son propios.

## Stackup

| Capa | Material | Espesor |
|---|---|---|
| L1 | Cu 1oz | 0,035 mm |
| | prepreg 7628 (FR4, Er 4,5) | 0,2104 mm |
| L2 | Cu 0,5oz | 0,0152 mm |
| | core (FR4, Er 4,5) | 1,065 mm |
| L3 | Cu 0,5oz | 0,0152 mm |
| | prepreg 7628 (FR4, Er 4,5) | 0,2104 mm |
| L4 | Cu 1oz | 0,035 mm |

Al pedir la placa hay que indicar este código de stackup, o JLCPCB elige el suyo y las
impedancias dejan de valer.

## Reglas de diseño

Al mínimo real del proceso de 4 capas. **No es el ancho con el que se rutea**: es el techo
al que se puede llegar cuando no cabe otra cosa.

| Parámetro | Valor |
|---|---|
| Pista mínima | 0,09 mm |
| Aislamiento mínimo | 0,09 mm |
| Anillo de vía mínimo | 0,05 mm |
| Diámetro de vía mínimo | 0,4 mm |
| Agujero pasante mínimo | 0,3 mm |
| Agujero a agujero | 0,2 mm |
| Cobre a borde | 0,2 mm |
| Máscara a cobre | 0,05 mm |
| Serigrafía: altura / trazo | 1,0 mm / 0,15 mm |

## Netclases

| Netclase | Pista | Aislamiento | Vía | Par diferencial |
|---|---|---|---|---|
| `Default` | 0,20 mm | 0,20 mm | 0,60 / 0,30 | — |
| `Power` | 0,50 mm | 0,20 mm | 0,80 / 0,40 | — |
| `USB` | 0,25 mm | 0,20 mm | 0,60 / 0,30 | 0,25 / 0,15 → ~90 Ω |
| `Diff100` | 0,20 mm | 0,20 mm | 0,60 / 0,30 | 0,20 / 0,15 → ~100 Ω |

`Default` va a 0,20 mm a propósito, no al mínimo del fabricante. Rutear toda una placa al
límite del proceso no aporta nada y te deja sin margen frente al sub-etching.

Las impedancias están calculadas para microstrip en capa exterior sobre el plano de L2
(h = 0,2104 mm, Er = 4,5) con fórmulas clásicas, ±10 %. Sirven para que las pistas nazcan
con la geometría adecuada. Si el diseño necesita impedancia controlada de verdad, hay que
pedírsela a JLCPCB y usar su calculadora, que conoce los Dk reales de sus materiales.

## Anchos y vías a mano

Para cambiarlos mientras se rutea con la tecla `W` (pistas) y `'` (vías):

- Pistas: 0,15 · 0,20 · 0,25 · 0,40 · 0,80 · 1,50 mm
- Vías: 0,60/0,30 · 0,80/0,40 · 0,45/0,25 mm
- Pares diferenciales: 0,25/0,15 (90 Ω) · 0,20/0,15 (100 Ω)

## Librerías

| Librería | Dónde vive | Para qué |
|---|---|---|
| `CC` | `${KICAD_CC_LIBS}` | la librería compartida de este repositorio |
| `Local` | `${KIPRJMOD}/libs` | lo específico de esta placa, que no merece entrar en `CC` |

`CC` necesita que la variable `KICAD_CC_LIBS` esté definida en *Preferencias → Configurar
rutas*, apuntando a la raíz de este repositorio.

## Ensamblaje

El campo **`LCSC PN`** viene declarado como plantilla de campo del proyecto y como columna
del BOM. Rellénalo en cada componente que vayas a mandar montar: sin él no hay fichero de
posicionamiento válido para JLCPCB.

## Cómo se usa

*Archivo → Nuevo proyecto desde plantilla*, y navegar hasta `templates/` de este
repositorio.
