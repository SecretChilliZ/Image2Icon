"""Title recomposition, used only when the intact title (the lockup) fails placement; the lockup itself is never
modified. Steps: split the lockup into its lines (only if they separate cleanly), clean each recomposed part up
(old shadow stripped, shadow redrawn from a model fitted on the lockup, specks dropped, centred on its letters),
search single-part and split layouts, and simplify parts for small sizes."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage, optimize

from . import compose
from .colour import srgb_to_oklab
from .types import Record

OVERLAP = 0.5  # pieces whose vertical extents overlap by more than this share of the shorter one share a line
ORPHAN = 0.002  # pieces smaller than this share of all letter pixels are specks: dropped
STYLE_SIM = 0.5  # lines at least this similar in style (openness, dark ink) read as one phrase: kept together
MIN_GAP = 2  # px between lines' letters (at WORK_PX), so each part's anti-aliased rim is its own
WORK_PX = 1024  # recomposition works at most this wide: titles are never drawn wider (icons are <= 1024 px)


def body(t: np.ndarray) -> np.ndarray:
    """Letter pixels of a title RGBA (float). Opaque pixels are letters, unless the data shows a soft halo (a
    shadow or glow) clearly darker than the letters: then opaque pixels of the halo's lightness are halo too,
    cut midway between the two measured levels. Small gaps closed; opaque enclosed areas (dark letters on a
    plaque) filled; transparent counters stay open."""
    a = t[..., 3]
    opaque = a > 0.97
    if not opaque.any():
        opaque = a > 0.5
    b = opaque
    soft = (a > 0.05) & ~opaque
    if opaque.any() and soft.sum() > 0.1 * opaque.sum():
        lum = srgb_to_oklab(t[..., :3])[..., 0]
        halo, letters = float(np.median(lum[soft])), float(np.percentile(lum[opaque], 10))
        if letters > halo + 0.1:
            b = opaque & (lum > (halo + letters) / 2)
    b = ndimage.binary_closing(np.pad(b, 3), iterations=2)[3:-3, 3:-3]
    return b | (ndimage.binary_fill_holes(b) & opaque)


def centre_on_letters(t: np.ndarray, b: np.ndarray | None = None) -> np.ndarray:
    """Pad transparent columns so the letters, not the offset shadow, are horizontally centred. Content is
    untouched."""
    b = body(t) if b is None else b
    xs = np.nonzero(b.any(0))[0]
    if not len(xs):
        return t
    shift = round((xs[0] + xs[-1] + 1) - t.shape[1])  # letters' centre minus canvas centre, doubled
    pad = ((0, 0), (0, shift), (0, 0)) if shift > 0 else ((0, 0), (-shift, 0), (0, 0))
    return np.pad(t, pad)


def shadow_model(t: np.ndarray, b: np.ndarray, q: float = 0.25) -> dict | None:
    """The lockup's drop shadow as opacity * blur(shift(grow(letters))), the usual drop-shadow recipe, fitted at
    scale q on the alpha outside the letters: offset dx, dy, blur sigma and spread in title px, opacity, RMS.
    The spread term halves the error on a real logo (0.043 -> 0.021) against a plain blurred copy. None when
    there are no letters or no alpha outside them to fit."""
    if not b.any():
        return None
    h, w = max(8, round(t.shape[0] * q)), max(8, round(t.shape[1] * q))
    small = lambda m: np.asarray(Image.fromarray(m.astype(np.float32), "F").resize((w, h), Image.BOX))
    letters, alpha = small(b), small(t[..., 3])
    outside = small(~ndimage.binary_dilation(b, iterations=3)) > 0.99
    target, dist = alpha[outside], ndimage.distance_transform_edt(letters < 0.5)
    if not outside.any() or target.max() < 0.02:
        return None

    def fit(p):
        grown = np.clip(p[3] + 0.5 - dist, 0, 1)
        s = ndimage.gaussian_filter(ndimage.shift(grown, (p[1], p[0]), order=1), max(p[2], 0.3))[outside]
        o = float(np.clip(s @ target / max(s @ s, 1e-9), 0, 1))
        return o * s - target, o

    runs = [optimize.least_squares(lambda p: fit(p)[0], p0, bounds=([-40, -40, 0.3, 0], [40, 40, 60, 40]))
            for p0 in ([0, 4, 4, 0], [0, 4, 2, 3], [0, 4, 4, 6])]
    p = min(runs, key=lambda r: r.cost).x
    res, o = fit(p)
    return {"dx": round(float(p[0]) / q, 2), "dy": round(float(p[1]) / q, 2), "sigma": round(float(p[2]) / q, 2),
            "spread": round(float(p[3]) / q, 2), "opacity": round(o, 3),
            "rms": round(float(np.sqrt(np.square(res).mean())), 4)}


def _grown(b: np.ndarray, m: dict) -> np.ndarray:
    return np.clip(m["spread"] + 0.5 - ndimage.distance_transform_edt(~b), 0, 1).astype(np.float32)


def _shadow(b: np.ndarray, m: dict) -> np.ndarray:
    return m["opacity"] * ndimage.gaussian_filter(ndimage.shift(_grown(b, m), (m["dy"], m["dx"]), order=1), m["sigma"])


def letters_alpha(t: np.ndarray, b: np.ndarray, m: dict | None) -> np.ndarray:
    """The letters' own alpha near their edge: the drop shadow unmixed out of the observed alpha
    (a = ab + (1 - ab) * S), so edges carry no shadow; zero beyond 1.5 px of the letters."""
    a = t[..., 3]
    if m is not None:
        S = _shadow(b, m)
        a = np.clip((a - S) / np.maximum(1 - S, 1e-3), 0, 1)
    return a * (ndimage.distance_transform_edt(~b) <= 1.5)


def lines(b: np.ndarray, rec: Record) -> list[np.ndarray]:
    """Letter masks grouped into lines (top to bottom): each piece, tallest first, joins the line it overlaps
    most vertically (more than OVERLAP of the shorter), else starts one. Specks under ORPHAN are dropped."""
    lab, n = ndimage.label(b)
    sizes = ndimage.sum(b, lab, range(1, n + 1))
    rows = [(o[0].start, o[0].stop) for o in ndimage.find_objects(lab)]
    keep = [i for i in range(n) if sizes[i] >= ORPHAN * sizes.sum()]
    found: list[list] = []  # [top, bottom, pieces]; tallest pieces first, so small ones (an apostrophe that
    for i in sorted(keep, key=lambda i: rows[i][0] - rows[i][1]):  # touches two lines' rows) join only the best
        (a0, a1), best, ratio = rows[i], None, OVERLAP
        for ln in found:
            r = (min(a1, ln[1]) - max(a0, ln[0])) / min(a1 - a0, ln[1] - ln[0])
            if r > ratio:
                best, ratio = ln, r
        if best is None:
            found.append([a0, a1, [i]])
        else:
            best[0], best[1] = min(best[0], a0), max(best[1], a1)
            best[2].append(i)
    masks = [np.isin(lab, [i + 1 for i in ln[2]]) for ln in sorted(found)]
    rec.note("recompose", f"{len(masks)} line(s) in the lockup", specks_dropped=n - len(keep))
    return masks


def style(t: np.ndarray, groups: list[np.ndarray]) -> tuple[list[dict], np.ndarray]:
    """Per line: openness (transparent share of its filled outline: a solid plaque has no windows, lettering
    does) and dark-ink share; and pairwise similarity 0..1. Alike lines read as one phrase."""
    lum = srgb_to_oklab(t[..., :3])[..., 0]
    feats = []
    for g in groups:
        h = int(np.ptp(np.nonzero(g.any(1))[0])) + 1
        r = max(2, round(0.08 * h))
        foot = ndimage.binary_fill_holes(ndimage.binary_closing(np.pad(g, r + 1), iterations=r))[r + 1:-r - 1, r + 1:-r - 1]
        feats.append({"openness": round(float(1 - g.sum() / foot.sum()), 3), "dark": round(float((lum[g] < 0.35).mean()), 3)})
    n = len(feats)
    sim = np.array([[np.exp(-(((feats[i]["openness"] - feats[j]["openness"]) / 0.1) ** 2
                               + ((feats[i]["dark"] - feats[j]["dark"]) / 0.15) ** 2) / 2) for j in range(n)] for i in range(n)])
    return feats, sim


def part(t: np.ndarray, sel: np.ndarray, m: dict | None) -> np.ndarray:
    """One recomposed part as tight RGBA: the letters in `sel` with their own anti-aliased rim, the old shadow
    stripped, a fresh shadow drawn from the model, centred on its letters."""
    pad = 2 if m is None else int(np.ceil(max(abs(m["dx"]), abs(m["dy"])) + m["spread"] + 3 * m["sigma"])) + 2
    t, sel = np.pad(t, ((pad, pad), (pad, pad), (0, 0))), np.pad(sel, pad)
    ab = letters_alpha(t, body(t), m) * (ndimage.distance_transform_edt(~sel) <= 1.5)  # the old shadow unmixed out
    a = ab if m is None else ab + (1 - ab) * _shadow(sel, m)
    rgb = t[..., :3] * (ab / np.maximum(a, 1e-6))[..., None]  # the shadow is black
    ys, xs = np.nonzero(a > 0.02)
    box = np.s_[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return centre_on_letters(np.dstack([rgb, a])[box], sel[box])


def candidates(t: np.ndarray, rec: Record) -> list[dict] | None:
    """Recomposed titles: each contiguous run of lines alone, and each top/bottom split. None, with the reason
    logged, if the lockup does not split cleanly. Works at most WORK_PX wide: no title is drawn wider."""
    if t.shape[1] > WORK_PX:
        t = compose._resize_rgba(t, WORK_PX, round(WORK_PX * t.shape[0] / t.shape[1]))
    b = body(t)
    groups = lines(b, rec)
    if len(groups) < 2:
        rec.note("recompose", "not dissectable: the lines are joined (one piece of letters spans them)")
        return None
    for k, g in enumerate(groups):
        others = np.any([o for j, o in enumerate(groups) if j != k], axis=0)
        gap = float(ndimage.distance_transform_edt(~others)[g].min())
        if gap < MIN_GAP:
            rec.note("recompose", f"not dissectable: line {k + 1} is {gap:.1f}px from another (minimum {MIN_GAP})")
            return None
    feats, sim = style(t, groups)
    alike = [(i, j) for i in range(len(groups)) for j in range(i + 1, len(groups)) if sim[i, j] >= STYLE_SIM]
    rec.note("recompose", "line styles", lines=feats, similarity=np.round(sim, 2).tolist(),
             alike=[[i + 1, j + 1] for i, j in alike])
    m = shadow_model(t, b)
    rec.note("recompose", "shadow model fitted on the lockup" if m else "no shadow to model", **(m or {}))
    width = lambda g: float(np.ptp(np.nonzero(g.any(0))[0]) + 1)
    full = width(b)
    cache: dict[tuple, np.ndarray] = {}

    def make(ix):
        if ix not in cache:
            cache[ix] = part(t, np.any([groups[i] for i in ix], axis=0), m)
        return cache[ix]

    rel = lambda ix: width(np.any([groups[i] for i in ix], axis=0)) / full  # letters' width share of the lockup's
    n, out = len(groups), []
    for i in range(n):
        for j in range(i + 1, n + 1):
            if (i, j) != (0, n):
                ix = tuple(range(i, j))
                parted = [(a + 1, b + 1) for a, b in alike if (a in ix) != (b in ix)]
                out.append({"kind": "single", "lines": [k + 1 for k in ix], "parts": [make(ix)], "rel": [rel(ix)],
                            "separates": parted, "shadow": m})
    for k in range(1, n):
        top, bot = tuple(range(k)), tuple(range(k, n))
        parted = [(a + 1, b + 1) for a, b in alike if (a < k) != (b < k)]
        out.append({"kind": "split", "lines": [[i + 1 for i in top], [i + 1 for i in bot]],
                    "parts": [make(top), make(bot)], "rel": [rel(top), rel(bot)], "separates": parted, "shadow": m})
    return out


def _label(c: dict) -> str:
    if c["kind"] == "single":
        return f"lockup modified: line{'s' if len(c['lines']) > 1 else ''} {'-'.join(map(str, c['lines'][::max(1, len(c['lines']) - 1)]))} only"
    top, bot = c["lines"]
    return f"lockup split: line {'-'.join(map(str, top[::max(1, len(top) - 1)]))} top, " \
           f"line {'-'.join(map(str, bot[::max(1, len(bot) - 1)]))} bottom"


def _split(art: np.ndarray, c: dict, parts: list, maps: tuple, budget: float | None) -> tuple[list, dict]:
    """Both halves at one shared letter scale, top half in the upper half, bottom in the lower, not colliding,
    together hiding no more than `budget`. Largest passing scale, else the least bad."""
    (top, bot), (rt, rb) = parts, c["rel"]
    tried = []
    for w in compose.WIDTHS:  # the wider half's width; the other follows at the same letter scale
        scale = w / max(rt, rb)
        wt, wb = scale * rt, scale * rb
        _, vt = compose.place(art, top, Record(), "top", widths=(wt,), min_width=compose.MIN_WIDTH * rt, maps=maps)
        _, vb = compose.place(art, bot, Record(), "bottom", widths=(wb,), min_width=compose.MIN_WIDTH * rb, maps=maps)
        why = [f"top: {r}" for r in vt["why"]] + [f"bottom: {r}" for r in vb["why"]]
        if vt["at"][1] + wt * top.shape[0] / top.shape[1] > vb["at"][1]:
            why.append("the halves collide")
        hidden = vt["hidden"] + vb["hidden"]
        if budget is not None and hidden > budget:
            why.append(f"hides {hidden:.1%} of the image's focus and detail (limit {budget:.1%})")
        v = {"appropriate": not why, "why": why, "width": w, "scale": round(scale, 3), "hidden": round(hidden, 4),
             "score": max(vt["score"], vb["score"]), "placements": [(wt, vt["at"][1]), (wb, vb["at"][1])]}
        tried.append(v)
        if v["appropriate"]:
            return v["placements"], v
    v = min(tried, key=lambda v: v["score"])
    return v["placements"], v


def recompose(art: np.ndarray, cands: list[dict], rec: Record, budget: float | None = None,
              keep_phrase: bool = True) -> dict:
    """Best recomposition for this art. Each candidate must pass placement, hide no more of the image than
    `budget` (what the intact title's compromise hid) and keep its letters at least MIN_WIDTH of the lockup's
    scale. Among passing ones: those that keep alike lines together first (the tool cannot read, so style
    stands in for phrase), then the largest letter scale (legibility per occlusion spent), then the split
    before single lines in reading order. If none passes, the least bad, flagged; several passing options are
    flagged as a choice. Separating alike lines (dropping or splitting them) breaks a phrase: with keep_phrase
    such an option can be an alternative but is never judged appropriate."""
    maps, results = compose.cost_map(art), []
    small = lambda t: compose._resize_rgba(t, 512, max(1, round(512 * t.shape[0] / t.shape[1])))
    for c in cands:  # search on small copies; apply_parts draws the full parts
        parts = [small(p) for p in c["parts"]]
        if c["kind"] == "single":
            _, v = compose.place(art, parts[0], Record(), maps=maps, min_width=compose.MIN_WIDTH * c["rel"][0],
                                 max_hidden=budget)
            v["scale"] = round(v["width"] / c["rel"][0], 3)
            placements = [(v["width"], v["at"][1])]
        else:
            placements, v = _split(art, c, parts, maps, budget)
        rank = (0,) if c["kind"] == "split" else (1, c["lines"][0]) if len(c["lines"]) == 1 else (2, c["lines"][0])
        results.append({**c, "label": _label(c), "verdict": v, "placements": placements, "rank": rank})
    passing = sorted((r for r in results if r["verdict"]["appropriate"]),
                     key=lambda r: (bool(r["separates"]), -r["verdict"]["scale"], r["rank"]))
    best = passing[0] if passing else min(results, key=lambda r: r["verdict"]["score"])
    if keep_phrase and best["separates"] and best["verdict"]["appropriate"]:
        best["verdict"] = {**best["verdict"], "appropriate": False,
                           "why": ["separates lines that look like one phrase (same style)"]}
        passing = [r for r in passing if r is not best] + [best]  # still offered, last
    best["out"] = apply_parts(art, best)
    best["alternatives"] = [r["label"] for r in passing if r is not best]
    best["notes"] = [f"separates lines {a} and {b}, which look alike (one phrase?)" for a, b in best["separates"]]
    rec.note("recompose", best["label"] + ("" if best["verdict"]["appropriate"] else ": best attempt, not appropriate"),
             why=best["verdict"]["why"], notes=best["notes"], budget=budget, hidden=best["verdict"]["hidden"],
             letter_scale=best["verdict"]["scale"], alternatives=best["alternatives"], choice=len(passing) > 1,
             candidates=[{"label": r["label"], "appropriate": r["verdict"]["appropriate"], "scale": r["verdict"]["scale"],
                          "hidden": r["verdict"]["hidden"], "separates": r["separates"]} for r in results])
    return best


def simplify(t: np.ndarray, px_per_out: float, stroke: float = 0.6) -> tuple[np.ndarray, int]:
    """For small sizes: an outer stroke `stroke` output px wide in the letters' outline colour, and a stronger
    shadow, so the letters keep their edge after downscaling. Returns (RGBA, padding added per side)."""
    r = stroke * px_per_out
    pad = int(np.ceil(r)) + 2
    t = np.pad(t, ((pad, pad), (pad, pad), (0, 0)))
    b = body(t)
    dist = ndimage.distance_transform_edt(~b)
    rim = b & ~ndimage.binary_erosion(b, iterations=max(2, round(r)))
    lum = srgb_to_oklab(t[..., :3])[..., 0]
    dark = rim & (lum < 0.35)
    ink = np.median(t[..., :3][dark if dark.any() else rim], axis=0)
    ab = t[..., 3] * (dist <= 1.5)
    st = np.clip(r + 0.5 - dist, 0, 1) * (dist > 0)
    sh = np.clip(1.5 * t[..., 3] * (dist > 1.5), 0, 1)
    a_low = st + (1 - st) * sh  # stroke over the shadow (black)
    rgb_low = ink * (st / np.maximum(a_low, 1e-6))[..., None]
    a = ab + (1 - ab) * a_low
    rgb = (t[..., :3] * ab[..., None] + rgb_low * (a_low * (1 - ab))[..., None]) / np.maximum(a, 1e-6)[..., None]
    return np.dstack([np.clip(rgb, 0, 1), a]), pad


def apply_parts(art: np.ndarray, c: dict, simple: bool = False) -> np.ndarray:
    """Composite a recomposition's parts at their placements; `simple` simplifies each for this output size."""
    s, out = art.shape[0], art
    for t, (w, y) in zip(c["parts"], c["placements"]):
        if simple:
            t2, pad = simplify(t, t.shape[1] / (w * s))
            y, w, t = y - pad * w / t.shape[1], w * t2.shape[1] / t.shape[1], t2
        out, _ = compose.apply(out, t, w, y)
    return out


VEC_KMAX = 4  # most colour regions a title is vectorised into
VEC_NOISE = 0.03  # Oklab RMS within regions below which more regions add nothing
VEC_GAIN = 0.75  # a further region must cut the within-region RMS to below this share
SHADOW_FIT = 0.05  # a fitted shadow model with RMS above this is not drawn


def _clusters(lab: np.ndarray, rec: Record) -> np.ndarray:
    """Colour centres for the letters, k chosen by the data: add a region while it cuts the within-region RMS
    clearly (VEC_GAIN) and the RMS is above noise (VEC_NOISE)."""
    from scipy.cluster.vq import kmeans2
    rng = np.random.default_rng(0)
    pts = lab[rng.choice(len(lab), min(len(lab), 20000), replace=False)]
    best, rms = pts.mean(0, keepdims=True), float(np.sqrt(((pts - pts.mean(0)) ** 2).sum(1).mean()))
    for k in range(2, VEC_KMAX + 1):
        if rms <= VEC_NOISE:
            break
        cents, lab_k = kmeans2(pts, k, minit="++", seed=1)
        r = float(np.sqrt(((pts - cents[lab_k]) ** 2).sum(1).mean()))
        if r > VEC_GAIN * rms:
            break
        best, rms = cents, r
    rec.note("vector", f"{len(best)} colour region(s) in the title", rms=round(rms, 4))
    return best


def vectorise(t: np.ndarray, m: dict | None, rec: Record, uid: str = "t", tol: float = 0.5) -> dict:
    """Title RGBA -> vector group in the title's pixel space: {"defs", "body", "w", "h", "score"}. The letters'
    silhouette is filled with the colour region that dominates its outline; every other region is stacked on top
    (largest first) with its own fitted paint; the drop shadow becomes an SVG filter if the model fits."""
    from . import contour, harness, paint, svg, symmetry
    h, w = t.shape[:2]
    b = body(t)
    if not b.any():
        rec.note("vector", "no letters to vectorise")
        return {"defs": "", "body": "", "w": w, "h": h}
    lab = srgb_to_oklab(t[..., :3])
    cents = _clusters(lab[b], rec)
    near = np.argmin(((lab[..., None, :] - cents[None, None]) ** 2).sum(-1), -1)
    rim = b & ~ndimage.binary_erosion(b, iterations=2)
    base = int(np.bincount(near[rim], minlength=len(cents)).argmax())
    fits = m is not None and m["opacity"] > 0.05 and m["rms"] <= SHADOW_FIT
    sil = letters_alpha(t, b, m if fits else None)  # the letters' own soft edge, shadow unmixed out

    def path(field):
        loops = contour.loops(field, min_area=9.0)
        return svg.path_d(symmetry.fit_loops(loops, None, tol, rec)) if loops else ""

    defs, layers = [], []
    d_sil = path(sil)
    base_field = ndimage.gaussian_filter(((near == base) & b).astype(float), 1.0)
    p = paint.fit_paint(t[..., :3], paint.inner_mask(base_field), rec)  # the base region's own colours
    df, bf = svg.shape(d_sil, p, f"{uid}0", w, h)
    defs.append(df)
    layers.append(bf.replace("<path ", f'<path id="{uid}s" ', 1) if bf.startswith("<path") else bf)
    order = sorted((k for k in range(len(cents)) if k != base), key=lambda k: -int((b & (near == k)).sum()))
    for i, k in enumerate(order, 1):
        field = ndimage.gaussian_filter(((near == k) & b).astype(float), 1.0)  # smooth away grain and cracks
        d = path(field)
        if d:
            df, bf = svg.shape(d, paint.fit_paint(t[..., :3], paint.inner_mask(field), rec), f"{uid}{i}", w, h)
            defs.append(df)
            layers.append(bf)
    shadow = ""
    if fits:  # the grown letters as an exact path (round growth), then blur, offset and opacity as a filter
        pad = round(abs(m["dx"]) + abs(m["dy"]) + 3 * m["sigma"]) + 2
        defs.append(f'<filter id="{uid}f" filterUnits="userSpaceOnUse" x="{-pad}" y="{-pad}" width="{w + 2 * pad}" '
                    f'height="{h + 2 * pad}"><feGaussianBlur in="SourceAlpha" stdDeviation="{m["sigma"]:.2f}"/>'
                    f'<feOffset dx="{m["dx"]:.2f}" dy="{m["dy"]:.2f}"/>'
                    f'<feComponentTransfer><feFuncA type="linear" slope="{m["opacity"]:.3f}"/></feComponentTransfer></filter>')
        shadow = f'<path fill="#000" filter="url(#{uid}f)" fill-rule="evenodd" d="{path(_grown(b, m))}"/>'
    out = {"defs": "".join(defs), "body": shadow + "".join(layers), "w": w, "h": h}
    if harness.have_rsvg():
        ref = np.round(np.clip(t, 0, 1) * 255).astype(np.uint8)
        s = harness.score(svg.document(out["body"], w, h, out["defs"]), ref)
        out["score"] = {k: s[k] for k in ("iou", "boundary_p95", "de_mean", "segments", "bytes")}
        rec.note("vector", "title vectorised", shadow=bool(shadow), **out["score"])
    return out
