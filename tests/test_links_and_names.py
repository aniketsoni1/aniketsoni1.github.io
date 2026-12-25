"""Internal links and accessible names of the built site. Runs when PROFILE_SITE points to a build.

Layout, focus, contrast and behavior need a browser: see tests/browser/site_check.py.
"""
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import pytest

SITE = os.environ.get("PROFILE_SITE")
pytestmark = pytest.mark.skipif(not SITE, reason="PROFILE_SITE is not set")
ROOT = Path(__file__).resolve().parents[1]
HOST = "https://aniketsoni.com"


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.named, self.empty, self._open = set(), [], [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k) is not None and tag not in ("base",):
                self.links.append(a[k])
        for part in (a.get("srcset") or "").split(","):
            if part.strip():
                self.links.append(part.split()[0])
        if tag in ("a", "button"):
            self._open.append([tag, a, ""])
        elif tag == "img" and self._open:
            self._open[-1][2] += " " + (a.get("alt") or "")

    def handle_data(self, data):
        if self._open:
            self._open[-1][2] += " " + data

    def handle_endtag(self, tag):
        if self._open and self._open[-1][0] == tag:
            _, a, text = self._open.pop()
            if a.get("aria-label"):
                self.named.append((a["aria-label"], text))
            elif not text.strip() and not a.get("aria-labelledby") and (a.get("href") or tag == "button") and a.get("aria-hidden") != "true":
                self.empty.append(str(a)[:120])


@pytest.fixture(scope="module")
def pages():
    out = {}
    for f in Path(SITE).rglob("*.html"):
        if f.name.startswith("google"):
            continue
        rel = "/" + f.relative_to(SITE).as_posix()
        out[rel[:-10] if rel.endswith("/index.html") else rel] = Page(f.read_text(encoding="utf-8"))
    return out


def test_internal_links_reach_a_file_and_a_section(pages):
    bad = []
    for url, page in pages.items():
        for link in page.links:
            u = urlsplit(urljoin(HOST + url, link.strip()))
            if u.scheme not in ("http", "https") or u.netloc != urlsplit(HOST).netloc:
                continue
            path = unquote(u.path) or "/"
            target = pages.get(path) or pages.get(path + "/")
            if not target and not (Path(SITE) / path.lstrip("/")).is_file():
                bad.append(f"{url}: {link}")
            elif target and u.fragment and u.fragment not in target.ids and not re.match(r"(all|top)$", u.fragment):
                bad.append(f"{url}: {link} (no such section)")
    assert not sorted(set(bad)), sorted(set(bad))[:20]


def test_visible_text_is_part_of_the_accessible_name(pages):
    """WCAG 2.5.3: a person who speaks the words on a button must reach that button."""
    words = lambda t: " ".join(re.findall(r"[a-z0-9]+", t.lower()))
    bad = {f"{url}: {label!r} does not contain {text.strip()!r}" for url, p in pages.items() for label, text in p.named if len(words(text)) > 1 and words(text) not in words(label)}
    assert not bad, sorted(bad)[:10]


def test_links_and_buttons_have_a_name(pages):
    bad = [f"{url}: {a}" for url, p in pages.items() for a in p.empty]
    assert not bad, bad[:10]


def test_a_failed_map_load_is_not_remembered():
    """The table replaced the map for the rest of the visit after one interrupted load."""
    js = (ROOT / "assets/js/profile-map.js").read_text(encoding="utf-8")
    failed = js[js.index(".catch(function ()"):][:700]
    assert "loading = false" in failed and "update(true)" in failed and "if (!temporary) save();" in js


def test_skipped_sections_are_printed():
    css = (ROOT / "assets/css/profile.css").read_text(encoding="utf-8")
    assert "content-visibility: auto" in css and "@media print { .pf-section { content-visibility: visible; } }" in css


def test_structured_data_names_the_current_extension_version():
    """The version was typed by hand on three pages and stayed behind the Marketplace."""
    import json
    listed = {x["id"]: x["version"] for x in json.loads((ROOT / "_data/marketplace.json").read_text(encoding="utf-8"))["extensions"]}
    for name, key in (("pipeline-failure-agent", "AniketSoni.pipeline-failure-agent-vscode"), ("code-trio", "AniketSoni.code-trio-compare-beautify-spellcheck"), ("docforge", "AniketSoni.docforge-vscode")):
        page = (Path(SITE) / "extensions" / name / "index.html").read_text(encoding="utf-8")
        assert re.search(r'"softwareVersion":\s*"([^"]+)"', page).group(1) == listed[key]
