#!/usr/bin/env python3
"""Can the kernel input path be developed in this container? Run with tools/mvp uinput-check
after tools/mvp up --uinput.

It does what the VM backend will do, against a synthetic keyboard: create a device through
/dev/uinput, open its event node, grab it exclusively (EVIOCGRAB), write a key, and read it
back. In a container there is no udev, so the event node is created by hand from sysfs; use
node_for() below for that in your own tests.
"""
import os
import select
import stat
import sys
import time
from pathlib import Path

try:
    from evdev import InputDevice, UInput, ecodes as e
except ImportError:
    sys.exit("python3-evdev is not installed")


def node_for(name: str, timeout: float = 3.0) -> str:
    """Return /dev/input/eventN for the device called name, creating the node if needed."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for event in Path("/sys/class/input").glob("event*"):
            try:
                if (event / "device" / "name").read_text().strip() != name:
                    continue
                major, minor = map(int, (event / "dev").read_text().strip().split(":"))
            except OSError:
                continue
            path = f"/dev/input/{event.name}"
            if not os.path.exists(path):
                os.makedirs("/dev/input", exist_ok=True)
                os.mknod(path, 0o660 | stat.S_IFCHR, os.makedev(major, minor))
            return path
        time.sleep(0.05)
    raise RuntimeError(f"no input device named {name!r} appeared")


def main() -> int:
    if not os.path.exists("/dev/uinput"):
        print("FAIL  /dev/uinput is not in this container: start it with tools/mvp up --uinput")
        return 1
    name = "oos-uinput-check"
    ui = UInput({e.EV_KEY: [e.KEY_A, e.KEY_B]}, name=name)
    try:
        path = node_for(name)
        dev = InputDevice(path)
        dev.grab()                                   # exclusive: this is what the VM backend does
        t0 = time.monotonic()
        ui.write(e.EV_KEY, e.KEY_A, 1)
        ui.write(e.EV_KEY, e.KEY_A, 0)
        ui.syn()
        got = []
        while time.monotonic() - t0 < 2 and len(got) < 2:
            if select.select([dev.fd], [], [], 0.2)[0]:
                got += [(ev.code, ev.value) for ev in dev.read() if ev.type == e.EV_KEY]
        dev.ungrab()
        dev.close()
        ok = got == [(e.KEY_A, 1), (e.KEY_A, 0)]
        print(f"{'PASS' if ok else 'FAIL'}  create, grab, write and read back a key through {path}: {got}")
        return 0 if ok else 1
    finally:
        ui.close()


if __name__ == "__main__":
    sys.exit(main())
