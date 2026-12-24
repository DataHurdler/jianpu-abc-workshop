"""The typed lines of a .jianpu file, page by page, as the scan check needs them."""
import re

BAR = r"\|\||\|\]|\|:|:\|:|:\||\.\||::|\|"
NOTE = re.compile(r"^([>^~!]*)([#b=]*[0-7x][',]*(?:\+[#b=]*[0-7][',]*)*)(_*)(\.*)(/*)$")
PART_LINE = re.compile(r"^([A-Za-z]\w*): (.*)$")
SYSTEM_LINE = re.compile(r"@ p(\d+)\s*(\S*)")


def tokens(text):
    """The digits of one typed line, without grace notes, text, and signs.

    Each is a dict: d = digits from top to bottom, oc = octave dots of each (above > 0),
    u = underlines, dot = rhythm dots, bar = bar in the line, raw = as typed.
    """
    text = re.sub(r"\{[^}]*\}", " ", text.strip())
    text = re.sub(r"^\s*\|:", "", text)
    out = []
    grace = second_line = False
    bar = 1
    for word in text.split():
        if re.match(r"^[ga]\($", word):
            grace = True
        elif word == ")" and grace:
            grace = False
        elif grace:
            continue
        elif re.match("^(%s)$" % BAR, word):
            out.append(dict(d=["|"], bar=bar, raw="|"))
            bar += 1
            second_line = False
        elif word == "//":
            second_line = True
        elif second_line:
            continue
        elif word == "%":
            out.append(dict(d=["%"], bar=bar, raw=word))
        else:
            m = NOTE.match(word)
            if m:
                digits = [re.sub(r"[#b=]", "", z) for z in m.group(2).split("+")]
                out.append(dict(d=[z[0] for z in digits], oc=[z.count("'") - z.count(",") for z in digits],
                                u=len(m.group(3)), dot=len(m.group(4)), bar=bar, raw="".join(m.group(2, 3, 4))))
    return out


def notes(line):
    """The tokens of a line that are digits."""
    return [t for t in line if t["d"][0] not in "|%"]


def bottom_digits(line):
    return "".join(t["d"][-1] for t in notes(line))


def read(path):
    """{page: [(system, part, tokens)]}. Tokens are None for a staff that is not printed."""
    pages = {}
    page = system = None
    for line in open(path, encoding="utf-8"):
        m = SYSTEM_LINE.match(line)
        if m:
            page, system = int(m.group(1)), m.group(2)
            pages.setdefault(page, [])
            continue
        m = PART_LINE.match(line)
        if page is None or not m:
            continue
        body = m.group(2).strip()
        printed = body != "absent" and not body.startswith("=")
        pages[page].append((system, m.group(1), tokens(body) if printed else None))
    return pages


def marked_bars(path):
    """{(page, system, part, bar in the line)} for every bar that carries {??} or {ed}."""
    out = set()
    page = system = None
    for line in open(path, encoding="utf-8"):
        m = SYSTEM_LINE.match(line)
        if m:
            page, system = int(m.group(1)), m.group(2)
            continue
        m = PART_LINE.match(line)
        if page is None or not m:
            continue
        body = re.sub(r"\{(\?\?|ed)[^}]*\}", "\x01", m.group(2))
        body = re.sub(r"^\s*\|:", "", re.sub(r"\{[^}]*\}", " ", body))
        for i, bar in enumerate(re.split(BAR, body), 1):
            if "\x01" in bar:
                out.add((page, system, m.group(1), i))
    return out
