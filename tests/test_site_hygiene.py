"""Public-site hygiene: published pages, social previews, descriptions, third-party images.

Rendered checks run when PROFILE_SITE points at a built site, for example
PROFILE_SITE=_site pytest tests/test_site_hygiene.py
"""

import os
import re
from pathlib import Path

import pytest

SITE = os.environ.get("PROFILE_SITE")
pytestmark = pytest.mark.skipif(not SITE, reason="PROFILE_SITE not set")

# Every top-level public page. A new page must be added here on purpose, which
# stops maintenance notes or drafts from being published by accident.
ALLOWED_TOP_LEVEL = {
    "index.html", "404.html", "google5ea494305f5de25e.html",
    "profile/index.html", "blog/index.html", "extensions/index.html",
    "extensions/code-trio/index.html", "extensions/docforge/index.html",
    "extensions/pipeline-failure-agent/index.html", "extensions/privacy/index.html",
    "extensions/support/index.html",
}
NON_CONTENT = {"google5ea494305f5de25e.html"}


def pages():
    site = Path(SITE)
    for p in sorted(site.rglob("*.html")):
        yield str(p.relative_to(site)), p.read_text(encoding="utf-8")


def meta(html, name):
    m = re.search(r'<meta (?:name|property)="%s" content="([^"]*)"' % re.escape(name), html)
    return m.group(1) if m else None


def test_only_intended_pages_are_published():
    site = Path(SITE)
    extra = [rel for rel, _ in pages()
             if not re.match(r"blog/\d{4}/\d{2}/\d{2}/", rel) and rel not in ALLOWED_TOP_LEVEL]
    assert not extra, extra
    stray = [p.name for p in site.iterdir() if p.suffix in (".md", ".py", ".bak", ".tmp", ".orig")]
    assert not stray, stray


def test_sitemap_lists_only_published_content():
    xml = (Path(SITE) / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>(.*?)</loc>", xml)
    assert locs and all(l.startswith("https://aniketsoni.com/") for l in locs)
    for bad in ("docs", "404", "google5ea494305f5de25e", "/tests/", "/scripts/"):
        assert not [l for l in locs if bad in l], bad


def test_every_content_page_has_a_complete_social_preview():
    for rel, html in pages():
        if rel in NON_CONTENT:
            continue
        for key in ("og:title", "og:description", "og:url", "og:image", "og:image:alt", "og:type"):
            assert meta(html, key), (rel, key)
        assert meta(html, "og:image").startswith("https://aniketsoni.com/"), rel
        assert meta(html, "og:image:width") and meta(html, "og:image:height"), rel
        assert meta(html, "twitter:card") == "summary_large_image", rel
        assert html.count('property="og:image"') == 1, rel
        assert 'content="@"' not in html, rel


def test_social_images_exist_with_declared_size():
    Image = pytest.importorskip("PIL.Image")
    site = Path(SITE)
    seen = set()
    for rel, html in pages():
        url = meta(html, "og:image")
        if not url or url in seen:
            continue
        seen.add(url)
        path = site / url.replace("https://aniketsoni.com/", "")
        assert path.exists(), url
        w, h = Image.open(path).size
        assert (str(w), str(h)) == (meta(html, "og:image:width"), meta(html, "og:image:height")), url


def test_descriptions_are_present_unique_and_readable():
    seen = {}
    for rel, html in pages():
        if rel in NON_CONTENT:
            continue
        d = meta(html, "description")
        assert d, rel
        assert 40 <= len(d) <= 160, (rel, len(d))
        assert d not in seen, (rel, seen.get(d))
        seen[d] = rel


def test_no_image_proxies_or_unexpected_image_hosts():
    allowed = ("https://aniketsoni.com/", "https://AniketSoni.gallerycdn.vsassets.io/")
    for rel, html in pages():
        assert "weserv" not in html, rel
        for src in re.findall(r'<img[^>]+src="(https?://[^"]+)"', html):
            assert src.startswith(allowed), (rel, src)


def test_404_is_noindex_and_links_home_profile_blog():
    html = (Path(SITE) / "404.html").read_text(encoding="utf-8")
    assert re.search(r'<meta name="robots" content="noindex', html)
    for href in ('href="/"', 'href="/profile/"', 'href="/blog/"'):
        assert href in html, href


def test_analytics_is_disclosed_wherever_it_loads():
    for rel, html in pages():
        if "gc.zgo.at/count.js" in html:
            assert 'class="analytics-note"' in html, rel
