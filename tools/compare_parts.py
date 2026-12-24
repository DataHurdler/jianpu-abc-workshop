#!/usr/bin/env python3
"""List the bars in which two parts of a .jianpu file differ.

Parts that double each other are the best check on a transcription: every
difference between them should be one that was seen on the page.

Usage:
    python3 tools/compare_parts.py jianpu/<book>/<piece>.jianpu suona:banhu yangqin:sanxian

Articulation marks, tremolo strokes, arcs, and {marks} are ignored; pitch,
octave marks, and rhythm are compared. Add --ignore-octave to compare
without octave marks. Systems in which either part has no staff (`absent`)
are skipped. Read-only: it writes nothing.

Works with Python 3.8 or later; standard library only.
"""
import argparse
import re
import sys

HEADER = {"title", "subtitle", "composer", "arranger", "source", "key", "meter", "tempo",
          "unit", "status", "number", "abc-file", "first-bar", "note", "score", "part", "voice", "percmap", "octave-shift"}


def read_parts(path):
    """Return {part: [bar, ...]}. A bar is a list of tokens, or None where the
    part has no staff in that system (`absent`), so that bar numbers agree with
    the converter's."""
    systems = [{}]
    open_ended = set()              # systems that end without a printed bar line (.|)
    order = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("@"):
            systems.append({})
            continue
        m = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*)$", line)
        if not m or line.startswith("#") or m.group(1) in HEADER:
            continue
        name, text = m.groups()
        if name not in order:
            order.append(name)
        if text == "absent":
            systems[-1][name] = None
        elif re.match(r"^=\s*[A-Za-z][\w-]*$", text):
            systems[-1][name] = systems[-1][text[1:].strip()]
        else:
            text = re.sub(r"\{[^}]*\}", " ", text)
            text = re.sub(r"\[\d+(,\d+)*", " ", text)
            if text.split()[-1:] == [".|"]:     # the bar goes on in the next system
                open_ended.add(len(systems) - 1)
                text = text[:-2] + "|"
            bars = [b.split() for b in re.split(r":\|:|\|:|:\||\|\]|\|\||\|", text)]
            bars = [b for b in bars if b]
            for i, b in enumerate(bars):
                if b == ["%"]:              # the sign for "repeat the bar before"
                    before = (systems[-2].get(name) or [None]) if i == 0 and len(systems) > 1 else bars[:i]
                    bars[i] = before[-1] if before else None
                elif len(b) == 1 and re.match(r"^=[A-Za-z]", b[0]):     # "same as" that part
                    bars[i] = systems[-1][b[0][1:]][i]
            systems[-1].setdefault(name, []).extend(bars)
    parts = {name: [] for name in order}
    for i, system in enumerate(systems):
        count = max([len(bars) for bars in system.values() if bars] or [0])
        for name, bars in system.items():
            bars = [None] * count if bars is None else list(bars)
            if i - 1 in open_ended and bars and parts[name]:
                last, more = parts[name].pop(), bars.pop(0)
                bars.insert(0, None if last is None and more is None else (last or []) + (more or []))
            parts[name].extend(bars)
    return parts


def first_bar(path):
    """The number of the first bar: the first-bar: header line, or 1."""
    m = re.search(r"^first-bar:\s*(-?\d+)\s*$", open(path, encoding="utf-8").read(), re.M)
    return int(m.group(1)) if m else 1


def strip(token, ignore_octave):
    t = re.sub(r"^[>^~!]+", "", token)
    t = re.sub(r"/+$", "", t)
    if ignore_octave:
        t = t.replace("'", "").replace(",", "")
    return t


def main():
    ap = argparse.ArgumentParser(description="List the bars in which two parts differ.")
    ap.add_argument("file")
    ap.add_argument("pairs", nargs="+", help="pairs of part ids, such as suona:banhu")
    ap.add_argument("--ignore-octave", action="store_true")
    args = ap.parse_args()
    parts = read_parts(args.file)
    for pair in args.pairs:
        a, _, b = pair.partition(":")
        if a not in parts or b not in parts:
            print("unknown part in %r; parts are: %s" % (pair, ", ".join(parts)), file=sys.stderr)
            return 1
        diffs = []
        both = 0
        for i, (x, y) in enumerate(zip(parts[a], parts[b]), first_bar(args.file)):
            if x is None or y is None:
                continue
            both += 1
            sx = [strip(t, args.ignore_octave) for t in x if t not in ("(", ")", ")(")]
            sy = [strip(t, args.ignore_octave) for t in y if t not in ("(", ")", ")(")]
            if sx != sy:
                diffs.append("  bar %d: %s  <>  %s" % (i, " ".join(sx), " ".join(sy)))
        print("%s vs %s: %d of %d bars differ" % (a, b, len(diffs), both))
        print("\n".join(diffs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
