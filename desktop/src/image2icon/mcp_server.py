"""MCP server over the same library as the CLI, so an agent can analyse inputs, make icon sets, look at the
results and take the choices the pipeline flags (for example which recomposed title lines to use). The CLI stays
the reference interface; every tool here maps to a CLI command. Run: python3 -m image2icon.mcp_server (stdio)."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

import numpy as np
from mcp.server.fastmcp import FastMCP, Image as McpImage
from PIL import Image

from . import harness, iconset
from .cli import convert_file
from .types import Record

mcp = FastMCP("image2icon", instructions=(
    "Turn images into icons. Start with analyse: 'art' images (paintings, scenes, framed panels) go to make_icons; "
    "a subject on a plain or chroma background goes to convert_to_svg, or serves as the title of make_icons. "
    "make_icons returns each icon's recommendation with reasons, and any choice left open (alternatives): look "
    "at the contact sheet, then rerun with title_lines to take another option. If the title sits in the wrong "
    "place, say where: title_pos 'top' or 'bottom' is followed and recommended, with any concerns reported. "
    "Use view to inspect any output."))

LINES = re.compile(r"^\d+(-\d+)?(\|\d+(-\d+)?)?$")


def _file(path: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_file():
        raise ValueError(f"not a file: {path}")
    return p


def _png(im: Image.Image, max_px: int) -> McpImage:
    im = im.copy()
    im.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return McpImage(data=buf.getvalue(), format="png")


@mcp.tool()
def analyse(images: list[str]) -> list[dict]:
    """Say how each image would be treated, without writing anything: route 'art' (with its panels, for
    make_icons) or 'subject on background' / 'subject on chroma screen' (for convert_to_svg or as a title)."""
    out = []
    for path in images:
        a = iconset.analyse(_file(path))
        out.append({k: a[k] for k in ("image", "size", "route", "panels")})
    return out


@mcp.tool()
def make_icons(images: list[str], out_dir: str, title: str | None = None, title_pos: str = "auto",
               title_min_size: int = 128, title_lines: str | None = None, vector: bool = True) -> list:
    """Make icon sets from full-bleed art: PNG sizes 1024..16 (finished per size), a recommended and a plain
    .ico, and SVGs (art raster inside, title vector). With a title, it is placed where it covers the least
    subject and detail, centred; judged; recomposed from its lines if the intact title fails (title_pos auto
    only; 'top' or 'bottom' places it there as asked). Returns a JSON
    summary (recommendation, reasons, open choices, files) and the contact sheet (red = compromise, green =
    recommended). title_pos: auto, top or bottom. title_lines: '1', '2-3' or a split '1|2-3' to force a
    recomposition."""
    if title_pos not in ("auto", "top", "bottom"):
        raise ValueError("title_pos must be auto, top or bottom")
    if not 16 <= title_min_size <= 1024:
        raise ValueError("title_min_size must be between 16 and 1024")
    if title_lines is not None and not LINES.match(title_lines):
        raise ValueError("title_lines must look like '1', '2-3' or '1|2-3'")
    paths = [_file(p) for p in images]
    summary = iconset.run(paths, _file(title) if title else None, Path(out_dir).expanduser(), title_pos,
                          title_min_size, title_lines, vector, Record())
    brief = {"messages": summary["messages"], "contact": summary["contact"], "record": summary["record"],
             "icons": [{"name": i["name"], "recommended": i["recommended"],
                        "title_verdict": None if i["verdict"] is None else
                        {k: i["verdict"][k] for k in ("appropriate", "why", "width", "hidden")},
                        "recomposition": i["recomposition"],
                        "ico": i["files"].get("ico"),
                        "svg": {v: f.get("svg") for v, f in i["files"].items() if isinstance(f, dict) and "pngs" in f}}
                       for i in summary["icons"]]}
    return [json.dumps(brief, indent=1), _png(Image.open(summary["contact"]), 1600)]


@mcp.tool()
def convert_to_svg(image: str, out_dir: str, tol: float = 0.5, symmetry: bool = True) -> list[dict]:
    """Vectorise flat graphics (logos, glyphs, badges; one SVG per subject on a sheet) with lines, arcs and
    curves, symmetry snapped, paints fitted. Returns each SVG's path and its score against the source."""
    if not 0.05 <= tol <= 5:
        raise ValueError("tol must be between 0.05 and 5 px")
    src = _file(image)
    out = Path(out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    rec = Record()
    results = convert_file(src, tol, symmetry, rec)
    report = []
    for k, res in enumerate(results):
        p = out / (src.stem + (f"_{k + 1}" if len(results) > 1 else "") + ".svg")
        p.write_text(res["svg"], "utf-8")
        entry = {"svg": str(p)}
        if harness.have_rsvg():
            entry.update(harness.score(res["svg"], res["ref"]))
            if res["src"] is not None:
                entry.update(harness.composite_error(res["svg"], res["src"], res["bg"]))
        report.append(entry)
    rec.save(out / (src.stem + ".record.json"))
    return report


@mcp.tool()
def score_svg(svg: str, reference: str) -> dict:
    """Render an SVG with rsvg and score it against a reference raster: IoU, boundary error, colour error,
    segments and bytes."""
    if not harness.have_rsvg():
        raise ValueError("rsvg-convert not found")
    ref = np.round(iconset.load_rgba(_file(reference)) * 255).astype(np.uint8)
    return harness.score(_file(svg).read_bytes(), ref)


@mcp.tool()
def view(path: str, max_px: int = 768) -> McpImage:
    """Look at any image output (PNG, ICO at its largest size, or SVG rendered with rsvg), scaled to fit max_px."""
    p = _file(path)
    max_px = max(16, min(int(max_px), 2048))
    if p.suffix.lower() == ".svg":
        if not harness.have_rsvg():
            raise ValueError("rsvg-convert not found")
        return _png(Image.fromarray(harness.render(p.read_bytes(), max_px, max_px)), max_px)
    return _png(Image.open(p), max_px)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
