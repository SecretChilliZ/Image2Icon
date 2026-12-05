import numpy as np
from scipy import ndimage

from image2icon import compose, title
from image2icon.types import Record

GOLD = (0.8, 0.6, 0.3)

def lockup(joined=(), dy=6, sigma=3.0, spread=2.0, opacity=0.7):
    """Three lines: a plate (rows 20-90), letters (rows 70-160, one tall at the left), letters (rows 190-260),
    an apostrophe touching the rows of both first lines; soft drop shadow. `joined` lists line gaps (1: lines 1-2, 2: lines 2-3) bridged by an ornament."""
    h, w = 290, 420
    b = np.zeros((h, w), bool)
    b[20:90, 110:310] = True  # plate
    b[70:160, 30:80] = True  # tall first letter of line 2, rising beside the plate
    for x in range(100, 330, 50):
        b[100:160, x:x + 35] = True
        b[115:145, x + 10:x + 25] = False  # counters: lettering has windows, the plate has none
    b[60:100, 345:360] = True  # apostrophe: rows overlap both the plate and line 2
    for x in range(60, 360, 60):
        b[190:260, x:x + 40] = True
        b[205:245, x + 12:x + 28] = False
    if 1 in joined:
        b[85:105, 200:215] = True  # ornaments joining lines 1-2, 2-3
    if 2 in joined:
        b[155:195, 200:215] = True
    grown = np.clip(spread + 0.5 - ndimage.distance_transform_edt(~b), 0, 1)
    sh = opacity * ndimage.gaussian_filter(ndimage.shift(grown, (dy, 0), order=1), sigma)
    ab = ndimage.gaussian_filter(b.astype(float), 0.7)
    a = ab + (1 - ab) * sh
    rgb = np.array(GOLD) * (ab / np.maximum(a, 1e-6))[..., None]
    return np.dstack([rgb, a])


def busy_disc_art(s=256, r=0.3, seed=5):
    yy, xx = np.mgrid[0:s, 0:s] / s - 0.5
    art = np.dstack([0.25 + 0.1 * yy, 0.2 + 0 * yy, 0.35 - 0.1 * yy])
    disc = np.hypot(xx, yy) < r
    art[disc] = np.random.default_rng(seed).random((int(disc.sum()), 3))
    return art


def test_lines_and_shadow_model():
    """Three lines despite an apostrophe whose rows overlap both of the first two; the drop shadow's offset is
    recovered and the model renders it closely (blur, spread and opacity trade off against each other)."""
    t = lockup()
    rec = Record()
    assert len(title.lines(title.body(t), rec)) == 3
    m = title.shadow_model(t, title.body(t))
    assert abs(m["dy"] - 6) < 1.5 and abs(m["dx"]) < 1 and m["rms"] < 0.04, m  # opacity trades off with spread too


def test_joined_lines_stay_together_and_all_joined_is_not_dissectable():
    rec = Record()
    cands = title.candidates(lockup(joined=(2,)), rec)
    assert rec.entries[0]["decision"] == "2 line(s) in the lockup" and len(cands) == 3  # 1, 2-3, split
    rec = Record()
    assert title.candidates(lockup(joined=(1, 2)), rec) is None
    assert "not dissectable" in rec.entries[-1]["decision"]


def test_part_has_its_own_fresh_shadow_and_is_centred_on_letters():
    t = lockup()
    cands = title.candidates(t, Record())
    plate = next(c for c in cands if c["lines"] == [1])["parts"][0]
    b = title.body(plate)
    xs = np.nonzero(b.any(0))[0]
    assert abs((xs[0] + xs[-1] + 1) - plate.shape[1]) <= 1  # letters centred
    below = plate[np.nonzero(b.any(1))[0][-1] + 3:, xs[0] + 5:xs[-1] - 5, 3]
    assert below.max() > 0.3  # the shadow under the plate was redrawn, not cut


def test_style_marks_lettered_lines_alike_and_the_plate_apart():
    rec = Record()
    cands = title.candidates(lockup(), rec)
    styles = next(e for e in rec.entries if e["decision"] == "line styles")
    assert styles["alike"] == [[2, 3]]
    assert next(c for c in cands if c["lines"] == [2])["separates"] == [(2, 3)]
    assert next(c for c in cands if c["lines"] == [1])["separates"] == []


def test_recompose_respects_budget_style_then_scale():
    """The intact lockup fails; the recomposition passes, hides no more than the lockup's compromise, keeps
    alike lines together when any passing option does, and has the largest letter scale among those."""
    t = lockup()
    cands = title.candidates(t, Record())
    for r in (0.3, 0.36):
        art = busy_disc_art(r=r)
        _, v = compose.place(art, t, Record())
        assert not v["appropriate"]
        rec = Record()
        best = title.recompose(art, cands, rec, budget=v["hidden"])
        assert best["verdict"]["appropriate"] and best["verdict"]["hidden"] <= v["hidden"] + 1e-9
        cs = [c for c in rec.entries[-1]["candidates"] if c["appropriate"]]
        keep = [c for c in cs if not c["separates"]] or cs
        assert best["verdict"]["scale"] == max(c["scale"] for c in keep) and not (best["separates"] and keep != cs)
        assert best["out"].shape == art.shape


def test_recompose_never_recommends_dropping_part_of_a_phrase():
    """When every option separates alike lines (one phrase), it may be offered but is not
    appropriate; naming the lines (keep_phrase=False) is the user's choice and stands."""
    art = busy_disc_art(r=0.3)
    _, v = compose.place(art, lockup(), Record())
    singles = [{**c, "separates": [(1, 2)]} for c in title.candidates(lockup(), Record()) if c["kind"] == "single"]
    best = title.recompose(art, singles, Record(), budget=v["hidden"])
    assert not best["verdict"]["appropriate"] and "phrase" in best["verdict"]["why"][0]
    assert title.recompose(art, singles, Record(), budget=v["hidden"], keep_phrase=False)["verdict"]["appropriate"]


def test_simplify_adds_an_outline_for_small_sizes():
    plate = title.candidates(lockup(), Record())[0]["parts"][0]
    s, pad = title.simplify(plate, px_per_out=4.0)
    b = title.body(s)
    ring = (ndimage.distance_transform_edt(~b) > 0.5) & (ndimage.distance_transform_edt(~b) <= 1.5)
    orig = np.pad(plate[..., 3], pad)
    assert s[..., 3][ring].mean() > orig[ring].mean() + 0.1
