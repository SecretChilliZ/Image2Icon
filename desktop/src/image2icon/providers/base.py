from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path


class ProviderUnavailable(RuntimeError):
    """Raised when a provider is not configured or fails; the enhance stage treats this as non-fatal."""


@dataclass
class Tags:
    category: str = ""
    purpose: str = ""
    use: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class EnhanceProvider(ABC):
    name = "base"

    @abstractmethod
    def edit(self, image: Path, prompt: str, output: Path) -> Path:
        """Write an edited version of `image` to `output` and return it."""

    def tag(self, image: Path) -> Tags:
        raise ProviderUnavailable(f"{self.name} does not support tagging")
