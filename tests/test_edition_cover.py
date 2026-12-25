"""Every edition without artwork gets a drawn cover: date, place in the year, linked contents. No file, no API, no script."""
import os
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

SITE = os.environ.get("PROFILE_SITE")
built = pytest.mark.skipif(not SITE, reason="PROFILE_SITE is not set")


def editions():
    return sorted(Path(SITE, "blog").glob("20*/*/*/*/index.html"))


@built
def test_every_edition_has_a_picture_or_a_drawn_cover():
    pages = editions()
    assert len(pages) > 150
    for page in pages:
        soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        assert soup.select_one(".post-hero img, .edition-cover"), page


@built
def test_cover_links_lead_to_headings_on_the_same_page():
    for page in editions()[-12:] + editions()[:6]:
        soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        cover = soup.select_one(".edition-cover")
        if not cover:
            continue
        links = cover.select("li a")
        assert len(links) >= 3, page
        for a in links:
            target = soup.find(id=a["href"][1:])
            assert target is not None and target.name in ("h2", "h3"), (page, a["href"])
            assert a.get_text(strip=True)
        day = cover.select_one("svg")["aria-label"].split()[1]
        assert 1 <= int(day) <= 366


def test_cover_needs_no_image_file_and_no_script():
    source = (Path(__file__).resolve().parents[1] / "_includes/edition-cover.html").read_text(encoding="utf-8")
    assert "<img" not in source and "<script" not in source and "http" not in source
