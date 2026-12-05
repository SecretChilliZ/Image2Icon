"""Provider that shells out to an external image tool (e.g. photocraft).

Configure with IMAGE2ICON_EDIT_CMD, a template using {input}, {output} and {prompt},
for example: `photocraft edit {input} -o {output} --prompt {prompt}`.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

from .base import EnhanceProvider, ProviderUnavailable


class CliToolProvider(EnhanceProvider):
    name = "cli"

    def __init__(self, template: str | None = None, timeout: int = 300):
        self.template = template or os.environ.get("IMAGE2ICON_EDIT_CMD", "")
        self.timeout = timeout

    def edit(self, image: Path, prompt: str, output: Path) -> Path:
        if not self.template:
            raise ProviderUnavailable("IMAGE2ICON_EDIT_CMD is not set")
        argv = [
            part.format(input=str(image), output=str(output), prompt=prompt)
            for part in shlex.split(self.template)
        ]
        try:
            subprocess.run(argv, check=True, capture_output=True, timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ProviderUnavailable(f"CLI provider failed: {exc}") from exc
        if not output.exists():
            raise ProviderUnavailable("CLI provider did not produce an output file")
        return output
