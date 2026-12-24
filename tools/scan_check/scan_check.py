#!/usr/bin/env python3
"""Compare the octave dots typed in .jianpu files with the scanned pages.

  python3 tools/scan_check/scan_check.py jianpu/<book>/<piece>.jianpu [more pieces of the same book]

Two programs look at every note on the page: one that has learned the print of the book from
the typing itself, and one that counts dots. A note is reported when both see the same thing
and it is not what is typed. Look at the page for every one of them: about the only thing the
report proves is that the place is worth a look.

It writes report.txt and pictures (sheet-1.jpg, ...) to tmp/scan-check/ (or --out). In the
pictures the typed note is blue, and what seems to be printed (dots above / between the digits
of a chord / below) is red. Bars that already carry a {??} or {ed} mark are only counted.

It does not look at rhythm lines, slurs, words, or signs, and it says which lines it could not
find on the page. Handwriting and small or blurred scans do not work, and neither do separate
parts that were typed as a score. Give several pieces of one book together: the more notes of the same print, the better the learned reader.

Where the pages are is in pages.json, in this folder:
  {"match": "<folder>/<start of the file name>", "pdf": "scans/book.pdf", "offset": 4, "dpi": 264}
  {"match": "...", "images": "scans/piece/page-%02d.jpg", "offset": 0}
offset is added to the page number of the .jianpu file ("@ p6 s1"). The last entry that fits
counts. "pages": {"2": 2} names single pages that do not follow the offset, and
"turn": [11] lists PDF pages that were scanned upside down.

Needs: python3 -m pip install pillow numpy scipy scikit-learn, and Ghostscript for PDFs.
"""
import argparse
import json
import os
import subprocess
import sys
import time

# one thread for each process: the work is spread over processes instead
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(name, "1")

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    import sklearn  # noqa: F401
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:
    sys.exit("scan_check.py needs four packages (%s): python3 -m pip install pillow numpy scipy scikit-learn" % e)

from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import layout  # noqa: E402
import match  # noqa: E402
import readers  # noqa: E402
import typed  # noqa: E402


# --- the pictures of the pages ----------------------------------------------

def place_of(path, places):
    name = "/".join(os.path.abspath(path).split(os.sep)[-2:])
    fitting = [p for p in places if name.startswith(p["match"])]
    if not fitting:
        sys.exit("%s: no entry in pages.json fits %s" % (path, name))
    return fitting[-1]


def picture(place, page, folder):
    """The file with the picture of a page; renders it from the PDF the first time."""
    number = place.get("pages", {}).get(str(page), page + place.get("offset", 0))
    if "images" in place:
        return os.path.join(ROOT, place["images"] % number)
    out = os.path.join(folder, "%s-%03d.png" % (place["match"].strip("/").replace("/", "_"), number))
    if not os.path.exists(out):
        os.makedirs(folder, exist_ok=True)
        subprocess.run(["gs", "-q", "-dSAFER", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pnggray", "-r%d" % place.get("dpi", 264),
                        "-dFirstPage=%d" % number, "-dLastPage=%d" % number, "-o", out + ".part",
                        os.path.join(ROOT, place["pdf"])], check=True)
        if number in place.get("turn", []):
            Image.open(out + ".part").rotate(180).save(out + ".part", "PNG")
        os.replace(out + ".part", out)
    return out


# --- one piece --------------------------------------------------------------

def look_at(job):
    """Read all pages of one piece and match them with the typing."""
    path, files, first_reader = job
    lines = typed.read(path)
    pages = {p: layout.read_page(files[p]) for p in sorted(lines)}
    found = match.learn_print(lines, pages, first_reader)
    name = os.path.basename(path)[:-len(".jianpu")]
    records, _, notes = readers.samples(name, lines, pages, found)
    dots, skipped, compared = readers.counted(name, lines, pages)
    gray = {p: (g["gray"], g["H"]) for p, g in pages.items()}
    return dict(name=name, path=path, records=records, dots=dots, skipped=skipped, notes=notes, compared=compared, gray=gray)


# --- the report -------------------------------------------------------------

def dots_text(values):
    return "/".join(str(v) for v in values)


