"""Quality harness: render SVG with rsvg-convert (the reference renderer) and score it against a raster."""
from __future__ import annotations

import io
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from skimage import measure

from .colour import srgb_to_oklab

_SVG = "{http://www.w3.org/2000/svg}"
_XLINK = "{http://www.w3.org/1999/xlink}href"
_URL = re.compile(r"url\(\s*['\"]?#([^)'\"\s]+)")
_TOKEN = re.compile(r"[MmZzLlHhVvCcSsQqTtAa]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_ARITY = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7, "z": 0}
_KIND = {"l": "lines", "h": "lines", "v": "lines", "c": "cubics", "s": "cubics", "q": "quads", "t": "quads",
         "a": "arcs"}
# Never painted unless referenced (by href, clip-path, mask, fill or stroke).
_NOT_PAINTED = {"defs", "clipPath", "mask", "symbol", "linearGradient", "radialGradient", "pattern",
                "marker", "style", "title", "desc", "metadata"}
_SHAPES = {"rect", "circle", "ellipse", "line", "polyline", "polygon"}


def have_rsvg() -> bool:
    return shutil.which("rsvg-convert") is not None


def render(svg: bytes | str, width: int, height: int) -> np.ndarray:
    """RGBA uint8 array of the SVG rendered by rsvg-convert at width x height."""
    data = svg.encode() if isinstance(svg, str) else svg
    png = subprocess.run(["rsvg-convert", "-w", str(width), "-h", str(height)], input=data,
                         capture_output=True, check=True).stdout
    return np.array(Image.open(io.BytesIO(png)).convert("RGBA"))


def count_path(d: str) -> dict:
    """Segment counts by kind for one path `d` string."""
    counts = {"lines": 0, "cubics": 0, "quads": 0, "arcs": 0}
    cmd, nums = None, []

    def flush():
        if cmd is None:
            return
        c = cmd.lower()
        groups = len(nums) // _ARITY[c] if _ARITY[c] else 0
        if c == "m":
            counts["lines"] += max(0, groups - 1)  # extra pairs after a moveto are implicit linetos
        elif c in _KIND:
            counts[_KIND[c]] += groups

    for tok in _TOKEN.findall(d):
        if tok.isalpha():
            flush()
            cmd, nums = tok, []
        else:
            nums.append(tok)
    flush()
    return counts


def structure(svg: bytes | str) -> dict:
    """Count only what is painted: elements outside defs, plus anything reachable through references."""
    root = ET.fromstring(svg)
    ids = {el.get("id"): el for el in root.iter() if el.get("id")}
    out = {"paths": 0, "shapes": 0, "lines": 0, "cubics": 0, "quads": 0, "arcs": 0, "gradients": 0}
    seen: set[int] = set()

    def refs(el):
        for key in ("clip-path", "mask", "fill", "stroke", "style"):
            yield from _URL.findall(el.get(key, ""))
        href = el.get("href") or el.get(_XLINK)
        if href and href.startswith("#"):
            yield href[1:]

    def visit(el, referenced=False):
        if id(el) in seen:
            return
        tag = el.tag.replace(_SVG, "")
        if tag in _NOT_PAINTED and not referenced:
            return
        seen.add(id(el))
        if tag in ("linearGradient", "radialGradient"):
            out["gradients"] += 1
        elif tag == "path":
            out["paths"] += 1
            for k, v in count_path(el.get("d", "")).items():
                out[k] += v
        elif tag in _SHAPES:
            out["shapes"] += 1
        for rid in refs(el):
            if rid in ids:
                visit(ids[rid], referenced=True)
        if tag not in ("linearGradient", "radialGradient"):
            for child in el:
                visit(child)

    visit(root)
    for style in root.iter(_SVG + "style"):  # class rules can reference paint servers too
        for rid in _URL.findall(style.text or ""):
            if rid in ids:
                visit(ids[rid], referenced=True)
    out["segments"] = out["lines"] + out["cubics"] + out["quads"] + out["arcs"]
    return out


def edge_points(alpha: np.ndarray, step: float = 0.25) -> np.ndarray:
    """Sub-pixel points (x, y) every `step` px along the alpha = 0.5 iso-contours (pixel i spans [i, i+1])."""
    pts = []
    for c in measure.find_contours(np.pad(alpha.astype(float) / 255, 1), 0.5):
        seg = np.diff(c, axis=0)
        s = np.concatenate([[0], np.cumsum(np.hypot(seg[:, 0], seg[:, 1]))])
        t = np.arange(0, s[-1], step) if s[-1] > 0 else [0.0]
        pts.append(np.c_[np.interp(t, s, c[:, 1]), np.interp(t, s, c[:, 0])] - 0.5)
    return np.concatenate(pts) if pts else np.empty((0, 2))


def score(svg: bytes | str, ref: np.ndarray) -> dict:
    """Score an SVG against a reference RGBA raster (uint8, H x W x 4) at the reference's size.

    Fidelity: alpha IoU, symmetric boundary distance (px), Oklab colour difference where both are opaque.
    Economy: painted segments by kind, gradients, bytes.
    """
    data = svg.encode() if isinstance(svg, str) else svg
    h, w = ref.shape[:2]
    out = render(data, w, h)
    a_ref, a_out = ref[..., 3] > 127, out[..., 3] > 127
    union = (a_ref | a_out).sum()
    iou = float((a_ref & a_out).sum() / union) if union else 1.0

    p_ref, p_out = edge_points(ref[..., 3]), edge_points(out[..., 3])
    if len(p_ref) and len(p_out):
        dists = np.concatenate([cKDTree(p_ref).query(p_out)[0], cKDTree(p_out).query(p_ref)[0]])
    else:
        dists = np.empty(0)
    solid = (ref[..., 3] > 230) & (out[..., 3] > 230)
    de = np.linalg.norm(srgb_to_oklab(ref[solid, :3] / 255) - srgb_to_oklab(out[solid, :3] / 255), axis=1)

    res = {
        "iou": round(iou, 4),
        "boundary_mean": round(float(dists.mean()), 3) if dists.size else 0.0,
        "boundary_p95": round(float(np.percentile(dists, 95)), 3) if dists.size else 0.0,
        "de_mean": round(float(de.mean()), 4) if de.size else None,
        "de_p95": round(float(np.percentile(de, 95)), 4) if de.size else None,
        "bytes": len(data),
    }
    res.update(structure(data))
    return res


def composite_error(svg: bytes | str, src_rgb: np.ndarray, bg: np.ndarray) -> dict:
    """For inputs without real alpha: render, composite over the modelled background (sRGB, as the source was
    anti-aliased) and compare with the source pixels everywhere. Not self-referential: a wrongly removed or
    kept region shows up here."""
    h, w = src_rgb.shape[:2]
    out = render(svg, w, h).astype(float) / 255
    a = out[..., 3:]
    comp = out[..., :3] * a + bg * (1 - a)
    de = np.linalg.norm(srgb_to_oklab(comp.reshape(-1, 3)) - srgb_to_oklab(src_rgb.reshape(-1, 3) / 255), axis=1)
    return {"src_de_mean": round(float(de.mean()), 4), "src_de_p95": round(float(np.percentile(de, 95)), 4),
            "src_de_p99": round(float(np.percentile(de, 99)), 4)}
