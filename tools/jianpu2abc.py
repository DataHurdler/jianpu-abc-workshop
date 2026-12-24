#!/usr/bin/env python3
"""Convert a plain-text jianpu file (see docs/jianpu-text-format.md) to ABC.

Usage:
    python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu           # check only
    python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu --write   # check, then write both ABC files
    python3 tools/jianpu2abc.py <file> --stdout                        # check, then print the ABC
    python3 tools/jianpu2abc.py <file> --stdout --playback             # the same for the version for listening

The ABC files are abc/<name>.abc, the full score, and abc-playback/<name>.abc,
the version for listening, without the signs that disturb playback (tremolo,
trills, mordents, accents, dynamics). <name> is the abc-file: line in the
header of the jianpu file (such as 雜技音乐曲集/01-开幕式).

Without --write nothing is written (dry run). The checks always run:
every bar of every part must add up to the meter, all parts of a system
must have the same number of bars, and bar lines must agree across parts.
Any error stops the conversion; no ABC is produced from a file that fails.

Works with Python 3.8 or later; standard library only.
"""
import argparse
import os
import re
import sys
from fractions import Fraction as F

LETTERS = "CDEFGAB"
SHARP_ORDER = "FCGDAEB"
FLAT_ORDER = "BEADGCF"
KEY_SIGS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
            "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7}
ACC_ABC = {-2: "__", -1: "_", 0: "=", 1: "^", 2: "^^"}

# {name} marks that become an ABC decoration on the next note.
DECORATIONS = {
    "pppp": "!pppp!", "ppp": "!ppp!", "pp": "!pp!", "p": "!p!", "mp": "!mp!",
    "mf": "!mf!", "f": "!f!", "ff": "!ff!", "fff": "!fff!", "ffff": "!ffff!",
    "sfz": "!sfz!", "sf": "!sfz!",
    "cresc(": "!crescendo(!", "cresc)": "!crescendo)!",
    "dim(": "!diminuendo(!", "dim)": "!diminuendo)!",
    "tr(": "!trill(!", "tr)": "!trill)!",
    "stacc": ".", "ten": "!tenuto!", "marcato": "!marcato!", "breath": "!breath!",
    "mordent": "!mordent!", "uppermordent": "!uppermordent!",
    "segno": "!segno!", "coda": "!coda!", "fine": "!fine!", "fermata": "!fermata!",
    "dc": "!D.C.!", "ds": "!D.S.!", "dcalfine": "!D.C.alfine!", "dsalfine": "!D.S.alfine!",
    "upbow": "!upbow!", "downbow": "!downbow!", "arpeggio": "!arpeggio!",
    "da": '"^扌"',                 # 打音: a finger taps between two equal notes
}
# Marks that may stand at the end of a bar, on the bar line itself.
BARLINE_DECOS = {"!fine!", "!fermata!", "!segno!", "!coda!", "!D.C.!", "!D.S.!", "!D.C.alfine!", "!D.S.alfine!"}
# What the playback version keeps of the signs: the ones that say which bar comes next.
ROAD_MAP = {"!segno!", "!coda!", "!fine!", "!D.C.!", "!D.S.!", "!D.C.alfine!", "!D.S.alfine!"}
PLACEHOLDER_TEMPO = "1/4=120"   # in the playback version, for a piece whose source gives no number
HIDDEN_TEMPO = "[I:printtempo 0]%s[I:printtempo 1]"     # a tempo that is played but not printed
PREFIX_DECOS = {">": "!accent!", "^": "!fermata!", "~": "!trill!", "!": "!wedge!"}
# n notes of a tuplet are played in the time of TUPLET_TIME[n] notes of the same kind.
TUPLET_TIME = {3: 2, 5: 4, 6: 4, 7: 4, 9: 4}
BARLINES = {"|": "|", "||": "||", "|]": "|]", ":|": ":|", ":|:": "::", "::": "::", ".|": "[|]"}
# Typed .| where a system ends and no bar line is printed (music without bar lines).
NO_BARLINE = "[|]"              # ABC's invisible bar line; abcjs does not count a bar there

NOTE_RE = re.compile(
    r"^(?P<pre>[>^~!]*)"
    r"(?P<body>(?:[#b=]?[0-7x][',]*\+)*[#b=]?[0-7x][',]*)"
    r"(?P<under>_*)(?P<dots>\.{0,2})(?P<trem>/{0,3})$")
MEMBER_RE = re.compile(r"^(?P<acc>[#b=]?)(?P<deg>[0-7x])(?P<oct>[',]*)$")
TOKEN_RE = re.compile(r"\{[^}]*\}|\S+")
SAME_RE = re.compile(r"^=([A-Za-z][\w-]*)$")
# Marks that a copied bar keeps when it is typed % or =part: how the notes are
# played, not the dynamics, words, signs, and remarks printed at the first bar.
COPIED_MARKS = {"stacc", "ten", "tr(", "tr)", "upbow", "downbow", "arpeggio", "da", "mordent", "uppermordent", "split"}


class JianpuError(Exception):
    pass


def balance_arcs(tokens, keep_left=False, keep_right=False):
    """Drop the arc ends in copied music whose other end was not copied.

    keep_left and keep_right leave the ends of arcs that come in from the system
    before or run on into the next one."""
    out = list(tokens)
    opened = []                     # positions of groups still open
    for i, tok in enumerate(tokens):
        if tok == ")(":
            if opened:
                opened.pop()
            elif not keep_left:
                raise JianpuError("a bar typed as % or =part copies music that starts on the last note of an arc; "
                                  "type that bar in full")
            opened.append(i)
        elif tok.endswith("(") and not tok.startswith("{"):
            opened.append(i)
        elif tok == ")":
            if opened:
                opened.pop()
            elif not keep_left:
                out[i] = None
    if not keep_right:
        for i in opened:
            out[i] = ")" if tokens[i] == ")(" else None
    return [tok for tok in out if tok is not None]


def copied_marks(tokens):
    """The tokens of a bar without the marks that belong to its first printing only."""
    return [t for t in tokens
            if not t.startswith("{") or t[1:-1].strip() in COPIED_MARKS or t.startswith("{perc:")]


class Key:
    """A jianpu key line such as 1=G or 6=E.

    A comma after the letter (1=bB,) puts 1 an octave lower than the usual place,
    the octave from middle C up; an apostrophe puts it an octave higher.
    """

    def __init__(self, text):
        m = re.match(r"^\s*([16])\s*=\s*(.+?)\s*$", text)
        if not m:
            raise JianpuError("cannot read key %r (expected 1=G or 6=E)" % text)
        degree, name = m.group(1), m.group(2)
        name = name.replace("♭", "b").replace("♯", "#")
        bare = name.rstrip(",'")
        self.octave = name[len(bare):].count("'") - name[len(bare):].count(",")
        name = bare
        # Chinese books print the accidental before the letter (bB); ABC wants Bb.
        if len(name) == 2 and name[0] in "b#" and name[1].upper() in LETTERS:
            name = name[1] + name[0]
        name = name[0].upper() + name[1:]
        if degree == "1":
            if name not in KEY_SIGS:
                raise JianpuError("unknown key %r" % text)
            major = name
            self.abc = name
        else:
            major = None
            for cand, n in KEY_SIGS.items():
                if Key._degree_name(cand, n, 6) == name:
                    major = cand
            if major is None:
                raise JianpuError("unknown key %r" % text)
            self.abc = name + "m"
        self.major = major
        self.nsig = KEY_SIGS[major]
        self.tonic_letter = LETTERS.index(major[0])
        self.text = "%s=%s" % (degree, name)

    @staticmethod
    def _sig_alt(nsig, letter):
        if nsig > 0 and letter in SHARP_ORDER[:nsig]:
            return 1
        if nsig < 0 and letter in FLAT_ORDER[:-nsig]:
            return -1
        return 0

    @staticmethod
    def _degree_name(major, nsig, degree):
        letter = LETTERS[(LETTERS.index(major[0]) + degree - 1) % 7]
        alt = Key._sig_alt(nsig, letter)
        return letter + {1: "#", -1: "b", 0: ""}[alt]

    def pitch(self, degree, octave_marks, octave_shift):
        """Return (letter index, octave relative to the C4 octave, key-signature alteration)."""
        steps = self.tonic_letter + degree - 1
        letter = steps % 7
        octave = steps // 7 + octave_marks + octave_shift + self.octave
        return letter, octave, Key._sig_alt(self.nsig, LETTERS[letter])


