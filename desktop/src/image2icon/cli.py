from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from . import contour, harness, paint, svg, symmetry
from .types import Record


def convert(rgba: np.ndarray, tol: float = 0.5, use_symmetry: bool = True, rec: Record | None = None) -> str:
    """RGBA image with real transparency -> SVG text. Every decision goes to `rec`."""
    rec = rec or Record()
    h, w = rgba.shape[:2]
    alpha = rgba[..., 3] / 255
    if alpha.min() > 0.99:
        raise ValueError("image has no transparency; background removal arrives in M2")
    axis = symmetry.find_axis(alpha) if use_symmetry else None
    rec.note("symmetry", "axis" if axis else "none",
             **({"axis": axis[0], "at": round(axis[1], 2), "iou": round(axis[2], 4)} if axis else {}))
    field = (alpha + symmetry.mirror_field(alpha, axis[0], axis[1])) / 2 if axis else alpha
    loops = contour.loops(field)
    rec.note("contour", f"{len(loops)} loops")
    segs = symmetry.fit_loops(loops, axis, tol, rec)
    p = paint.fit_paint(rgba[..., :3] / 255, paint.inner_mask(alpha), rec)
    defs, body = svg.shape(svg.path_d(segs), p, "a", w, h)
    return svg.document(body, w, h, defs)


def _load(path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def _convert(args) -> int:
    rgba = _load(args.image)
    rec = Record(echo=args.verbose)
    doc = convert(rgba, args.tol, not args.no_symmetry, rec)
    out = Path(args.output or Path(args.image).with_suffix(".svg").name)
    out.write_text(doc, "utf-8")
    rec.save(out.with_suffix(".record.json"))
    print(f"wrote {out} and {out.with_suffix('.record.json')}", file=sys.stderr)
    if harness.have_rsvg():
        print(json.dumps(harness.score(doc, rgba), indent=1))
    return 0


def _score(args) -> int:
    if not harness.have_rsvg():
        print("error: rsvg-convert not found (apt install librsvg2-bin / brew install librsvg)", file=sys.stderr)
        return 2
    print(json.dumps(harness.score(Path(args.svg).read_bytes(), _load(args.reference)), indent=1))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="image2icon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("convert", help="raster with transparency -> SVG (+ decision record, + score)")
    p.add_argument("image")
    p.add_argument("-o", "--output")
    p.add_argument("--tol", type=float, default=0.5, help="max fitting error in source px (default 0.5)")
    p.add_argument("--no-symmetry", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true", help="print decisions as they are made")
    p.set_defaults(func=_convert)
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
