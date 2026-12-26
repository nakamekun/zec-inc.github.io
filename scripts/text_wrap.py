"""Static break opportunities for visible copy only. Never change its text."""
import html
from pathlib import Path
import re

# Each editorial entry is the original text with ¦ at safe phrase boundaries.
# A copy change cannot accidentally apply stale offsets to the new wording.
PHRASES = {
    line.replace("¦", ""): line.split("¦")
    for line in (Path(__file__).resolve().parents[1] / "data/wrap-phrases.txt").read_text(encoding="utf-8").splitlines()
    if line
}
CJK = re.compile(r"[一-鿿ぁ-んァ-ヺー]")
NAMES = re.compile(
    r"Dr\. Martens|La Sportiva|Adobe Document Cloud|PoopTap Plus|Study Buddy|Foot Size Check|OCR Copy|Access Lens|Body Rhythm Log|Big Text Note|"
    r"Blur Before Share|CleanURL Tap|Caffeine Tap|Expiry Catch|Laundry Tap|Monitor Cam|"
    r"Plant Tap|Sheep to Sleep|Today Ready|Silly Word Beat|Photo Stamp Cutout|"
    r"Baby Teeth Log|Food Photo Diary|Face Blur Video|Animal Face Hide|Help Screen SOS|"
    r"hands-free|sign-up|Station Alarm|Hong Kong|Phrase Cards?|Water Reminder|Number Forge|PinLog Text Notes|Age Profile|Vocal Pitch Monitor|DailyAlbum|"
    r"Apple (?:Watch|Health|ID|Pencil|Music)|Google (?:Drive|Lens|Photos)|Microsoft Lens|"
    r"Live Text|Family Sharing|Voice Memos|ZEC Inc\.|Wi-Fi|Air Pressure Log|"
    r"暗記・勉強タイマー|足はかる|こえこぴ|ごはんスナップ|きょうのひとつ|どうぶつかくし|OCRコピー"
)
UNITS = re.compile(
    r"KB/MB|App Store(?: Connect)?|LINE STORE|(?:iOS|iPadOS|iPhone) \d+(?:\.\d+)*|"
    r"(?:R\$|[$€£¥]) ?\d+(?:[.,]\d+)*|"
    r"\d+(?:[.,]\d+)*(?:[–〜-]\d+)?[ \u00a0]?"
    r"(?:[€$£¥%％]|円|時間|週間|か月|ヶ月|分|秒|日|年|月|回|人|枚|件|問|本|つ|語|"
    r"小时|小時|分钟|分鐘|张|張|个|個|种|種|"
    r"(?:KB|MB|GB|mm|cm|kg|mg|ml|px|fps|min(?:utes?)?|hours?|days?|weeks?|months?|years?|"
    r"languages?|pages?|photos?|images?|seconds?|USD|EUR|PLN|zł|Minuten|Sprachen|langues|idiomas|lingue)\b)"
)


def segments(text):
    """Reuse name breaks inside CTA templates and directory links."""
    if text in PHRASES:
        return PHRASES[text].copy()
    if text.endswith(" をApp Storeで開く"):
        return segments(text.removesuffix(" をApp Storeで開く")) + [" をApp Storeで開く"]
    for prefix in ("在 App Store 打开 ", "在 App Store 開啟 "):
        if text.startswith(prefix):
            return [prefix] + segments(text[len(prefix):])
    if " — " in text and CJK.search(text):
        name, desc = text.split(" — ", 1)
        parts = segments(name)
        parts[-1] += " — "
        return parts + clauses(desc)
    if CJK.search(text):
        return clauses(text)
    return [text]


def clauses(text):
    """Longer table cells, prices and store descriptions can break at clauses."""
    parts = re.split(r"(?<=[，、。！？；])(?!\.)(?=.)", text)
    return [phrase for part in parts for phrase in PHRASES.get(part, [part])]


def protected(text):
    for pattern in (NAMES, UNITS):
        yield from (m.span() for m in pattern.finditer(text))


def render_label(text):
    """Escape plain text, leaving original spaces outside atomic spans."""
    if text in PHRASES or CJK.search(text):
        parts = segments(text)
        if len(parts) > 1:
            return "".join(phrase(part) for part in parts)
    return render_units(text, bind_tail=True)


def render_units(text, *, bind_tail=False):
    """Protect names and quantities while keeping prose free to reflow."""
    ranges = list(protected(text))
    # Attach separated punctuation (including French spaces) to the preceding word.
    for mark in re.finditer(r"\S+ [;:!?|/–—-](?= |$)", text):
        for i, (start, end) in enumerate(ranges):
            if end == mark.end() - 2:
                ranges[i] = start, mark.end()
                break
        else:
            ranges.append(mark.span())
    # Keep a short trailing word with its neighbour even without text-wrap.
    if bind_tail and (len(text) >= 18 or re.search("[가-힣]", text)) and not CJK.search(text):
        tail = re.search(r"(?<!\S)(?![|/–—-] )\S{1,16} \w{1,4}[.?!…]*$", text)
        if tail:
            for i, (start, end) in enumerate(ranges):
                if end > tail.start():
                    if end == text.rfind(" ") and len(text) - start <= 18:
                        ranges[i] = start, len(text)
                    break
            else:
                ranges.append(tail.span())
    out = []
    pos = 0
    for start, end in sorted(ranges):
        if start < pos or (start == 0 and end == len(text)):
            continue
        out.extend((html.escape(text[pos:start]), '<span class="unit">', html.escape(text[start:end]), '</span>'))
        pos = end
    return "".join(out) + html.escape(text[pos:])


def phrase(part):
    return re.sub(r"\S(?:.*\S)?", lambda m: '<span class="phrase">' + html.escape(m[0]) + '</span>', part)
