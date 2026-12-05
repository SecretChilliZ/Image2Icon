import numpy as np
from PIL import Image, ImageDraw

from image2icon import segment
from image2icon.cli import convert_file
from image2icon.types import Record


def sheet(path):
    """White JPEG with two black discs (each with a white hole) and a small 'label' bar under each."""
    ss, w, h = 4, 400, 220
    im = Image.new("L", (w * ss, h * ss), 255)
    d = ImageDraw.Draw(im)
    for cx in (100, 300):
        d.ellipse([(cx - 70) * ss, 20 * ss, (cx + 70) * ss, 160 * ss], fill=0)
        d.ellipse([(cx - 15) * ss, 75 * ss, (cx + 15) * ss, 105 * ss], fill=255)
        d.rectangle([(cx - 30) * ss, 190 * ss, (cx + 30) * ss, 200 * ss], fill=0)
    im.resize((w, h), Image.BOX).convert("RGB").save(path, quality=90)


def test_sheet_two_tone_labels_dropped(tmp_path):
    path = tmp_path / "sheet.jpg"
    sheet(path)
    rec = Record()
    results = convert_file(path, rec=rec)
    decisions = " | ".join(e["decision"] for e in rec.entries)
    assert len(results) == 2 and "two-tone" in decisions and "(sheet)" in decisions
    drop = next(e for e in rec.entries if "subject(s)" in e["decision"])
    assert drop["dropped_clusters"] == 2
    for res in results:
        assert res["svg"].count("M") == 2  # disc + hole, label gone


def test_background_prefers_constant():
    rgb = np.full((50, 80, 3), 0.9) + np.random.default_rng(1).normal(0, 0.003, (50, 80, 3))
    rec = Record()
    segment.background(rgb, rec)
    assert rec.entries[0]["decision"] == "background const"
