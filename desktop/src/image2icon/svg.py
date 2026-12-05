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


def document(body: str, width: int, height: int, defs: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">' + (f"<defs>{defs}</defs>" if defs else "") + body + "</svg>")
