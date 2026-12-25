"""Facts about roles, dates and titles that earlier versions of the site had wrong.

Data checks always run. Page checks run when PROFILE_SITE points to a production build.
"""
import html
import json
import os
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
P = yaml.safe_load((ROOT / "_data" / "profile.yml").read_text(encoding="utf-8"))
XP = {x["id"]: x for x in P["experience"]}
SITE = os.environ.get("PROFILE_SITE")
PAGES = ["index.html", "profile/index.html", "extensions/index.html", "404.html"]
built = pytest.mark.skipif(not SITE, reason="PROFILE_SITE is not set")


def page_text(name):
    raw = (Path(SITE) / name).read_text(encoding="utf-8")
    raw = re.sub(r"<(script|style)\b(?![^>]*ld\+json).*?</\1>", " ", raw, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def test_cognizant_titles_are_in_order_and_2026_stays_approximate():
    job = XP["cognizant"]
    assert (job["role"], job["role_label"]) == ("Data Engineer", "Current internal designation")
    steps = [(s["role"], s["period"]) for s in job["progression"]]
    assert steps == [
        ("Associate - Projects (joined as Hadoop Developer)", "2021 - Oct 2024"),
        ("Sr. Associate - Projects", "Nov 2024 - about Oct 2026"),
        ("Data Engineer", "about Oct 2026 - present"),
    ]
    assert "Senior Data Engineer (functional role)" in job["summary"]


def test_engagement_periods():
    assert [(p["id"], p["period"]) for p in XP["cognizant"]["projects"]] == [
        ("claims-integrity", "2026"), ("asset-management", "Dec 2025 - Mar 2026"),
        ("healthcare-analytics", "Sep - Nov 2025"), ("financial-data", "2021 - Jul 2025")]


def test_real_time_scoring_is_not_called_production():
    text = json.dumps(XP["cognizant"]).lower()
    assert "batch scoring runs in production" in text
    for m in re.finditer("real-time", text):
        assert "testing" in text[m.start():m.start() + 60]


def test_earlier_roles():
    assert (XP["alok"]["role"], XP["alok"]["period"], XP["alok"]["engagement"]) == (
        "Computer Programmer and Data Analyst", "Sep 2016 - Jul 2018", "Part-time")
    assert (XP["climate"]["period"], XP["climate"]["engagement"], XP["climate"]["location"]) == ("Sep 2020 - Mar 2021", "Volunteer", "Remote")
    assert (XP["converseon"]["role"], XP["converseon"]["engagement"]) == ("Junior Software Developer", "Part-time")
    assert [(s["role"], s["period"]) for s in XP["sau"]["progression"]] == [
        ("Student Worker, College of Science and Engineering", "Nov 2018 - May 2019"),
        ("Graduate Assistant, Magale Library", "Aug - Dec 2019"),
        ("Graduate Assistant, Honors College", "Spring 2020")]
    bsnl = next(c for c in P["career"] if c["id"] == "career-bsnl-2013")
    assert bsnl["title"].startswith("Student training")


def test_presenters_are_named_correctly():
    pubs = {p.get("id"): p for p in P["publications"]}
    for key in ("pub-itai-2026", "pub-dasa-2025"):
        assert "by co-author Milan Parikh" in pubs[key]["note"], key
    assert pubs["pub-itai-2026"]["status"] == "presented"
    talk = P["speaking"][0]
    assert talk["title"] == "The Tech Mentor's Journey - Navigating Challenges and Shaping Futures"
    assert "accepted" in talk["role_note"] and len(P["speaking"]) == 1


def test_iadas_text_claims_only_what_is_documented():
    m = next(x for x in P["memberships"] if x.get("id") == "m-iadas")
    assert "Webby" not in m["summary"] and "Associate Member" in m["summary"]


NEVER = ["Microsoft Fabric", "Business Central", "ERP ", "SQL Server", "Principal Data Engineer", "Lead Data Architect", "TechAltius",
         "AI-powered analytics", "AI analytics", "7+ years", "10M", "Official designation: Sr. Associate", "Data contracts"]


@built
@pytest.mark.parametrize("name", PAGES)
def test_withdrawn_claims_are_gone_from_pages(name):
    text = page_text(name)
    assert [w for w in NEVER if w.lower() in text.lower()] == []


@built
def test_homepage_metadata_and_structured_data():
    raw = (Path(SITE) / "index.html").read_text(encoding="utf-8")
    desc = re.search(r'<meta name="description" content="([^"]*)"', raw).group(1)
    assert 70 <= len(desc) <= 160 and "Databricks" in desc
    blocks = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', raw, flags=re.S)]
    people = [n for b in blocks for n in (b.get("@graph") or [b]) if n.get("@type") == "Person"]
    me = next(n for n in people if n.get("name") == "Aniket Abhishek Soni" and "knowsAbout" in n)
    assert me["jobTitle"] == "Senior Data Engineer"
    assert {"dbt", "Data Quality", "Databricks"} <= set(me["knowsAbout"])
    assert not {"Azure", "Google Cloud Platform", "Machine Learning", "Distributed Systems"} & set(me["knowsAbout"])


@built
def test_profile_page_shows_three_titles_and_the_approximate_note():
    text = page_text("profile/index.html")
    for want in ("Nov 2024 - about Oct 2026", "about Oct 2026 - present", "Its month is approximate", "Graduate Assistant, Magale Library", "Computer Programmer and Data Analyst (part-time)"):
        assert want in text, want


@built
def test_extension_pages_do_not_promise_connections_that_do_not_exist():
    """Version 0.1 of Pipeline Failure Agent has no network code: its platform connectors run on recorded samples."""
    page = page_text("extensions/pipeline-failure-agent/index.html")
    assert "Sample data only" in page and "makes no network requests" in page
    for name in ("index.html", "profile/index.html", "extensions/index.html", "extensions/privacy/index.html", "extensions/pipeline-failure-agent/index.html"):
        text = page_text(name)
        for claim in ("correlates root causes across", "6 Connectors", "files the incident to Jira", "platforms you explicitly connect", "never hard-fails"):
            assert claim.lower() not in text.lower(), (name, claim)
