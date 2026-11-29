"""Assembles the three single-file pages from the parts in this folder.

  python3 build.py

Reads shared.css, shared.js, ducks.js, nuke-card.js and each *.src.html, and writes the served pages
web/index.html (phone), web/board.html and web/operator.html, plus two dev aids in web/_src/dev/
(gitignored): _cast.html, a contact sheet of the ducks, and _harness.html, a screenshot aid that
drives interactions. Edit the sources here, never the built pages, then run this script. Markers in the sources:
  /*@shared.css*/   /*@shared.js*/   /*@ducks.js*/   /*@nuke-card.js*/   %%DENIM%%   %%FREDOKA%%

nuke-card.js is the rm -rf / launch plate (the phone's card) and the board's doomsday block: a standalone component,
window.NukeCard, kept as approved. The phone and the board inline it after ducks.js and inject its CSS themselves.

%%FREDOKA%% becomes Fredoka-latin.woff2 as a base64 data URI (see subset_font.py), so a page is one
file and asks the server for no font.
"""
import base64
import os
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))


def data_uri(svg):
    return "url(\"data:image/svg+xml," + urllib.parse.quote(svg, safe="/:=,;()'! ") + "\")"


def denim():
    """Indigo denim: a quiet twill and a scatter of sashiko crosses. Kept under 1.3:1 with itself."""
    twill = "".join("M%d -2L%d 50" % (k, k - 52) for k in range(0, 108, 12))
    return ("<svg xmlns='http://www.w3.org/2000/svg' width='48' height='48'>"
            "<rect width='48' height='48' fill='#26346e'/>"
            "<path d='%s' stroke='#2b3a7a' stroke-width='3'/>"
            "<path d='M8 12h8M12 8v8M32 36h8M36 32v8' stroke='#3a4c96' stroke-width='1.8' stroke-linecap='round'/>"
            "</svg>") % twill


def fredoka():
    with open(os.path.join(HERE, "Fredoka-latin.woff2"), "rb") as f:
        return "data:font/woff2;base64," + base64.b64encode(f.read()).decode("ascii")


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def main():
    parts = {"/*@shared.css*/": read("shared.css"), "/*@shared.js*/": read("shared.js"), "/*@ducks.js*/": read("ducks.js"),
             "/*@nuke-card.js*/": read("nuke-card.js")}
    web = os.path.dirname(HERE)
    dev = os.path.join(HERE, "dev")
    os.makedirs(dev, exist_ok=True)
    for page, out_dir, out in (("phone", web, "index"), ("board", web, "board"), ("operator", web, "operator"),
                               ("cast", dev, "_cast"), ("harness", dev, "_harness")):
        src = os.path.join(HERE, page + ".src.html")
        if not os.path.exists(src):
            continue
        html = read(page + ".src.html")
        for k, v in parts.items():
            html = html.replace(k, v)
        html = html.replace("%%DENIM%%", data_uri(denim())).replace("%%FREDOKA%%", fredoka())
        with open(os.path.join(out_dir, out + ".html"), "w", encoding="utf-8") as f:
            f.write(html)
        print("wrote %s.html (%d bytes)" % (out, len(html.encode("utf-8"))))


if __name__ == "__main__":
    main()
