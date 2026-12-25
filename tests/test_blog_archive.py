"""Archive search and lead stories on /blog/. Runs when PROFILE_SITE points to a build."""
import json
import os
import re
from pathlib import Path

import pytest

SITE = os.environ.get("PROFILE_SITE")
pytestmark = pytest.mark.skipif(not SITE, reason="PROFILE_SITE is not set")
ROOT = Path(__file__).resolve().parents[1]
POSTS = sorted((ROOT / "_posts").glob("*.md"))


def page(name):
    return (Path(SITE) / name).read_text(encoding="utf-8")


def test_every_older_edition_is_listed_without_javascript():
    html = page("blog/index.html")
    assert html.count('class="archive-row"') == len(POSTS) - 1
    assert "data-archive-tools hidden" in html  # the search field appears only when the script runs
    assert "archive-row\" hidden" not in html


def test_headline_file_covers_every_edition():
    data = json.loads(page("blog/search.json"))
    assert len(data) == len(POSTS)
    assert all(re.match(r"^/blog/20\d\d/", k) for k in data)
    filled = [k for k, v in data.items() if len(v) > 40]
    assert len(filled) > 0.8 * len(data)
    assert "search.json" not in page("sitemap.xml")


def test_rows_show_the_lead_story_and_no_repeated_date():
    leads = re.findall(r'<span class="archive-lead">(.*?)</span>', page("blog/index.html"), flags=re.S)
    assert len(leads) > 100
    assert not [x for x in leads if re.match(r"\s*[A-Z][a-z]+ \d{1,2}, 20\d\d:", x) or "source-linked" in x]


def test_article_tags_link_to_the_archive():
    newest = max(p for p in (Path(SITE) / "blog").glob("20*/*/*/*/index.html"))
    html = newest.read_text(encoding="utf-8")
    assert re.search(r'<a class="post-tag" href="/blog/\?q=[^"]+#archive">', html)
