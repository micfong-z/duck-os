"""Makes Fredoka-latin.woff2, the font that build.py embeds in every page as a data URI.

  pip install fonttools brotli
  python3 subset_font.py /path/to/Fredoka.ttf

Keeps Basic Latin, Latin-1 and a few punctuation marks, and both variable axes (weight 300 to 700,
width 75% to 125%: the phone cards use the width axis). About 64 KB, 85 KB once base64 encoded.
Fredoka is under the SIL Open Font License: see web/fonts/OFL-Fredoka.txt.
"""
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
UNICODES = list(range(0x20, 0x7F)) + list(range(0xA0, 0x100)) + [0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x2212]


def main(src):
    font = TTFont(src)
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.notdef_outline = True
    opts.hinting = False
    opts.flavor = "woff2"
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=UNICODES)
    sub.subset(font)
    font.flavor = "woff2"
    out = os.path.join(HERE, "Fredoka-latin.woff2")
    font.save(out)
    axes = [(a.axisTag, a.minValue, a.maxValue) for a in TTFont(out)["fvar"].axes]
    print("wrote %s (%d bytes), axes %s" % (out, os.path.getsize(out), axes))


if __name__ == "__main__":
    main(sys.argv[1])
