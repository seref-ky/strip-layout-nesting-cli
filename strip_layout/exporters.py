"""Shared station geometry for modelspace and headless drawing."""
import csv
import json
from pathlib import Path

import ezdxf
import numpy as np

from .optimizer import MODES, oriented, rotate

LAYERS = {"STRIP_EDGE": 7, "BLANK_OUTLINE": 4, "INNER_CUTOUTS": 3,
          "PILOT_HOLES": 30, "CENTERLINES": 8, "ANNOTATIONS": 2}
BG, PANEL, GRID = "#0d1117", "#111b27", "#2a3b4f"
CYAN, ORANGE, LIGHT, MUTED = "#38bdf8", "#f97316", "#f0f6fc", "#9fb3c8"


def stations(blank, report):
    r = report["best"]
    angle, pitch = r["angle_deg"], r["pitch_mm"]
    a, origin = oriented(blank, angle)
    size = a.max(0)
    margin = report["edge_mm"] + report["outer_chord_allowance_mm"]
    start = report["bridge_mm"]/2
    parts = []
    for k in range(4):
        for i in range(r["parts_per_pitch"]):
            offset = [start+k*pitch+i*r["phase_mm"], margin]

            def place(xy):
                p = rotate(xy, angle)-origin
                return (size-p if i else p)+offset

            holes = [(place(h.xy), (place(h.circle[0]), h.circle[1]) if h.circle else None)
                     for h in blank.holes]
            parts.append((place(blank.outer.xy), holes))
    length = max(4*pitch, max(p[:, 0].max() for p, _ in parts)+start)
    # Pilots are schematic. Skip if a 4 mm pilot cannot fit with 1 mm web.
    pilots = [(pitch*(k+.5), report["edge_mm"]/2) for k in range(4)
              if report["edge_mm"] >= 6 and pitch >= 6]
    return parts, length, pilots


def write_dxf(path, report, layout):
    doc = ezdxf.new("R2010", setup=True, units=4)
    for layer, color in LAYERS.items():
        doc.layers.add(layer, color=color,
                       linetype="CENTER" if layer == "CENTERLINES" else "CONTINUOUS")
    m = doc.modelspace()
    parts, length, pilots = layout
    r, s = report["best"], report["settings"]
    w, p = r["strip_width_mm"], r["pitch_mm"]
    m.add_lwpolyline([(0, 0), (length, 0), (length, w), (0, w)], close=True,
                     dxfattribs={"layer": "STRIP_EDGE"})
    for outer, holes in parts:
        m.add_lwpolyline(outer, close=True, dxfattribs={"layer": "BLANK_OUTLINE"})
        for points, circle in holes:
            if circle:
                m.add_circle(*circle, dxfattribs={"layer": "INNER_CUTOUTS"})
            else:
                m.add_lwpolyline(points, close=True, dxfattribs={"layer": "INNER_CUTOUTS"})
    for xy in pilots:
        m.add_circle(xy, 2, dxfattribs={"layer": "PILOT_HOLES"})
    m.add_line((0, w/2), (length, w/2), dxfattribs={"layer": "CENTERLINES"})
    for k in range(5):
        m.add_line((p*k, 0), (p*k, w), dxfattribs={"layer": "CENTERLINES"})
    notes = [f"{s['material']}  t={s['thickness']:g} mm  |  {r['mode']}  |  CUT {r['cutting_tf']:.2f} tf",
             f"W={w:.3f} mm   P={p:.3f} mm   θ={r['angle_deg']:g}°   η={r['net_util_pct']:.2f}% net"]
    height = min(length/60, w/20)
    for i, line in enumerate(notes, 1):
        m.add_text(line, height=height, dxfattribs={"layer": "ANNOTATIONS"}).set_placement(
            (0, w+height*i*2))
    doc.saveas(path)


