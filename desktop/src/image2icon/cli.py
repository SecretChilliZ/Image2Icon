from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from . import contour, harness, iconset, paint, segment, svg, symmetry
from .types import Record


def convert(rgba: np.ndarray, tol: float = 0.5, use_symmetry: bool = True, rec: Record | None = None,
            min_area: float = 4.0) -> str:
    """RGBA image with real transparency -> SVG text. Every decision goes to `rec`."""
    rec = rec or Record()
    h, w = rgba.shape[:2]
    alpha = rgba[..., 3] / 255
    if alpha.min() > 0.99:
        raise ValueError("image has no transparency; background removal arrives in M2")
    axis = symmetry.find_axis(alpha) if use_symmetry else None
    rec.note("symmetry", "axis" if axis else "none",
             **({"axis": axis[0], "at": round(axis[1], 2), "iou": round(axis[2], 4)} if axis else {}))
    loops = contour.loops(alpha, min_area=min_area)  # symmetry is decided per loop, never by mirror-blending
    rec.note("contour", f"{len(loops)} loops")
    segs = symmetry.fit_loops(loops, axis, tol, rec)
    p = paint.fit_paint(rgba[..., :3] / 255, paint.inner_mask(alpha), rec)
    defs, body = svg.shape(svg.path_d(segs), p, "a", w, h)
    return svg.document(body, w, h, defs)


def _load(path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def convert_file(path, tol: float = 0.5, use_symmetry: bool = True, rec: Record | None = None) -> list[dict]:
    """Any raster -> one result per subject: {"svg", "ref" (RGBA the SVG targets), "src", "bg" (crops)}.
    Images with real transparency go straight to `convert`; others are segmented first."""
    rec = rec or Record()
    rgba = _load(path)
    if rgba[..., 3].min() < 250:
        return [{"svg": convert(rgba, tol, use_symmetry, rec), "ref": rgba, "src": None, "bg": None}]
    lossy = str(path).lower().endswith(segment.LOSSY)
    rgb = rgba[..., :3] / 255
    bg, _ = segment.background(rgb, rec)
    alpha, fg = segment.soft_alpha(rgb, bg, lossy, rec)
    results = []
    for k, region in enumerate(segment.subjects(alpha, rec)):
        x0, y0, side = segment.square_crop(region & (alpha > 0.5))
        a = segment.crop(alpha * region, x0, y0, side)
        ref = np.dstack([segment.crop(fg, x0, y0, side), a])
        ref = np.round(np.clip(ref, 0, 1) * 255).astype(np.uint8)
        rec.note("segment", f"subject {k + 1}", box=[x0, y0, side])
        doc = convert(ref, tol, use_symmetry, rec, min_area=9.0 if lossy else 4.0)
        src = segment.crop(rgba[..., :3], x0, y0, side)
        bgc = segment.crop(bg, x0, y0, side)
        pad = segment.crop(np.ones(rgb.shape[:2], bool), x0, y0, side)
        src[~pad] = np.round(bgc[~pad] * 255).astype(np.uint8)  # outside the image: plain background
        results.append({"svg": doc, "ref": ref, "src": src, "bg": bgc})
    return results


def _convert(args) -> int:
    rec = Record(echo=args.verbose)
    results = convert_file(args.image, args.tol, not args.no_symmetry, rec)
    stem = Path(args.output or Path(args.image).name).with_suffix("")
    for k, res in enumerate(results):
        out = stem.with_name(stem.name + (f"_{k + 1}" if len(results) > 1 else "")).with_suffix(".svg")
        out.write_text(res["svg"], "utf-8")
        print(f"wrote {out}", file=sys.stderr)
        if harness.have_rsvg():
            s = harness.score(res["svg"], res["ref"])
            if res["src"] is not None:
                s.update(harness.composite_error(res["svg"], res["src"], res["bg"]))
            print(json.dumps({"file": str(out), **s}))
    rec.save(stem.with_suffix(".record.json"))
    print(f"wrote {stem.with_suffix('.record.json')}", file=sys.stderr)
    return 0


def _icon(args) -> int:
    summary = iconset.run(args.images, args.title, args.output or "icons", args.title_pos, args.title_min_size,
                          args.title_lines, not args.no_vector, Record(echo=args.verbose))
    for msg in summary["messages"]:
        print(msg, file=sys.stderr)
    print(json.dumps({i["name"]: {"recommended": i["recommended"], "ico": i["files"].get("ico")} for i in summary["icons"]}))
    print(f"wrote {len(summary['icons'])} icons, {summary['contact']} and {summary['record']}", file=sys.stderr)
    return 0


def _analyse(args) -> int:
    for path in args.images:
        a = iconset.analyse(path)
        print(json.dumps({k: a[k] for k in ("image", "size", "route", "panels")}))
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
    p = sub.add_parser("convert", help="raster -> SVG per subject (+ decision record, + score)")
    p.add_argument("image")
    p.add_argument("-o", "--output")
    p.add_argument("--tol", type=float, default=0.5, help="max fitting error in source px (default 0.5)")
    p.add_argument("--no-symmetry", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true", help="print decisions as they are made")
    p.set_defaults(func=_convert)
    p = sub.add_parser("icon", help="full-bleed art -> icons (PNG sizes, .ico, .svg), plain and with an optional title")
    p.add_argument("images", nargs="+")
    p.add_argument("--title", help="title or logo image (transparent, or on a plain or chroma background)")
    p.add_argument("--title-pos", choices=["auto", "top", "bottom"], default="auto",
                   help="auto: anywhere; top/bottom: keep the title in that half")
    p.add_argument("--title-min-size", type=int, default=128, help="smallest size that gets the title (default 128)")
    p.add_argument("--title-lines", help="when the title is recomposed, use these lines: '1', '2-3', or a split '1|2-3'")
    p.add_argument("--no-vector", action="store_true", help="skip SVG export (vectorising a title takes seconds)")
    p.add_argument("-o", "--output", help="output folder (default ./icons)")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=_icon)
    p = sub.add_parser("analyse", help="say how images would be treated (art panels, or subject on a background)")
    p.add_argument("images", nargs="+")
    p.set_defaults(func=_analyse)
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
