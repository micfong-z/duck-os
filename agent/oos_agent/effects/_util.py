"""Helpers shared by effect modules: run a command, find the active window, read its geometry."""
from __future__ import annotations

import asyncio
from typing import Dict, Optional


async def sh(*argv: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await proc.communicate()
    return out.decode(errors="replace").strip()


async def active_window() -> Optional[str]:
    wid = await sh("xdotool", "getactivewindow")
    return wid if wid.isdigit() else None


async def geometry(wid: str) -> Optional[Dict[str, int]]:
    out = await sh("xdotool", "getwindowgeometry", "--shell", wid)
    try:
        return {k: int(v) for k, v in (line.split("=", 1) for line in out.splitlines()) if k in ("X", "Y", "WIDTH", "HEIGHT")}
    except ValueError:
        return None
