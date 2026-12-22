import json
import math

import ezdxf
import pytest

from conftest import INPUT
from strip_layout.geometry import load_blank


RECT = [[0, 0], [40, 0], [40, 20], [0, 20], [0, 0]]
HOLE = [[1, 1], [4, 1], [4, 5], [1, 5], [1, 1]]


def read(tmp_path, outer=RECT, holes=None):
    file = tmp_path/"part.json"
    file.write_text(json.dumps(dict(outer=outer, holes=holes or [])))
    return load_blank(file)


def test_net_and_bounds(tmp_path):
    b = read(tmp_path, RECT[::-1], [HOLE])
    assert b.net == 788
    assert b.perimeter == 134
    assert b.bounds == [0, 0, 40, 20]


@pytest.mark.parametrize("outer", [
    RECT[:-1], [], [[0, 0], [1, 1], [2, 2], [0, 0]],
    [[0, 0], [10, 9], [0, 10], [10, 0], [0, 0]],
    [*RECT[:2], *RECT[1:]], [[0, 0], [1, 0], [float("inf"), 4], [0, 0]],
    [[0, 0], [4, 0], [2, 0], [2, 3], [0, 0]],
])
def test_invalid_outer(tmp_path, outer):
    with pytest.raises(ValueError):
        read(tmp_path, outer)


@pytest.mark.parametrize("holes", [
    [HOLE, HOLE], [RECT], [[[39, 2], [41, 2], [41, 4], [39, 2]]],
    [HOLE, [[2, 2], [3, 2], [3, 3], [2, 2]]], [HOLE[:-1]],
])
def test_invalid_cutouts(tmp_path, holes):
    with pytest.raises(ValueError):
        read(tmp_path, holes=holes)


def test_join_tolerance(tmp_path):
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_line((0, 0), (10, 0))
    m.add_line((0, 10), (10, 0))
    m.add_line((0, .005), (0, 10))
    f = tmp_path/"lines.dxf"
    doc.saveas(f)
    assert load_blank(f).net == pytest.approx(50, abs=.03)


def test_bulge_and_circle(tmp_path):
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_lwpolyline([(-10, 0, 1), (10, 0, 1)], format="xyb", close=True)
    m.add_circle((0, 0), 2)
    f = tmp_path/"bulge.dxf"
    doc.saveas(f)
    b = load_blank(f)
    assert b.net == pytest.approx(math.pi*96, abs=1e-8)
    assert b.perimeter == pytest.approx(math.pi*24, abs=1e-8)
    assert b.bounds == pytest.approx([-10, -10, 10, 10])


def test_unclosed():
    with pytest.raises(ValueError, match="open"):
        load_blank(INPUT/"bad_open_contour.dxf")


def test_analytic_slot_and_holes():
    b = load_blank(INPUT/"sb180_blank.dxf")
    assert len(b.holes) == 7
    assert b.outer.area-b.net == pytest.approx(1000+math.pi*(100+4*5.5**2+2*4.5**2))
    assert b.perimeter == pytest.approx(1338.609909, abs=1e-6)


def test_bracket():
    b = load_blank(INPUT/"l_bracket_blank.dxf")
    assert b.outer.area == 8840
    assert b.net == pytest.approx(8840-3*math.pi*6.5**2)
    assert b.perimeter == pytest.approx(530+39*math.pi)