class Event:
    def __init__(self, kind, line_no):
        self.kind = kind            # "note" or "rest"
        self.line_no = line_no
        self.pitches = []           # [(letter, octave, alteration, key alteration)], low to high
        self.typed = []             # the same pitches in the order typed (top line first)
        self.dur = F(0)             # nominal length, in quarter notes
        self.scale = F(1)           # tuplet scaling of the real length
        self.tuplet = None          # ABC prefix such as "(3" on the first note of a tuplet
        self.in_tuplet = False
        self.decos = []
        self.inline = []            # inline fields and annotations before the note
        self.grace = []
        self.after = []             # small notes printed after this note
        self.word = ""              # the syllable sung on this note
        self.tie = False
        self.slur_open = 0
        self.slur_close = 0

    def real(self):
        return self.dur * self.scale


class Bar:
    def __init__(self):
        self.events = []
        self.right = None           # ABC bar line that closes the bar
        self.start_repeat = False
        self.ending = None
        self.partial = False
        self.split = False          # the staff is printed as two or more braced lines in this bar
        self.lines = None           # braced lines typed one after another with //: [events, events, ...]
        self.meter = None           # (numerator, denominator) in force
        self.leading_inline = []    # inline fields for a bar without notes
        self.end_decos = []         # decorations printed on the closing bar line


def parse_meter(text):
    m = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*$", text)
    if not m:
        raise JianpuError("cannot read meter %r" % text)
    return int(m.group(1)), int(m.group(2))


def syllables(text):
    """Split sung text: one syllable per Chinese character, or per word in letters. * is a note without one."""
    out, glue, word = [], "", False
    for ch in text:
        if ch.isspace():
            word = False
        elif ch == "*":
            out.append("")
            word = False
        elif ch in "（「《“(":
            glue, word = ch, False
        elif ch in "，。、；：？！）」》”,.;:?!)" and out:
            out[-1] += ch
            word = False
        elif word and ch < "\u2e80":
            out[-1] += ch
        else:
            out.append(glue + ch)
            glue, word = "", ch < "\u2e80"
    return out


def quote_abc(text):
    return text.replace('"', "'")


def tempo_abc(text):
    """The value of a Q: field: words, a number (1/4=96), or words and then a number."""
    m = re.match(r"^(.*?)\s*(\d+/\d+\s*=\s*\d+)?$", text.strip())
    words, number = m.group(1), (m.group(2) or "").replace(" ", "")
    return " ".join(x for x in ('"%s"' % quote_abc(words) if words else "", number) if x)


class Part:
    def __init__(self, pid, name, extra):
        self.pid = pid
        self.name = name
        self.extra = extra
        self.systems = []           # list of lists of Bar
        self.all_events = []        # every note and rest, in order
        self.stack = []             # open arcs, tuplets, grace groups
        self.line = 0               # the line of a braced staff being read (0 = the top one)
        self.line_state = {}        # line -> (stack, all_events) while another line is read
        self.pending = []           # decorations waiting for the next note
        self.pending_inline = []
        self.pending_grace = []
        self.pending_words = []     # syllables waiting for the next notes of the bar
        self.pending_starts = []    # arcs and tuplets waiting for their first note


