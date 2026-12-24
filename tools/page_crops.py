#!/usr/bin/env python3
"""Turn PDF pages into pictures, enlarge parts of them, and lay pages side by side.

For reading a score from a scan. Needs Pillow (pip install pillow); "render" also needs
Ghostscript (the command gs).

  render  python3 tools/page_crops.py render book.pdf --pages 5-8 --dpi 264 --out tmp/pages
  sheet   python3 tools/page_crops.py sheet tmp/pages/*.png --columns 4 --out tmp/overview.jpg
  crop    python3 tools/page_crops.py crop tmp/pages/p005.png:0,300,700,760 tmp/pages/p005.png:700,300,1400,760 --out tmp/s1.jpg

A crop is given as picture:left,top,right,bottom, measured on the page as if it were 1,400
wide (change that with --view). Several crops go under each other in one picture. --trim
first cuts off the empty margins, so that the numbers mean the same on every page of a book
that was scanned unevenly.

How to use it well: one overview sheet of all pages, then half a system at a time, no more
than six staves in one crop, with room above the top line for octave dots.
"""
import argparse
import os
import subprocess
import sys

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:
    sys.exit("page_crops.py needs Pillow: python3 -m pip install pillow")


def page_numbers(text):
    """'5-8,12' -> [5, 6, 7, 8, 12]"""
    out = []
    for piece in text.split(","):
        first, _, last = piece.partition("-")
        out.extend(range(int(first), int(last or first) + 1))
    return out


def render(pdf, pages, dpi, folder):
    """Write the pages of a PDF as gray PNG files p001.png, p002.png, and so on."""
    os.makedirs(folder, exist_ok=True)
    out = []
    for n in pages:
        name = os.path.join(folder, "p%03d.png" % n)
        subprocess.run(
            ["gs", "-q", "-dSAFER", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pnggray", "-r%d" % dpi,
             "-dFirstPage=%d" % n, "-dLastPage=%d" % n, "-o", name, pdf], check=True)
        out.append(name)
    return out


def trim_margins(image):
    """Cut off the paper around the print."""
    ink = ImageOps.invert(image).point(lambda v: 255 if v > 120 else 0)
    return image.crop(ink.getbbox())


def crops(places, width, view=1400, trim=False, label=True):
    """One picture with the places under each other. A place is (file, (left, top, right, bottom))."""
    strips = []
    for path, box, name in places:
        page = Image.open(path).convert("L")
        if trim:
            page = trim_margins(page)
        scale = page.width / view
        strip = page.crop([int(v * scale) for v in box])
        strip = strip.resize((width, int(strip.height * width / strip.width)), Image.LANCZOS)
        if label:
            ImageDraw.Draw(strip).text((2, 2), name, fill=0)
        strips.append(strip)
    out = Image.new("L", (width, sum(s.height + 8 for s in strips)), 200)
    top = 0
    for strip in strips:
        out.paste(strip, (0, top))
        top += strip.height + 8
    return out


def sheet(files, columns, width, label=True):
    """One picture with whole pages side by side, each `width` wide."""
    small = []
    for path in files:
        page = Image.open(path).convert("L")
        page = page.resize((width, int(page.height * width / page.width)), Image.LANCZOS)
        if label:
            ImageDraw.Draw(page).text((2, 2), os.path.splitext(os.path.basename(path))[0], fill=0)
        small.append(page)
    height = max(p.height for p in small)
    rows = -(-len(small) // columns)
    out = Image.new("L", (columns * width, rows * height), 255)
    for i, page in enumerate(small):
        out.paste(page, (i % columns * width, i // columns * height))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="job", required=True)
    p = sub.add_parser("render", help="PDF pages to PNG files")
    p.add_argument("pdf")
    p.add_argument("--pages", required=True, type=page_numbers, help="PDF pages, such as 5-8,12")
    p.add_argument("--dpi", type=int, default=264, help="best: the resolution of the scan (default 264)")
    p.add_argument("--out", required=True, help="folder for the pictures")
    p = sub.add_parser("sheet", help="whole pages side by side")
    p.add_argument("files", nargs="+")
    p.add_argument("--columns", type=int, default=3)
    p.add_argument("--width", type=int, default=500, help="width of each page")
    p.add_argument("--out", required=True)
    p = sub.add_parser("crop", help="enlarged parts of pages, under each other")
    p.add_argument("places", nargs="+", help="picture:left,top,right,bottom")
    p.add_argument("--width", type=int, default=1500, help="width of the picture that comes out")
    p.add_argument("--view", type=int, default=1400, help="the page width that the four numbers refer to")
    p.add_argument("--trim", action="store_true", help="cut off the margins first")
    p.add_argument("--no-label", action="store_true")
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.job == "render":
        print("\n".join(render(a.pdf, a.pages, a.dpi, a.out)))
        return
    if a.job == "sheet":
        out = sheet(a.files, a.columns, a.width)
    else:
        places = []
        for text in a.places:
            path, _, box = text.rpartition(":")
            numbers = [int(v) for v in box.split(",")]
            if not path or len(numbers) != 4:
                ap.error("cannot read %r (expected picture:left,top,right,bottom)" % text)
            places.append((path, numbers, os.path.basename(path) + ":" + box))
        out = crops(places, a.width, a.view, a.trim, not a.no_label)
    out.save(a.out, quality=90)
    print("%s, %d x %d" % (a.out, out.width, out.height))


if __name__ == "__main__":
    main()
