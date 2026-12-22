import math

import numpy as np
import pytest

from strip_layout.geometry import Blank, Ring
from strip_layout.optimizer import Settings, optimize, periodic_pitch


def point_edge(points, ring):
    lines = np.roll(ring, -1, axis=0)-ring
    rel = points[:, None]-ring
    t = np.clip((rel*lines).sum(-1)/(lines**2).sum(-1), 0, 1)
    return np.linalg.norm(rel-t[..., None]*lines, axis=2).min()


def clearance(a, b):
    """Independent segment crossing and closest-point calculation."""
    def straddles(p, q):
        dx, dy = (np.roll(p, -1, axis=0)-p).T
        x, y = (q[None]-p[:, None]).transpose(2, 0, 1)
        sign = dx[:, None]*y - dy[:, None]*x
        return sign*np.roll(sign, -1, axis=1) < -1e-10

    if np.any(straddles(a, b) & straddles(b, a).T):
        return 0
    mids = (a+np.roll(a, -1, axis=0))*.5
    return min(point_edge(np.vstack((a, mids)), b), point_edge(b, a))


def test_all_periodic_clearances(example):
    _, blank, report = example
    gap = report["bridge_mm"]
    assert len(report["sweep"]) == 72
    for row in report["sweep"]:
        angle = math.radians(row["angle_deg"])
        c, s = math.cos(angle), math.sin(angle)
        a = blank.outer.xy @ [[c, s], [-s, c]]
        a -= a.min(0)
        w, h = a.max(0)
        pitch = row["pitch_mm"]
        assert row["strip_width_mm"] == pytest.approx(h + 2*report["edge_mm"])
        # Any farther stations have horizontal separation alone > gap.
        reach = math.ceil((w+gap)/pitch)+1
        for k in range(-reach, reach+1):
            if k > 0:
                assert clearance(a, a+[k*pitch, 0]) >= gap-1e-6, row
            if row["mode"] == "paired-180":
                b = [w, h]-a+[row["phase_mm"]+k*pitch, 0]
                assert clearance(a, b) >= gap-1e-6, row


def test_winners(example):
    name, _, report = example
    one, two = report["best_by_mode"].values()
    if name == "l_bracket":
        assert two["net_util_pct"] > one["net_util_pct"]+8
        assert two["pitch_mm"] == pytest.approx(189)
        assert two["phase_mm"] == pytest.approx(34.5)
        assert report["best"] is two
    else:
        assert one["net_util_pct"] == pytest.approx(two["net_util_pct"])
        assert report["best"] is one


def test_higher_neighbor():
    # P=5 would clear the first neighbor but collide at 2P.
    assert periodic_pitch([(-5., 5.), (9., 12.)], 2.)[0] == 6.


@pytest.mark.parametrize("key,value", [("thickness", 0), ("min_bridge", -1),
    ("min_edge", float("inf")), ("shear", 0), ("density", -5),
    ("angle_step", float("nan")), ("angle_step", 181), ("angle_step", 0)])
def test_settings(key, value):
    with pytest.raises(ValueError):
        Settings(**{"thickness": 2, key: value})


def test_rectangular_pitch_and_forces():
    b = Blank(Ring(np.array([[0., 0], [20, 0], [20, 10], [0, 10]])), [])
    report = optimize(b, Settings(2, angle_step=60, density=8, shear=300, min_edge=1))
    assert len(report["sweep"]) == 6
    assert report["bridge_mm"] == 3
    assert report["edge_mm"] == 2.5
    for row in report["sweep"][:2]:
        n = row["parts_per_pitch"]
        assert row["pitch_mm"] == pytest.approx(23*n)
        assert row["strip_width_mm"] == 15
        assert row["net_util_pct"] == pytest.approx(20000/345)
        assert row["gross_util_pct"] == row["net_util_pct"]
        assert row["cutting_kN"] == 36*n
        assert row["stripping_kN"] == 36*n*.08
        assert row["scrap_kg_per_1000"] == pytest.approx(145*2*8/1000)
