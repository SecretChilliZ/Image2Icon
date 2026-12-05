"""Shared data types. Record: every decision and fallback, saved as record.json."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path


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
