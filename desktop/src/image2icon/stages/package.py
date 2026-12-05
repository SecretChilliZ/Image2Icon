"""Stage 4: trace each size to vector and pack all sizes + light/dark into one SVG."""
from __future__ import annotations

import re

import vtracer
from PIL import Image

from ..project import SIZES, Project, StageError

_BODY = re.compile(r"<svg[^>]*>(.*)</svg>", re.S)

_CSS = (
    ".lt{fill:#000}.dk{fill:#fff;display:none}"
    "@media (prefers-color-scheme:dark){.lt{display:none}.dk{display:inline}}"
)


def _trace(img: Image.Image, size: int, strip_fill: bool) -> str:
    img = img.resize((size, size), Image.LANCZOS)
    svg = vtracer.convert_pixels(img.tobytes(), size, size)
    body = _BODY.search(svg).group(1)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()
    if strip_fill:
        body = re.sub(r'\sfill="[^"]*"', "", body)
    return body


def _standalone(body: str, size: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}">{body}</svg>'
    )


def build_svg(project: Project) -> dict:
    info = project.require("variants", "image2icon variants")
    if not project.get("approved"):
        raise StageError("variants not approved; run `image2icon review --approve` (or pass --yes)")
    mono = info["mono"]
    light = Image.open(project.path(info["files"]["light"]["png"])).convert("RGBA")
    dark = Image.open(project.path(info["files"]["dark"]["png"])).convert("RGBA")

    symbols = []
    standalone = {"light": "", "dark": ""}
    for size in SIZES:
        if mono:
            shapes = _trace(light, size, strip_fill=True)
            inner = f'<g class="lt">{shapes}</g><g class="dk">{shapes}</g>'
            if size == 512:
                standalone["light"] = _standalone(f'<g fill="#000">{shapes}</g>', size)
                standalone["dark"] = _standalone(f'<g fill="#fff">{shapes}</g>', size)
        else:
            inner = _trace(light, size, strip_fill=False)
            if size == 512:
                standalone["light"] = _standalone(inner, size)
                standalone["dark"] = _standalone(_trace(dark, size, strip_fill=False), size)
        symbols.append(f'<symbol id="i{size}" viewBox="0 0 {size} {size}">{inner}</symbol>')

    css = f"<style>{_CSS}</style>" if mono else ""
    main = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="512" height="512" viewBox="0 0 512 512">'
        f"{css}<defs>{''.join(symbols)}</defs>"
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
