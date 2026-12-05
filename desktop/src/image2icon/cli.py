from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from . import compose, contour, harness, paint, segment, svg, symmetry, title as titles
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


def _title(path, rec: Record) -> np.ndarray:
    """Title as tight RGBA float: real transparency is used as is, otherwise it is cut out of its background."""
    rgba = _load(path) / 255
    if rgba[..., 3].min() > 0.98:
        return compose.cutout(rgba[..., :3], rec)
    ys, xs = np.nonzero(rgba[..., 3] > 0.02)
    return rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _icon(args) -> int:
    rec = Record(echo=args.verbose)
    out = Path(args.output or "icons")
    out.mkdir(parents=True, exist_ok=True)
    title = _title(args.title, rec) if args.title else None
    if title is not None:
        Image.fromarray(np.round(title * 255).astype(np.uint8), "RGBA").save(out / "title.png")
        rec.note("title", f"titled sizes >= {args.title_min_size}px; smaller sizes stay plain (letters too small)")
        title = titles.centre_on_letters(title)  # transparent padding only: the shadow's offset must not shift it
    cands, rows = None, []
    for path in args.images:
        rgb = _load(path)[..., :3] / 255
        boxes = compose.art_boxes(rgb, rec)
        if boxes is None:
            print(f"skip {path}: subject on a background, not full-bleed art (use convert)", file=sys.stderr)
            continue
        for k, (x0, y0, x1, y1) in enumerate(boxes):
            name = Path(path).stem + (f"_{k + 1}" if len(boxes) > 1 else "")
            rec.note("icon", name, box=[x0, y0, x1, y1])
            art = compose.square(rgb[y0:y1, x0:x1], rec)
            m = min(compose.SIZES[0], art.shape[0])
            art = np.asarray(compose.to_png(art, m)) / 255
            variants, marks, rc = {"plain": art}, {}, None
            if title is not None:
                variants["titled"], verdict = compose.place(art, title, rec, args.title_pos)
                if not verdict["appropriate"]:
                    print(f"{name} titled: best compromise made, but not appropriate: " + "; ".join(verdict["why"]),
                          file=sys.stderr)
                    if args.title_pos == "auto":  # recomposition only when the lockup fails and placement is free
                        cands = titles.candidates(title, rec) if cands is None else cands
                        rc = titles.recompose(art, cands, rec, budget=verdict["hidden"]) if cands else None
                    if rc is not None:
                        variants["recomposed"] = rc["out"]
                    if rc is not None and rc["verdict"]["appropriate"]:
                        marks = {"titled": "compromise", "recomposed": "recommended"}
                        print(f"{name} recomposed: {rc['label']}: letters {rc['verdict']['scale'] / verdict['width']:.1f}x "
                              f"the size of the intact title's compromise, hiding {rc['verdict']['hidden']:.1%} of the "
                              f"image (compromise: {verdict['hidden']:.1%})" + "".join(f"; note: {x}" for x in rc["notes"])
                              + f". Recommended: {name}_recomposed"
                              + (f" (also passing: {'; '.join(rc['alternatives'])})" if rc["alternatives"] else ""),
                              file=sys.stderr)
                    else:
                        marks = {"titled": "compromise", "recomposed": "compromise", "plain": "recommended"}
                        print(f"{name}: no title placement is appropriate. Recommended: {name}_plain (no title)",
                              file=sys.stderr)
            for v, img in variants.items():
                ims = []
                for size in compose.SIZES:
                    if size > m or (v != "plain" and size < args.title_min_size):
                        continue
                    if v == "recomposed" and size < 256:  # recomposed parts get simplified for small sizes
                        small = np.asarray(compose.to_png(art, size)) / 255
                        img_s = titles.apply_parts(small, rc, simple=True)
                        im = compose.to_png(img_s, size)
                    else:
                        im = compose.to_png(img, size)
                    im.save(out / f"{name}_{v}_{size}.png")
                    ims.append(im)
                rows.append((f"{name} {v}", [im for im in ims if im.width <= 256], marks.get(v)))
    if not rows:
        raise ValueError("no full-bleed art among the inputs")
    compose.contact(rows).save(out / "contact.png")
    rec.save(out / "record.json")
    print(f"wrote {len(rows)} icon sets, contact.png and record.json to {out}", file=sys.stderr)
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
    p = sub.add_parser("icon", help="full-bleed art -> square PNG icon sizes, plain and with an optional title")
    p.add_argument("images", nargs="+")
    p.add_argument("--title", help="title or logo image (transparent, or on a plain or chroma background)")
    p.add_argument("--title-pos", choices=["auto", "top", "bottom"], default="auto",
                   help="auto: anywhere; top/bottom: keep the title in that half")
    p.add_argument("--title-min-size", type=int, default=128, help="smallest size that gets the title (default 128)")
    p.add_argument("-o", "--output", help="output folder (default ./icons)")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=_icon)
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
