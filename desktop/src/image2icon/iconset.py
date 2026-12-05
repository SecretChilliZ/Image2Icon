"""The icon pipeline shared by the CLI and the MCP server: full-bleed art -> square icons, plain and titled
(placed, judged, recomposed when the intact title fails), finished per size, exported as PNG sizes, .ico and
.svg (the art stays raster inside the SVG, the title is vector)."""
from __future__ import annotations

import base64
import io
from pathlib import Path

import numpy as np
from PIL import Image

from . import compose, finish, segment, svg as svgw, title as titles
from .types import Record

SIZES = (1024, 512, 256, 128, 64, 48, 32, 24, 16)
ICO_SIZES = (256, 128, 64, 48, 32, 24, 16)


def load_rgba(path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA")) / 255


def load_title(path, rec: Record) -> np.ndarray:
    """Title as tight RGBA float: real transparency is used as is, otherwise it is cut out of its background."""
    rgba = load_rgba(path)
    if rgba[..., 3].min() > 0.98:
        return compose.cutout(rgba[..., :3], rec)
    ys, xs = np.nonzero(rgba[..., 3] > 0.02)
    return rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def analyse(path) -> dict:
    """How an image would be treated, without writing anything: full-bleed art (with its panels) for `icon`, or a
    subject on a background (plain or chroma screen) for `convert` or as a title."""
    rec = Record()
    rgb = load_rgba(path)[..., :3]
    boxes = compose.art_boxes(rgb, rec)
    route = "art" if boxes else ("subject on chroma screen" if segment.chroma_channel(rgb) is not None
                                 else "subject on background")
    return {"image": str(path), "size": [rgb.shape[1], rgb.shape[0]], "route": route, "panels": boxes or [],
            "record": rec.entries}


def _img(rgb: np.ndarray) -> Image.Image:
    return Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8))


def _parse_lines(spec: str):
    """'2' or '2-3' -> single run; '1|2-3' -> split."""
    run = lambda x: list(range(int(x.split("-")[0]), int(x.split("-")[-1]) + 1))
    return ("split", [run(x) for x in spec.split("|")]) if "|" in spec else ("single", run(spec))


def _icon_svg(art: np.ndarray, layers: list[tuple[dict, float, float]]) -> str:
    """Square SVG: the finished art embedded as JPEG, each vector title layer at its placement (width, top)."""
    s = art.shape[0]
    buf = io.BytesIO()
    _img(art).save(buf, "JPEG", quality=92)
    body = (f'<image width="{s}" height="{s}" href="data:image/jpeg;base64,'
            f'{base64.b64encode(buf.getvalue()).decode()}"/>')
    defs = ""
    for vec, w, y in layers:
        tw = round(s * w)
        th = round(tw * vec["h"] / vec["w"])
        x, yy = (s - tw) // 2, min(round(y * s), s - th)
        body += f'<g transform="translate({x} {yy}) scale({tw / vec["w"]:.6f})">{vec["body"]}</g>'
        defs += vec["defs"]
    return svgw.document(body, s, s, defs)


