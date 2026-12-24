"""Blog disclosure checks.

Source checks always run. Rendered checks run when PROFILE_SITE points at a built site.
The wording must describe what the pipeline does: AI-assisted generation from linked
sources with automated publishing checks (format, metadata, source links). It must not
imply factual verification or an individual human review.
"""

import os
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
POSTS = sorted((ROOT / "_posts").glob("*.md"))
SITE = os.environ.get("PROFILE_SITE")
UNSUPPORTED = ("source-reviewed", "automatically validated", "fact-checked by", "editorially reviewed")


def front_matter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    return (yaml.safe_load(m.group(1)) if m else {}), text


def test_posts_avoid_unsupported_review_wording():
    bad = [p.name for p in POSTS for term in UNSUPPORTED if term in p.read_text(encoding="utf-8").lower()]
    assert not bad, bad


def test_clarification_date_is_not_backdated():
    for p in POSTS:
        fm, _ = front_matter(p)
        if "disclosure_clarified" in fm:
            assert str(fm["disclosure_clarified"]) >= "2026-12-22", p.name
            assert str(fm["disclosure_clarified"]) >= str(fm["date"])[:10], p.name


def test_site_disclaimer_states_limits():
    cfg = yaml.safe_load((ROOT / "_config.yml").read_text(encoding="utf-8"))
    text = cfg["blog"]["disclaimer"]
    assert "do not establish factual accuracy" in text
    assert "does not require individual editorial review" in text


@pytest.mark.skipif(not SITE, reason="PROFILE_SITE not set")
def test_rendered_posts_show_clarification_and_no_unsupported_wording():
    site = Path(SITE)
    clarified = 0
    for p in POSTS:
        fm, _ = front_matter(p)
        if "disclosure_clarified" not in fm:
            continue
        slug = p.stem[11:]
        d = str(fm["date"])[:10].split("-")
        page = site / "blog" / d[0] / d[1] / d[2] / slug / "index.html"
        assert page.exists(), (p, page)
        html = page.read_text(encoding="utf-8")
        assert html.count('class="disclosure-clarified"') == 1, page
        clarified += 1
    assert clarified > 0
    for page in site.rglob("*.html"):
        low = page.read_text(encoding="utf-8").lower()
        for term in ("source-reviewed", "automatically validated"):
            assert term not in low, (page, term)
