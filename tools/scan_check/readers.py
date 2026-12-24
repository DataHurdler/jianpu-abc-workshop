"""Two independent looks at the octave dots of every note that could be found on the page.

learned(): a reader that learns from the typing itself what each digit and each octave dot
looks like in this book. Every note is judged by a reader that was not taught with it, so a
typing error stands out against the many notes that are right.
counted(): counts the printed dots above, between, and below the digits.

Each reports the notes where the page looks different from the typing.
"""
import collections

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import match
import typed

ENOUGH = .72        # share of a line's notes that must be found, or the line is skipped


def row_above(page, rows, y, H):
    return max([z for z in rows if z < y - .5 * H] or [y - 6 * H])


def matched_well(lines, found, rows):
    """The lines whose digits agree well with the row they were matched to."""
    out = set()
    for i, (_, _, tokens) in enumerate(lines):
        if i in found and tokens is not None:
            want = typed.bottom_digits(tokens)
            if want and match.common(want, rows[found[i]]) >= .6 * len(want):
                out.add(i)
    return out


# --- the learned reader -----------------------------------------------------

def window(gray, x, top, bottom, half, size):
    """A small picture of the page around x, as numbers between 0 (paper) and 1 (ink)."""
    top, bottom, left, right = int(top), int(bottom), int(x - half), int(x + half)
    out = np.full((bottom - top, right - left), 255, np.uint8)
    y0, x0 = max(top, 0), max(left, 0)
    part = gray[y0:max(bottom, 0), x0:max(right, 0)]
    out[y0 - top:y0 - top + part.shape[0], x0 - left:x0 - left + part.shape[1]] = part
    return (255 - np.asarray(Image.fromarray(out).resize(size, Image.BOX), np.float32)).ravel() / 255


def samples(piece, lines, pages, found):
    """One record for each printed digit, with pictures of the digit and of the places for its dots."""
    out, skipped, typed_notes = [], [], 0
    for p, on_page in lines.items():
        page = pages[p]
        H, rows = page["H"], match.row_strings(page)
        first = found.get(p, {})
        good_lines = matched_well(on_page, first, rows)
        now = dict(first)
        taken = sorted(page["rows"][j][0] for j in now.values())
        for i, (system, part, tokens) in enumerate(on_page):
            line = typed.notes(tokens) if tokens is not None else []
            if not line:
                continue
            typed_notes += len(line)
            want = typed.bottom_digits(line)
            if i not in now or match.common(want, rows[now[i]]) < .6 * len(want):
                # look again, only between the neighbors above and below, to keep the order of the page
                low = max([first[q] for q in range(i) if q in good_lines] or [-1])
                high = min([first[q] for q in range(i + 1, len(on_page)) if q in good_lines] or [len(rows)])
                near = [(match.common(want, rows[k]) - .2 * len(rows[k]), k) for k in range(low + 1, high)]
                now.pop(i, None)
                if near and match.common(want, rows[max(near)[1]]) >= .6 * len(want):
                    now[i] = max(near)[1]
            if i not in now:
                skipped.append((p, system, part, len(line)))
                continue
            y = page["rows"][now[i]][0]
            cols = match.columns(page, now[i], row_above(page, taken, y, H), H)
            pairs = match.align(line, cols)
            if match.agreement(line, cols, pairs) < ENOUGH:
                skipped.append((p, system, part, len(line)))
                continue
            for a, b in pairs:
                if a is None or b is None or len(cols[b]) != len(line[a]["d"]):
                    continue
                note, col = line[a], cols[b]
                for q, z in enumerate(col):
                    height = min(max(z["y1"] - z["y0"], .45 * H), 1.05 * H)
                    top, bottom = z["y1"] - height, z["y1"]
                    out.append(dict(
                        piece=piece, page=p, system=system, part=part, bar=note["bar"], typed=note["raw"], note=a,
                        digit=q, digits=len(col), x=int(z["cx"]), y=int(z["y1"]), d=note["d"][q],
                        dots=note["oc"][q] if note["oc"] else 0, look=z["f"],
                        above=window(page["gray"], z["cx"], top - .85 * H, top + .12 * H, .42 * H, (12, 14)),
                        below=window(page["gray"], z["cx"], bottom - .1 * H, bottom + 1.35 * H, .42 * H, (12, 22))))
    return out, skipped, typed_notes


