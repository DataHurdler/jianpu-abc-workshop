"""Match typed lines to rows of digits on the page, and typed notes to printed ones."""
import numpy as np

import layout
import typed


# --- lines to rows ----------------------------------------------------------

def common(a, b):
    """Length of the longest common subsequence of two strings."""
    where = {}
    for i, ch in enumerate(a):
        where[ch] = where.get(ch, 0) | (1 << i)
    full = (1 << len(a)) - 1
    v = full
    for ch in b:
        u = v & where.get(ch, 0)
        v = ((v + u) | (v - u)) & full
    return len(a) - bin(v).count("1")


def common_pairs(a, b):
    """The longest common subsequence as pairs of positions."""
    n, m = len(a), len(b)
    if not n or not m:
        return []
    best = np.zeros((n + 1, m + 1), int)
    for i in range(n):
        for j in range(m):
            best[i + 1][j + 1] = max(best[i][j] + (a[i] == b[j]), best[i][j + 1], best[i + 1][j])
    i, j, out = n, m, []
    while i and j:
        if a[i - 1] == b[j - 1] and best[i][j] == best[i - 1][j - 1] + 1:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif best[i - 1][j] >= best[i][j - 1]:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def lines_to_rows(lines, rows):
    """{line number: row number}, in the order of the page. Both are strings of digits."""
    n, m = len(lines), len(rows)
    score = np.zeros((n, m))
    for i in range(n):
        for j in range(m):
            k = common(lines[i], rows[j])
            score[i, j] = k - 0.35 * (len(lines[i]) - k) - 0.35 * (len(rows[j]) - k)
    best = np.full((n + 1, m + 1), -1e9)
    best[0, :] = 0
    step = {}
    for i in range(1, n + 1):
        best[i, 0] = best[i - 1, 0] - 3
        for j in range(1, m + 1):
            best[i, j], step[i, j] = max(
                (best[i, j - 1], "row"), (best[i - 1, j] - 3, "line"),
                (best[i - 1, j - 1] + score[i - 1, j - 1], "both"), key=lambda z: z[0])
    i, j, out = n, m, {}
    while i and j:
        if step[i, j] == "both":
            out[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif step[i, j] == "row":
            j -= 1
        else:
            i -= 1
    return out


def row_strings(page):
    return ["".join(d["l"][0] for d in row) for _, row in page["rows"]]


def learn_print(lines, pages, first_reader):
    """Teach the reader the print of this piece from the typing.

    lines: {page: typed lines}; pages: {page: layout.read_page()}. Three rounds: read the
    digits, match the typed lines to the rows, and learn from the digits that agree. Leaves
    each digit's reading in d["l"] and returns {page: {line number: row number}}.
    """
    reader = first_reader
    for turn in range(3):
        examples, answers, found = [], [], {}
        for p, on_page in lines.items():
            page = pages[p]
            if not page["digits"]:
                continue
            for d, reading in zip(page["digits"], reader(np.array([d["f"] for d in page["digits"]]))):
                d["l"] = reading
            printed = [(i, line[2]) for i, line in enumerate(on_page) if line[2] is not None]
            rows = row_strings(page)
            pairs = lines_to_rows([typed.bottom_digits(t) for _, t in printed], rows)
            found[p] = {printed[i][0]: j for i, j in pairs.items()}
            for i, j in pairs.items():
                want = typed.bottom_digits(printed[i][1])
                same = common_pairs(want, rows[j])
                if len(same) < 0.45 * len(want):
                    continue
                row = page["rows"][j][1]
                ends = [(-1, -1)] + same + [(len(want), len(rows[j]))]
                for (a0, b0), (a1, b1) in zip(ends, ends[1:]):
                    if a1 < len(want):
                        examples.append(row[b1]["f"])
                        answers.append(want[a1])
                        # a digit that the reader still gets wrong, between two that agree
                        if a1 - a0 == b1 - b0 and 1 < a1 - a0 <= 3 and turn < 2 and a0 >= 0:
                            for q in range(1, a1 - a0):
                                examples.append(row[b0 + q]["f"])
                                answers.append(want[a0 + q])
        examples, answers = np.array(examples), np.array(answers)
        if len(answers) > 5000:
            some = np.random.RandomState(0).choice(len(answers), 5000, False)
            examples, answers = examples[some], answers[some]
        if len(set(answers)) < 3:
            break
        keep = np.isin(answers, [z for z in set(answers) if (answers == z).sum() >= 2])
        reader = layout.DigitReader(examples[keep], answers[keep])
    return found


# --- typed notes to printed notes -------------------------------------------

def columns(page, j, above, H):
    """The notes of row j from left to right, each a list of digits from top to bottom.

    above is the height on the page where the row above it ends.
    """
    y = page["rows"][j][0]
    near = sorted((d for d in page["digits"] if above + .45 * H < d["cy"] < y + .9 * H), key=lambda d: d["cx"])
    used, out = set(), []
    for d in sorted((d for d in near if abs(d["y1"] - y) < .75 * H), key=lambda d: -d["y1"]):
        if id(d) in used:
            continue
        stack = [d]
        used.add(id(d))
        for z in sorted((z for z in near if z is not d and abs(z["cx"] - d["cx"]) < .42 * H), key=lambda z: -z["y1"]):
            if id(z) in used:
                continue
            if z["y1"] <= stack[-1]["y0"] + .12 * H and stack[-1]["y0"] - z["y1"] < 1.0 * H:
                stack.append(z)
                used.add(id(z))
        out.append(stack[::-1])
    return sorted(out, key=lambda s: s[-1]["cx"])


def difference(digits, column):
    """0 if the reader sees the typed digits, more the less they agree."""
    seen = [z["l"][0] for z in column]
    if seen == digits:
        return 0
    if len(seen) == len(digits):
        return .25 + 1.0 * sum(a != b for a, b in zip(seen, digits)) / len(digits)
    if seen[-len(digits):] == digits or digits[-len(seen):] == seen:
        return .5
    return .6 if seen[-1] == digits[-1] else 1.5


def align(line, cols):
    """Pairs (typed note, column) in order; None where one side has nothing."""
    n, m = len(line), len(cols)
    extra = [.8 if "small" not in c[-1] else .15 for c in cols]
    total = np.zeros((n + 1, m + 1))
    total[:, 0] = np.arange(n + 1) * .8
    total[0, 1:] = np.cumsum(extra)
    cost = np.zeros((n, m))
    for i in range(n):
        for j in range(m):
            cost[i, j] = difference(line[i]["d"], cols[j])
            total[i + 1, j + 1] = min(total[i, j + 1] + .8, total[i + 1, j] + extra[j], total[i, j] + cost[i, j])
    i, j, out = n, m, []
    while i or j:
        if i and j and abs(total[i, j] - total[i - 1, j - 1] - cost[i - 1, j - 1]) < 1e-6:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif j and abs(total[i, j] - total[i, j - 1] - extra[j - 1]) < 1e-6:
            out.append((None, j - 1))
            j -= 1
        else:
            out.append((i - 1, None))
            i -= 1
    return out[::-1]


def agreement(line, cols, pairs):
    """The share of the typed notes that the reader sees in the same place."""
    good = sum(1 for a, b in pairs if a is not None and b is not None and difference(line[a]["d"], cols[b]) < .55)
    return good / len(line)