class Piece:
    def __init__(self, path):
        self.path = path
        self.header = {}
        self.notes = []
        self.parts = []
        self.part_by_id = {}
        self.voices = []            # [(voice id, name, staff part id, extra)]
        self.percmaps = []          # %%percmap lines, as typed
        self.systems = []           # [(label, line_no)]
        self.doubts = []            # [(system index, part id, bar index, text)]
        self.edits = []             # editorial notes, same shape
        self.key = None
        self.meter = None
        self.octave_shift = 0

    # ---------- reading ----------

    def read(self):
        with open(self.path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        current = None              # index of the system being read
        seen = None
        for no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                if line.startswith("@"):
                    if current is not None:
                        self._close_system(current, seen)
                    self._begin_music()
                    self.systems.append((line[1:].strip(), no))
                    self._keys_before = {p.pid: p.key for p in self.parts}
                    current = len(self.systems) - 1
                    seen = set()
                    continue
                m = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*)$", line)
                if not m:
                    raise JianpuError("cannot read this line")
                name, value = m.group(1), m.group(2)
                if current is None:
                    self._header(name, value)
                else:
                    if name not in self.part_by_id:
                        raise JianpuError("unknown part %r" % name)
                    if name in seen:
                        raise JianpuError("part %r appears twice in this system" % name)
                    seen.add(name)
                    self._part_line(self.part_by_id[name], value, no, current)
            except JianpuError as exc:
                raise JianpuError("%s:%d: %s" % (os.path.basename(self.path), no, exc))
        if current is None:
            raise JianpuError("%s: no systems found (a system starts with a line beginning with @)"
                              % os.path.basename(self.path))
        self._close_system(current, seen)
        for part in self.parts:
            if part.stack or any(k != part.line and st[0] for k, st in part.line_state.items()):
                raise JianpuError("part %s: an opening ( is never closed" % part.pid)

    def _header(self, name, value):
        if name == "part":
            m = re.match(r"^([A-Za-z][\w-]*)\s*=\s*([^|]*?)\s*(?:\|\s*(.*))?$", value)
            if not m:
                raise JianpuError("cannot read part line (expected: part: id = name)")
            options = " ".join(x.strip() for x in (m.group(3) or "").split("|") if x.strip())
            part = Part(m.group(1), m.group(2), options)
            if part.pid in self.part_by_id:
                raise JianpuError("part %r is defined twice" % part.pid)
            self.parts.append(part)
            self.part_by_id[part.pid] = part
        elif name == "voice":
            fields = [x.strip() for x in value.split("|")]
            m = re.match(r"^([A-Za-z][\w-]*)\s*=\s*(.+)$", fields[0])
            staff = [x[len("staff="):].strip() for x in fields[1:] if x.startswith("staff=")]
            if not m or len(staff) != 1:
                raise JianpuError("cannot read voice line (expected: voice: id = name | staff=partid)")
            extra = " ".join(x for x in fields[1:] if not x.startswith("staff="))
            if any(v[0] == m.group(1) for v in self.voices):
                raise JianpuError("voice %r is defined twice" % m.group(1))
            self.voices.append((m.group(1), m.group(2).strip(), staff[0], extra))
        elif name == "note":
            self.notes.append(value)
        elif name == "percmap":
            self.percmaps.append(value)
        else:
            self.header[name] = value

    def outputs(self):
        """The ABC voices, in score order: [(voice id, name, extra, part, shift)].

        A part with voice: lines is written once per voice (one staff shared by
        several instruments becomes one line per instrument, with the same
        notes). A part without them is written as itself. shift=N in the
        options moves that voice's notes N octaves in the ABC.
        """
        def split(extra):
            shift = 0
            keep = []
            for word in extra.split():
                m = re.match(r"^shift=([+-]?\d+)$", word)
                if word.startswith("perc=") or word == "second-line":
                    continue
                if m:
                    shift = int(m.group(1))
                elif word.startswith("shift="):
                    raise JianpuError("cannot read %r (expected shift=-1 or shift=1)" % word)
                else:
                    keep.append(word)
            return " ".join(keep), shift
        outs = []
        for part in self.parts:
            mine = [v for v in self.voices if v[2] == part.pid]
            if mine:
                outs.extend((vid, name) + (split(extra)[0], part, split(extra)[1])
                            for (vid, name, _, extra) in mine)
            else:
                outs.append((part.pid, part.name) + (split(part.extra)[0], part, split(part.extra)[1]))
        return outs

    def _check_voices(self):
        for (vid, _, staff, _) in self.voices:
            if staff not in self.part_by_id:
                raise JianpuError("voice %s: unknown staff %r" % (vid, staff))
        ids = [o[0] for o in self.outputs()]
        twice = sorted(set(i for i in ids if ids.count(i) > 1))
        if twice:
            raise JianpuError("voice id used twice in the output: %s" % ", ".join(twice))
        if "score" in self.header:
            named = re.findall(r"[A-Za-z][\w-]*", self.header["score"])
            if sorted(named) != sorted(ids):
                raise JianpuError("the score: line must name each output voice once; voices are: %s"
                                  % " ".join(ids))

    def _begin_music(self):
        if self.key is not None:
            return
        for need in ("title", "key", "meter"):
            if need not in self.header:
                raise JianpuError("the header has no %s: line" % need)
        if not self.parts:
            raise JianpuError("the header defines no parts")
        self.key = Key(self.header["key"])
        self.meter = parse_meter(self.header["meter"])
        self.octave_shift = int(self.header.get("octave-shift", "0"))
        self._check_voices()
        for part in self.parts:
            part.key = self.key
            part.meter = self.meter
            perc = [w[len("perc="):] for w in part.extra.split() if w.startswith("perc=")]
            part.perc = perc[0] if perc else None

    def _close_system(self, index, seen):
        label, no = self.systems[index]
        missing = [p.pid for p in self.parts if p.pid not in seen]
        if missing:
            raise JianpuError("%s:%d: system %r lacks part(s): %s"
                              % (os.path.basename(self.path), no, label, ", ".join(missing)))
        present = [p for p in self.parts if p.systems[index] is not None]
        if not present:
            raise JianpuError("%s:%d: system %r: every part is absent"
                              % (os.path.basename(self.path), no, label))
        ref = present[0]
        for p in self.parts:
            if p.systems[index] is not None:
                continue
            # The key of an absent staff changes only as it does for the printed staves that
            # were in the same key as this one: the timpani, say, may have a key of their own.
            like = [q for q in present if self._keys_before[q.pid].text == p.key.text]
            keys = [q.key.text for q in like]
            like = [q for q in like if keys.count(q.key.text) == max(map(keys.count, keys))][:1]
            bars = []
            for bi, rb in enumerate(ref.systems[index]):
                b = Bar()
                b.right, b.start_repeat, b.ending = rb.right, rb.start_repeat, rb.ending
                b.partial, b.meter = rb.partial, rb.meter
                ev = Event("rest", no)
                ev.dur = sum((e.real() for e in rb.events), F(0))
                if like:
                    ev.inline = [x for e in like[0].systems[index][bi].events for x in e.inline
                                 if x.startswith(("[K:", "[M:"))]
                else:
                    ev.inline = [x for e in rb.events for x in e.inline if x.startswith("[M:")]
                b.events = [ev]
                bars.append(b)
                p.all_events.append(ev)
            p.systems[index] = bars
            p.meter = ref.meter
            if like:
                p.key = like[0].key

    # ---------- one part line ----------

    def _expand(self, part, text, sys_index):
        """Write out bars typed as % (the sign for "repeat the bar before") or =part
        ("same as" that part, in this bar). Marks typed beside the sign stay."""
        if not hasattr(self, "_bars"):
            self._bars = {}         # (system index, part id) -> [tokens of each bar]

        def music(tokens):
            return [t for t in tokens if not t.startswith("{") and not re.match(r"^\[\d", t)]

        pieces = [[]]               # bars (lists of tokens) and bar lines (strings), as typed
        for tok in TOKEN_RE.findall(text):
            if tok in BARLINES or tok == "|:":
                pieces.extend([tok, []])
            else:
                pieces[-1].append(tok)
        where = [i for i, x in enumerate(pieces) if isinstance(x, list) and music(x)]
        signs = [music(pieces[i]) for i in where]
        for sign in signs:
            if len(sign) > 1 and any(t == "%" or SAME_RE.match(t) for t in sign):
                raise JianpuError("part %s: %% and =part must stand alone in their bar" % part.pid)

        for n, sign in enumerate(signs):
            changed = [i for i, t in enumerate(pieces[where[n]]) if t.startswith("{perc:")]
            if changed and n + 1 < len(signs) and signs[n + 1] == ["%"] and \
                    music(pieces[where[n]][:changed[-1]]):
                raise JianpuError("part %s: %% after a bar that changes its {perc:...} in the middle; "
                                  "type that bar in full" % part.pid)

        def put(n, new):            # replace the sign in bar n by the music it stands for
            i = pieces[where[n]].index(signs[n][0])
            pieces[where[n]][i:i + 1] = new

        n = 0
        while n < len(where):
            same = SAME_RE.match(signs[n][0])
            if same:
                src = self._bars.get((sys_index, same.group(1)))
                if src is None:
                    raise JianpuError("part %s: %s must come after the line of %s in the same system, "
                                      "and that staff must be printed there" % (part.pid, signs[n][0], same.group(1)))
                end = n             # take the bars with the same sign together, for arcs that cross a bar line
                while end < len(where) and signs[end] == signs[n]:
                    end += 1
                if end > len(src):
                    raise JianpuError("part %s: %s in bar %d, but %s has only %d bar(s) in this system"
                                      % (part.pid, signs[n][0], end, same.group(1), len(src)))
                run = []
                for k in range(n, end):
                    run.extend(copied_marks(src[k]) + ["|"])
                run = balance_arcs(run, keep_left=n == 0, keep_right=end == len(where))
                for k in range(n, end):
                    cut = run.index("|")
                    put(k, run[:cut])
                    run = run[cut + 1:]
                n = end
                continue
            if signs[n] == ["%"]:
                before = pieces[where[n - 1]] if n else getattr(part, "last_bar", None)
                if before is None:
                    raise JianpuError("part %s: %% with no typed bar before it" % part.pid)
                put(n, balance_arcs(copied_marks([t for t in before if not re.match(r"^\[\d", t)])))
            n += 1
        bars = [[t for t in pieces[i] if not re.match(r"^\[\d", t)] for i in where]
        self._bars[(sys_index, part.pid)] = bars
        if bars:
            part.last_bar = bars[-1]
        return " ".join(x if isinstance(x, str) else " ".join(x) for x in pieces)

    def _part_line(self, part, text, line_no, sys_index):
        if not hasattr(self, "_raw"):
            self._raw = {}
        m = re.match(r"^=\s*([A-Za-z][\w-]*)$", text.strip())
        if m:
            # This instrument shares another part's staff in this system only:
            # it gets that staff's notes. Doubts and editorial notes stay with the staff.
            src = (sys_index, m.group(1))
            if src not in self._raw:
                raise JianpuError("part %s: =%s must come after the line of %s in the same system"
                                  % (part.pid, m.group(1), m.group(1)))
            text = re.sub(r"\{(\?\?|ed):[^}]*\}", " ", self._raw[src])
            text = re.sub(r"\{(mark|tempo|segno|fine|dc|ds|dsalfine|dcalfine|coda)(:[^}]*)?\}", " ", text)
        self._raw[(sys_index, part.pid)] = text
        if text.strip() == "absent":
            # The staff is not printed in this system; it is filled with rests when the system closes.
            part.systems.append(None)
            part.last_bar = None
            return
        text = self._expand(part, text, sys_index)
        self._raw[(sys_index, part.pid)] = text
        bars = []
        bar = Bar()
        bar.meter = part.meter
        jp_state = {}               # (degree, octave marks) -> alteration, within the bar

        def go_to_line(k):
            # Arcs run on from bar to bar within one line of a braced staff.
            part.line_state[part.line] = (part.stack, part.all_events)
            part.stack, part.all_events = part.line_state.get(k, ([], []))
            part.line = k

        def close(right):
            nonlocal bar, jp_state
            if part.pending_words:
                raise JianpuError("part %s: {w:...} has more syllables than the bar has notes after it"
                                  % part.pid)
            if part.pending:
                stray = [d for d in part.pending if d not in BARLINE_DECOS]
                if stray:
                    raise JianpuError("part %s: %s stands before a bar line with no note after it"
                                      % (part.pid, " ".join(stray)))
                bar.end_decos = part.pending
                part.pending = []
            if bar.lines is not None:
                bar.lines.append(bar.events)
                bar.events = bar.lines[0]
                go_to_line(0)
            bar.right = right
            bars.append(bar)
            bar = Bar()
            bar.meter = part.meter
            jp_state = {}

        def last_note_or_rest():
            return bar.events[-1] if bar.events else None

        for tok in TOKEN_RE.findall(text):
            if tok in BARLINES or tok == "|:":
                if tok == "|:":
                    if bar.events:
                        close("|")
                    bar.start_repeat = True
                elif tok in (":|:", "::"):
                    if not bar.events:
                        raise JianpuError("part %s: %s with no notes before it" % (part.pid, tok))
                    close(":|")
                    bar.start_repeat = True
                else:
                    if bar.events:
                        close(BARLINES[tok])
                    elif bars and tok != "|":
                        bars[-1].right = BARLINES[tok]
                    elif tok != "|":
                        raise JianpuError("part %s: %s with no notes before it" % (part.pid, tok))
                continue
            if re.match(r"^\[\d+(,\d+)*$", tok):
                if bar.events:
                    raise JianpuError("part %s: ending %s must come right after a bar line" % (part.pid, tok))
                bar.ending = tok[1:]
                continue
            if tok.startswith("{"):
                self._mark(part, bar, tok[1:-1].strip(), sys_index, len(bars))
                continue
            if tok == "//":
                # The staff is printed as braced lines with different rhythms:
                # the next line of this bar starts here (top line first).
                if not bar.events:
                    raise JianpuError("part %s: // with nothing before it in the bar" % part.pid)
                if any(e["type"] != "arc" for e in part.stack):
                    raise JianpuError("part %s: // inside an open triplet or grace group" % part.pid)
                if bar.lines is None:
                    bar.lines = []
                bar.lines.append(bar.events)
                bar.events = []
                jp_state = {}
                go_to_line(part.line + 1)
                continue
            if tok in (")0(", "^)0("):
                # A whole-bar rest, as printed (with a fermata over it: ^)0( ).
                if bar.events:
                    raise JianpuError("part %s: )0( must stand alone in its bar" % part.pid)
                ev = Event("rest", line_no)
                ev.dur = F(bar.meter[0] * 4, bar.meter[1])
                if tok.startswith("^"):
                    ev.decos.append("!fermata!")
                self._add_event(part, bar, ev)
                continue
            if tok == "-":
                prev = last_note_or_rest()
                if prev is not None:
                    if prev.in_tuplet:
                        raise JianpuError("part %s: a dash after a tuplet note is not supported" % part.pid)
                    prev.dur += 1
                else:
                    prev = None
                    for ev in reversed(part.all_events):
                        prev = ev
                        break
                    if prev is None:
                        raise JianpuError("part %s: a dash with no note before it" % part.pid)
                    ev = Event(prev.kind, line_no)
                    ev.pitches = list(prev.pitches)
                    ev.typed = list(prev.typed)
                    ev.dur = F(1)
                    if prev.kind == "note":
                        prev.tie = True
                    self._add_event(part, bar, ev)
                continue
            if tok == "(" or re.match(r"^\d+\($", tok) or tok in ("g(", "a(", "s("):
                if tok == "(":
                    entry = {"type": "arc", "start": None}
                elif tok == "s(":
                    # An arc over equal notes that are played again (one bow, say): never a tie.
                    entry = {"type": "arc", "start": None, "slur": True}
                elif tok == "g(":
                    entry = {"type": "grace"}
                elif tok == "a(":
                    if not bar.events or bar.events[-1].kind != "note":
                        raise JianpuError("part %s: a( must come right after a note" % part.pid)
                    entry = {"type": "after"}
                else:
                    n = int(tok[:-1])
                    if n not in TUPLET_TIME:
                        raise JianpuError("part %s: tuplets of %d are not supported (known: %s)"
                                          % (part.pid, n, ", ".join(str(k) for k in sorted(TUPLET_TIME))))
                    entry = {"type": "tuplet", "n": n, "members": []}
                part.stack.append(entry)
                if entry["type"] not in ("grace", "after"):
                    part.pending_starts.append(entry)
                continue
            if tok == ")":
                if not part.stack:
                    raise JianpuError("part %s: ) without an opening (" % part.pid)
                self._close_group(part, part.stack.pop())
                continue
            if tok == ")(":
                # One arc ends on the last note and the next arc starts on that same note.
                if not part.stack or part.stack[-1]["type"] != "arc":
                    raise JianpuError("part %s: )( without an open arc" % part.pid)
                self._close_group(part, part.stack.pop())
                part.stack.append({"type": "arc", "start": len(part.all_events) - 1})
                continue
            m = NOTE_RE.match(tok)
            if not m:
                raise JianpuError("part %s: cannot read token %r" % (part.pid, tok))
            members = m.group("body").split("+")
            is_rest = members == ["0"]
            in_grace = any(e["type"] in ("grace", "after") for e in part.stack)
            ev = Event("rest" if is_rest else "note", line_no)
            ev.dur = F(1, 2 ** len(m.group("under")))
            if m.group("dots") == ".":
                ev.dur *= F(3, 2)
            elif m.group("dots") == "..":
                ev.dur *= F(7, 4)
            if not is_rest:
                for member in members:
                    mm = MEMBER_RE.match(member)
                    deg = mm.group("deg")
                    if deg == "0":
                        raise JianpuError("part %s: a rest inside a chord in %r" % (part.pid, tok))
                    if deg == "x":
                        if part.perc is None:
                            raise JianpuError("part %s: x needs perc=<abc note> on the part line" % part.pid)
                        if len(members) > 1 or mm.group("acc") or mm.group("oct") not in ("", "'"):
                            raise JianpuError("part %s: x takes no accidental, low dot, or chord (%r)"
                                              % (part.pid, tok))
                        if mm.group("oct"):         # a dot above an X: a damped stroke
                            ev.decos.append(".")
                        ev.pitches.append((part.perc, 0, 0, 0))
                        continue
                    marks = mm.group("oct").count("'") - mm.group("oct").count(",")
                    letter, octave, key_alt = part.key.pitch(int(deg), marks, self.octave_shift)
                    acc = mm.group("acc")
                    if acc:
                        alt = key_alt + {"#": 1, "b": -1, "=": 0}[acc]
                        jp_state[(deg, marks)] = alt
                    else:
                        alt = jp_state.get((deg, marks), key_alt)
                    ev.pitches.append((letter, octave, alt, key_alt))
                ev.typed = list(ev.pitches)
                ev.pitches.sort(key=lambda p: (p[1], p[0]))
            elif m.group("pre").replace("^", "") or m.group("trem"):
                raise JianpuError("part %s: a rest cannot carry %r" % (part.pid, tok))
            for ch in m.group("pre"):
                ev.decos.append(PREFIX_DECOS[ch])
            if m.group("trem"):
                ev.decos.append("!%s!" % m.group("trem"))
            if in_grace:
                if is_rest:
                    raise JianpuError("part %s: a rest inside a grace group" % part.pid)
                part.pending_grace.append(ev)
                continue
            self._add_event(part, bar, ev)

        if bar.events:
            raise JianpuError("part %s: the line must end with a bar line" % part.pid)
        if bar.start_repeat or bar.ending or bar.leading_inline:
            raise JianpuError("part %s: |: or an ending at the end of a line; put it at the start of the next system"
                              % part.pid)
        if any(b.right == NO_BARLINE for b in bars[:-1]):
            raise JianpuError("part %s: .| (no bar line printed) can only end a line" % part.pid)
        part.systems.append(bars)

    def _add_event(self, part, bar, ev):
        ev.decos = part.pending + ev.decos
        ev.inline = bar.leading_inline + part.pending_inline
        ev.grace = part.pending_grace
        part.pending, part.pending_inline, part.pending_grace = [], [], []
        bar.leading_inline = []
        if ev.kind == "note" and part.pending_words:
            ev.word = part.pending_words.pop(0)
        for entry in part.pending_starts:
            if entry["type"] == "arc":
                entry["start"] = len(part.all_events)
        part.pending_starts = []
        for entry in part.stack:
            if entry["type"] == "tuplet":
                entry["members"].append(ev)
                ev.in_tuplet = True
                ev.scale = F(TUPLET_TIME[entry["n"]], entry["n"])
        bar.events.append(ev)
        part.all_events.append(ev)

    def _close_group(self, part, entry):
        if entry["type"] == "grace":
            if not part.pending_grace:
                raise JianpuError("part %s: empty grace group" % part.pid)
            return
        if entry["type"] == "after":
            if not part.pending_grace:
                raise JianpuError("part %s: empty a( ) group" % part.pid)
            part.all_events[-1].after = part.pending_grace
            part.pending_grace = []
            return
        if entry["type"] == "tuplet":
            members = entry["members"]
            if not members:
                raise JianpuError("part %s: empty tuplet" % part.pid)
            n = entry["n"]
            q = TUPLET_TIME[n]
            members[0].tuplet = "(3" if (n == 3 and len(members) == 3) else "(%d:%d:%d" % (n, q, len(members))
            return
        start = entry["start"]
        end = len(part.all_events) - 1
        if start is None or end < start:
            raise JianpuError("part %s: an arc with no notes under it" % part.pid)
        span = part.all_events[start:end + 1]
        notes = [e for e in span if e.kind == "note"]
        if len(notes) < 2:
            raise JianpuError("part %s: an arc over fewer than two notes" % part.pid)
        same = all(e.kind == "note" for e in span) and all(
            [p[:3] for p in e.pitches] == [p[:3] for p in span[0].pitches] for e in span)
        # A small note before a later note means that note is played again: a slur, not a tie.
        # So does a sign that starts a later note anew: 扌 (打音, a finger tap) or a short wavy line.
        again = (DECORATIONS["da"], DECORATIONS["uppermordent"])
        same = same and not any(e.grace or any(d in e.decos for d in again) for e in span[1:])
        if same and not entry.get("slur"):
            for e in span[:-1]:
                e.tie = True
        else:
            span[0].slur_open += 1
            span[-1].slur_close += 1

    def _mark(self, part, bar, mark, sys_index, bar_index):
        if mark in DECORATIONS:
            part.pending.append(DECORATIONS[mark])
            return
        if mark == "partial":
            bar.partial = True
            return
        if mark == "split":
            bar.split = True
            return
        name, _, value = mark.partition(":")
        name, value = name.strip(), value.strip()
        if name == "??":
            self.doubts.append((sys_index, part.pid, bar_index, value))
        elif name == "ed":
            self.edits.append((sys_index, part.pid, bar_index, value))
        elif name == "perc":
            # Unpitched notes after this point are written as this ABC note.
            if part.perc is None:
                raise JianpuError("part %s: {perc:...} needs perc=<abc note> on the part line" % part.pid)
            part.perc = value
        elif name == "text":
            part.pending_inline.append('"^%s"' % quote_abc(value))
        elif name == "below":
            part.pending_inline.append('"_%s"' % quote_abc(value))
        elif name == "w":
            if part.pending_words:
                raise JianpuError("part %s: {w:...} begins before the last one has run out" % part.pid)
            part.pending_words = syllables(value)
        elif name == "mark":
            part.pending_inline.append("[P:%s]" % value)
        elif name == "tempo":
            part.pending_inline.append("[Q:%s]" % tempo_abc(value))
        elif name == "key":
            part.key = Key(value)
            if bar.events:  # printed inside the bar: it holds from the next note on
                part.pending_inline.append("[K:%s]" % part.key.abc)
            else:
                bar.leading_inline.append("[K:%s]" % part.key.abc)
        elif name == "meter":
            if bar.events:
                raise JianpuError("part %s: a meter change must come at the start of a bar" % part.pid)
            part.meter = parse_meter(value)
            bar.meter = part.meter
            bar.leading_inline.append("[M:%d/%d]" % part.meter)
        else:
            raise JianpuError("part %s: unknown mark {%s}" % (part.pid, mark))

    # ---------- checks ----------

    def check(self):
        errors = []
        first = self.first_bar()
        bar_no = first - 1
        self.bar_ranges = []
        for si, (label, line_no) in enumerate(self.systems):
            counts = {p.pid: len(p.systems[si]) for p in self.parts}
            if len(set(counts.values())) != 1:
                detail = ", ".join("%s=%d" % kv for kv in counts.items())
                errors.append("system %r (line %d): parts have different numbers of bars: %s"
                              % (label, line_no, detail))
                self.bar_ranges.append((bar_no + 1, bar_no))
                continue
            n = len(self.parts[0].systems[si])
            self.bar_ranges.append((bar_no + 1, bar_no + n))
            for bi in range(n):
                where = "system %r, bar %d (bar %d of the system)" % (label, bar_no + bi + 1, bi + 1)
                ref = self.parts[0].systems[si][bi]
                lengths = {}
                for p in self.parts:
                    b = p.systems[si][bi]
                    total = sum((e.real() for e in b.events), F(0))
                    lengths[p.pid] = total
                    full = F(b.meter[0] * 4, b.meter[1])
                    if not b.partial and total != full:
                        errors.append("%s, part %s: bar holds %s quarter notes, meter %d/%d needs %s"
                                      % (where, p.pid, total, b.meter[0], b.meter[1], full))
                    if b.lines is not None:
                        nv = len([v for v in self.voices if v[2] == p.pid])
                        if len(b.lines) != nv:
                            errors.append("%s, part %s: %d lines separated by //, but the staff has %d voice: lines"
                                          % (where, p.pid, len(b.lines), nv))
                        for k, line in enumerate(b.lines):
                            t = sum((e.real() for e in line), F(0))
                            if t != total:
                                errors.append("%s, part %s: line %d of the // bar holds %s quarter notes, line 1 holds %s"
                                              % (where, p.pid, k + 1, t, total))
                    if b.split:
                        nv = len([v for v in self.voices if v[2] == p.pid])
                        if nv < 2:
                            errors.append("%s, part %s: {split} needs a staff with two or more voice: lines"
                                          % (where, p.pid))
                        elif any(e.kind == "note" and len(e.typed) != nv for e in b.events):
                            errors.append("%s, part %s: in a {split} bar every chord needs %d digits, one per voice"
                                          % (where, p.pid, nv))
                    if (b.right, b.start_repeat, b.ending, b.partial, b.meter) != \
                            (ref.right, ref.start_repeat, ref.ending, ref.partial, ref.meter):
                        errors.append("%s, part %s: bar line, repeat, ending, partial mark, or meter differs from part %s"
                                      % (where, p.pid, self.parts[0].pid))
                if len(set(lengths.values())) != 1 and ref.partial:
                    errors.append("%s: partial bar has different lengths: %s"
                                  % (where, ", ".join("%s=%s" % kv for kv in lengths.items())))
            bar_no += n
            if n and self.parts[0].systems[si][-1].right == NO_BARLINE:
                bar_no -= 1         # the same bar goes on in the next system
        self.total_bars = bar_no - first + 1
        if not errors and self.header.get("tempo-marks", "").strip() == "every part":
            self._tempo_in_every_part()
        return errors

    def _tempo_in_every_part(self):
        """Give every part its own copy of each tempo change, hidden in the score.

        abcjs passes a tempo change on to the other parts only where their time is the
        same to the last decimal. The time of a part that has played a triplet can be a
        little off, and then the parts drift apart. tools/check_abc.js finds such pieces."""
        for si in range(len(self.systems)):
            for bi in range(len(self.parts[0].systems[si])):
                changes = {}                        # place in the bar -> (tempo field, parts that have it)
                for p in self.parts:
                    pos = F(0)
                    for e in p.systems[si][bi].events:
                        for x in e.inline:
                            if x.startswith("[Q:"):
                                changes.setdefault(pos, (x, set()))[1].add(p.pid)
                        pos += e.real()
                for at, (field, have) in changes.items():
                    for p in self.parts:
                        b = p.systems[si][bi]
                        for line in [] if p.pid in have else b.lines or [b.events]:
                            pos = F(0)
                            for e in line:          # the first note or rest from that place on
                                if pos >= at:
                                    n = len([x for x in e.inline if x.startswith("[")])
                                    e.inline.insert(n, HIDDEN_TEMPO % field)    # after a key or meter
                                    break
                                pos += e.real()

    def first_bar(self):
        """The number of the first bar: 1, or less where the book leaves an opening unnumbered.

        An opening of one bar is bar 0; one of five bars is bars -4 to 0."""
        value = self.header.get("first-bar", "1").strip()
        if not re.match(r"^(1|0|-[1-9]\d*)$", value):
            raise JianpuError("cannot read first-bar %r (expected 1, 0, or a negative number)" % value)
        return int(value)

    # ---------- ABC output ----------

    def unit(self):
        m = re.match(r"^1/(\d+)$", self.header.get("unit", "1/8").strip())
        if not m:
            raise JianpuError("cannot read unit %r (expected 1/8 or 1/16)" % self.header.get("unit"))
        return F(1, int(m.group(1)))

    @staticmethod
    def _split(dur):
        """Split a length (in quarters) into lengths that one note can show."""
        out = []
        rest = dur
        while rest > 0:
            best = None
            k = 8
            while k >= -6 and best is None:
                base = F(2) ** k
                for mult in (F(7, 4), F(3, 2), F(1)):
                    if base * mult <= rest and (best is None or base * mult > best):
                        best = base * mult
                k -= 1
            if best is None:
                raise JianpuError("cannot write a note of %s quarter notes" % dur)
            out.append(best)
            rest -= best
        return out

    def _length(self, dur):
        units = dur / (self.unit() * 4)
        if units == 1:
            return ""
        if units.denominator == 1:
            return str(units.numerator)
        if units.numerator == 1:
            return "/%d" % units.denominator
        return "%d/%d" % (units.numerator, units.denominator)

    _shift = 0      # octave shift of the voice being written
    _playback = False   # writing the version for listening: see playback()
    _top = True         # the voice being written is the first one of its staff
    _pick = None    # in a {split} bar: which typed digit of each chord this voice takes

    def _pitch_text(self, pitch, touched):
        letter, octave, alt, key_alt = pitch
        if isinstance(letter, str):     # an unpitched note: a fixed ABC note, see %%percmap
            return letter
        octave += self._shift
        name = LETTERS[letter]
        acc = ""
        if alt != key_alt or name in touched:
            acc = ACC_ABC[alt]
            touched.add(name)
        if octave >= 1:
            body = name.lower() + "'" * (octave - 1)
        else:
            body = name + "," * (-octave)
        return acc + body

    def _small_notes(self, group, touched):
        return "{" + "".join(self._pitch_text(g.pitches[0], touched) if len(g.pitches) == 1
                             else "[" + "".join(self._pitch_text(p, touched) for p in g.pitches) + "]"
                             for g in group) + "}"

    def _event_text(self, ev, touched):
        pieces = self._split(ev.dur)
        first_meter = parse_meter(self.header["meter"])
        if ev.kind == "rest" and F(*first_meter) < 1:
            # abcjs plays a rest of four beats at the length of a bar in the piece's first
            # meter. If that is shorter than 4/4, the voices drift apart after a change to
            # a longer meter, so the rest is written as two half rests.
            pieces = [x for d in pieces for x in ([F(2), F(2)] if d == 4 else [d])]
        out = []
        for i, d in enumerate(pieces):
            first, last = i == 0, i == len(pieces) - 1
            text = ""
            if first:
                # Inline fields go first: abcjs reads "[" right after an annotation
                # or an opening slur as the start of a chord.
                fields = [x for x in ev.inline if x.startswith("[")]
                notes = [x for x in ev.inline if not x.startswith("[")]
                if self._playback:
                    # A tempo in words alone makes abcjs play on at 60, so it becomes plain text.
                    words = [x for x in fields if re.match(r'^\[Q:"[^"]*"\]$', x)]
                    fields = [x for x in fields if x not in words
                              and not re.match(r'^\[I:printtempo 0\]\[Q:"[^"]*"\]\[', x)]
                    if self._top:
                        notes = ['"^' + x[4:-1] for x in words] + notes
                text += "".join(fields)
                text += "(" * ev.slur_open
                if ev.tuplet:
                    text += ev.tuplet
                if ev.grace:
                    text += self._small_notes(ev.grace, touched)
                text += "".join(notes) + "".join(ev.decos)
            pitches = ev.pitches
            if self._pick is not None and ev.kind == "note":
                pitches = [ev.typed[self._pick]]
            if ev.kind == "rest":
                text += "z"
            elif len(pitches) == 1:
                text += self._pitch_text(pitches[0], touched)
            else:
                text += "[" + "".join(self._pitch_text(p, touched) for p in pitches) + "]"
            text += self._length(d)
            if ev.kind == "note" and (not last or ev.tie):
                text += "-"
            if last:
                text += ")" * ev.slur_close
                if ev.after:
                    text += self._small_notes(ev.after, touched)
            out.append(text)
        return out

    def _is_second_line(self, vid):
        """True for a voice that only holds the lower line of the bars typed with //."""
        return any(v[0] == vid and "second-line" in v[3].split() for v in self.voices)

    def _empty_bar(self, bar):
        """A bar of invisible rests, for a second-line voice where the staff has one line."""
        total = sum((e.real() for e in bar.events), F(0))
        return " ".join("x" + self._length(d) for d in self._split(total))

    def _bar_text(self, bar, which=0):
        meter = bar.meter
        events = bar.lines[which] if bar.lines is not None else bar.events
        if meter[1] == 8 and meter[0] % 3 == 0:
            beat = F(3, 2)
        else:
            beat = F(1)
        touched = set()
        out = ""
        pos = F(0)
        prev = None
        for ev in events:
            texts = self._event_text(ev, touched)
            beamable = ev.kind == "note" and ev.dur < 1 and len(texts) == 1
            joined = (prev is not None and prev["beamable"] and beamable
                      and (pos // beat == prev["pos"] // beat or (ev.in_tuplet and prev["in_tuplet"]))
                      and not ev.inline and not ev.tuplet)
            if out and not joined:
                out += " "
            out += " ".join(texts)
            prev = {"beamable": beamable, "pos": pos, "in_tuplet": ev.in_tuplet}
            pos += ev.real()
        return out

    def _words(self, bars):
        """The w: line under one line of a voice, or "" if nothing is sung there.

        Every note gets a syllable or ~, a blank one. The signs * and | would be shorter,
        but abcjs counts rests for * and an opening repeat sign for |."""
        out = []
        for ev in (e for bar in bars for e in bar.events if e.kind == "note"):
            out.append(re.sub(r"([-_*|~\\])", r"\\\1", ev.word) or "~")
            out.extend("~" * (len(self._split(ev.dur)) - 1))
        while out and out[-1] == "~":
            out.pop()
        return " ".join(out)

    def _system_label(self, index):
        label = self.systems[index][0]
        m = re.match(r"^p(\d+)\s+s(\d+)$", label)
        text = "p. %s, system %s" % (m.group(1), m.group(2)) if m else label
        lo, hi = self.bar_ranges[index]
        if hi == lo:
            return "%s, bar %d" % (text, lo)
        return "%s, bars %d%s%d" % (text, lo, " to " if lo < 0 else "-", hi)

    def playback(self, source_name):
        """The ABC for listening: the same notes, rhythms, ties, slurs, grace notes, repeats,
        words, and percussion, without tremolo, trills, mordents, accents, dynamics, and the
        other signs over and under the notes."""
        for part in self.parts:
            for bar in (b for bars in part.systems for b in bars):
                bar.end_decos = [d for d in bar.end_decos if d in ROAD_MAP]
                for ev in [e for line in [bar.events] + list(bar.lines or []) for e in line]:
                    ev.decos = [d for d in ev.decos if d in ROAD_MAP]
                    ev.inline = [x for x in ev.inline if not x.startswith("!") or x in ROAD_MAP]
        self._playback = True
        try:
            return self.abc(source_name)
        finally:
            self._playback = False

    def abc(self, source_name):
        h = self.header
        out = ["%abc-2.1",
               "%% Generated by tools/jianpu2abc.py from %s." % source_name,
               "% Do not edit this file by hand: edit the .jianpu file and convert again.",
               "X:%s" % h.get("number", "1"),
               "T:%s" % h["title"]]
        if "subtitle" in h:
            out.append("T:%s" % h["subtitle"])
        for field in ("composer", "arranger"):
            if field in h:
                out.append("C:%s" % h[field])
        if "source" in h:
            out.append("S:%s" % h["source"])
        out.append("N:Source notation: jianpu, %s, %s." % (self.key.text, h["meter"]))
        if self._playback:
            out.append("N:For listening: without tremolo, trills, mordents, accents, dynamics, and playing signs.")
        for note in [] if self._playback else self.notes:
            out.append("N:%s" % note)
        out.append("N:Status: %s" % h.get("status", "draft"))
        out.append("M:%s" % h["meter"].replace(" ", ""))
        out.append("L:%s" % h.get("unit", "1/8").strip())
        tempo = tempo_abc(h.get("tempo", ""))
        if self._playback and "=" not in tempo.split('"')[-1]:
            out.insert(-2, "N:The tempo at the start, %s, is a placeholder: the source gives no number."
                       % PLACEHOLDER_TEMPO)
            tempo = " ".join(x for x in (tempo, PLACEHOLDER_TEMPO) if x)
        if tempo:
            out.append("Q:%s" % tempo)
        out.append("%%barnumbers 0")    # a bar number at the start of every line
        if self.first_bar() != 1:
            out.append("%%setbarnb 0")  # abcjs prints no number for bar 0, and it knows no lower one
        for pm in self.percmaps:
            out.append("%%%%percmap %s" % pm)
        if "score" in h:
            out.append("%%%%score %s" % h["score"])
        outs = self.outputs()
        for (vid, vname, vextra, _, vshift) in outs:
            extra = vextra if "clef=" in vextra else ("clef=treble " + vextra).strip()
            out.append('V:%s name="%s" %s' % (vid, quote_abc(vname), extra))
        for (vid, vname, vextra, _, vshift) in outs:
            if vshift:
                out.append("%% %s (%s) is written %d octave(s) %s than the source prints it."
                           % (vname, vid, abs(vshift), "higher" if vshift > 0 else "lower"))
        out.append("K:%s" % self.key.abc)
        width = max(len(o[0]) for o in outs)
        recount = False
        for si in range(len(self.systems)):
            out.append("% " + self._system_label(si))
            order = {p.pid: i for i, p in enumerate(self.parts)}
            for (dsi, pid, bi, text) in sorted(self.doubts, key=lambda d: (d[0], d[2], order[d[1]])):
                if dsi == si and not self._playback:
                    out.append("%%?? bar %d, %s: %s" % (self.bar_ranges[si][0] + bi, pid, text))
            for (dsi, pid, bi, text) in sorted(self.edits, key=lambda d: (d[0], d[2], order[d[1]])):
                if dsi == si and not self._playback:
                    out.append("%%ed bar %d, %s: %s" % (self.bar_ranges[si][0] + bi, pid, text))
            # Which voice of its staff each output is: the first voice: line is 0 (the top line).
            index, seen = {}, {}
            for o in outs:
                index[o[0]] = seen.get(o[3].pid, 0)
                seen[o[3].pid] = index[o[0]] + 1
            lines = {}
            for (vid, _, _, p, shift) in outs:
                self._shift = shift
                self._top = index[vid] == 0
                line = ""
                for bar in p.systems[si]:
                    self._pick = index[vid] if bar.split else None
                    if bar.start_repeat:
                        if line.endswith(":| "):
                            line = line[:-3] + ":: "
                        elif line.endswith("| ") and not line.endswith("|| "):
                            line = line[:-2] + "|: "
                        else:
                            line += "|: "
                    if bar.ending:
                        line += "[%s " % bar.ending
                    if self._is_second_line(vid) and bar.lines is None:
                        body = "".join(x for x in bar.events[0].inline if x.startswith(("[K:", "[M:")))
                        body += self._empty_bar(bar)
                    else:
                        body = self._bar_text(bar, index[vid])
                    line += body + " " + "".join(bar.end_decos) + bar.right + " "
                if index[vid] > 0:
                    # Section marks, tempo words, and repeat signs such as the segno are
                    # printed once per staff: keep them in the staff's first voice only.
                    line = re.sub(r"\[[PQ]:[^\]]*\]", "", line)
                    for deco in BARLINE_DECOS - {"!fermata!"}:
                        line = line.replace(deco, "")
                lines[vid] = line.rstrip()
            # abcjs moves its count back when it meets an ending. Bars are counted
            # straight through here, so its count is set right on the next line.
            # The same goes for a line that began before bar 0.
            if recount:
                out.append("%%%%setbarnb %d" % max(0, self.bar_ranges[si][0]))
            recount = self.bar_ranges[si][0] < 0 or any(bar.ending for bar in outs[0][3].systems[si])
            self._shift = 0
            self._pick = None
            for (vid, _, vextra, p, shift) in outs:
                text = lines[vid]
                # abcjs 6.7.3 gives every voice the first voice's clef when a line
                # begins with an inline key field, so the clef is repeated there.
                # The Eskin tool's build does the same when a line begins with a meter
                # field, so a voice with another clef gets its own again there too.
                clef = _clef(vextra)
                m = re.match(r"^\[K:([^\] ]+)\]", text)
                if m:
                    text = "[K:%s %s]" % (m.group(1), clef) + text[m.end():]
                elif clef != _clef(outs[0][2]):
                    text = re.sub(r"^((?:\|: )?)(?=\[M:)", lambda m: m.group(1) + "[K:%s]" % clef, text, count=1)
                # abcjs 6.7.3 stops with an error when a second voice of a staff begins a
                # line with an inline key or meter field. A spacer (y) before it prevents that.
                if self._is_second_line(vid) and text.startswith(("[K:", "[M:", "[I:")):
                    text = "y" + text
                out.append("[V:%s]%s %s" % (vid, " " * (width - len(vid)), text))
                words = self._words(p.systems[si]) if index[vid] == 0 else ""
                if words:
                    out.append("w: " + words)
        return "\n".join(out) + "\n"


def _clef(extra):
    """The clef= word of a V: line's options."""
    return ([w for w in extra.split() if w.startswith("clef=")] or ["clef=treble"])[0]


def default_output(path, name, folder="abc"):
    """The ABC file for a jianpu file: abc/ beside its jianpu/ folder, plus its abc-file: line."""
    if not name:
        raise JianpuError("the header has no abc-file: line (such as abc-file: 雜技音乐曲集/01-开幕式); add one or give -o")
    if not re.match(r"^[^/\\\s.][^/\\\s]*/[^/\\\s.][^/\\\s]*$", name) or name.endswith(".abc"):
        raise JianpuError("abc-file: must be a folder, a slash, and a file name, with no spaces and no .abc: %r" % name)
    parts = os.path.abspath(path).split(os.sep)
    if "jianpu" not in parts:
        raise JianpuError("the input is not under a jianpu/ folder; give -o")
    i = len(parts) - 1 - parts[::-1].index("jianpu")
    return os.sep.join(parts[:i] + [folder] + name.split("/")) + ".abc"


def main():
    ap = argparse.ArgumentParser(description="Check a plain-text jianpu file and convert it to ABC.")
    ap.add_argument("file")
    ap.add_argument("--write", action="store_true", help="write the ABC files (default: check only)")
    ap.add_argument("--stdout", action="store_true", help="print the ABC instead of writing a file")
    ap.add_argument("--playback", action="store_true",
                    help="with --stdout or -o: the version for listening instead of the full score")
    ap.add_argument("-o", "--output", help="output path (default: abc/ and the abc-file: line of the header)")
    args = ap.parse_args()

    piece = Piece(args.file)
    try:
        piece.read()
        errors = piece.check()
    except JianpuError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    if errors:
        for e in errors:
            print("ERROR: %s" % e, file=sys.stderr)
        print("%d error(s); no ABC produced." % len(errors), file=sys.stderr)
        return 1
    try:
        source = os.path.relpath(args.file).replace(os.sep, "/")
        full = piece.abc(source)            # first: playback() drops the signs from the piece
        listen = piece.playback(source)
        text = listen if args.playback else full
    except JianpuError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1

    report = sys.stderr if args.stdout else sys.stdout
    print("checked: %d part(s), %d system(s), %d bar(s); every bar adds up and all parts line up."
          % (len(piece.parts), len(piece.systems), piece.total_bars), file=report)
    if piece.voices:
        print("written as %d voice(s): %s" % (len(piece.outputs()), " ".join(o[0] for o in piece.outputs())),
              file=report)
    print("doubtful readings marked {??}: %d" % len(piece.doubts), file=report)
    order = {p.pid: i for i, p in enumerate(piece.parts)}
    for (si, pid, bi, why) in sorted(piece.doubts, key=lambda d: (d[0], d[2], order[d[1]])):
        print("  bar %d, %s: %s" % (piece.bar_ranges[si][0] + bi, pid, why), file=report)
    print("editorial notes marked {ed}: %d" % len(piece.edits), file=report)
    for (si, pid, bi, why) in sorted(piece.edits, key=lambda d: (d[0], d[2], order[d[1]])):
        print("  bar %d, %s: %s" % (piece.bar_ranges[si][0] + bi, pid, why), file=report)
    if args.stdout:
        sys.stdout.write(text)
    elif args.write:
        try:
            if args.output:
                files = [(args.output, text)]
            else:
                name = piece.header.get("abc-file")
                files = [(default_output(args.file, name), full),
                         (default_output(args.file, name, "abc-playback"), listen)]
        except JianpuError as exc:
            print("ERROR: %s" % exc, file=sys.stderr)
            return 1
        for out, content in files:
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(content)
            print("wrote %s" % os.path.relpath(out), file=report)
    else:
        print("dry run: nothing written. Add --write to write the ABC files.", file=report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
