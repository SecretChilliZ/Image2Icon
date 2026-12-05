"""Stage 4: trace each size to vector and pack all sizes + light/dark into one SVG."""
from __future__ import annotations

import re

import numpy as np
from PIL import Image
from scipy import ndimage

from ..project import SIZES, Project, StageError
from ..vectorize import trace_colour, trace_mask

_BODY = re.compile(r"<svg[^>]*>(.*)</svg>", re.S)

_CSS = (
    ".lt{fill:#000}.dk{fill:#fff;display:none}"
    "@media (prefers-color-scheme:dark){.lt{display:none}.dk{display:inline}}"
)
_CSS_SWITCH = (
    ".dk{display:none}@media (prefers-color-scheme:dark){.lt{display:none}.dk{display:inline}}"
)


def _trace_mono(img: Image.Image, trace_size: int) -> str:
    img = img.resize((trace_size, trace_size), Image.LANCZOS)
    alpha = ndimage.gaussian_filter(np.array(img.getchannel("A"), float), 0.7 * trace_size / 512)
    return trace_mask(alpha > 127, turd=max(4, trace_size // 128) ** 2 // 2)


def _standalone(defs: str, body: str, size: int, view: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {view} {view}">'
        f"{'<defs>' + defs + '</defs>' if defs else ''}{body}</svg>"
    )


def build_svg(project: Project) -> dict:
    info = project.require("variants", "image2icon variants")
    if not project.get("approved"):
        raise StageError("variants not approved; run `image2icon review --approve` (or pass --yes)")
    mono = info["mono"]
    same_art = mono or not info["border"]
    light = Image.open(project.path(info["files"]["light"]["png"])).convert("RGBA")
    dark = Image.open(project.path(info["files"]["dark"]["png"])).convert("RGBA")

    all_defs, symbols = [], []
    standalone = {}
    for size in SIZES:
        trace = min(1024, size * 2)  # trace at 2x so curves stay smooth when scaled
        if mono:
            shapes = _trace_mono(light, trace)
            inner = f'<g class="lt">{shapes}</g><g class="dk">{shapes}</g>'
            if size == 512:
                standalone["light"] = _standalone("", f'<g fill="#000">{shapes}</g>', 512, trace)
                standalone["dark"] = _standalone("", f'<g fill="#fff">{shapes}</g>', 512, trace)
        else:
            ldefs, lbody = trace_colour(light, trace, f"l{size}")
            if same_art:
                ddefs, dbody = ldefs, lbody
                inner = lbody
            else:
                ddefs, dbody = trace_colour(dark, trace, f"d{size}")
                inner = f'<g class="lt">{lbody}</g><g class="dk">{dbody}</g>'
            all_defs += [ldefs] + ([ddefs] if ddefs is not ldefs else [])
            if size == 512:
                standalone["light"] = _standalone(ldefs, lbody, 512, trace)
                standalone["dark"] = _standalone(ddefs, dbody, 512, trace)
        symbols.append(f'<symbol id="i{size}" viewBox="0 0 {trace} {trace}">{inner}</symbol>')

    css = _CSS if mono else ("" if same_art else _CSS_SWITCH)
    css = f"<style>{css}</style>" if css else ""
    main = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="512" height="512" viewBox="0 0 512 512">'
        f"{css}<defs>{''.join(all_defs)}{''.join(symbols)}</defs>"
        '<use href="#i512" xlink:href="#i512" width="512" height="512"/></svg>'
    )
    out = project.path("icon.svg")
    out.write_text(main, "utf-8")

    sizes_dir = project.path("sizes")
    sizes_dir.mkdir(exist_ok=True)
    files = {"svg": out.name, "themes": {}, "png": []}
    for theme, text in standalone.items():
        p = project.path(f"icon_{theme}.svg")
        p.write_text(text, "utf-8")
        files["themes"][theme] = p.name
    for size in SIZES:
        for theme, src in (("light", light), ("dark", dark)):
            name = f"{theme}_{size}.png"
            src.resize((size, size), Image.LANCZOS).save(sizes_dir / name)
            files["png"].append(f"sizes/{name}")
    project.set("package", files)
    return files
