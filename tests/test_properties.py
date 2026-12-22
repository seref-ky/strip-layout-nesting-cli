from itertools import combinations

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st
from shapely.geometry import Polygon

from strip_layout.exporters import stations
from strip_layout.geometry import Blank, Ring
from strip_layout.optimizer import Settings, optimize


@settings(max_examples=16, derandomize=True, deadline=None)
@given(st.integers(15, 90), st.integers(12, 60), st.integers(1, 6))
def test_periodic_trapezoids_clearance_and_material_balance(w, h, t):
    xy = np.array([[0, 0], [w, 0], [w / 2, h], [0, h]], float)
    blank = Blank(Ring(xy), [])
    shape = Polygon(xy)
    report = optimize(blank, Settings(thickness=t, angle_step=45))
    for row in report["sweep"]:
        parts, _, _ = stations(blank, dict(report, best=row))
        polygons = [Polygon(points) for points, _ in parts]
        width = row["strip_width_mm"]
        margin = max(7, 1.25 * t)
        for p in polygons:
            assert p.area == pytest.approx(shape.area)
            assert p.bounds[1] >= margin - 1e-7
            assert p.bounds[3] <= width - margin + 1e-7
        for a, b in combinations(polygons, 2):
            assert a.distance(b) >= max(2, 1.5 * t) - 1e-7
        gross = width * row["pitch_mm"] * 4
        net = sum(p.area for p in polygons)
        assert 0 < row["net_util_pct"] <= 100
        assert row["net_util_pct"] == pytest.approx(100 * net / gross)
        scrap = row["scrap_kg_per_1000"] * len(parts) / 1000
        assert scrap + net * t * 7.85e-6 == pytest.approx(gross * t * 7.85e-6)
        assert row["cutting_kN"] * 4000 == pytest.approx(len(parts) * shape.length * t * 320)
