import csv
import json
import subprocess
import sys

import ezdxf
import pytest
from PIL import Image

from conftest import ROOT, INPUT
from strip_layout.exporters import LAYERS


def run(out, filename, *args):
    return subprocess.run([sys.executable, "-m", "strip_layout", "optimize",
                           str(INPUT/filename), "--out-dir", str(out), *args],
                          cwd=ROOT, capture_output=True, text=True)


@pytest.mark.parametrize("filename,arguments", [
    ("bad_open_contour.dxf", ["--thickness", "3"]),
    ("l_bracket_blank.dxf", ["--thickness", "0"]),
    ("l_bracket_blank.dxf", ["--thickness", "1", "--min-bridge", "-1"]),
    ("missing.dxf", ["--thickness", "1"]),
])
def test_negative(tmp_path, filename, arguments):
    result = run(tmp_path, filename, *arguments)
    assert result.returncode == 2
    report = json.loads((tmp_path/"strip_report.json").read_text())
    assert report["status"] == "FAIL" and report["error"]
    assert json.loads(result.stderr) == report
    assert not (tmp_path/"strip_layout.dxf").exists()


def test_success(tmp_path):
    result = run(tmp_path, "l_bracket_blank.dxf", "--thickness", "3", "--angle-step", "10")
    assert result.returncode == 0, result.stderr
    with (tmp_path/"sweep_table.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 36
    report = json.loads((tmp_path/"strip_report.json").read_text())
    assert report["status"] == "PASS"
    assert report["best"]["mode"] == "paired-180"
    verify_outputs(tmp_path, 8, 24)


def verify_outputs(folder, outlines, holes):
    doc = ezdxf.readfile(folder/"strip_layout.dxf")
    assert doc.units == 4
    assert not doc.audit().errors
    layers = [e.dxf.layer for e in doc.modelspace()]
    assert set(layers) == set(LAYERS)
    assert layers.count("BLANK_OUTLINE") == outlines
    assert layers.count("INNER_CUTOUTS") == holes
    assert layers.count("PILOT_HOLES") == 4
    with Image.open(folder/"strip_layout_preview.png") as img:
        assert img.size == (1600, 950) and img.format == "PNG"
        img.verify()


def test_published_examples(example):
    name, b, report = example
    folder = ROOT/"examples"/"output"/name
    published = json.loads((folder/"strip_report.json").read_text())
    assert len(published["sweep"]) == 72
    for r, saved in zip(report["sweep"], published["sweep"]):
        assert saved == pytest.approx(r)
    n = report["best"]["parts_per_pitch"]*4
    verify_outputs(folder, n, n*len(b.holes))
