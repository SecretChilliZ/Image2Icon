"""Stub provider for a hosted image-generation/editing API.

Expects IMAGE2ICON_API_URL to accept a multipart POST (`image`, `prompt`) and return PNG bytes.
Adapt `edit`/`tag` to a concrete vendor when one is chosen.
"""
from __future__ import annotations

import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .base import EnhanceProvider, ProviderUnavailable


class ImageGenApiProvider(EnhanceProvider):
    name = "api"

    def __init__(self, url: str | None = None, api_key: str | None = None, timeout: int = 120):
        self.url = url or os.environ.get("IMAGE2ICON_API_URL", "")
        self.api_key = api_key or os.environ.get("IMAGE2ICON_API_KEY", "")
        self.timeout = timeout

    def edit(self, image: Path, prompt: str, output: Path) -> Path:
        if not self.url:
            raise ProviderUnavailable("IMAGE2ICON_API_URL is not set")
        boundary = uuid.uuid4().hex
        body = b"".join(
            [
                f'--{boundary}\r\nContent-Disposition: form-data; name="prompt"\r\n\r\n{prompt}\r\n'.encode(),
                f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="image.png"\r\n'
                "Content-Type: image/png\r\n\r\n".encode(),
                image.read_bytes(),
                f"\r\n--{boundary}--\r\n".encode(),
            ]
        )
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                output.write_bytes(resp.read())
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderUnavailable(f"API provider failed: {exc}") from exc
        return output
