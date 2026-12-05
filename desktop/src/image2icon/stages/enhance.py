"""Stage 2 (optional, experimental): provider-driven edits and tagging. Never fatal."""
from __future__ import annotations

import shutil

from ..project import Project
from ..providers import EnhanceProvider, ProviderUnavailable


def enhance(project: Project, provider: EnhanceProvider | None, prompt: str = "", tag: bool = True) -> dict:
    prep = project.require("prepare", "image2icon prepare")
    src = project.path(prep["file"])
    out = project.path("enhanced.png")
    result = {"provider": provider.name if provider else None, "edited": False, "tags": None, "warnings": []}

    current = src
    if provider and prompt:
        try:
            provider.edit(src, prompt, out)
            current = out
            result["edited"] = True
        except ProviderUnavailable as exc:
            result["warnings"].append(f"edit skipped: {exc}")
    if current is src:
        shutil.copyfile(src, out)

    if provider and tag:
        try:
            result["tags"] = provider.tag(out).to_dict()
        except ProviderUnavailable as exc:
            result["warnings"].append(f"tagging skipped: {exc}")

    result["file"] = out.name
    project.set("enhance", result)
    return result
