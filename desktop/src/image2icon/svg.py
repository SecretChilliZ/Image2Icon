"""SVG writing: path data from fitted segments, and the document wrapper."""
from __future__ import annotations

import numpy as np

from .types import Seg


def fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def path_d(loops: list[list[Seg]]) -> str:
    """One path `d` for many closed loops (use fill-rule evenodd so holes need no winding care)."""
    out = []
    for segs in loops:
        out.append(f"M{fmt(segs[0].p0[0])} {fmt(segs[0].p0[1])}")
        for k, s in enumerate(segs):
            x, y = fmt(s.p1[0]), fmt(s.p1[1])
            if s.kind == "L":
                if k < len(segs) - 1:  # the closing line is drawn by Z
                    out.append(f"L{x} {y}")
            elif s.kind == "A":
                half = float(np.hypot(*(s.p1 - s.p0))) / 2
                r = s.r
                if np.sqrt(max(r * r - half * half, 0)) < 0.5:
                    # Near-semicircle: rounding r would move the bulge by up to ~sqrt(r * 0.01) px. Write r just
                    # under the half chord; renderers scale it up to exactly half (SVG arc out-of-range rule).
                    r = half - 0.01
                out.append(f"A{fmt(r)} {fmt(r)} 0 {s.large} {s.sweep} {x} {y}")
            else:
                out.append(f"C{fmt(s.c1[0])} {fmt(s.c1[1])} {fmt(s.c2[0])} {fmt(s.c2[1])} {x} {y}")
        out.append("Z")
    return "".join(out)


def hexc(rgb) -> str:
    v = np.clip(np.round(np.asarray(rgb, float) * 255), 0, 255).astype(int)
    return "#%02x%02x%02x" % tuple(v[:3])


def shape(d: str, paint, uid: str, width: int, height: int) -> tuple[str, str]:
    """(defs, body) for one painted shape. Linear + radial uses a clip path around two rects, so the edge is
    anti-aliased once."""
    if paint.kind == "flat":
        return "", f'<path fill="{hexc(paint.colour)}" fill-rule="evenodd" d="{d}"/>'
    stops = "".join(f'<stop offset="{fmt(t)}" stop-color="{hexc(c)}"/>' for t, c in paint.stops)
    defs = (f'<linearGradient id="{uid}l" gradientUnits="userSpaceOnUse" x1="{fmt(paint.p1[0])}" '
            f'y1="{fmt(paint.p1[1])}" x2="{fmt(paint.p2[0])}" y2="{fmt(paint.p2[1])}">{stops}</linearGradient>')
    if paint.kind == "linear":
        return defs, f'<path fill="url(#{uid}l)" fill-rule="evenodd" d="{d}"/>'
    from .paint import FALLOFF_F, FALLOFF_S
    col = hexc(paint.overlay)  # every stop keeps the overlay RGB, so fading never tints toward black
    rstops = "".join(f'<stop offset="{fmt(s)}" stop-color="{col}" stop-opacity="{f * paint.alpha:.3f}"/>'
                     for s, f in zip(FALLOFF_S, FALLOFF_F))
    defs += (f'<radialGradient id="{uid}r" gradientUnits="userSpaceOnUse" cx="{fmt(paint.centre[0])}" '
             f'cy="{fmt(paint.centre[1])}" r="{fmt(paint.radius)}">{rstops}</radialGradient>'
             f'<clipPath id="{uid}c"><path fill-rule="evenodd" clip-rule="evenodd" d="{d}"/></clipPath>')
    body = (f'<g clip-path="url(#{uid}c)"><rect width="{width}" height="{height}" fill="url(#{uid}l)"/>'
            f'<rect width="{width}" height="{height}" fill="url(#{uid}r)"/></g>')
    return defs, body


def document(body: str, width: int, height: int, defs: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">' + (f"<defs>{defs}</defs>" if defs else "") + body + "</svg>")
