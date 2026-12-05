"""The MCP server, end to end over stdio, as an agent would use it."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

mcp = pytest.importorskip("mcp")
import anyio  # noqa: E402  (arrives with mcp)
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

SRC = str(Path(__file__).resolve().parents[1] / "src")


def art(path):
    rng = np.random.default_rng(0)
    a = np.clip(np.cumsum(rng.normal(0, 0.04, (300, 260, 3)), 1) % 1.0, 0, 1)
    Image.fromarray((a * 255).astype(np.uint8)).save(path)


async def session_run(fn):
    params = StdioServerParameters(command=sys.executable, args=["-m", "image2icon.mcp_server"],
                                   env={**os.environ, "PYTHONPATH": SRC})
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        return await fn(s)


def test_mcp_tools_end_to_end(tmp_path):
    src = tmp_path / "art.png"
    art(src)

    async def flow(s):
        names = {t.name for t in (await s.list_tools()).tools}
        assert {"analyse", "make_icons", "convert_to_svg", "score_svg", "view"} <= names
        a = await s.call_tool("analyse", {"images": [str(src)]})
        assert json.loads(a.content[0].text)["route"] == "art"
        m = await s.call_tool("make_icons", {"images": [str(src)], "out_dir": str(tmp_path / "out"), "vector": False})
        assert not m.isError
        brief = json.loads(m.content[0].text)
        assert brief["icons"][0]["recommended"] == "plain" and m.content[1].type == "image"
        ico = brief["icons"][0]["ico"]["art"]
        v = await s.call_tool("view", {"path": ico, "max_px": 64})
        assert v.content[0].type == "image"
        bad = await s.call_tool("make_icons", {"images": [str(src)], "out_dir": str(tmp_path), "title_pos": "left"})
        assert bad.isError  # inputs are checked at the boundary
        return True

    assert anyio.run(session_run, flow)
