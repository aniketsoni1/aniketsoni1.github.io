"""Draw the social preview card for a daily post. Local, deterministic, no API.

Why this exists: from July 10 to December 24, 2026 the paid image step answered
every one of 147 recorded requests with HTTP 429 (no free quota for image output)
and no second provider was configured, so no post ever received artwork.

The card shows facts from the same run: the date, how many sources and items were
checked, and how the collected items split by topic. The same input always gives
the same bytes, so a re-run never creates a different file.

The card is used for link previews only. It is not shown as an illustration in the
article, because the template adds `image_credit` only for AI artwork.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from datetime import date
from pathlib import Path

W, H = 1200, 630
VERSION = "signal-cover-1"
INK, PAPER, TEAL, MUTED, RULE = (17, 24, 28), (246, 247, 244), (0, 110, 110), (86, 98, 104), (208, 214, 212)

# First match wins, so every item is counted once.
TOPICS: list[tuple[str, str]] = [
    ("Security", r"security|vulnerab|cve|ransom|breach|zero.?day|malware"),
    ("Data", r"\bdata\b|databricks|snowflake|spark|sql|lakehouse|warehouse|etl|analytics|postgres|duckdb|iceberg|kafka"),
    ("AI", r"\bai\b|a\.i\.|llm|gpt|gemini|claude|machine learning|model compan|agents?\b|inference|neural"),
    ("Cloud", r"cloud|aws|azure|kubernetes|serverless|gcp"),
    ("Hardware", r"gpu|cpu|chip|silicon|nvidia|amd\b|arm\b|hardware|semiconductor"),
    ("Open source", r"open.?source|linux|foundation|github"),
    ("Developer tools", r"developer|\bapi|devtool|programming|framework|language|compiler"),
]


def topic_counts(items: list[dict]) -> list[tuple[str, int]]:
    """Items per topic, largest first; ties keep the order above. 'Other' is last."""
    seen: Counter[str] = Counter()
    for item in items:
        text = " ".join([str(item.get("title", "")), " ".join(map(str, item.get("tags") or []))]).lower()
        seen[next((name for name, rx in TOPICS if re.search(rx, text)), "Other")] += 1
    order = {name: i for i, (name, _) in enumerate(TOPICS)}
    ranked = sorted(((n, c) for n, c in seen.items() if n != "Other"), key=lambda x: (-x[1], order[x[0]]))
    return ranked + ([("Other", seen["Other"])] if seen["Other"] else [])


def _font(root: Path, family: str, size: int, weight: int):
    """A local web font of the site that has the basic Latin letters."""
    from PIL import Image, ImageDraw, ImageFont

    def ink(font, letter: str) -> bytes:
        box = Image.new("L", (size * 2, size * 2), 0)
        ImageDraw.Draw(box).text((0, 0), letter, font=font, fill=255)
        return box.tobytes()

    best = None
    for path in sorted((root / "assets" / "fonts").glob(f"{family}-*.woff2")):
        font = ImageFont.truetype(str(path), size)
        if "italic" in " ".join(font.getname()).lower():
            continue
        # A subset without Latin draws the same empty box for every letter.
        if any(ink(font, "W")) and ink(font, "W") != ink(font, "e"):
            best = font
            break
    if best is None:
        raise RuntimeError(f"no usable {family} font")
    try:
        best.set_variation_by_axes([weight])
    except OSError:
        pass
    return best


def render(root: Path, day: date, items: list[dict], sources_checked: int) -> bytes:
    """Return the 1200 x 630 card as PNG bytes."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    name, mono, small = (_font(root, "plusjakartasans", 40, 600), _font(root, "jetbrainsmono", 24, 500),
                         _font(root, "jetbrainsmono", 21, 400))
    month_day = f"{day:%B} {day.day},"
    size = 92
    big = _font(root, "plusjakartasans", size, 700)
    while big.getlength(month_day) > 530 and size > 56:  # 'September 30,' must not touch the chart
        size -= 4
        big = _font(root, "plusjakartasans", size, 700)
    d.rectangle((0, 0, 14, H), fill=TEAL)
    d.text((70, 58), "THE DAILY TECH SIGNAL", font=mono, fill=TEAL)
    d.text((66, 120), month_day, font=big, fill=INK)
    d.text((66, 212), f"{day.year}", font=big, fill=INK)
    d.text((70, 352), f"{sources_checked} sources checked", font=name, fill=INK)
    d.text((70, 404), f"{len(items)} items collected", font=name, fill=INK)
    d.line((70, 520, 560, 520), fill=RULE, width=2)
    d.text((70, 540), "AI-assisted brief, linked to its sources", font=small, fill=MUTED)
    d.text((70, 572), "aniketsoni.com/blog", font=small, fill=MUTED)

    # Right side: collected items by topic. Bars start at zero and carry their number.
    rows = topic_counts(items)[:7]
    x0, x1, top = 660, 1130, 58
    d.text((x0, top), "Items by topic", font=mono, fill=MUTED)
    if rows:
        peak = max(c for _, c in rows)
        step = min(74, (H - top - 90) // len(rows))
        for i, (label, count) in enumerate(rows):
            y = top + 48 + i * step
            d.text((x0, y), label, font=mono, fill=INK)
            num = str(count)
            d.text((x1 - d.textlength(num, font=mono), y), num, font=mono, fill=INK)
            d.rectangle((x0, y + 36, x0 + max(4, round((x1 - x0) * count / peak)), y + 46), fill=TEAL if i == 0 else (120, 160, 160))
    out = io.BytesIO()
    im.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, "PNG", optimize=True)
    return out.getvalue()


def alt_text(day: date, items: list[dict], sources_checked: int) -> str:
    rows = topic_counts(items)[:3]
    mix = ", ".join(f"{n} {c}" for n, c in rows)
    return (f"The Daily Tech Signal, {day:%B} {day.day}, {day.year}: {sources_checked} sources checked, "
            f"{len(items)} items collected" + (f". Largest topics: {mix}." if mix else "."))
