"""Shared data types. Record: every decision and fallback, saved as record.json. Seg: one fitted primitive."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Seg:
    """A path segment from p0 to p1 in pixel-edge coordinates (x right, y down).

    kind "L": line. "A": circular arc (r, large, sweep as in SVG). "C": cubic with controls c1, c2.
    """
    kind: str
    p0: np.ndarray
    p1: np.ndarray
    r: float = 0.0
    large: int = 0
    sweep: int = 0
    c1: np.ndarray | None = None
    c2: np.ndarray | None = None


@dataclass
class Record:
    entries: list[dict] = field(default_factory=list)
    echo: bool = False

    def note(self, stage: str, decision: str, **why) -> None:
        self.entries.append({"stage": stage, "decision": decision, **why})
        if self.echo:
            print(f"[{stage}] {decision}" + (f" {why}" if why else ""), file=sys.stderr)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.entries, indent=1, default=str), "utf-8")