def judge(job):
    """For each example, what a reader taught with the others sees. Returns (seen, how sure)."""
    from sklearn.decomposition import PCA
    from sklearn.svm import SVC
    pictures, answers = np.asarray(job[0], np.float32), np.asarray(job[1])
    count = collections.Counter(answers)
    usable = np.array([count[y] >= 8 for y in answers])
    seen, sure = answers.copy(), np.zeros(len(answers))
    if sum(1 for c in count if count[c] >= 8) < 2:
        return seen, sure
    rs = np.random.RandomState(0)
    group = rs.randint(0, 5, len(answers))
    for g in range(5):
        teach, test = np.where(usable & (group != g))[0], np.where(group == g)[0]
        if len(teach) > 6000:       # keep the rare answers whole
            part = []
            for c in set(answers[teach]):
                q = teach[answers[teach] == c]
                part.append(q if len(q) < 1500 else rs.choice(q, 1500, False))
            teach = np.concatenate(part)
        if not len(test):
            continue
        pca = PCA(min(30, pictures.shape[1], len(teach) - 1), random_state=0).fit(pictures[teach])
        svm = SVC(C=4, gamma="scale").fit(pca.transform(pictures[teach]), answers[teach])
        score = svm.decision_function(pca.transform(pictures[test]))
        if score.ndim == 1:
            score = np.stack([-score, score], 1)
        best = score.argmax(1)
        seen[test] = svm.classes_[best]
        place = {c: i for i, c in enumerate(svm.classes_)}
        typed_score = [score[i, place[y]] if y in place else -2 for i, y in enumerate(answers[test])]
        sure[test] = score[np.arange(len(test)), best] - np.array(typed_score)
    return seen, sure


def learned(records, run=map):
    """The digits and dots that look different from the typing, over all pieces of a book."""
    kinds = {
        "one": lambda r: r["digits"] == 1,
        "top": lambda r: r["digits"] > 1 and r["digit"] == 0,
        "low": lambda r: r["digits"] > 1 and r["digit"] == r["digits"] - 1,
        "mid": lambda r: 0 < r["digit"] < r["digits"] - 1,
    }
    jobs = [("digit", list(range(len(records))), "look", [r["d"] for r in records])]
    for name, wanted in kinds.items():
        some = [i for i, r in enumerate(records) if wanted(r) and r["d"] not in "0x"]
        jobs.append(("above-" + name, some, "above", [str(max(records[i]["dots"], 0)) for i in some]))
        jobs.append(("below-" + name, some, "below", [str(max(-records[i]["dots"], 0)) for i in some]))
    jobs = [j for j in jobs if len(j[1]) > 40]
    work = [(np.array([records[i][field] for i in some]), np.array(answers)) for _, some, field, answers in jobs]
    out = []
    for (kind, some, _, answers), (seen, sure) in zip(jobs, run(judge, work)):
        for i, want, got, m in zip(some, answers, seen, sure):
            if got != want:
                r = {k: v for k, v in records[i].items() if k not in ("look", "above", "below")}
                out.append(dict(r, kind=kind, want=str(want), got=str(got), sure=float(m)))
    return out


# --- the dot counter --------------------------------------------------------

