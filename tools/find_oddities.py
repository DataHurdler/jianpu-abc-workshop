#!/usr/bin/env python3
"""List places in typed .jianpu files that deserve a second look at the page.

  python3 tools/find_oddities.py jianpu/<book>/<piece>.jianpu [more files]
  python3 tools/find_oddities.py --dots <file>      same figure, other octave dots
  python3 tools/find_oddities.py --pairs <file>     every bar in which two parts differ in a note or two

Nothing here is an error by itself. Composers vary a figure, and books have misprints. The
list only says where a slip in the typing would look just like this:

  digit    several parts have the same bar; one part has one other digit
  rhythm   several parts have the same digits; one part has another rhythm
  repeat   a part plays the same bar several times, and once with one other digit
  leap     a leap of a sixth or more to a note and back, which one octave dot would undo
  extreme  a part's highest or lowest note, if it occurs once and lies far from the next

Leaps that a part makes often, or that another part makes at the same place, are left out
(--all shows them). Bars with a {??} or {ed} mark are left out, except with --pairs.
"""
import argparse
import collections
import itertools
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_parts  # noqa: E402

NOTE = re.compile(r"^[>^~!]*([#b=]*)([0-7x])([',]*)((?:\+[#b=]*[0-7][',]*)*)(_*)(\.*)(/*)$")
BAR = r"\s(?:\|\||\|\]|:\|:|:\||\.\||::|\|)(?:\s\|:)?(?=\s|$)"
SEMITONES = {"1": 0, "2": 2, "3": 4, "4": 5, "5": 7, "6": 9, "7": 11}


# --- reading ----------------------------------------------------------------

def notes(bar):
    """The notes, rests, and dashes of a bar, without grace notes and a second line."""
    out, grace = [], False
    for t in bar or []:
        if t.startswith("//"):
            break
        if re.match(r"^[ga]\($", t):
            grace = True
        elif t == ")" and grace:
            grace = False
        elif not grace:
            t = t if NOTE.match(t) else t.strip("()")
            if t == "-" or NOTE.match(t):
                out.append(t)
    return out


def digit(t):
    """The top digit, without dots and signs."""
    return "-" if t == "-" else re.sub(r"[',_./>^~!]", "", t).split("+")[0]


def rhythm(t):
    return "-" if t == "-" else re.sub(r"[^_.]", "", t)


def pitch(t):
    """Semitones above an undotted 1, or None for a rest or a drum."""
    m = NOTE.match(t)
    if not m or m.group(2) in "0x":
        return None
    accidentals, dots = m.group(1), m.group(3)
    return SEMITONES[m.group(2)] + 12 * (dots.count("'") - dots.count(",")) + accidentals.count("#") - accidentals.count("b")


def is_digit(t):
    return re.search("[1-7]", t)


class Piece:
    """A typed file: bars per part, where each bar is on the page, and which bars carry a mark."""

    def __init__(self, path):
        self.path = path
        self.first = compare_parts.first_bar(path)
        self.typed = compare_parts.read_parts(path)
        self.parts = {k: [notes(b) for b in v] for k, v in self.typed.items()}
        self.pitched = [k for k, v in self.parts.items() if not any("x" in t for b in v for t in b)]
        self.place, self.marked = {}, collections.defaultdict(set)
        self._places()

    def _places(self):
        done = width = 0
        page = None
        for line in open(self.path, encoding="utf-8"):
            if line.startswith("@"):
                done, width, page = done + width, 0, line[1:].strip()
                continue
            m = re.match(r"(\w+): (.*)", line)
            if page is None or not m or m.group(2).strip() == "absent" or m.group(2).startswith("="):
                continue
            text = re.sub(r"^\|:", "", m.group(2).strip()).replace("| |:", "|").replace(":| |:", ":|")
            bars = re.split(BAR, " " + text)
            if not bars[-1].strip():
                bars.pop()
            width = max(width, len(bars))
            for i, bar in enumerate(bars):
                number = done + i + self.first
                self.place[number] = (page, i + 1)
                if "{??" in bar or "{ed" in bar:
                    self.marked[m.group(1)].add(number)

    def line(self, part):
        """[(bar, note, pitch)] for the single notes of a part."""
        return [(i + self.first, t, pitch(t)) for i, b in enumerate(self.parts[part]) for t in b
                if "+" not in t and pitch(t) is not None]


