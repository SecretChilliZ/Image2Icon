"""Stage 5: strip metadata, stamp tags, save to the internal store and/or export."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
from html import escape
from pathlib import Path

import numpy as np
from PIL import Image

from ..project import Project, StageError


def store_path() -> Path:
    home = os.environ.get("IMAGE2ICON_HOME")
    if home:
        base = Path(home)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home())) / "image2icon"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "image2icon"
    base.mkdir(parents=True, exist_ok=True)
    return base / "icons.db"


def strip_svg_metadata(svg: str) -> str:
    svg = re.sub(r"<\?xml.*?\?>", "", svg, flags=re.S)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    svg = re.sub(r"<metadata.*?</metadata>", "", svg, flags=re.S)
    svg = re.sub(r"<(title|desc)\b.*?</\1>", "", svg, flags=re.S)
    return svg.strip()


def stamp_svg(svg: str, name: str, tags: dict | None) -> str:
    parts = [f"<title>{escape(name)}</title>"]
    if tags:
        desc = "; ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in tags.items() if v)
        if desc:
            parts.append(f"<desc>{escape(desc)}</desc>")
    return re.sub(r"(<svg\b[^>]*>)", lambda m: m.group(1) + "".join(parts), svg, count=1)


def strip_png_metadata(path: Path) -> None:
    with Image.open(path) as im:
        clean = Image.fromarray(np.array(im))
    clean.save(path)


def finish(
    project: Project,
    name: str,
    *,
    tags: dict | None = None,
    save_internal: bool = True,
    export_dir: str | Path | None = None,
) -> dict:
    pkg = project.require("package", "image2icon package")
    if tags is None:
        tags = (project.get("enhance") or {}).get("tags")

    final = project.path("final")
    if final.exists():
        shutil.rmtree(final)
    (final / "sizes").mkdir(parents=True)

    svgs = {"icon.svg": pkg["svg"], "icon_light.svg": pkg["themes"]["light"], "icon_dark.svg": pkg["themes"]["dark"]}
    for dest, src in svgs.items():
        text = stamp_svg(strip_svg_metadata(project.path(src).read_text("utf-8")), name, tags)
        (final / dest).write_text(text, "utf-8")
    for rel in pkg["png"]:
        dest = final / rel
        shutil.copyfile(project.path(rel), dest)
        strip_png_metadata(dest)
    (final / "tags.json").write_text(json.dumps({"name": name, "tags": tags or {}}, indent=2), "utf-8")

    result = {"name": name, "dir": str(final), "stored": False, "exported": None}
    if save_internal:
        db = sqlite3.connect(store_path())
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS icons (id INTEGER PRIMARY KEY, name TEXT, tags TEXT,"
                " svg TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            db.execute(
                "INSERT INTO icons (name, tags, svg) VALUES (?, ?, ?)",
                (name, json.dumps(tags or {}), (final / "icon.svg").read_text("utf-8")),
            )
        db.close()
        result["stored"] = True
    if export_dir:
        target = Path(export_dir) / name
        if target.exists():
            raise StageError(f"export target already exists: {target}")
        shutil.copytree(final, target)
        result["exported"] = str(target)
    project.set("finish", result)
    return result
