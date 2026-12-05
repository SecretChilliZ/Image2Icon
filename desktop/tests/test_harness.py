from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from image2icon import harness

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
needs_rsvg = pytest.mark.skipif(not harness.have_rsvg(), reason="rsvg-convert not installed")
needs_reference = pytest.mark.skipif(not (SAMPLES / "reference" / "antigravity").is_dir(),
                                     reason="third-party benchmark art is not published with the repo")


def test_count_path():
    d = "M0 0 10 0 L10 10 H0 V5 C1 1 2 2 3 3 S4 4 5 5 Q6 6 7 7 A1 1 0 0 1 9 9 Z"
    assert harness.count_path(d) == {"lines": 4, "cubics": 2, "quads": 1, "arcs": 1}


def test_structure_counts_only_painted():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><defs>
      <linearGradient id="unused"/><radialGradient id="g"/>
      <clipPath id="c"><path d="M0 0 L5 5"/></clipPath><path id="dup" d="M0 0 C1 1 2 2 3 3"/></defs>
      <path fill="url(#g)" clip-path="url(#c)" d="M0 0 L1 1 L2 2"/></svg>"""
    s = harness.structure(svg)
    assert (s["paths"], s["lines"], s["cubics"], s["gradients"]) == (2, 3, 0, 1)


def test_edge_points_pixel_convention():
    alpha = np.zeros((12, 12), np.uint8)
    alpha[2:8, 3:9] = 255  # pixels 3..8 cover x in [3, 9]
    pts = harness.edge_points(alpha)
    assert np.isclose(pts[:, 0].min(), 3) and np.isclose(pts[:, 0].max(), 9)
    assert np.isclose(pts[:, 1].min(), 2) and np.isclose(pts[:, 1].max(), 8)


@needs_rsvg
def test_score_identical_square():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect x="10" y="10" width="20" height="20" fill="#3366cc"/></svg>'
    ref = harness.render(svg, 40, 40)
    s = harness.score(svg, ref)
    assert s["iou"] == 1 and s["boundary_p95"] < 0.05 and s["de_mean"] < 1e-3


@needs_rsvg
@needs_reference
def test_reference_benchmark_reproduces():
    """M0 acceptance: a benchmark SVG against its own PNG."""
    ref_dir = SAMPLES / "reference" / "antigravity"
    ref = np.array(Image.open(ref_dir / "antigravity-gradient-1000x1000.png").convert("RGBA"))
    s = harness.score((ref_dir / "antigravity-gradient-vector.svg").read_bytes(), ref)
    assert s["iou"] > 0.995 and s["boundary_p95"] < 0.5
    assert (s["paths"], s["cubics"], s["gradients"], s["bytes"]) == (1, 71, 1, 7462)


@needs_rsvg
@needs_reference
def test_m1_beats_reference_benchmark():
    """M1 acceptance: converting the benchmark PNG beats the reference SVG."""
    from image2icon.cli import convert
    ref = np.array(Image.open(SAMPLES / "reference" / "antigravity" / "antigravity-gradient-1000x1000.png").convert("RGBA"))
    s = harness.score(convert(ref), ref)
    assert s["iou"] >= 0.99 and s["segments"] <= 36 and s["bytes"] < 7462 and s["de_mean"] < 0.1589
