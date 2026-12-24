"""Find the digits, dots, and rows on a scanned page of number notation."""
import glob
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd

PAGE_WIDTH = 2200       # every page is brought to this width


# --- the page as ink and paper ---------------------------------------------

def load(path):
    """The page in gray, and True where there is ink (darker than the paper around it)."""
    image = Image.open(path).convert("L")
    image = image.resize((PAGE_WIDTH, int(image.height * PAGE_WIDTH / image.width)), Image.LANCZOS)
    gray = np.array(image).astype(np.float32)
    paper = nd.uniform_filter(nd.maximum_filter(gray, 25), 41)
    return gray, gray < paper * 0.68


def tilt(ink):
    """How many pixels the lines rise over the width of the page."""
    small = ink[::2, ::2]
    height, width = small.shape
    ys, xs = np.nonzero(small)
    if len(ys) > 400000:
        some = np.random.RandomState(0).choice(len(ys), 400000, False)
        ys, xs = ys[some], xs[some]
    best = (0, 0)
    for t in range(-24, 25, 2):
        rows = np.clip((ys + t * (xs - width / 2) / width).astype(int), 0, height)
        profile = np.bincount(rows, minlength=height + 1).astype(float)
        sharpness = ((profile[1:] - profile[:-1]) ** 2).sum()
        if sharpness > best[0]:
            best = (sharpness, t)
    return best[1] * 2


def straighten(page, t, fill):
    """Undo a tilt by moving narrow columns up or down."""
    if not t:
        return page
    height, width = page.shape
    out = np.full_like(page, fill)
    for x in range(0, width, 20):
        d = int(round(t * (x + 10 - width / 2) / width))
        column = page[:, x:x + 20]
        if d > 0:
            out[d:, x:x + 20] = column[:-d]
        elif d < 0:
            out[:d, x:x + 20] = column[-d:]
        else:
            out[:, x:x + 20] = column
    return out


def shapes(ink):
    """The separate pieces of ink: dicts with box, size, amount of ink (n), and mask (None if huge)."""
    labels, _ = nd.label(ink, structure=np.ones((3, 3)))
    out = []
    for i, (y, x) in enumerate(nd.find_objects(labels), 1):
        w, h = x.stop - x.start, y.stop - y.start
        if w * h < 16:
            continue
        box = dict(x0=x.start, x1=x.stop, y0=y.start, y1=y.stop, w=w, h=h)
        if w > 400 or h > 400:
            out.append(dict(box, n=int(w * h * 0.1), m=None))
        else:
            mask = labels[y, x] == i
            out.append(dict(box, n=int(mask.sum()), m=mask))
    return out


def features(mask):
    """What a digit looks like, as numbers: a 16 x 24 picture and the width against the height."""
    small = Image.fromarray((mask * 255).astype("uint8")).resize((16, 24), Image.BILINEAR)
    return np.concatenate([np.array(small).astype(np.float32).ravel() / 255, [mask.shape[1] / mask.shape[0]]])


def close_box(mask):
    ys, xs = np.where(mask.any(1))[0], np.where(mask.any(0))[0]
    return ys[0], xs[0], mask[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]


# --- digits and rows --------------------------------------------------------

def digit_height(ink):
    """The height of a digit: the most common height of the shapes that could be one."""
    heights = [s["h"] for s in shapes(ink)
               if s["m"] is not None and 0.28 < s["w"] / s["h"] < 0.95 and 16 < s["h"] < 60
               and s["n"] > 0.2 * s["w"] * s["h"]]
    count = np.convolve(np.bincount(heights, minlength=70).astype(float), np.ones(5), "same")
    return int(count[20:55].argmax() + 20)


def without_underlines(ink, H):
    """The ink without the rhythm lines, so that digits that touch them come free."""
    long_lines = nd.binary_opening(ink, np.ones((1, int(H))))
    labels, _ = nd.label(long_lines)
    lines = np.zeros_like(ink)
    for i, box in enumerate(nd.find_objects(labels), 1):
        if box[0].stop - box[0].start <= 0.32 * H:
            lines[box] |= labels[box] == i
    return ink & ~nd.binary_dilation(lines, np.ones((3, 1)))


def split_digits(shape, H):
    """Cut a shape that is too wide for one digit where it is thinnest."""
    w = shape["w"]
    n = max(2, int(round(w / (0.66 * H))))
    edges = np.linspace(0, w, n + 1).astype(int)
    ink = shape["m"].sum(0).astype(float)
    for j in range(1, n):
        low = max(1, edges[j] - int(.18 * H))
        high = edges[j] + int(.18 * H)
        edges[j] = low + int(np.argmin(ink[low:high]))
    for a, b in zip(edges[:-1], edges[1:]):
        mask = shape["m"][:, a:b]
        if mask.sum() < 30:
            continue
        top, left, mask = close_box(mask)
        x0, y0 = shape["x0"] + a + left, shape["y0"] + top
        h, w = mask.shape
        yield dict(m=mask, w=w, h=h, n=int(mask.sum()), x0=x0, x1=x0 + w, y0=y0, y1=y0 + h,
                   cx=x0 + w / 2, cy=y0 + h / 2)


