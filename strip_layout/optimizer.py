"""Horizontal configuration-space slices for periodic, fixed-width lanes."""
from dataclasses import asdict, dataclass
import math

import numpy as np

from .geometry import SAG, Blank

MODES = ("single-row", "paired-180")


@dataclass(frozen=True)
class Settings:
    thickness: float
    material: str = "S235JR"
    min_bridge: float = 2.
    min_edge: float = 7.
    density: float = 7.85
    shear: float = 320.
    angle_step: float = 5.

    def __post_init__(self):
        for name, value in asdict(self).items():
            if name != "material" and (not math.isfinite(value) or value <= 0):
                raise ValueError(f"{name} must be finite and positive")
        if self.angle_step > 180:
            raise ValueError("angle_step must be <= 180")
        if not self.material.strip() or len(self.material) > 20 or not self.material.isprintable():
            raise ValueError("provide a printable material name up to 20 characters")

    @property
    def bridge(self):
        return max(1.5*self.thickness, self.min_bridge)

    @property
    def edge(self):
        return max(1.25*self.thickness, self.min_edge)


def rotate(xy, angle):
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return xy @ np.array([[c, s], [-s, c]])


def merge(intervals):
    """Union of open forbidden intervals. Touching endpoints can be feasible."""
    result = []
    for l, r in sorted(intervals):
        if result and l < result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], r))
        elif l < r:
            result.append((l, r))
    return result


def _capsules(d, v, gap):
    """Extrema of the y=0 slice of segment [d,d+v] swept by a radius-gap disc."""
    x, y = d[..., 0], d[..., 1]
    vx, vy = v[..., 0], v[..., 1]
    # End discs plus both straight tangents. Horizontal sides need only discs.
    dx = np.sqrt(np.maximum(0, gap*gap-y*y))
    low = np.where(abs(y) <= gap, x-dx, np.inf)
    high = np.where(abs(y) <= gap, x+dx, -np.inf)
    length = np.hypot(vx, vy)
    for sign, result, op in ((1, high, np.maximum), (-1, low, np.minimum)):
        yc = sign * gap * vx * np.sign(vy) / length
        u = (yc-y) / np.where(vy == 0, 1., vy)
        contact = x + u*vx + sign*gap*abs(vy)/length
        ok = (vy != 0) & (u >= 0) & (u <= 1)
        op(result, contact, out=result, where=ok)
    return low, high


def forbidden(a, b, gap):
    """All horizontal shifts of B giving clearance < gap to A.

    Each edge pair produces a difference parallelogram. Its rounded offset
    intersects the feed axis in one interval. Only its four sides and corner
    discs can supply extrema. Equal-area copies cannot strictly contain one
    another, so these boundary tests also cover all interior collisions.
    """
    va, vb = np.roll(a, -1, axis=0)-a, np.roll(b, -1, axis=0)-b
    ranges = []
    # Include an extra row for the opposite side of the last parallelogram.
    size = max(1, 100000 // len(b))
    for start in range(0, len(a), size):
        idx = np.arange(start, min(start+size, len(a))+1) % len(a)
        d = a[idx, None, :] - b[None, :, :]
        f, g = _capsules(d, va[idx, None, :], gap)
        h, j = _capsules(d, -vb[None, :, :], gap)
        # Include all four endpoint discs, including the far diagonal.
        low = np.minimum(h[:-1], h[1:])
        high = np.maximum(j[:-1], j[1:])
        corner = np.roll(d[1:], -1, 1)
        cx, cy = corner[..., 0], corner[..., 1]
        dx = np.sqrt(np.maximum(0, gap*gap-cy*cy))
        low = np.minimum(low, np.where(abs(cy) <= gap, cx-dx, np.inf))
        high = np.maximum(high, np.where(abs(cy) <= gap, cx+dx, -np.inf))
        low = np.minimum(low, np.minimum(f[:-1], np.roll(f[:-1], -1, 1)))
        high = np.maximum(high, np.maximum(g[:-1], np.roll(g[:-1], -1, 1)))
        y = d[..., 1]
        ymin, ymax = np.minimum(y[:-1], y[1:]), np.maximum(y[:-1], y[1:])
        ok = ((low < high) & (np.minimum(ymin, np.roll(ymin, -1, 1)) < gap)
              & (np.maximum(ymax, np.roll(ymax, -1, 1)) > -gap))
        ranges = merge(ranges + list(zip(low[ok].tolist(), high[ok].tolist())))
    return ranges


def periodic_pitch(same, lower, flipped=None):
    """Find the first feasible period for one lane or a pair with free phase.

    A feasible phase can slide to a right boundary of a forbidden interval
    modulo P. Anchor there, then exclude P for which any signed multiple
    re-enters any forbidden interval. The area bound makes the search finite.
    """
    options = []
    for anchor in ([r for _, r in flipped] if flipped else [0.]):
        excluded = []
        for intervals, origin in ((same, 0.), (flipped or [], anchor)):
            for left, right in intervals:
                for l, r in ((left-origin, right-origin), (origin-right, origin-left)):
                    for k in range(1, math.floor(r/lower)+1):
                        excluded.append((l/k, r/k))
        pitch = lower
        for l, r in merge(excluded):
            if l < pitch < r:
                pitch = r
        options.append((pitch, anchor % pitch))
    return min(options)


def oriented(blank, angle):
    xy = rotate(blank.outer.xy, angle)
    return xy-xy.min(0), xy.min(0)


def optimize(blank: Blank, settings: Settings):
    s = settings
    rows = []
    pad = SAG if blank.outer.curved else 0.
    gap = s.bridge + 2*pad
    for theta in np.arange(0., 180., s.angle_step):
        a, _ = oriented(blank, theta)
        w, h = a.max(0)
        width = h + 2*(s.edge+pad)
        same = forbidden(a, a, gap)
        flip = forbidden(a, [w, h]-a, gap)
        for n, mode in enumerate(MODES, 1):
            pitch, phase = periodic_pitch(same, n*blank.outer.area/(h+2*pad),
                                          flip if n == 2 else None)
            cell = width * pitch
            cut = n * blank.perimeter * s.thickness * s.shear / 1000
            rows.append(dict(angle_deg=theta, mode=mode, strip_width_mm=width,
                             pitch_mm=pitch, net_util_pct=100*n*blank.net/cell,
                             gross_util_pct=100*n*blank.outer.area/cell,
                             scrap_kg_per_1000=(cell/n-blank.net)*s.thickness*s.density/1000,
                             parts_per_pitch=n, phase_mm=phase, cutting_kN=cut,
                             stripping_kN=.08*cut, cutting_tf=cut/9.80665,
                             cut_plus_strip_tf=1.08*cut/9.80665))
    best = {mode: max((r for r in rows if r["mode"] == mode),
                      key=lambda r: r["net_util_pct"]) for mode in MODES}
    return dict(status="PASS", settings=asdict(s), bridge_mm=s.bridge, edge_mm=s.edge,
                outer_area_mm2=blank.outer.area, net_area_mm2=blank.net,
                perimeter_mm=blank.perimeter, bounds_mm=blank.bounds, holes=len(blank.holes),
                outer_chord_allowance_mm=pad, best_by_mode=best,
                best=max(best.values(), key=lambda r: r["net_util_pct"]), sweep=rows)