def dot_shapes(page):
    H = page["H"]
    ink = page["gray"] < 140
    labels, n = nd.label(ink, np.ones((3, 3)))
    size = nd.sum(ink, labels, range(1, n + 1))
    out = []
    for (ys, xs), a in zip(nd.find_objects(labels), size):
        h, w = ys.stop - ys.start, xs.stop - xs.start
        if .07 * H <= h <= .34 * H and .07 * H <= w <= .34 * H and max(h, w) <= 2.1 * min(h, w) and a >= .5 * h * w:
            out.append(((xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2))
    return np.array(out) if out else np.zeros((0, 2))


def between(dots, x, top, bottom, H):
    if not len(dots):
        return []
    return sorted(dots[(abs(dots[:, 0] - x) < .24 * H) & (dots[:, 1] > top) & (dots[:, 1] < bottom)][:, 1])


def chain(ys, start, down, H, first, gap):
    """How many dots follow each other from the digit outward."""
    n, at = 0, start
    for y in ys if down else ys[::-1]:
        if abs(y - at) >= (gap if n else first) * H:
            break
        n, at = n + 1, y
    return n


def best_rows(on_page, page, H):
    """{line number: (score, agreement, row, line, columns, pairs)}: the best rows, in the order of the page."""
    rows = match.row_strings(page)
    ys = [r[0] for r in page["rows"]]
    options = {}
    for i, (_, _, tokens) in enumerate(on_page):
        line = typed.notes(tokens) if tokens is not None else []
        if not line or all(t["d"][0] in "0x" for t in line):
            continue
        want, found = typed.bottom_digits(line), []
        for j, row in enumerate(rows):
            if match.common(want, row) < .6 * len(want):
                continue
            cols = match.columns(page, j, row_above(page, ys, ys[j], H), H)
            pairs = match.align(line, cols)
            share = match.agreement(line, cols, pairs)
            found.append((share - .02 * abs(len(cols) - len(line)), share, j, line, cols, pairs))
        if found:
            options[i] = {f[2]: f for f in found}
    order, m = sorted(options), len(rows)
    best, step = np.zeros((len(order) + 1, m + 1)), {}
    for a, i in enumerate(order):
        for j in range(m):
            ways = [(best[a, j + 1], "line"), (best[a + 1, j], "row")]
            if j in options[i]:
                o = options[i][j]
                ways.append((best[a, j] + (o[0] - .5) * len(o[3]), o))
            best[a + 1, j + 1], step[a + 1, j + 1] = max(ways, key=lambda w: w[0])
    picked, a, j = {}, len(order), m
    while a and j:
        way = step[a, j]
        if way == "line":
            a -= 1
        elif way == "row":
            j -= 1
        else:
            picked[order[a - 1]] = way
            a, j = a - 1, j - 1
    return options, picked


def counted(piece, lines, pages):
    """The notes whose printed dots do not add up to the typed ones."""
    out, skipped, compared = [], [], 0
    for p, on_page in lines.items():
        page = pages[p]
        H, dots = page["H"], dot_shapes(page)
        options, picked = best_rows(on_page, page, H)
        for i in options:
            system, part, _ = on_page[i]
            if i not in picked or picked[i][1] < ENOUGH:
                skipped.append((p, system, part, len(next(iter(options[i].values()))[3])))
                continue
            _, _, _, line, cols, pairs = picked[i]
            for a, b in pairs:
                if a is None or b is None:
                    continue
                note, col = line[a], cols[b]
                if len(col) != len(note["d"]) or note["d"][0] in "x" or note["d"] == ["0"]:
                    continue
                compared += 1
                octave = note["oc"] or [0] * len(col)
                last = len(col) - 1
                want = ([max(octave[0], 0)] + [max(-octave[k], 0) + max(octave[k + 1], 0) for k in range(last)]
                        + [max(-octave[-1], 0)])
                top, bottom = col[0]["y0"], col[-1]["y1"]
                got = [chain(between(dots, col[0]["cx"], top - 1.5 * H, top + .02 * H, H), top, False, H, .45, .42)]
                for k in range(last):
                    x = (col[k]["cx"] + col[k + 1]["cx"]) / 2
                    got.append(len(between(dots, x, col[k]["y1"] - .05 * H, col[k + 1]["y0"] + .05 * H, H)))
                got.append(chain(between(dots, col[-1]["cx"], bottom - .02 * H, bottom + 1.9 * H, H),
                                 bottom, True, H, .45 + .2 * (note["u"] or 0), .42))
                if got != want:
                    out.append(dict(piece=piece, page=p, system=system, part=part, bar=note["bar"], typed=note["raw"],
                                    note=a, x=int(col[-1]["cx"]), y=int(col[-1]["y1"]), want=want, got=got))
    return out, skipped, compared


# --- where both agree with each other and not with the typing ----------------

def both(counted_notes, learned_notes):
    """The counted notes for which the learned reader sees the same change."""
    seen = collections.defaultdict(list)
    for r in learned_notes:
        if r["kind"] != "digit":
            seen[r["piece"], r["page"], r["system"], r["part"], r["note"]].append(r)
    out = []
    for c in counted_notes:
        want, got = c["want"], c["got"]
        for r in seen[c["piece"], c["page"], c["system"], c["part"], c["note"]]:
            up = r["kind"].startswith("above")
            if len(want) == 2:
                k, most = (0, 2) if up else (1, 3)
                same = got[k] != want[k] and str(min(got[k], most)) == r["got"]
            else:
                k = r["digit"] + (0 if up else 1)
                same = (got[k] - want[k]) * (int(r["got"]) - int(r["want"])) > 0
            if same:
                out.append(c)
                break
    return out
