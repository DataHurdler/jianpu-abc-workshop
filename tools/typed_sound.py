#!/usr/bin/env python3
"""What typed .jianpu files should sound like, worked out from the digits.

  python3 tools/typed_sound.py jianpu/*/*.jianpu > tmp/typed.json
  node tools/same_sound.js --typed tmp/typed.json

The converter turns digits into letters; this turns them into sounding pitches by a separate
way (key note + steps of the scale + octave dots + the voice's clef or shift), and writes out the
repeats by its own rule. So a mistake in the ABC text, in a clef, or in how abcjs reads a line
shows up as a difference. It does not follow D.S., D.C., or a third time, and neither does it know
whether the typing agrees with the page.
"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jianpu2abc  # noqa: E402

SEMITONES = [0, 2, 4, 5, 7, 9, 11]      # C D E F G A B


def bars_in_playing_order(bars):
    """Bar numbers with repeats and first and second endings written out."""
    order, i, start, time = [], 0, 0, 1
    while i < len(bars) and len(order) < 5000:
        bar = bars[i]
        if bar.start_repeat and i != start:
            start, time = i, 1
        if bar.ending and str(time) not in re.findall(r"\d", str(bar.ending)):
            i += 1
            while i < len(bars) and not bars[i].ending and not bars[i - 1].right.startswith(":|"):
                i += 1
            continue
        order.append(i)
        if bar.right.startswith(":|") and time == 1:
            i, time = start, 2
            continue
        if bar.right.startswith(":|"):
            start, time = i + 1, 1
        i += 1
    return order


def sound(path):
    """(name of the ABC file, [[voice, [[start in beats, pitch or "x", length]], length of the part]])"""
    piece = jianpu2abc.Piece(path)
    piece.read()
    problems = piece.check()
    if problems:
        raise SystemExit("%s does not pass the converter's checks: %s" % (path, problems[0]))
    outputs = piece.outputs()
    top = outputs[0][3]
    where = [(s, b) for s, system in enumerate(top.systems) for b in range(len(system))]
    order = bars_in_playing_order([top.systems[s][b] for s, b in where])
    voices, used = [], {}
    for voice, _, options, part, shift in outputs:
        k = used.get(part.pid, 0)       # which of the voices that share this staff
        used[part.pid] = k + 1
        octave = 12 * (shift + ("treble+8" in options) - ("treble-8" in options))
        at, notes, tied = Fraction(0), [], {}
        for number in order:
            s, b = where[number]
            bar = part.systems[s][b]
            events = bar.lines[k] if bar.lines is not None else bar.events
            silent = piece._is_second_line(voice) and bar.lines is None
            for ev in events:
                length = ev.real()
                now = {}
                if ev.kind == "note" and not silent:
                    for x in [ev.typed[k]] if bar.split else ev.pitches:
                        drum = isinstance(x[0], str)
                        pitch = "x" + x[0] if drum else 60 + 12 * x[1] + SEMITONES[x[0]] + x[2] + octave
                        if pitch in tied:
                            now[pitch] = tied[pitch]
                            now[pitch][2] += length
                        else:
                            now[pitch] = [at, "x" if drum else pitch, length]
                            notes.append(now[pitch])
                tied = now if ev.kind == "note" and ev.tie else {}
                at += length
        voices.append([voice, [[float(t), p, float(d)] for t, p, d in notes], float(at)])
    return piece.header.get("abc-file", os.path.basename(path)), voices


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help=".jianpu files")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.jobs) as pool:
        json.dump(dict(pool.map(sound, a.files)), sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