def run(images: list, title=None, out="icons", title_pos: str = "auto", title_min_size: int = 128,
        title_lines: str | None = None, vector: bool = True, rec: Record | None = None) -> dict:
    """Make icon sets for every full-bleed art panel in `images`. Returns a summary: per icon the files, the
    verdicts, the recommendation and any choice left open; plus messages, the contact sheet and the record."""
    rec = rec or Record()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    msgs, icons, rows = [], [], []
    lockup = cands = vec_lockup = None
    vec_cache: dict[int, dict] = {}
    if title is not None:
        lockup = load_title(title, rec)
        Image.fromarray(np.round(lockup * 255).astype(np.uint8), "RGBA").save(out / "title.png")
        rec.note("title", f"titled sizes >= {title_min_size}px; smaller sizes stay plain (letters too small)")
        lockup = titles.centre_on_letters(lockup)  # transparent padding only: the shadow's offset must not shift it

    def lockup_vector():
        nonlocal vec_lockup
        if vec_lockup is None:
            t = compose._resize_rgba(lockup, titles.WORK_PX, round(titles.WORK_PX * lockup.shape[0] / lockup.shape[1]))
            vec_lockup = titles.vectorise(t, titles.shadow_model(t, titles.body(t)), rec, uid="L")
        return vec_lockup

    def part_vector(c, k):
        key = id(c["parts"][k])
        if key not in vec_cache:
            vec_cache[key] = titles.vectorise(c["parts"][k], c["shadow"], rec, uid=f"P{len(vec_cache)}")
        return vec_cache[key]

    for path in images:
        rgb = load_rgba(path)[..., :3]
        boxes = compose.art_boxes(rgb, rec)
        if boxes is None:
            msgs.append(f"skip {path}: subject on a background, not full-bleed art (use convert)")
            continue
        for k, (x0, y0, x1, y1) in enumerate(boxes):
            name = Path(path).stem + (f"_{k + 1}" if len(boxes) > 1 else "")
            rec.note("icon", name, box=[x0, y0, x1, y1])
            crop = compose.square(rgb[y0:y1, x0:x1], rec)
            m = min(SIZES[0], crop.shape[0])
            art = finish.downscale(crop, m)  # the master; every size is finished from it
            variants, marks, rc, verdict, rec_variant = {"plain": art}, {}, None, None, "plain"
            if lockup is not None:
                variants["titled"], verdict = compose.place(art, lockup, rec, title_pos)
                if verdict["appropriate"]:
                    rec_variant = "titled"
                elif title_pos != "auto":  # the caller said where: that stands, and the concerns are reported
                    rec_variant = "titled"
                    msgs.append(f"{name} titled at the {title_pos}, as asked. Concerns: " + "; ".join(verdict["why"]))
                else:
                    msgs.append(f"{name} titled: best compromise made, but not appropriate: " + "; ".join(verdict["why"]))
                    cands = titles.candidates(lockup, rec) if cands is None else cands
                    pool, forced = cands, False
                    if cands and title_lines:
                        kind, lines = _parse_lines(title_lines)
                        pool = [c for c in cands if c["kind"] == kind and c["lines"] == lines]
                        if not pool:
                            msgs.append(f"{name}: no recomposition with lines {title_lines}; choosing automatically")
                            pool = cands
                        forced = pool is not cands
                    rc = titles.recompose(art, pool, rec, budget=verdict["hidden"], keep_phrase=not forced) if pool else None
                    if rc is not None:
                        variants["recomposed"] = rc["out"]
                    if rc is not None and rc["verdict"]["appropriate"]:
                        rec_variant = "recomposed"
                        marks = {"titled": "compromise", "recomposed": "recommended"}
                        msgs.append(f"{name} recomposed: {rc['label']}: letters {rc['verdict']['scale'] / verdict['width']:.1f}x "
                                    f"the size of the intact title's compromise, hiding {rc['verdict']['hidden']:.1%} of "
                                    f"the image (compromise: {verdict['hidden']:.1%})"
                                    + "".join(f"; note: {x}" for x in rc["notes"]) + f". Recommended: {name}_recomposed"
                                    + (f" (also passing: {'; '.join(rc['alternatives'])})" if rc["alternatives"] else ""))
                    else:
                        marks = {v: "compromise" for v in variants if v != "plain"} | {"plain": "recommended"}
                        msgs.append(f"{name}: no title placement is appropriate. Recommended: {name}_plain (no title)")
            files: dict[str, dict] = {}
            finished: dict[str, dict[int, Image.Image]] = {}
            for v, img in variants.items():
                finished[v], files[v] = {}, {"pngs": {}}
                for size in SIZES:
                    if size > m or (v != "plain" and size < title_min_size):
                        continue
                    if v == "recomposed" and size < 256:  # recomposed parts are simplified for small sizes
                        im = _img(finish.sharpen(titles.apply_parts(finish.downscale(art, size), rc, simple=True), size))
                    else:
                        im = _img(finish.finish(img, size))
                    p = out / f"{name}_{v}_{size}.png"
                    im.save(p)
                    finished[v][size], files[v]["pngs"][size] = im, str(p)
                rows.append((f"{name} {v}", [im for sz, im in finished[v].items() if sz <= 256], marks.get(v)))
                if vector:
                    layers = ([] if v == "plain" else [(lockup_vector(), verdict["width"], verdict["at"][1])]
                              if v == "titled" else [(part_vector(rc, i), w, y) for i, (w, y) in enumerate(rc["placements"])])
                    p = out / f"{name}_{v}.svg"
                    big = np.asarray(finished["plain"][max(finished["plain"])]) / 255  # art stays raster, title vector
                    p.write_text(_icon_svg(big, layers), "utf-8")
                    files[v]["svg"] = str(p)
            icos = [(rec_variant, name)] + ([("plain", f"{name}_plain")] if rec_variant != "plain" else [])
            for v, label in icos:  # the recommended variant above the title's minimum size, plain below it
                sizes = [s for s in ICO_SIZES if s in finished["plain"]]
                ims = [finished[v][s] if s in finished[v] else finished["plain"][s] for s in sizes]
                p = out / f"{label}.ico"
                ims[0].save(p, sizes=[(s, s) for s in sizes], append_images=ims[1:])
                files.setdefault("ico", {})[label] = str(p)
            plain_resize = lambda s: np.asarray(_img(art).resize((s, s), Image.LANCZOS)) / 255
            sharp = {s: round(finish.acutance(np.asarray(finished["plain"][s]) / 255) / finish.acutance(plain_resize(s)), 3)
                     for s in (256, 64, 16) if s in finished["plain"]}
            rec.note("finish", f"{name}: sharpness vs plain resize", gain=sharp)
            icons.append({"name": name, "recommended": rec_variant, "files": files, "verdict": verdict,
                          "recomposition": None if rc is None else {
                              "label": rc["label"], "appropriate": rc["verdict"]["appropriate"],
                              "why": rc["verdict"]["why"], "notes": rc["notes"], "alternatives": rc["alternatives"],
                              "choice": len(rc["alternatives"]) > 0}})
    if not rows:
        raise ValueError("no full-bleed art among the inputs")
    compose.contact(rows).save(out / "contact.png")
    rec.save(out / "record.json")
    return {"icons": icons, "messages": msgs, "contact": str(out / "contact.png"), "record": str(out / "record.json"),
            "title": str(out / "title.png") if lockup is not None else None}
