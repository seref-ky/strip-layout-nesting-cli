"""Command-line entry point."""
import argparse
import json
from pathlib import Path
import sys

from ezdxf.lldxf.const import DXFError

from .exporters import export
from .geometry import load_blank
from .optimizer import Settings, optimize


def main(argv=None):
    parser = argparse.ArgumentParser(prog="strip-layout")
    sub = parser.add_subparsers(required=True)
    cmd = sub.add_parser("optimize", help="compare two periodic strip layouts")
    cmd.add_argument("input", type=Path)
    cmd.add_argument("--thickness", required=True, type=float, help="sheet thickness (mm)")
    cmd.add_argument("--material", default="S235JR")
    cmd.add_argument("--out-dir", type=Path, default=Path("out"))
    for flag, default, unit in [("angle-step", 5., "degrees"), ("min-bridge", 2., "mm"),
                                ("min-edge", 7., "mm"), ("density", 7.85, "g/cm³"),
                                ("shear", 320., "MPa")]:
        cmd.add_argument("--"+flag, default=default, type=float, help=f"{unit}, default {default}")
    args = vars(parser.parse_args(argv))
    source, out = args.pop("input"), args.pop("out_dir")
    try:
        settings = Settings(**args)
        blank = load_blank(source)
        report = optimize(blank, settings)
        report["input"] = source.name
        export(out, blank, report)
    except (ValueError, TypeError, OSError, ArithmeticError, DXFError) as exc:
        message = exc.strerror if isinstance(exc, OSError) else str(exc)
        error = json.dumps(dict(status="FAIL", input=source.name, error=message), indent=2)
        print(error, file=sys.stderr)
        try:
            out.mkdir(parents=True, exist_ok=True)
            (out/"strip_report.json").write_text(error+"\n", encoding="utf8")
        except OSError as write_error:
            print(write_error, file=sys.stderr)
        return 2
    print("PASS", json.dumps(report["best"]))
    return 0
