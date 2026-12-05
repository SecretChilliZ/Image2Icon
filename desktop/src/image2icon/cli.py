from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from . import harness


def _score(args) -> int:
    if not harness.have_rsvg():
        print("error: rsvg-convert not found (apt install librsvg2-bin / brew install librsvg)", file=sys.stderr)
        return 2
    ref = np.array(Image.open(args.reference).convert("RGBA"))
    print(json.dumps(harness.score(Path(args.svg).read_bytes(), ref), indent=1))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="image2icon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("score", help="render an SVG with rsvg and score it against a reference raster")
    p.add_argument("svg")
    p.add_argument("reference")
    p.set_defaults(func=_score)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