def label_font():
    for name in ("/System/Library/Fonts/Supplemental/Arial.ttf", "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, 13)
        except OSError:
            continue
    return ImageFont.load_default()


def draw(notes, gray, out, columns=12, width=130, height=126):
    """A sheet with the place of every reported note."""
    font = label_font()
    sheet = Image.new("RGB", (columns * width, -(-len(notes) // columns) * height), "white")
    pen = ImageDraw.Draw(sheet)
    for i, z in enumerate(notes):
        page, H = gray[z["piece"]][z["page"]]
        scale = 24 / H
        half, tall = (width - 6) / 2 / scale, (height - 34) / scale
        left, top = int(z["x"] - half), int(z["y"] - tall * .62)
        part = Image.fromarray(page).crop((left, top, left + int(2 * half), top + int(tall)))
        # outside the page, crop() gives black; make it paper
        paper = Image.new("L", part.size, 255)
        paper.paste(part, mask=Image.new("L", (page.shape[1], page.shape[0]), 255).crop(
            (left, top, left + int(2 * half), top + int(tall))))
        x, y = i % columns * width, i // columns * height
        sheet.paste(paper.resize((width - 6, height - 34), Image.LANCZOS), (x + 3, y + 31))
        pen.rectangle([x, y, x + width - 1, y + height - 1], outline=(190, 190, 190))
        pen.text((x + 3, y + 1), "%d  %s" % (z["id"], z["typed"][:12]), fill=(0, 0, 200), font=font)
        pen.text((x + 3, y + 15), "%s, not %s" % (dots_text(z["got"]), dots_text(z["want"])), fill=(200, 0, 0), font=font)
    sheet.save(out, quality=88)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help=".jianpu files of one book (the same print)")
    ap.add_argument("--pages", default=os.path.join(HERE, "pages.json"), help="where the pages are (default: pages.json here)")
    ap.add_argument("--out", default=os.path.join(ROOT, "tmp", "scan-check"), help="folder for the report")
    ap.add_argument("--jobs", type=int, default=3, help="processes at the same time (default 3)")
    a = ap.parse_args()
    start = time.time()
    places = json.load(open(a.pages, encoding="utf-8"))
    os.makedirs(a.out, exist_ok=True)
    first_reader = layout.reader_from_fonts()
    jobs = []
    for f in a.files:
        place = place_of(f, places)
        jobs.append((f, {p: picture(place, p, os.path.join(a.out, "pages")) for p in typed.read(f)}, first_reader))
    with ProcessPoolExecutor(a.jobs) as pool:
        pieces = list(pool.map(look_at, jobs))
        records = [r for z in pieces for r in z["records"]]
        learned = readers.learned(records, pool.map)
    counted = [c for z in pieces for c in z["dots"]]
    notes = readers.both(counted, learned)
    marks = {z["name"]: typed.marked_bars(z["path"]) for z in pieces}
    marked = [z for z in notes if (z["page"], z["system"], z["part"], z["bar"]) in marks[z["piece"]]]
    notes = [z for z in notes if z not in marked]
    lines = ["Dots are given as above/below, or above/between/below for a chord.", ""]
    for z in pieces:
        lines.append("%s: %d notes typed, %d compared by the counter, %d digits read by the learned reader"
                     % (z["name"], z["notes"], z["compared"], len(z["records"])))
        for p, system, part, n in z["skipped"]:
            lines.append("  not found on the page: p. %d, %s, %s (%d notes)" % (p, system, part, n))
    lines += ["", "%d notes to look at; %d more in bars that already have a mark" % (len(notes), len(marked)), ""]
    for i, z in enumerate(notes, 1):
        z["id"] = i
        lines.append("%4d  %s p. %d %s, %s, bar %d of the line: typed %s (dots %s), printed dots seem to be %s" % (
            i, z["piece"], z["page"], z["system"], z["part"], z["bar"], z["typed"], dots_text(z["want"]), dots_text(z["got"])))
    text = "\n".join(lines) + "\n"
    with open(os.path.join(a.out, "report.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(dict(notes=notes, marked=marked, counted=counted, learned=learned), f, ensure_ascii=False)
    gray = {z["name"]: z["gray"] for z in pieces}
    for k in range(0, len(notes), 144):
        draw(notes[k:k + 144], gray, os.path.join(a.out, "sheet-%d.jpg" % (k // 144 + 1)))
    print(text if len(notes) <= 40 else "\n".join(lines[:lines.index("", 2) + 2]))
    print("report: %s (%.0f s)" % (os.path.relpath(os.path.join(a.out, "report.txt")), time.time() - start))


if __name__ == "__main__":
    main()
