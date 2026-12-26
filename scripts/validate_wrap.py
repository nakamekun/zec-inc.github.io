"""Offline mobile line-break audit. Widths are CSS pixels, not device pixels."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
import re
import unicodedata

from text_wrap import CJK, NAMES, UNITS, PHRASES

WIDTHS = (320, 375, 390, 430)
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class Label:
    kind: str
    context: set[str]
    line: int
    text: str = ""
    groups: list[tuple[int, int]] = field(default_factory=list)


class Labels(HTMLParser):
    """Read visible labels, preserving offsets across inline markup."""
    def __init__(self, source):
        super().__init__()
        self.lang = ""
        self.pricing = False
        self.labels = []
        self.stack = []
        self.current = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang", "")
        if tag == "a" and "button" in attrs.get("class", "").split() and attrs.get("href","").startswith("/guides/"):
            attrs["class"] += " guide-action"
        if tag in VOID:
            return
        classes = set(attrs.get("class", "").split())
        context = classes.union(self.stack[-1][1] if self.stack else ())
        kind = None
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "th", "td", "summary", "button"):
            kind = tag
        elif tag == "ol" and "crumbs" in context:
            kind = "crumbs"
        elif tag == "a" and context.intersection(("button", "app-link", "category-link", "guide-list", "work-actions", "all", "mail")):
            kind = "button"
        elif tag == "b" and context.intersection(("work", "way", "txt", "answer")):
            kind = "card"
        elif classes.intersection(("chip", "tag")):
            kind = "chip"
        elif "price" in classes or (tag == "p" and (
            ("info-card" in context and self.pricing) or ("cta" in context and "meta" not in classes)
        )):
            kind = "price"
        if "info-pair" in classes:
            self.pricing = True
        if kind and self.current is None and "visually-hidden" not in context:
            self.current = Label(kind, context, self.getpos()[0])
            self.depth = len(self.stack)
        start = None
        if self.current:
            if tag == "li" and self.current.kind == "crumbs" and self.current.text:
                self.current.text += " › "
            if (tag == "small" and "price" in context) or classes.intersection(("phrase", "unit", "ln", "keep")) or attrs.get("style") == "display:inline-block":
                start = len(self.current.text)
        self.stack.append((tag, context, start))

    def handle_data(self, data):
        if self.current and "comparison-label" not in self.stack[-1][1]:
            self.current.text += data

    def handle_endtag(self, tag):
        if not self.stack:
            return
        _, context, start = self.stack.pop()
        if tag == "section" and "info-card" in context:
            self.pricing = False
        if not self.current:
            return
        if start is not None:
            self.current.groups.append((start, len(self.current.text)))
        if len(self.stack) == self.depth:
            if self.current.text.strip():
                self.labels.append(self.current)
            self.current = None


# Core Text glyph advances at 1000 pt, U+0020..007E. CSS fallback faces:
# Hiragino Maru Gothic ProN W4 and Hiragino Sans W6. Full-width CJK = 1em.

DISPLAY = (
    333, 302, 374, 644, 639, 889, 771, 290, 366, 366, 403, 669, 301, 444, 301, 474,
    652, 652, 652, 652, 652, 652, 652, 652, 652, 652, 306, 306, 545, 669, 545, 579,
    908, 760, 726, 742, 771, 647, 653, 765, 793, 270, 523, 692, 630, 954, 779, 805,
    699, 803, 720, 671, 676, 774, 726, 1033, 720, 708, 681, 381, 474, 381, 569, 500,
    500, 573, 624, 554, 625, 574, 400, 618, 601, 234, 281, 536, 233, 877, 600, 603,
    624, 624, 432, 535, 403, 597, 550, 807, 525, 551, 516, 396, 372, 397, 649,
)
BODY = (
    333, 339, 406, 719, 712, 935, 860, 234, 406, 406, 382, 685, 270, 412, 270, 520,
    712, 712, 712, 712, 712, 712, 712, 712, 712, 712, 270, 270, 540, 685, 540, 617,
    937, 808, 754, 793, 806, 685, 644, 790, 826, 293, 591, 780, 643, 987, 821, 838,
    711, 838, 773, 715, 709, 829, 784, 1058, 811, 758, 707, 406, 520, 406, 588, 504,
    500, 634, 706, 625, 707, 637, 477, 692, 673, 271, 309, 652, 271, 1010, 673, 670,
    708, 706, 492, 593, 434, 673, 621, 850, 617, 628, 541, 411, 424, 411, 609,
)


BAD_START = "-–—|/ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶー々、。，．！？：；）］】」』〉》・…｜／,.!?;:)]}%›"
OPEN = "（［【「『〈《(["
EAST = re.compile(r"[ぁ-ヿ一-鿿가-힣　-〿！-～]")


@lru_cache(None)
def advance(c, display):
    if '가' <= c <= '힣':
        return .865
    if unicodedata.east_asian_width(c) in ("F", "W"):
        return 1
    c = unicodedata.normalize("NFD", c)[0]
    if ' ' <= c <= '~':
        return (DISPLAY if display else BODY)[ord(c)-32] / 1000
    return .65


def box(label, width, before):
    """Available content width after padding, borders, icons and controls."""
    k, ctx = label.kind, label.context
    w = width - 32
    if k == 'crumbs':
        return w, 13
    if 'plan' in ctx:
        return width - 111, 15
    if 'work-title' in ctx:
        return w, 25.6
    if 'wrap' in ctx and k == 'h1':
        return width - 40, 30 if before else min(30, width * .076)
    if k == 'h1':
        return w, 28 if before else min(28, width * .08)
    if k in ('th', 'td'):
        return w - 30, 16
    if k == 'summary' and 'faq' not in ctx:
        return w - 44, 16
    if k == 'summary':
        return (w - 66, 16) if before else (w - 54, 15 if width < 360 else 16)
    if k == 'price':
        return (w - 36, 16) if 'cta' in ctx else (w - 50, 15)
    if k == 'card' and 'work' in ctx:
        return w - 108, 17
    if k == 'chip':
        return (w - 26, 13) if before else (w - 20, 12)
    if 'app-link' in ctx:
        return w - 68, 13
    if 'guide-list' in ctx:
        return w - 66, 15
    if 'big' in ctx:
        return w - (94 if before else 62), 16
    if 'hero' in ctx and 'actions' in ctx and 'primary' not in ctx and not before:
        if "guide-action" in ctx:
            return w - 131, 13
    if k == 'button':
        return w - (74 if 'guide' in ctx else 34), 16 if 'guide' in ctx else 14
    if 'related-card' in ctx:
        return w - 104, 15
    if ctx.intersection(('app-card','app-mini-card')):
        return w - 42, 17
    if 'show-card' in ctx:
        return w - 34, 16
    if 'info-card' in ctx:
        return w - 50, 18
    if 'section' in ctx:
        return w - 54, 19
    if k == 'h2':
        return w - (38 if 'cta' in ctx else 16), 22
    return w, 18


def breaks(text, groups, lang, before):
    fixed = {i for a, b in groups for i in range(a+1, b)}
    edges = {i for group in groups for i in group}
    for i in range(1, len(text)):
        a, b = text[i-1:i+1]
        if i in fixed or b.isspace() or a in "\u00a0\u202f":
            continue
        if a.isspace() or (i in edges and b not in BAD_START and a not in OPEN):
            yield i
        elif b not in (BAD_START if not before else "、。，．！？）」』,.!?") and a not in OPEN:
            if a in "-/" or ((before or lang != 'ko') and (EAST.match(a) or EAST.match(b))):
                yield i
    yield len(text)


def layout(label, width, lang, before=False, balance=True):
    t, k = label.text, label.kind
    w, size = box(label, width, before)
    display = k in ("h1", "h2") and not label.context.intersection(("app-card", "app-mini-card"))
    px = [0]
    for c in t:
        px.append(px[-1] + size * (advance(c, display) + .02))
    if px[-1] <= w:
        return [t], set()
    if k == 'crumbs':
        if before:
            return t.split(" › "), {"ア"}
        # Only the first link has a fixed width. Reserve 4em for the current page.
        first = len(t.split(" › ")[0])
        return [t], {"オ"} if px[first] + 4 * size + 4 * t.count(" › ") > w else set()
    stops = list(breaks(t, label.groups, lang, before))
    issues = set()

    def lines(limit):
        cuts = []
        start = last = 0
        for stop in stops:
            end = stop
            while end > start and t[end-1].isspace():
                end -= 1
            if px[end] - px[start] > limit:
                if last > start:
                    cuts.append(last)
                    start = last
                if px[end] - px[start] > limit:
                    return None
            last = stop
        return cuts

    cuts = lines(w)
    if cuts is None:
        return [t], {"オ"}
    if balance and (k in ('h1', 'h2', 'button') or not before):
        # Approximate text-wrap:balance by finding the narrowest line box
        # that doesn't increase the number of lines.
        lo, hi = 0, w
        for _ in range(10):
            mid = (lo + hi)/2
            trial = lines(mid)
            if trial is None or len(trial) > len(cuts):
                lo = mid
            else:
                cuts, hi = trial, mid
    result = [t[a:b].strip() for a,b in zip([0]+cuts, cuts+[len(t)])]
    for cut in cuts:
        if t[cut] in BAD_START or t[cut-1] in OPEN:
            issues.add("ア")
        if lang == 'ko' and re.match('[가-힣]{2}', t[cut-1:cut+1]):
            issues.add("ア")
        for pattern, code in ((NAMES, "イ"), (UNITS, "エ")):
            if any(m.start() < cut < m.end() for m in pattern.finditer(t)):
                issues.add(code)
        # A new Japanese or Chinese heading must provide explicit boundaries.
        if (k.startswith("h") or k == "summary") and lang.startswith(("ja", "zh")):
            if CJK.search(t[cut-1:cut+1]) and not t[cut-1].isspace() and cut not in {x for g in label.groups for x in g}:
                issues.add("ア")
        if t in PHRASES:
            safe = {len(''.join(PHRASES[t][:i]).rstrip()) for i in range(1,len(PHRASES[t]))}
            if len(t[:cut].rstrip()) not in safe:
                issues.add("ア")
    if cuts:
        tail = result[-1]
        if len(tail) <= 2 or (not CJK.search(tail) and len(tail.split()) == 1 and len(tail.strip('.,?!')) <= 4):
            issues.add("ウ")
    return result, issues


def audit(root, widths=WIDTHS, before=False, balance=True):
    for path in sorted(root.rglob("*.html")):
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        page = Labels(path.read_text(encoding="utf-8"))
        for i, label in enumerate(page.labels):
            for width in widths:
                lines, issues = layout(label, width, page.lang, before, balance)
                yield str(path.relative_to(root)), page.lang, i, label, width, lines, issues

REASONS = {
    "ア": "unsafe line boundary",
    "イ": "split name",
    "ウ": "short final line",
    "エ": "split unit or store",
    "オ": "word or phrase wider than box",
}


def validate_mobile(root, errors, widths=WIDTHS):
    """Check assumptions shared by the static line model and the stylesheet."""
    css = re.sub(r"\s+", "", (root / "assets/site.css").read_text(encoding="utf-8"))
    if "overflow-wrap:anywhere" in css:
        errors.append("assets/site.css: unrestricted line breaking")
    for selector, prop in (
        ("body", "line-break:strict"), ("body", "overflow-wrap:break-word"),
        ("body", "text-wrap:pretty"), (".phrase", "display:inline-block"),
        (".unit", "white-space:nowrap"), (":lang(ko)", "word-break:keep-all"),
        (":lang(de)", "hyphens:auto"), (".crumbs ol", "white-space:nowrap"),
        (".crumbs li:last-child", "text-overflow:ellipsis"),
    ):
        if not re.search(re.escape(selector.replace(" ", "")) + r"\{[^}]*" + re.escape(prop), css):
            errors.append(f"assets/site.css: expected {prop} on {selector}")
    for path, lang, _, label, width, lines, issues in audit(root, widths):
        if not lang or ("/de/" in path and lang != "de"):
            errors.append(f"{path}: missing or inconsistent html lang")
            continue
        fallback, risks = layout(label, width, lang, balance=False)
        if issues or risks:
            reasons = ", ".join(REASONS[c] for c in sorted(issues or risks))
            preview = " / ".join(lines if issues else fallback)
            errors.append(f"{path}:{label.line} {lang} {width}px {label.kind}: {reasons}: {preview[:160]}")
