"""Laggy windows. Owner: Effects 2 (m-wkr), issue #108.

While it runs, a window that moves (dragged by the volunteer, or by Drifting windows) leaves a
trail of copies of itself behind, like an old PC that cannot repaint in time. Each copy goes
after trail_ms.

About 20 times a second the effect copies each window's frame off the screen into a pixmap, on
the X server (no pixels travel to us). When a window has moved since the last look, the copy from
its old spot becomes a click-through window there, stacked just below the real window, so the real
one stays on top and usable and newer copies sit over older ones.

It has an X connection of its own, not overlay.py's, because its copies must sit below the
volunteer's windows, not on top of everything. stop() destroys every copy; if the agent dies, the
X server removes them with the connection.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, List, Optional, Tuple

from Xlib import X, display as xdisplay
from Xlib.ext import shape

from ..core import Effect, Param

log = logging.getLogger("oos.trail")

TICK_S = 0.05                                 # how often windows are looked at
MAX_COPIES = 80                               # however fast things move, never more than this
SKIP_TYPES = ("_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_DOCK")


class _Tracked:
    """One of the volunteer's windows: where its frame was at the last look, and a copy of it."""

    def __init__(self, frame):
        self.frame = frame
        self.geom: Optional[Tuple[int, int, int, int]] = None
        self.pix = None


class WindowTrail(Effect):
    id, name = "display.window_trail", "Laggy windows"
    description = "Moving windows leave a trail of copies behind them, as if the screen can't keep up."
    category, group, tier = "display", "window-trail", 2
    params = {"trail_ms": Param(300, 3000, 1200, "ms")}
    default_duration_ms = 20_000
    max_duration_ms = 45_000
    cooldown_ms = 30_000

    def __init__(self):
        self.d = None
        self.task: Optional[asyncio.Task] = None
        self.tracked: Dict[int, _Tracked] = {}
        self.copies: List[Tuple[float, object]] = []      # (when it goes, window)

    # --- X -----------------------------------------------------------------------------------

    def _connect(self) -> None:
        d = xdisplay.Display()
        if not d.has_extension("SHAPE"):
            d.close()
            raise RuntimeError("X server has no SHAPE extension")
        d.set_error_handler(lambda err, *_: None)          # windows come and go between looks
        self.d, self.root = d, d.screen().root
        self.depth = d.screen().root_depth
        self.a_clients = d.intern_atom("_NET_CLIENT_LIST_STACKING")
        self.a_type = d.intern_atom("_NET_WM_WINDOW_TYPE")
        self.skip = {d.intern_atom(t) for t in SKIP_TYPES}
        self.gc = self.root.create_gc(subwindow_mode=X.IncludeInferiors, graphics_exposures=False)

    def _frame(self, client):
        """The window manager's frame around a client: its ancestor that is a child of the root."""
        win = client
        for _ in range(8):
            tree = win.query_tree()
            if tree.parent.id == self.root.id or tree.parent.id == 0:
                return win
            win = tree.parent
        return win

    def _windows(self) -> Dict[int, object]:
        """{frame id: frame} for the volunteer's visible windows (no desktop, no panels)."""
        prop = self.root.get_full_property(self.a_clients, X.AnyPropertyType)
        out = {}
        for cid in (prop.value if prop else []):
            client = self.d.create_resource_object("window", cid)
            try:
                kind = client.get_full_property(self.a_type, X.AnyPropertyType)
                if kind and any(t in self.skip for t in kind.value):
                    continue
                frame = self._frame(client)
                if frame.get_attributes().map_state != X.IsViewable:
                    continue
                out[frame.id] = frame
            except Exception:
                continue
        return out

    def _copy(self, x, y, w, h):
        pix = self.root.create_pixmap(w, h, self.depth)
        pix.copy_area(self.gc, self.root, x, y, w, h, 0, 0)
        return pix

    def _leave_copy(self, t: _Tracked, until: float) -> None:
        """The copy taken at the window's old spot stays there, just below the window."""
        x, y, w, h = t.geom
        win = self.root.create_window(x, y, w, h, 0, self.depth, X.InputOutput, X.CopyFromParent,
                                      override_redirect=True, background_pixmap=t.pix)
        win.set_wm_name("oos-trail")
        win.set_wm_class("oos-trail", "oos-overlay")
        win.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])   # click-through
        win.map()
        win.configure(sibling=t.frame, stack_mode=X.Below)
        self.copies.append((until, win))

    def _look(self, trail_s: float) -> None:
        now = time.monotonic()
        frames = self._windows()
        for fid in list(self.tracked):
            if fid not in frames:                          # closed or minimised
                t = self.tracked.pop(fid)
                if t.pix is not None:
                    t.pix.free()
        for fid, frame in frames.items():
            t = self.tracked.setdefault(fid, _Tracked(frame))
            try:
                g = frame.get_geometry()
            except Exception:
                continue
            geom = (g.x, g.y, g.width, g.height)
            if t.geom is not None and t.pix is not None and geom[:2] != t.geom[:2]:
                self._leave_copy(t, now + trail_s)
                t.pix.free()                               # the copy window keeps its own reference
                t.pix = None
            if t.pix is not None:
                t.pix.free()
            t.geom, t.pix = geom, self._copy(*geom)
        while self.copies and (self.copies[0][0] <= now or len(self.copies) > MAX_COPIES):
            _, win = self.copies.pop(0)
            win.destroy()
        self.d.flush()

    # --- effect ------------------------------------------------------------------------------

    async def start(self, params: Dict[str, int]):
        await self.stop()
        trail_s = self.params["trail_ms"].clamp(params.get("trail_ms", 1200)) / 1000
        self._connect()
        self._look(trail_s)                                 # first copies, and any X error now
        self.task = asyncio.create_task(self._run(trail_s))

    async def _run(self, trail_s: float) -> None:
        try:
            while True:
                await asyncio.sleep(TICK_S)
                self._look(trail_s)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("the window trail stopped")
            self._clear()

    def _clear(self) -> None:
        d, self.d = self.d, None
        self.tracked.clear()
        self.copies.clear()
        if d is not None:
            try:
                d.close()                                  # the server destroys every copy with it
            except Exception:
                pass

    async def stop(self):
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        self._clear()
