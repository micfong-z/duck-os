"""The overlay layer: click-through windows drawn over the desktop. Owner: Effects 2 (session level).

A layer is an override-redirect window (the window manager ignores it) with an empty input
shape (pointer and keys pass straight through to whatever is underneath). Layers are kept on
top by re-raising them a few times a second, because menus and tooltips mapped later would
otherwise cover them.

Every layer and every cursor hide belongs to the one X connection this module holds. That makes
the undo exact twice over: an effect's stop() destroys its layer, and if the agent dies the X
server itself removes everything the connection created, cursor hides included (XFixes protocol:
"When a client with outstanding cursor hiding requests terminates its connection these requests
will be deleted").

Nothing here needs root: it needs DISPLAY (and XAUTHORITY on a real Xorg). In the VM it moves into
the session helper unchanged.
"""
from __future__ import annotations

import asyncio
import logging
from typing import List, Optional, Tuple

from Xlib import X, display as xdisplay
from Xlib.ext import shape

log = logging.getLogger("oos.overlay")

PREFIX = "oos-"          # our windows' names; display.WindowDrift skips anything with it
RAISE_S = 0.25

# Arrow pointer, hotspot at (0, 0). 13 x 20 pixels.
ARROW = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11)]
ARROW_SIZE = (13, 20)


class Layer:
    """One click-through window. z orders layers among themselves: higher is on top."""

    def __init__(self, overlay: "Overlay", win, z: int):
        self.overlay, self.win, self.z = overlay, win, z

    def move(self, x: int, y: int) -> None:
        self.win.configure(x=int(x), y=int(y), stack_mode=X.Above)
        self.overlay.flush()

    def destroy(self) -> None:
        """Safe to call twice, and after the X connection is gone."""
        self.overlay._forget(self)


