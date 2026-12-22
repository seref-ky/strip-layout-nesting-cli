from pathlib import Path

import pytest

from strip_layout.geometry import load_blank
from strip_layout.optimizer import Settings, optimize

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT/"examples"/"input"


@pytest.fixture(scope="session", params=[("l_bracket", 3), ("sb180", 4)])
def example(request):
    name, t = request.param
    blank = load_blank(INPUT/f"{name}_blank.dxf")
    return name, blank, optimize(blank, Settings(t))
