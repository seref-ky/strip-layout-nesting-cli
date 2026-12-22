"""Build the three portable DXF fixtures from dimensions in mm."""
from pathlib import Path

import ezdxf

ROOT = Path(__file__).resolve().parent / "input"


def drawing():
    doc = ezdxf.new("R2010", units=4)
    doc.layers.add("OUTER")
    doc.layers.add("CUTOUTS")
    return doc, doc.modelspace()


def bracket():
    doc, m = drawing()
    # 150 x 104, 30 mm upright and 48 mm foot, opposing bend reliefs.
    xy = [(0, 0), (150, 0), (150, 48), (33, 48), (33, 43), (29, 43),
          (29, 48), (30, 48), (30, 104), (0, 104), (0, 48),
          (5, 48), (5, 44), (0, 44)]
    m.add_lwpolyline(xy, close=True, dxfattribs={"layer": "OUTER"})
    for c in [(15, 86), (55, 23), (128, 23)]:
        m.add_circle(c, 6.5, dxfattribs={"layer": "CUTOUTS"})
    doc.saveas(ROOT/"l_bracket_blank.dxf")


def sb180():
    doc, m = drawing()
    a, w = 34.78584, 249.57168
    y = 94.78584
    half = [(a, 0), (a, y+6), (a+6, y+6), (a+6, y+10), (31, y+10),
            (31, y), (0, y), (0, y+110), (10, y+120)]
    pts = half + [(w-x, z) for x, z in reversed(half)]
    for p, q in zip(pts, pts[1:] + pts[:1]):
        m.add_line(p, q, dxfattribs={"layer": "OUTER"})
    attr = {"layer": "CUTOUTS"}
    for x in [a+25, w-a-25]:
        for z in [20, 70]:
            m.add_circle((x, z), 5.5, dxfattribs=attr)
    for x in [a+35, w-a-35]:
        m.add_circle((x, y+75), 4.5, dxfattribs=attr)
    for z in [y+65, y+85]:
        m.add_line((w/2-25, z), (w/2+25, z), dxfattribs=attr)
    m.add_arc((w/2-25, y+75), 10, 90, 270, dxfattribs=attr)
    m.add_arc((w/2+25, y+75), 10, 270, 90, dxfattribs=attr)
    doc.saveas(ROOT/"sb180_blank.dxf")


def bad():
    doc, m = drawing()
    m.add_lwpolyline([(0, 0), (60, 0), (60, 30), (0, 30), (0, .5)],
                     dxfattribs={"layer": "OUTER"})
    doc.saveas(ROOT/"bad_open_contour.dxf")


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    bracket()
    sb180()
    bad()
