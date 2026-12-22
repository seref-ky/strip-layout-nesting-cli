# Progressive Die Strip Layout & Material Utilization Optimizer

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab)
![License MIT](https://img.shields.io/badge/license-MIT-38bdf8)
![Tests](https://img.shields.io/badge/pytest-39%20passed-238636)
![Net yield](https://img.shields.io/badge/L%20bracket%20net%20yield-75.70%25-f97316)

Plan a repeating strip from one flat blank. Compare a single row with a pair of parts rotated 180° relative to each other. Inspect the winning four-station layout in DXF and check every tested angle in CSV or JSON.

On the 3 mm L bracket, the flipped pair reduced estimated scrap by **34.77%** at the expense of twice the cutting force per stroke. On the 4 mm SB-180, both modes achieved the same yield. The tool selects the single row on an exact tie.

![Four stations and utilization sweep for the L bracket](examples/output/l_bracket/strip_layout_preview.png)

## Run

Use Python 3.12 from the repository root. The MIT code can be used commercially. NumPy, ezdxf and Matplotlib are open-source dependencies with their own licenses. No CAD application, GUI, proprietary solver or geometry service is required.

```sh
python -m pip install .
python -m strip_layout optimize examples/input/l_bracket_blank.dxf --thickness 3 --material S235JR --out-dir out/bracket
python -m strip_layout optimize examples/input/sb180_blank.dxf --thickness 4 --out-dir out/sb180
strip-layout optimize --help
```

Alternatively, install `requirements.txt` and run the module directly. Each run should use a separate output folder. A successful run exits with **0** and writes four files.

| Output | Contents |
| --- | --- |
| `strip_layout.dxf` | Four complete stations, dimensions in mm, annotation and carrier pilots |
| `strip_layout_preview.png` | 1600 × 950 plan and net utilization curves |
| `strip_report.json` | Input metrics, settings, optimum for each mode, overall winner and sweep |
| `sweep_table.csv` | One row per angle and mode, including forces, phase and scrap |

The DXF layers are `STRIP_EDGE`, `BLANK_OUTLINE`, `INNER_CUTOUTS`, `PILOT_HOLES`, `CENTERLINES` and `ANNOTATIONS`. The drawing shows complete parts even when they extend past a pitch boundary. Utilization uses the repeating cell, excluding any extra strip length at the drawing ends.

## Verified examples

Both runs used a 5° step, S235JR label, 7.85 g/cm³ density, 320 MPa shear strength and 7 mm carrier margins. Cutting force is in metric tonnes-force per stroke. The paired pitch advances **two** finished blanks.

| Blank | Mode | θ | W mm | P mm | Net % | Gross % | Scrap kg / 1,000 | Cut tf |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [L bracket](examples/output/l_bracket/strip_report.json) | single-row | 125° | 196.525 | 64.091 | 67.02 | 70.18 | 97.82 | 63.88 |
| L bracket | paired-180 | 0° | 118.000 | 189.000 | 75.70 | 79.28 | 63.80 | 127.75 |
| [SB-180](examples/output/sb180/strip_report.json) | single-row | 90° | 263.572 | 220.786 | 77.27 | 80.40 | 415.36 | 174.72 |
| SB-180 | paired-180 | 90° | 263.572 | 441.572 | 77.27 | 80.40 | 415.36 | 349.44 |

[SB-180 drawing and sweep](examples/output/sb180/strip_layout_preview.png) · [L bracket DXF](examples/output/l_bracket/strip_layout.dxf) · [SB-180 DXF](examples/output/sb180/strip_layout.dxf)

## Input contract

- Supply clean XY modelspace geometry in millimetres. Unitless DXF coordinates are interpreted as mm. Use one outer contour and optional non-touching interior cutouts. Remove dimensions, construction geometry, bend lines, blocks and duplicate cuts.
- Supported DXF entities include LINE, ARC, CIRCLE and LWPOLYLINE with straight or bulged segments. Endpoints may be reversed and unordered. The join tolerance is 0.01 mm. Keep distinct endpoints farther apart than the tolerance.
- JSON uses explicit closure. Repeat the first XY coordinate at the end of every ring.

```json
{
  "outer": [[0,0],[60,0],[60,30],[0,30],[0,0]],
  "holes": [[[10,10],[20,10],[20,15],[10,15],[10,10]]]
}
```

An open loop, self-intersection, degenerate ring, invalid cutout or nonpositive numeric setting returns **2**. Geometry and numeric validation errors write a diagnostic `strip_report.json` when the output directory is writable. Other files from earlier runs may remain. The negative fixture has a 0.5 mm gap.

```sh
python -m strip_layout optimize examples/input/bad_open_contour.dxf --thickness 3 --out-dir out/bad
```

[Expected diagnostic](examples/output/bad_open_contour/strip_report.json)

## Method and assumptions

At each sampled angle in `[0°, 180°)`, align the bottom of each rotated bounding box to the same carrier margin. The second part in a pair is turned by another 180°. Its longitudinal offset (phase) is free. No transverse offsets are searched.

1. For each pair of straight edges, compute the parallelogram of point differences. Expand it by a disc of radius equal to the bridge and intersect with the feed axis. The union of these open intervals gives all forbidden horizontal translations. Holes contribute to mass and force only. Other blanks cannot nest inside them.
2. Exclude pitches for which **any** repeated neighbor enters a forbidden interval. A feasible phase can slide to the right endpoint of a forbidden interval modulo the pitch. Test each such anchor with both positive and negative repeats. An area bound limits the number of neighbors. This handles disconnected collision intervals on concave parts.
3. Select the minimum feasible pitch for each mode, then the highest net utilization on the angle grid. The polygon calculation uses floating-point geometry. The result is conditional on the tested angles and aligned lanes.

Curves use analytical circular-segment corrections for area and perimeter. Topology checks and layout use chords with maximum sagitta 0.002 mm. Curved outer boundaries reserve an extra 0.002 mm per side and 0.004 mm between blanks. Allow for input snapping at joined endpoints. Circles in cutouts are preserved in the DXF. Other curved outlines are exported as chords.

| Quantity | Calculation |
| --- | --- |
| Bridge b | max(1.5 t, `--min-bridge`), default minimum 2 mm |
| Edge e | max(1.25 t, `--min-edge`), default minimum 7 mm |
| Strip width W | Rotated height + 2 e + any curve allowance |
| Pitch P | Feed distance between repeats of the same station |
| Gross / net | 100 n A_outer / (W P) and 100 n (A_outer − A_holes) / (W P) |
| Scrap kg per 1,000 | (W P / n − A_net) t ρ / 1,000 |
| Cutting force kN | n × total cut perimeter × t × τ / 1,000 |
| Stripping estimate | 8% of cutting force, reported separately |
| Metric tonnes-force | kN / 9.80665 |

The part count n is 1 or 2. Supply thickness t in mm. Set `--angle-step` in degrees (default 5), `--density` in g/cm³ (default 7.85) and `--shear` in MPa (default 320). The `--material` label does not change these inputs. Confirm properties for the actual stock.

This is a **2D nesting and preliminary blanking-force estimate**. Force assumes all part contours cut together and excludes pilot punching, forming loads and press dynamics. The optional cut-plus-strip sum is a reference value. Ø4 mm pilots are schematic and omitted if edge margin or pitch is below 6 mm. No process sequence, grain direction, carrier strength, coil availability, lead-in waste, die clearance, springback or forming FEA is modeled. Review tooling, feed and press requirements before production.

## Reproduce and test

```sh
python -m pip install ".[test]"
python examples/generate.py
python -m pytest -q
```

The generator rebuilds both industrial blanks and the negative control from local dimensions. Tests independently check crossings and closest distances for periodic neighbors across both example sweeps, plus analytical metrics, CLI diagnostics, DXF layers and PNG dimensions.

[MIT license](LICENSE)
