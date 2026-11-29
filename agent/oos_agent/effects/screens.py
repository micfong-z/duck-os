"""Full-screen pictures for fake system moments: the kernel panic and the restart after it.
Owner: Effects 2 (session level).

Each function returns a Pillow RGB image the size of the screen, shown with Overlay.picture().
Text only, no logos. Dark backgrounds throughout and soft changes between screens, so nothing
flashes. Ubuntu-flavoured, to match the crash screen.
"""
from __future__ import annotations

from typing import List, Tuple

from ..session import desktop_env

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
GREY, WHITE, GREEN, RED = (170, 170, 170), (235, 235, 235), (60, 200, 60), (230, 60, 60)
KERNEL = "6.8.0-51-generic"


def _font(path: str, size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _canvas(width: int, height: int, colour=(0, 0, 0)):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (width, height), colour)
    return img, ImageDraw.Draw(img)


def black(width: int, height: int):
    return _canvas(width, height)[0]


def bios(width: int, height: int):
    """The VM's firmware text screen, as QEMU's SeaBIOS prints it."""
    img, draw = _canvas(width, height)
    font = _font(MONO, 16)
    lines = ["SeaBIOS (version 1.16.3-debian-1.16.3-2)", "",
             "Machine UUID 3f6a1c2e-9b7d-4e21-a0c4-5d8e7f1b2a90", "",
             "iPXE (https://ipxe.org) 00:03.0 CA00 PCI2.10 PnP PMM+7EFD0F20+7EF30F20 CA00", "", "",
             "Booting from Hard Disk..."]
    for i, line in enumerate(lines):
        draw.text((8, 8 + i * 20), line, font=font, fill=GREY)
    return img


def grub(width: int, height: int, seconds_left: int):
    """GRUB's text menu with the first entry highlighted and the countdown in the footer."""
    img, draw = _canvas(width, height)
    font = _font(MONO, 16)
    cw, lh = 9.6, 20                                   # DejaVu Sans Mono 16: about 9.6 px per character
    title = "GNU GRUB  version 2.12"
    draw.text(((width - len(title) * cw) / 2, 40), title, font=font, fill=GREY)
    left, top, right = 80, 80, width - 80
    bottom = top + 12 * lh
    draw.rectangle((left, top, right, bottom), outline=GREY, width=1)
    entries = ["*Ubuntu", " Advanced options for Ubuntu", " Memory test (memtest86+x64.efi)",
               " Memory test (memtest86+x64.efi, serial console)", " UEFI Firmware Settings"]
    for i, entry in enumerate(entries):
        y = top + 8 + i * lh
        if i == 0:
            draw.rectangle((left + 4, y - 1, right - 4, y + lh - 3), fill=GREY)
            draw.text((left + 10, y), entry, font=font, fill=(0, 0, 0))
        else:
            draw.text((left + 10, y), entry, font=font, fill=GREY)
    foot = ["Use the ↑ and ↓ keys to select which entry is highlighted.",
            "Press enter to boot the selected OS, `e' to edit the commands",
            "before booting or `c' for a command-line.",
            f"The highlighted entry will be executed automatically in {seconds_left}s."]
    for i, line in enumerate(foot):
        draw.text((left + 30, bottom + 16 + i * lh), line, font=font, fill=GREY)
    return img


BOOT: List[Tuple[str, str]] = [
    ("", f"Loading Linux {KERNEL} ..."),
    ("", "Loading initial ramdisk ..."),
    ("", ""),
    ("", "Starting systemd-journald.service - Journal Service..."),
    ("OK", "Started systemd-journald.service - Journal Service."),
    ("OK", "Mounted sys-kernel-debug.mount - Kernel Debug File System."),
    ("OK", "Finished systemd-remount-fs.service - Remount Root and Kernel File Systems."),
    ("OK", "Finished systemd-udev-trigger.service - Coldplug All udev Devices."),
    ("FAILED", "Failed to start home.mount - /home."),
    ("", "See 'systemctl status home.mount' for details."),
    ("OK", "Reached target local-fs.target - Local File Systems."),
    ("OK", "Started systemd-udevd.service - Rule-based Manager for Device Events and Files."),
    ("FAILED", "Failed to start sanity.service - Restore User Sanity."),
    ("OK", "Started NetworkManager.service - Network Manager."),
    ("OK", "Reached target network.target - Network."),
    ("OK", "Started systemd-logind.service - User Login Management."),
    ("FAILED", "Failed to start trust.service - Trust In This Computer."),
    ("OK", "Started accounts-daemon.service - Accounts Service."),
    ("OK", "Started lightdm.service - Light Display Manager."),
    ("OK", "Reached target graphical.target - Graphical Interface."),
]


def boot(width: int, height: int, shown: int):
    """The first `shown` boot lines, systemd style: green OK, red FAILED."""
    img, draw = _canvas(width, height)
    font, bold = _font(MONO, 16), _font(MONO_BOLD, 16)
    y = 8
    for status, text in BOOT[:shown]:
        if "lightdm" in text and desktop_env() == "gnome":
            text = "Started gdm.service - GNOME Display Manager."
        x = 8
        if status:
            colour = GREEN if status == "OK" else RED
            draw.text((x, y), "[", font=font, fill=GREY)
            draw.text((x + 9.6, y), status.center(6), font=bold, fill=colour)
            draw.text((x + 9.6 * 7, y), "]", font=font, fill=GREY)
            x += 9.6 * 9
        draw.text((x, y), text, font=font, fill=GREY)
        y += 20
    return img


def login(width: int, height: int, dots: int, user: str = "demo"):
    """A plain dark display-manager greeter, with the password being typed by itself."""
    img, draw = _canvas(width, height, (34, 36, 40))
    font, small = _font(SANS, 22), _font(SANS, 16)
    bw, bh = 360, 190
    x0, y0 = (width - bw) // 2, (height - bh) // 2
    draw.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=10, fill=(52, 55, 61))
    draw.text((x0 + 30, y0 + 24), user, font=font, fill=WHITE)
    draw.rounded_rectangle((x0 + 30, y0 + 74, x0 + bw - 30, y0 + 112), radius=5, fill=(30, 32, 36))
    draw.text((x0 + 42, y0 + 80), "•" * dots, font=font, fill=WHITE)
    draw.text((x0 + 30, y0 + 136), "Log In", font=small, fill=(200, 200, 200))
    draw.text((16, height - 30), "oos", font=small, fill=(140, 140, 140))
    return img