class Overlay:
    """Holds the X connection. Connects lazily, so the agent starts even before X is up."""

    def __init__(self):
        self.d = None
        self.layers: List[Layer] = []
        self.hides = 0
        self._keeper: Optional[asyncio.Task] = None

    # --- connection --------------------------------------------------------------------------

    def _conn(self):
        if self.d is None:
            d = xdisplay.Display()                      # $DISPLAY
            for ext in ("SHAPE", "XFIXES"):
                if not d.has_extension(ext):
                    d.close()
                    raise RuntimeError(f"X server has no {ext} extension")
            d.xfixes_query_version()                    # must come before any other XFIXES request
            d.set_error_handler(lambda err, *_: log.warning("X error: %s", err))
            self.d, self.screen = d, d.screen()
            self.root = self.screen.root
        return self.d

    def _drop(self) -> None:
        """The connection broke: everything it owned is already gone on the server."""
        d, self.d = self.d, None
        self.layers.clear()
        self.hides = 0
        try:
            if d is not None:
                d.close()
        except Exception:
            pass

    def flush(self) -> None:
        if self.d is None:
            return
        try:
            self.d.flush()
            while self.d.pending_events():              # nothing is selected, but never let it pile up
                self.d.next_event()
        except Exception:
            log.exception("X connection lost")
            self._drop()

    def size(self) -> Tuple[int, int]:
        self._conn()
        g = self.root.get_geometry()
        return g.width, g.height

    def pointer(self) -> Tuple[int, int]:
        """Where the real pointer is, in root coordinates. Works while another client grabs it."""
        self._conn()
        p = self.root.query_pointer()
        return p.root_x, p.root_y

    # --- layers ------------------------------------------------------------------------------

    def _window(self, x, y, w, h, name: str, z: int, **attrs) -> Layer:
        self._conn()
        win = self.root.create_window(
            x, y, w, h, 0, self.screen.root_depth, X.InputOutput, X.CopyFromParent,
            override_redirect=True, **attrs)
        win.set_wm_name(PREFIX + name)
        win.set_wm_class(PREFIX + name, "oos-overlay")
        win.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])   # click-through
        return Layer(self, win, z)

    def _show(self, layer: Layer) -> Layer:
        layer.win.map()
        self.layers.append(layer)
        self._raise_all()
        if self._keeper is None or self._keeper.done():
            self._keeper = asyncio.get_running_loop().create_task(self._keep_on_top())
        return layer

    def _forget(self, layer: Layer) -> None:
        if layer in self.layers:
            self.layers.remove(layer)
            try:
                layer.win.destroy()
            except Exception:
                pass
            self.flush()

    def _raise_all(self) -> None:
        for layer in sorted(self.layers, key=lambda l: l.z):
            layer.win.configure(stack_mode=X.Above)
        self.flush()

    async def _keep_on_top(self) -> None:
        while self.layers and self.d is not None:
            try:
                self._raise_all()
            except Exception:
                log.exception("X connection lost")
                self._drop()
            await asyncio.sleep(RAISE_S)

    def freeze(self, x: int = 0, y: int = 0, w: int = 0, h: int = 0, z: int = 10,
               instance: str = "freeze") -> Layer:
        """Copy what is on screen now into a layer over the same spot. The copy happens on the
        server before the layer is mapped (one connection, so requests run in order): there is no
        transfer of pixels to us and no chance of capturing the layer itself. The X server paints
        the layer from its background pixmap, so there is nothing for us to redraw. A real pointer
        is never part of such a copy, so it keeps gliding over the still picture."""
        sw, sh = self.size()
        w, h = (w or sw - x), (h or sh - y)
        depth = self.screen.root_depth
        pix = self.root.create_pixmap(w, h, depth)
        gc = pix.create_gc(subwindow_mode=X.IncludeInferiors, graphics_exposures=False)
        pix.copy_area(gc, self.root, x, y, w, h, 0, 0)
        gc.free()
        layer = self._window(x, y, w, h, "freeze", z, background_pixmap=pix)
        if instance != "freeze":                        # its WM_CLASS instance, for picom's rules
            layer.win.set_wm_class(PREFIX + instance, "oos-overlay")
        pix.free()                                      # the window keeps its own reference
        return self._show(layer)

    def grab(self, x: int = 0, y: int = 0, w: int = 0, h: int = 0):
        """What the screen shows now, as a Pillow RGB image (never the pointer). Our own layers are
        part of the picture, so grab before showing any. Needs a 24-bit screen, like picture()."""
        from PIL import Image
        sw, sh = self.size()
        w, h = (w or sw - x), (h or sh - y)
        if self.screen.root_depth != 24:
            raise RuntimeError(f"grab needs a 24-bit screen, not {self.screen.root_depth}")
        reply = self.root.get_image(x, y, w, h, X.ZPixmap, 0xFFFFFFFF)
        return Image.frombytes("RGB", (w, h), reply.data, "raw", "BGRX")

    def picture(self, image, x: int = 0, y: int = 0, z: int = 30) -> Layer:
        """Show a Pillow RGB image in a layer at (x, y). The pixels are sent once, into a pixmap the
        X server paints the layer from. Needs a 24-bit TrueColor screen (Xvnc and Xorg both are)."""
        self._conn()
        if self.screen.root_depth != 24:
            raise RuntimeError(f"picture layers need a 24-bit screen, not {self.screen.root_depth}")
        w, h = image.size
        data = image.convert("RGB").tobytes("raw", "BGRX")       # 32 bits per pixel, LSB first
        pix = self.root.create_pixmap(w, h, 24)
        gc = pix.create_gc()
        rows = max(1, 200_000 // (w * 4))                         # stay under the request size limit
        for top in range(0, h, rows):
            n = min(rows, h - top)
            pix.put_image(gc, 0, top, w, n, X.ZPixmap, 24, 0, data[top * w * 4:(top + n) * w * 4])
        gc.free()
        layer = self._window(x, y, w, h, "picture", z, background_pixmap=pix)
        pix.free()
        return self._show(layer)

    def sprite(self, z: int = 20) -> Layer:
        """A pointer-shaped layer: a white arrow with a black outline, shaped so only the arrow
        exists. Its hotspot is its top-left corner, so move(x, y) puts the tip at (x, y)."""
        self._conn()
        w, h = ARROW_SIZE
        depth = self.screen.root_depth
        black, white = self.screen.black_pixel, self.screen.white_pixel
        face = self.root.create_pixmap(w, h, depth)
        g = face.create_gc(foreground=black)
        face.fill_rectangle(g, 0, 0, w, h)
        g.change(foreground=white)
        face.fill_poly(g, X.Nonconvex, X.CoordModeOrigin, ARROW)
        g.change(foreground=black)
        face.poly_line(g, X.CoordModeOrigin, ARROW + [ARROW[0]])
        g.free()
        mask = self.root.create_pixmap(w, h, 1)
        m = mask.create_gc(foreground=0)
        mask.fill_rectangle(m, 0, 0, w, h)
        m.change(foreground=1)
        mask.fill_poly(m, X.Nonconvex, X.CoordModeOrigin, ARROW)
        mask.poly_line(m, X.CoordModeOrigin, ARROW + [ARROW[0]])
        m.free()
        layer = self._window(-w, -h, w, h, "cursor", z, background_pixmap=face)
        layer.win.shape_mask(shape.SO.Set, shape.SK.Bounding, 0, 0, mask)
        face.free()
        mask.free()
        return self._show(layer)

    # --- the real cursor ---------------------------------------------------------------------

    def hide_cursor(self) -> None:
        """Hide the real pointer everywhere. Counted: each hide needs one show_cursor()."""
        self._conn()
        self.root.xfixes_hide_cursor()
        self.hides += 1
        self.flush()

    def show_cursor(self) -> None:
        if self.hides and self.d is not None:
            self.hides -= 1
            try:
                self.root.xfixes_show_cursor()          # showing without a hide is a BadMatch: counted
            except Exception:
                pass
            self.flush()

    def reset(self) -> None:
        """Remove every layer and cursor hide this connection holds."""
        for layer in list(self.layers):
            layer.destroy()
        while self.hides:
            self.show_cursor()