# --- looking ----------------------------------------------------------------

def one_other(a, b):
    """True if two equally long lists differ in exactly one place."""
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


def shape(bar):
    return tuple(map(digit, bar)), tuple(map(rhythm, bar))


def against_other_parts(p):
    for i in range(max(len(v) for v in p.parts.values())):
        groups = collections.defaultdict(list)
        for k in p.pitched:
            if i < len(p.parts[k]) and sum(1 for t in p.parts[k][i] if is_digit(t)) >= 4:
                groups[shape(p.parts[k][i])].append(k)
        for (digits, beats), few in groups.items():
            for (digits2, beats2), many in groups.items():
                if len(many) < max(2, 2 * len(few)):
                    continue
                kind = None
                if beats == beats2 and one_other(digits, digits2):
                    kind = "digit"
                elif beats != beats2 and digits == digits2:
                    kind = "rhythm"
                for k in few if kind else ():
                    yield kind, i + p.first, k, " ".join(p.parts[k][i]), "%s: %s" % (", ".join(many), " ".join(p.parts[many[0]][i]))


def against_itself(p):
    for k in p.pitched:
        groups = collections.defaultdict(list)
        for i, bar in enumerate(p.parts[k]):
            if sum(1 for t in bar if is_digit(t)) >= 5:
                groups[shape(bar)].append(i + p.first)
        for (digits, beats), where in groups.items():
            for (digits2, beats2), often in groups.items():
                if len(where) == 1 and len(often) >= 2 and beats == beats2 and one_other(digits, digits2):
                    yield ("repeat", where[0], k, " ".join(p.parts[k][where[0] - p.first]),
                           "bars %s: %s" % (", ".join(map(str, often[:5])), " ".join(p.parts[k][often[0] - p.first])))


def leaps(p, everything):
    lines = {k: p.line(k) for k in p.pitched}
    steps = {k: collections.Counter((a[2], b[2]) for a, b in zip(v, v[1:])) for k, v in lines.items()}
    wide = {k: sum(abs(a[2] - b[2]) >= 9 for a, b in zip(v, v[1:])) / max(1, len(v)) for k, v in lines.items()}
    # which parts make a step (pitch, pitch) in the same bars; listed by bar
    together = collections.defaultdict(lambda: collections.defaultdict(set))
    for k, v in lines.items():
        for a, b in zip(v, v[1:]):
            for bar in {a[0], b[0]}:
                together[bar][a[0], b[0], a[2], b[2]].add(k)
    for k, v in lines.items():
        for a, b, c in zip(v, v[1:], v[2:]):
            up, down = b[2] - a[2], b[2] - c[2]
            if c[0] - a[0] > 2 or abs(up) < 9 or abs(down) < 9 or up * down < 0:
                continue
            octave = -12 if up > 0 else 12
            if abs(up + octave) > 5 or abs(down + octave) > 5:
                continue
            pairs = ((a[2], b[2]), (b[2], c[2]))
            habit = wide[k] > 0.06 or any(steps[k][q] > 1 for q in pairs)
            shared = any(k in who and len(who) > 1 for step, who in together[b[0]].items() if step[2:] in pairs)
            if everything or not (habit or shared):
                yield "leap", b[0], k, "%s %s %s" % (a[1], b[1], c[1]), ""


def extremes(p):
    for k in p.pitched:
        line = p.line(k)
        heights = sorted(set(z[2] for z in line))
        if len(line) < 30 or len(heights) < 2:
            continue
        for end, following in ((heights[0], heights[1]), (heights[-1], heights[-2])):
            where = [z for z in line if z[2] == end]
            if len(where) == 1 and abs(end - following) >= 3:
                yield "extreme", where[0][0], k, where[0][1], "the next note is %d semitones away" % abs(end - following)


def oddities(p, everything=False):
    found = itertools.chain(against_other_parts(p), against_itself(p), leaps(p, everything), extremes(p))
    return [z for z in found if z[1] not in p.marked[z[2]]]


# --- octave dots of the same figure -----------------------------------------

def dots(bar):
    return tuple(z.count("'") - z.count(",") for t in bar for z in t.split("+") if is_digit(z))