def find_digits(ink, H):
    """Every shape that may be a digit. Small ones (grace notes) are marked small=1."""
    out = []
    for s in shapes(ink):
        w, h = s["w"], s["h"]
        s["cx"], s["cy"] = (s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2
        if s["m"] is None or (h > 1.45 * H and w < 0.5 * H):
            continue                                        # a bar line, or a large blot
        if (0.66 * H <= h <= 1.32 * H and 0.08 * H <= w <= 0.95 * H and s["n"] > 0.12 * w * h
                and (w >= 0.16 * H or s["n"] > 0.6 * w * h)):
            out.append(s)
        elif 0.42 * H <= h < 0.66 * H and 0.06 * H <= w <= 0.6 * H and s["n"] > 0.15 * w * h and h > 0.95 * w:
            out.append(dict(s, small=1))
        elif 0.66 * H <= h <= 1.25 * H and 0.95 * H < w <= 3.2 * H and s["n"] > 0.15 * w * h:
            out.extend(split_digits(s, H))
    for s in out:
        s["f"] = features(s["m"])
    return out


def find_rows(digits, H):
    """The rows of digits: [(baseline, digits from left to right)]."""
    digits = [d for d in digits if "small" not in d]
    if not digits:
        return []
    feet = np.array([d["y1"] for d in digits])
    profile = nd.gaussian_filter1d(np.bincount(feet.astype(int), minlength=int(feet.max()) + 60).astype(float), 0.11 * H)
    lines = []
    while True:
        y = int(profile.argmax())
        if profile[y] < 0.12:
            break
        lines.append(y)
        profile[max(0, y - int(.62 * H)):y + int(.62 * H)] = 0
    lines.sort()
    rows = [[] for _ in lines]
    for d in digits:
        j = int(np.argmin([abs(d["y1"] - y) for y in lines]))
        if abs(d["y1"] - lines[j]) < .34 * H:
            rows[j].append(d)
    return [(y, sorted(row, key=lambda d: d["cx"])) for y, row in zip(lines, rows) if row]


def read_page(path):
    """dict(gray, H = height of a digit, digits, rows) for the picture of a page."""
    gray, ink = load(path)
    t = tilt(ink)
    if t:
        ink, gray = straighten(ink, t, False), straighten(gray, t, 255)
    H = digit_height(ink)
    digits = find_digits(without_underlines(ink, H), H)
    return dict(gray=gray.astype(np.uint8), H=H, digits=digits, rows=find_rows(digits, H))


# --- which digit is it? -----------------------------------------------------

class DigitReader:
    """Learns digits from examples. Reading gives [(digit, second guess, margin)]."""

    def __init__(self, examples, digits):
        from sklearn.decomposition import PCA
        from sklearn.svm import SVC
        n = min(40, len(examples) - 1, examples.shape[1])
        self.pca = PCA(n, random_state=0).fit(examples)
        self.svm = SVC(C=5, gamma="scale", decision_function_shape="ovr").fit(self.pca.transform(examples), digits)

    def __call__(self, examples):
        score = self.svm.decision_function(self.pca.transform(examples))
        order = np.argsort(-score, 1)
        names = self.svm.classes_
        return [(names[o[0]], names[o[1]], float(s[o[0]] - s[o[1]])) for o, s in zip(order, score)]


FONTS = r"(Times New Roman|Arial|Georgia|Verdana|Helvetica|Times|Tahoma|Trebuchet|Courier New Bold|Palatino|DejaVu|Liberation)"


def reader_from_fonts():
    """A first reader, taught with the digits of common fonts. The page's own print replaces it."""
    files = (glob.glob("/System/Library/Fonts/Supplemental/*.ttf") + glob.glob("/System/Library/Fonts/*.ttc")
             + glob.glob("/usr/share/fonts/**/*.ttf", recursive=True) + glob.glob("C:/Windows/Fonts/*.ttf"))
    examples, digits = [], []
    for name in files:
        if not re.search(FONTS, name) or "Italic" in name:
            continue
        for index in (0, 1):
            try:
                font = ImageFont.truetype(name, 60, index=index)
            except Exception:       # no second face in this file, or not readable
                continue
            for ch in "01234567X":
                image = Image.new("L", (120, 120), 0)
                ImageDraw.Draw(image).text((30, 20), ch, fill=255, font=font)
                mask = np.array(image) > 128
                if not mask.any():
                    continue
                mask = close_box(mask)[2]
                for bolder in (0, 1, 2):
                    examples.append(features(nd.binary_dilation(mask, iterations=bolder) if bolder else mask))
                    digits.append("x" if ch == "X" else ch)
    if not examples:
        raise SystemExit("no usable fonts found; add a folder to reader_from_fonts() in tools/scan_check/layout.py")
    return DigitReader(np.array(examples), np.array(digits))
