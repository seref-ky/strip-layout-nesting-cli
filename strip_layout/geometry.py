"""Read a single blank. Curved segments retain analytical integral corrections."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

import ezdxf
import numpy as np

JOIN = 0.01
SAG = 0.002
EPS = 1e-9


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def inside(point, ring):
    x, y = point
    a, b = ring, np.roll(ring, -1, axis=0)
    mask = (a[:, 1] > y) != (b[:, 1] > y)
    a, b = a[mask], b[mask]
    hits = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return bool(np.count_nonzero(hits > x) % 2)


def intersects(a, b):
    """Include touching and collinear segments, excluding adjacent edges of one ring."""
    same = a is b
    end = np.roll(b, -1, axis=0)
    lo, hi = np.minimum(b, end), np.maximum(b, end)
    for i, (p, q) in enumerate(zip(a, np.roll(a, -1, axis=0))):
        possible = ((hi >= np.minimum(p, q) - EPS) & (lo <= np.maximum(p, q) + EPS)).all(1)
        if same:
            possible[:i+2] = False
            if i == 0:
                possible[-1] = False
        if not possible.any():
            continue
        c, d = b[possible], end[possible]
        if ((cross(q-p, c-p) * cross(q-p, d-p) <= EPS) &
                (cross(d-c, p-c) * cross(d-c, q-c) <= EPS)).any():
            return True
    return False


@dataclass
class Ring:
    xy: np.ndarray
    area_correction: float = 0.
    length_correction: float = 0.
    curved: bool = False
    circle: tuple | None = None

    @property
    def area(self):
        a = self.xy - self.xy[0]
        return abs(cross(a, np.roll(a, -1, axis=0)).sum() / 2 + self.area_correction)

    @property
    def perimeter(self):
        return np.linalg.norm(np.roll(self.xy, -1, axis=0)-self.xy, axis=1).sum() + self.length_correction

    def validate(self):
        p = self.xy
        if p.ndim != 2 or p.shape[1] != 2 or len(p) < 3 or not np.isfinite(p).all():
            raise ValueError("expected at least three finite XY vertices")
        v = np.roll(p, -1, axis=0)-p
        w = np.roll(v, 1, axis=0)
        if (np.linalg.norm(v, axis=1) <= EPS).any():
            raise ValueError("zero length segment")
        if ((abs(cross(v, w)) < EPS) & ((v*w).sum(1) < 0)).any() or intersects(p, p):
            raise ValueError("self-intersection or backtracking contour")
        if self.area <= EPS:
            raise ValueError("zero area")


@dataclass
class Blank:
    outer: Ring
    holes: list[Ring]

    @property
    def net(self):
        return self.outer.area - sum(h.area for h in self.holes)

    @property
    def perimeter(self):
        return self.outer.perimeter + sum(h.perimeter for h in self.holes)

    @property
    def bounds(self):
        p = self.outer.xy
        return [*p.min(0), *p.max(0)]


def arc(center, radius, start, sweep):
    if not (radius > 0 and 0 < abs(sweep) <= math.tau + EPS):
        raise ValueError("invalid arc")
    n = max(4, math.ceil(abs(sweep) / (2 * math.acos(max(-1., 1-SAG/radius)))))
    # Include all cardinal extrema so the source bounding box is exact.
    angles = np.linspace(start, start+sweep, n+1)
    low, high = min(angles), max(angles)
    extra = np.arange(math.ceil(low*2/math.pi), math.ceil(high*2/math.pi))*math.pi/2
    angles = np.sort(np.r_[angles, [a for a in extra if np.min(abs(angles-a)) > 1e-10]])
    if sweep < 0:
        angles = angles[::-1]
    steps = np.diff(angles)
    xy = center + radius*np.column_stack((np.cos(angles), np.sin(angles)))
    return Ring(xy, radius**2 * sum(steps-np.sin(steps))/2,
                radius*sum(abs(steps)-2*np.sin(abs(steps)/2)), True)


def poly_segment(a, b, bulge):
    if not bulge:
        return Ring(np.array([a, b]))
    dx, dy = b-a
    center = (a+b)/2 + np.array([-dy, dx])*(1-bulge**2)/(4*bulge)
    start = math.atan2(*(a-center)[::-1])
    return arc(center, np.linalg.norm(a-center), start, 4*math.atan(bulge))


def stitch(pieces):
    rings = []
    while pieces:
        first = pieces.pop()
        path = list(first.xy)
        da, dl, curved = first.area_correction, first.length_correction, first.curved
        while np.linalg.norm(path[-1]-path[0]) > JOIN:
            matches = [(i, rev) for i, piece in enumerate(pieces) for rev in (False, True)
                       if np.linalg.norm(piece.xy[-int(rev)]-path[-1]) <= JOIN]
            if len(matches) != 1:
                raise ValueError("open or ambiguous contour at (%.4f, %.4f)" % tuple(path[-1]))
            i, rev = matches[0]
            p = pieces.pop(i)
            path.extend(p.xy[-2::-1] if rev else p.xy[1:])
            da += (-1 if rev else 1)*p.area_correction
            dl += p.length_correction
            curved |= p.curved
        rings.append(Ring(np.array(path[:-1]), da, dl, curved))
    return rings


def read_dxf(path):
    doc = ezdxf.readfile(path)
    if doc.units not in (0, 4):
        raise ValueError("expected DXF units mm or unitless")
    pieces, rings = [], []
    for e in doc.modelspace():
        kind = e.dxftype()
        if e.dxf.is_supported('extrusion') and tuple(e.dxf.extrusion) != (0, 0, 1):
            raise ValueError("expected XY plane")
        if kind == "LWPOLYLINE":
            pts = list(e.get_points("xyb"))
            if len(pts) < 2 or e.dxf.elevation:
                raise ValueError("invalid 2D polyline")
            for a, b in zip(pts, pts[1:] + pts[:int(e.closed)]):
                pieces.append(poly_segment(np.array(a[:2]), np.array(b[:2]), a[2]))
        elif kind == "LINE":
            if e.dxf.start.z or e.dxf.end.z:
                raise ValueError("expected XY plane")
            pieces.append(Ring(np.array([tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]])))
        elif kind in ("ARC", "CIRCLE"):
            if e.dxf.center.z:
                raise ValueError("expected XY plane")
            c, r = np.array(tuple(e.dxf.center)[:2]), e.dxf.radius
            if kind == "CIRCLE":
                p = arc(c, r, 0, math.tau)
                p.xy = p.xy[:-1]
                p.circle = (c, r)
                rings.append(p)
            else:
                pieces.append(arc(c, r, math.radians(e.dxf.start_angle),
                                  math.radians((e.dxf.end_angle-e.dxf.start_angle) % 360)))
        else:
            raise ValueError(f"unsupported DXF entity {kind}")
    return rings + stitch(pieces)


def json_ring(points):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 4 or np.linalg.norm(p[0]-p[-1]) > JOIN:
        raise ValueError("open JSON contour, repeat the first XY vertex")
    return Ring(p[:-1])


def load_blank(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or "outer" not in data or not isinstance(data.get("holes", []), list):
            raise ValueError("expected JSON outer and optional holes")
        rings = [json_ring(data["outer"]), *map(json_ring, data.get("holes", []))]
    elif suffix == ".dxf":
        rings = read_dxf(path)
    else:
        raise ValueError("expected .dxf or .json")
    if not rings:
        raise ValueError("missing contour")
    for ring in rings:
        ring.validate()
    if suffix == ".dxf":
        rings.sort(key=lambda r: -r.area)
    outer, *holes = rings
    for i, h in enumerate(holes):
        if not inside(h.xy[0], outer.xy) or intersects(h.xy, outer.xy):
            raise ValueError("hole outside or touching outer contour")
        for other in holes[:i]:
            if (intersects(h.xy, other.xy) or inside(h.xy[0], other.xy)
                    or inside(other.xy[0], h.xy)):
                raise ValueError("overlapping or nested holes")
    blank = Blank(outer, holes)
    if blank.net <= EPS:
        raise ValueError("zero net area")
    return blank