def chord(t):
    """All digits of a note, without dots and signs."""
    return re.sub(r"[^0-7#b=+-]", "", t)


def same_figure(figure):
    """Two figures with the same key differ only in octave dots."""
    return tuple((chord(t), rhythm(t)) for t in figure)


def plain(figure):
    return " ".join(re.sub(r"[>^~!]|/+$", "", t) for t in figure)


def level(d):
    """The dots relative to the first note, so that a figure moved by an octave counts as the same."""
    return tuple(x - d[0] for x in d)


def figures(p):
    """Every figure of two beats: (part, bar, beat, notes)."""
    for k, bars in p.parts.items():
        for i, bar in enumerate(bars):
            at, timed = 0, []
            for t in bar:
                if t == "-":
                    at += 1
                    continue
                timed.append((round(at, 4), t))
                at += .5 ** t.count("_") * (1.5 if t.rstrip("/").endswith(".") else 1)
            for beat in range(int(round(at)) - 1):
                figure = [t for when, t in timed if beat <= when < beat + 2]
                digits = [t for t in figure if is_digit(t)]
                if (any(when == beat for when, _ in timed) and not any("x" in t for t in figure)
                        and len(digits) >= 4 and len(set(map(chord, digits))) > 2):
                    yield k, i + p.first, beat + 1, figure


def other_dots(p):
    """Same part, same figure, other octave dots; then two parts on the same beat."""
    in_part, on_beat = collections.OrderedDict(), collections.OrderedDict()
    for f in figures(p):
        in_part.setdefault((f[0], same_figure(f[3])), []).append(f)
        on_beat.setdefault((f[1], f[2], same_figure(f[3])), []).append(f)
    for (part, _), same in in_part.items():
        kinds = collections.OrderedDict()
        for f in same:
            kinds.setdefault(dots(f[3]), []).append(f)
        if len(set(level(d) for d in kinds)) > 1:
            yield part + ", bar and beat: " + " || ".join(
                "%s: %s" % (", ".join("%d.%d" % f[1:3] for f in v), plain(v[0][3])) for v in kinds.values())
    for (bar, beat, _), same in sorted(on_beat.items(), key=lambda z: z[0][:2]):
        kinds = collections.OrderedDict()
        for f in same:
            kinds.setdefault(level(dots(f[3])), []).append(f)
        if len(kinds) > 1:
            yield "bar %d, beat %d: " % (bar, beat) + " || ".join(
                "%s: %s" % (", ".join(f[0] for f in v), plain(v[0][3])) for v in kinds.values())


# --- pairs of parts ---------------------------------------------------------

def pairs(p):
    """Bars in which two parts differ in at most a quarter of their notes."""
    def digits(bar):
        found = [re.sub(r"[^0-7#b=+xX]", "", t) for t in bar if t != "-"]
        return [t for t in found if t]
    for a, b in itertools.combinations(p.typed, 2):
        for i, (x, y) in enumerate(zip(p.typed[a], p.typed[b])):
            if not x or not y or len(x) != len(y) or len(x) < 3:
                continue
            u, v = digits(x), digits(y)
            differ = sum(s != t for s, t in zip(u, v))
            if len(u) == len(v) and len(set(u)) > 2 and 1 <= differ <= max(1, len(u) // 4):
                yield "bar %d, %s and %s: %s  <>  %s" % (i + p.first, a, b, " ".join(x), " ".join(y))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--dots", action="store_true", help="the same figure with other octave dots")
    ap.add_argument("--pairs", action="store_true", help="bars in which two parts differ in a note or two")
    ap.add_argument("--all", action="store_true", help="also leaps that are a habit of the part")
    a = ap.parse_args()
    for path in a.files:
        p = Piece(path)
        print("== " + path)
        if a.dots or a.pairs:
            for text in itertools.chain(other_dots(p) if a.dots else (), pairs(p) if a.pairs else ()):
                print("  " + text)
            continue
        for kind, bar, part, text, other in oddities(p, a.all):
            page, number = p.place.get(bar, ("?", 0))
            print("  %-7s bar %d (%s, bar %d), %s: %s%s" % (kind, bar, page, number, part, text, "  | " + other if other else ""))


if __name__ == "__main__":
    main()
