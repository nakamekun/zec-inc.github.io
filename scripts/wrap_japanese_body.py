"""Add safe break points to Japanese guide paragraphs. Idempotent; never changes visible text."""
from pathlib import Path
import re
import sys

BOUNDARY = re.compile(r"(?<=[はがをにでとものへやてたるばらくい])(?=(?:<(?:a|strong|span)\b[^>]*>)*[一-鿿ァ-ヺA-Za-z0-9「（])")
AFTER_MARK = re.compile(r"(?<=[、。）])(?=[^<、。）])")
PARAGRAPH = re.compile(r"(<p\b[^>]*>)(.*?)(</p>)", re.S)


def wrap(source):
    def paragraph(match):
        body = match[2].replace("<wbr>", "")
        if not re.search(r"[ぁ-ん]", body):
            return match[0]
        parts = re.split(r"(<[^>]*>)", body)
        # Work on the joined copy so a boundary may precede an opening tag, but never inside one.
        marked = "".join(AFTER_MARK.sub("<wbr>", part) if not part.startswith("<") else part for part in parts)
        marked = re.sub(r"<[^>]*>|[^<]+", lambda m: m[0], marked)
        out, last = [], 0
        tags = [m.span() for m in re.finditer(r"<[^>]*>", marked)]
        for point in (m.start() for m in BOUNDARY.finditer(marked)):
            if any(a < point < b for a, b in tags):
                continue
            out.append(marked[last:point])
            last = point
        out.append(marked[last:])
        opening = match[1]
        if "ja-body" not in opening:
            opening = (opening.replace('class="', 'class="ja-body ', 1) if 'class="' in opening
                       else opening.replace("<p", '<p class="ja-body"', 1))
        return opening + "<wbr>".join(out).replace("<wbr><wbr>", "<wbr>") + match[3]
    return PARAGRAPH.sub(paragraph, source)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        path = Path(name)
        before = path.read_text(encoding="utf-8")
        after = wrap(before)
        strip = lambda text: re.sub(r"<[^>]*>", "", text)
        assert strip(before) == strip(after), name
        assert wrap(after) == after, name
        path.write_text(after, encoding="utf-8")