def preview(path, report, layout):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    from matplotlib.ticker import PercentFormatter

    parts, length, pilots = layout
    r, s = report["best"], report["settings"]
    w, p = r["strip_width_mm"], r["pitch_mm"]
    fig = plt.figure(figsize=(16, 9.5), dpi=100, facecolor=BG)

    def label(x, y, text, size=12, color=LIGHT, bold=False, **kwargs):
        fig.text(x, y, text, color=color, fontsize=size, va="center",
                 fontweight="bold" if bold else "normal", **kwargs)

    def block(x, y, width, height, color=PANEL):
        fig.add_artist(Rectangle((x, y), width, height, transform=fig.transFigure,
                                 facecolor=color, edgecolor=GRID, zorder=-1))

    label(.036, .94, "Progressive die strip layout", 26, bold=True)
    label(.962, .94, f"{s['material']}    /    {s['thickness']:g} mm", 15, CYAN, True, ha="right")
    block(.035, .155, .55, .70)
    block(.601, .155, .364, .70)
    label(.055, .81, "01    STRIP PLAN", 12, MUTED, True)
    label(.563, .81, "FEED   →    4 STATIONS", 11, MUTED, True, ha="right")
    label(.055, .751, r["mode"].upper(), 17, ORANGE, True)
    label(.563, .751, f"{r['parts_per_pitch']} per pitch    /    θ = {r['angle_deg']:g}°",
          14, ha="right")
    ax = fig.add_axes([.048, .335, .52, .36])
    ax.axis("off")
    ax.set_aspect("equal")
    ax.add_patch(Rectangle((0, 0), length, w, fc="#1b2b3b", ec=MUTED, lw=1.3))
    for outer, holes in parts:
        ax.fill(*outer.T, fc="#124563", ec=CYAN, lw=1.3)
        for points, _ in holes:
            ax.fill(*points.T, fc=BG, ec=CYAN, lw=1.)
    for c in pilots:
        ax.add_patch(Circle(c, 2, fc=BG, ec=ORANGE, lw=1.3))
    for k in range(1, 4):
        ax.plot([p*k]*2, [0, w], color=MUTED, ls=(0, (4, 5)), lw=.7, alpha=.65)
    unit = max(length/720, w/245)
    ax.set_xlim(-110*unit, length+18*unit)
    ax.set_ylim(-24*unit, w+72*unit)
    arrow = dict(arrowstyle="<->", color=ORANGE, lw=1.6, shrinkA=0, shrinkB=0)
    for x in [p, 2*p]:
        ax.plot([x, x], [w, w+32*unit], color=MUTED, lw=.8)
    ax.annotate("", (2*p, w+25*unit), (p, w+25*unit), arrowprops=arrow)
    ax.text(1.5*p, w+37*unit, f"P  {p:.2f} mm", ha="center", va="bottom", color=LIGHT, size=12)
    for y in [0, w]:
        ax.plot([-32*unit, 0], [y, y], color=MUTED, lw=.8)
    ax.annotate("", (-25*unit, w), (-25*unit, 0), arrowprops=arrow)
    ax.text(-40*unit, w/2, f"W  {w:.2f} mm", rotation=90, ha="right", va="center", color=LIGHT, size=12)
    block(.055, .192, .51, .118, BG)
    for x, name, value in [(.071, "MATERIAL" if len(s["material"]) <= 9 else "THICKNESS", s["material"] if len(s["material"]) <= 9 else f"{s['thickness']:g} mm"),
                           (.19, "CUT / STROKE", f"{r['cutting_tf']:.2f} tf"),
                           (.316, "STRIPPING", f"{r['stripping_kN']:.1f} kN"),
                           (.438, "SCRAP / 1,000", f"{r['scrap_kg_per_1000']:.2f} kg")]:
        label(x, .272, name, 10, MUTED, True)
        label(x, .228, value, 15, bold=True)
    label(.623, .81, "02    NET UTILIZATION", 12, MUTED, True)
    label(.623, .751, f"{r['net_util_pct']:.2f}%  at  {r['angle_deg']:g}°", 18, ORANGE, True)
    ax = fig.add_axes([.658, .312, .28, .355], facecolor=PANEL)
    ax.grid(color=GRID, lw=.8)
    ax.set_axisbelow(True)
    for mode, color, style in zip(MODES, [CYAN, ORANGE], ["-", "--"]):
        data = [v for v in report["sweep"] if v["mode"] == mode]
        ax.plot([v["angle_deg"] for v in data], [v["net_util_pct"] for v in data],
                style, marker=".", ms=5, lw=2, color=color, label=mode)
    ax.scatter(r["angle_deg"], r["net_util_pct"], color=ORANGE, s=110, edgecolors=LIGHT, zorder=5)
    ax.set_xlim(-6, 186)
    ax.margins(y=.12)
    ax.set_xticks(range(0, 181, 30))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=1))
    ax.tick_params(colors=MUTED, labelsize=10, length=0, pad=8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xlabel("Rotation angle θ (°)", color=LIGHT, labelpad=10, fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.26), frameon=False,
              ncol=2, labelcolor=LIGHT, fontsize=11)
    label(.036, .091, f"Bridge  {report['bridge_mm']:g} mm     /     Carrier edge  {report['edge_mm']:g} mm"
          + ("     /     Pilot  Ø4 mm" if pilots else ""), 12, MUTED)
    label(.963, .091, f"Gross utilization   {r['gross_util_pct']:.2f}%", 13, CYAN, True, ha="right")
    fig.savefig(path, dpi=100)
    plt.close(fig)


def export(out, blank, report):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    layout = stations(blank, report)
    report["pilot_diameter_mm"] = 4 if layout[2] else None
    write_dxf(out/"strip_layout.dxf", report, layout)
    preview(out/"strip_layout_preview.png", report, layout)
    with (out/"sweep_table.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=report["sweep"][0])
        writer.writeheader()
        writer.writerows(report["sweep"])
    (out/"strip_report.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
