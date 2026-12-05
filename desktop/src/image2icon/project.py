"""A project directory holds stage artifacts plus a manifest.json so stages are resumable."""
from __future__ import annotations

import json
from pathlib import Path

MIN_SIZE = 1024
SIZES = (512, 256, 128, 64, 32, 16)


class StageError(RuntimeError):
    pass


class Project:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.json"
        self.data: dict = {}
        if self.manifest_path.exists():
            self.data = json.loads(self.manifest_path.read_text("utf-8"))

    def path(self, name: str) -> Path:
        return self.root / name

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.save()

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def require(self, key: str, hint: str):
        if key not in self.data:
            raise StageError(f"Stage not completed yet: run `{hint}` first")
        return self.data[key]

    def save(self) -> None:
        self.manifest_path.write_text(json.dumps(self.data, indent=2), "utf-8")
