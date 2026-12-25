"""Phase 8B checks for timeline events and geographic associations.

Source checks always run. Rendered-page checks run when PROFILE_SITE points at a
built site (for example: PROFILE_SITE=_site pytest tests/test_phase8_records.py).
Interactive behaviour (filters, panels, print restoration) also needs a real
browser; the static checks here only confirm that the hooks are present.
"""
import json
import os
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
P = yaml.safe_load((ROOT / "_data/profile.yml").read_text(encoding="utf-8"))
FM = yaml.safe_load((ROOT / "profile/index.html").read_text(encoding="utf-8").split("---")[1])
GEO = yaml.safe_load((ROOT / "_data/geo.yml").read_text(encoding="utf-8"))
SITE = os.environ.get("PROFILE_SITE")
MODES = {"in_person", "remote", "location"}


def judging(org_id):
    return next(j for j in P["judging"] if j.get("org_id") == org_id or j.get("id") == org_id)


def site_page():
    if not SITE:
        pytest.skip("PROFILE_SITE not set")
    return (Path(SITE) / "profile/index.html").read_text(encoding="utf-8")


def map_data(html):
    m = re.search(r'<script type="application/json" id="pf-map-data">(.*?)</script>', html, re.S)
    assert m, "map data block missing"
    return json.loads(m.group(1))


# ── Source records ──────────────────────────────────────────────────────────

def test_stable_ids_unique():
    ids = [x["id"] for k in ("career", "community", "speaking", "publications", "contributions", "awards")
           for x in P.get(k) or [] if x.get("id")]
    assert len(ids) == len(set(ids)), [k for k, v in Counter(ids).items() if v > 1]
    for k in ("career", "community", "speaking"):
        for x in P[k]:
            if x.get("geo") or k == "career":
                assert x.get("id"), (k, x.get("title"))


def test_no_duplicate_records():
    for k in ("career", "community", "speaking", "awards", "publications", "contributions"):
        keys = [(x.get("title"), x.get("org"), str(x.get("year"))) for x in P.get(k) or []]
        assert len(keys) == len(set(keys)), k


def test_map_groups_reference_real_collections():
    for g in FM["map"]["groups"]:
        assert g["source"] == "peer_review" or g["source"] in P, g
        assert g["mode"] in MODES, g


def test_participation_values_valid():
    for k in P:
        if not isinstance(P[k], list):
            continue
        for x in P[k]:
            if isinstance(x, dict):
                assert x.get("mode") in (None, *MODES), (k, x.get("title"))
                for r in x.get("rows") or []:
                    assert r.get("mode") in (None, *MODES), (x.get("title"), r.get("name"))


def test_geo_codes_known():
    venues = P["peer_review"]["venues"]
    for k, items in [*((k, P[k]) for k in ("career", "community", "speaking", "publications", "contributions", "awards", "judging")), ("peer", venues)]:
        for x in items:
            for c in ([x["geo"]] if isinstance(x.get("geo"), str) else x.get("geo") or []):
                assert c == "WW" or c in GEO, (k, x.get("title") or x.get("name"), c)


def test_career_map_records_classified():
    for x in P["career"]:
        if x.get("geo"):
            assert x.get("mode") in MODES and x.get("basis") and x.get("map_cat") in ("experience", "education"), x["title"]


def test_date_precision_preserved():
    # Year-only and month-only records keep their recorded text; no invented day.
    alok = next(x for x in P["career"] if x.get("id") == "career-alok-2018")
    # Employer letter of Aug 5, 2018: Sep 5, 2016 - Jul 31, 2018. The id keeps its old suffix so links stay valid.
    assert alok["date"] == "Sep 2016 - Jul 2018" and alok["year"] == 2016
    ccx = next(x for x in P["career"] if x.get("id") == "career-ccx-2020")
    # Start date settled in Dec 2026: signed letter, Sep 28, 2020 - Mar 14, 2021.
    assert ccx["date"] == "Sep 2020 - Mar 2021"


def test_patent_one_record_two_events():
    pats = [c for c in P["contributions"] if "patent application" in str(c.get("kind", ""))]
    assert len(pats) == 1
    p = pats[0]
    assert sorted(int(y) for y in p["year"]) == [2025, 2026]
    notes = " ".join(str(v) for v in (p.get("year_notes") or {}).values()).lower()
    assert "filed" in notes and "published" in notes
    text = json.dumps(p).lower()
    for bad in ("granted", "allowance", "allowed", "issue fee", "issued patent"):
        assert bad not in text, bad


def test_committee_appointments_dated_by_acceptance():
    rows = judging("j-committees")["rows"]
    acc = [r for r in rows if r["status"] == "accepted"]
    assert len(acc) == 3
    for r in acc:
        assert r["year"] == 2026 and "2027" in r["name"], r


def test_mixed_mode_ieee_panels():
    rows = judging("j-ieee-sm")["rows"]
    modes = sorted((r["year"], r.get("mode")) for r in rows if r["status"] == "completed")
    assert modes == [(2025, "in_person"), (2026, "remote")]


def test_money_talks_in_person():
    rows = judging("j-moneytalks")["rows"]
    assert [r.get("mode") for r in rows] == ["in_person"]


def test_no_bahrain_participation_claim():
    dasa = next(p for p in P["publications"] if p.get("id") == "pub-dasa-2025")
    assert dasa.get("mode") in (None, "location"), "DASA participation must stay unconfirmed"


def test_distinct_mentoring_titles():
    titles = [x.get("tl_title") or x["title"] for x in P["community"] if x.get("year") in (2023, "2023")]
    mentors = [t for t in titles if t.lower().startswith("mentor")]
    assert len(mentors) == len(set(mentors)) >= 2, mentors


def test_core_totals_unchanged():
    venues = [v for v in P["peer_review"]["venues"] if v.get("completed")]
    conf = sum(sum(v["completed"].values()) for v in venues)
    opn = len(P["peer_review"]["open_reviews"]["records"])
    assert (conf, opn, conf + opn) == (83, 4, 87)
    done = [(j, r) for j in P["judging"] if j.get("area") != "committee" for r in j["rows"] if r["status"] == "completed"]
    assert len(done) == 16
    assert len({j["org_id"] for j, _ in done}) == 8


def test_reviews_reconciled_on_december_25():
    rows = {v["name"]: v for v in P["peer_review"]["venues"] if v.get("series")}
    # Two reviews confirmed by the review system.
    assert rows["ICoMMS 2025"]["completed"] == {2025: 2}
    # Completed in December 2026 for 2027 editions.
    assert rows["IEEE SysCon 2027"]["completed"] == {2026: 3} and rows["IEEE SysCon 2027"]["geo"] == "CA"
    assert rows["IEEE EDUCON 2027"]["completed"] == {2026: 2} and rows["IEEE EDUCON 2027"]["geo"] == "RO"
    # Two in November and three on December 25, one confirmation for each paper.
    assert rows["IEEE IATMSI 2027"]["completed"] == {2026: 5} and rows["IEEE IATMSI 2026"]["completed"] == {2026: 2}
    assert len(rows) == 30 and len({v["series"] for v in rows.values()}) == 24
    by_year = Counter()
    for v in rows.values():
        by_year.update(v["completed"])
    assert by_year == {2025: 47, 2026: 36}
    # The two typed forms of the same number agree in every row.
    assert all(v["papers"] == sum(v["completed"].values()) for v in rows.values())


def test_abstract_reviews_stay_out_of_every_peer_review_figure():
    records = P["abstract_reviews"]
    assert [(r["id"], r["abstracts"]) for r in records] == [("ar-ags-2027", 56)]
    text = json.dumps(P["peer_review"]).lower()
    assert "geriatric" not in text and "abstract" not in text
    # Count only: a record never carries titles, authors or scores.
    assert all(set(r) == {"id", "name", "field", "abstracts", "date", "link"} for r in records)


# ── Rendered page ───────────────────────────────────────────────────────────

def test_map_counts_consistent():
    html = site_page()
    d = map_data(html)
    items = d["items"]
    assert len({i["id"] for i in items}) == len(items), "duplicate association ids"
    countries = {i["c"] for i in items if i["c"] != "WW"}
    ww = [i for i in items if i["c"] == "WW"]
    assert all(i["m"] == "online" for i in ww)
    assert set(d["geo"]) == countries, "WW must not be a country"
    for i in items:
        assert i["m"] in MODES | {"online"} and i["b"], i
    stat = dict(re.findall(r'data-stat="(\w+)">(\d+)<', html))
    n = Counter(i["m"] for i in items)
    assert int(stat["countries"]) == len(countries)
    assert int(stat["in_person"]) == n["in_person"] and int(stat["remote"]) == n["remote"]
    assert int(stat["location"]) == n["location"] and int(stat["online"]) == n["online"] == len(ww)
    rows = re.findall(r'<tr id="pm-([^"]+)" data-k="([^"]+)" data-mode="([^"]+)"', html)
    assert sorted(r[0] for r in rows) == sorted(i["id"] for i in items), "table and map differ"


def test_remote_never_counted_in_person():
    d = map_data(site_page())
    for i in d["items"]:
        if i["k"] == "peer":
            assert i["m"] in ("remote", "online")
        if i["c"] == "BH":
            assert i["m"] == "location"


def test_judging_associations_equal_completed_engagements():
    d = map_data(site_page())
    assert sum(1 for i in d["items"] if i["k"] == "judging") == 16


def test_timeline_counts_consistent():
    html = site_page()
    m = re.search(r'<div><span>(\d+)</span><small>Dated milestones</small>', html)
    years = re.findall(r'<details class="pf-tl-year" id="tl-(\d{4})"', html)
    total = 0
    for y in years:
        block = html.split(f'id="tl-{y}"', 1)[1].split("</details>", 1)[0]
        total += len(re.findall(r"<li data-g=", block))
    assert m and int(m.group(1)) == total
    ids = re.findall(r'<li data-g="[^"]+" data-y="[^"]+" id="(tl-ev-[^"]+)"', html)
    assert len(ids) == len(set(ids)), "duplicate timeline event ids"


def test_years_collapsible_and_deep_links_kept():
    html = site_page()
    opened = re.findall(r'<details class="pf-tl-year" id="tl-(\d{4})" open data-default-open', html)
    assert len(opened) == 2
    assert 'id="tl-forthcoming"' in html and 'href="#tl-2026"' in html
    assert 'data-tl="expand"' in html and 'data-tl="collapse"' in html


def test_forthcoming_not_counted():
    html = site_page()
    block = html.split('id="tl-forthcoming"', 1)[1].split("</details>", 1)[0]
    assert "Forthcoming" in block
    for y in re.findall(r'id="tl-(\d{4})"', html):
        yb = html.split(f'id="tl-{y}"', 1)[1].split("</details>", 1)[0]
        assert "Digital Twins" not in yb


def test_no_js_content_available():
    html = site_page()
    table = html.split('<table class="pm-table">', 1)[1].split("</table>", 1)[0]
    assert "<caption>" in table and table.count("<tr id=\"pm-") > 50
    assert '<div class="pm-controls" hidden>' in html and '<div class="pm-mapwrap" hidden>' in html


def test_print_and_empty_state_hooks():
    html = site_page()
    js = (Path(SITE) / "assets/js/profile-map.js").read_text(encoding="utf-8")
    assert "beforeprint" in js and "afterprint" in js
    assert 'class="pm-empty" hidden' in html
    tjs = (Path(SITE) / "assets/js/profile-timeline.js").read_text(encoding="utf-8")
    assert "hashchange" in tjs and "profile:search" in tjs


def test_employment_and_education_do_not_infer_physical_attendance():
    # Letters establish roles/institutions, not attendance. CCX explicitly documents Zoom supervision.
    for record in P['career']:
        if record.get('geo') and record['id'] != 'career-ccx-2020':
            assert record['mode'] == 'location'
    assert next(r for r in P['career'] if r['id'] == 'career-ccx-2020')['mode'] == 'remote'


def test_engin_public_scope_preserves_mentee_privacy():
    r = next(r for r in P['community'] if r.get('id') == 'c-engin-2023')
    assert r['geo'] == 'WW'
    assert "student's country" not in r.get('basis', '').lower()
    assert 'student in Ukraine' not in r.get('summary', '')


def test_bdaa_is_an_appointment_not_a_completed_term():
    rows = [r for j in P['judging'] if j['area'] == 'committee' for r in j['rows']]
    bdaa = next(r for r in rows if r['name'] == 'BDAA 2025')
    assert bdaa['status'] == 'appointed' and bdaa['label'] == 'Appointed (Jun 2025)'
    assert bdaa['geo'] == 'AT' and bdaa['mode'] == 'location'
    assert 'completed' not in bdaa['basis'].lower() and 'term' not in bdaa['basis'].lower()


def test_committee_appointment_is_distinct_from_judging_and_future_appointments():
    data = map_data(site_page())
    committee = [i for i in data['items'] if i['k'] == 'committee']
    assert len(committee) == 1
    assert committee[0]['c'] == 'AT' and committee[0]['m'] == 'location'
    assert 'BDAA 2025' in committee[0]['n']
    assert not any('2027' in i['n'] for i in committee)
    assert len([i for i in data['items'] if i['k'] == 'judging']) == 16


def test_bsnl_occurs_once_and_table_links_identify_records():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(site_page(), 'html.parser')
    data = map_data(site_page())
    assert len([i for i in data['items'] if 'career-bsnl' in i['id']]) == 1
    assert len(soup.select('.pm-table tbody tr')) == len(data['items'])
    ids = {e.get('id') for e in soup.select('[id]')}
    for row in soup.select('.pm-table tbody tr'):
        assert row.select_one('td').get_text(strip=True)
        assert row.select_one('a')['href'][1:] in ids
    assert soup.select_one('#tl-ev-c-engin-2023-2023')


def test_abstract_reviews_are_shown_as_separate():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(site_page(), 'html.parser')
    section = soup.select_one('.pr-abstracts').get_text(' ', strip=True)
    total = sum(sum(v['completed'].values()) for v in P['peer_review']['venues'] if v.get('completed')) + len(P['peer_review']['open_reviews']['records'])
    assert f'not part of the {total} peer reviews' in section and '56 abstracts scored' in section
    assert soup.select_one('#peer-review .pr-stat--lead .pr-stat-v').get_text(strip=True) == str(total)
    assert 'eriatric' not in str(soup.select_one('#pf-map-data')) and 'eriatric' not in soup.select_one('#peer-review .pr-summary').get_text()


def test_annual_summaries_do_not_call_open_reviews_conference_editions():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(site_page(), 'html.parser')
    for li in soup.select('[id^="tl-ev-peer-review-"]'):
        year = int(li['data-y'])
        venues = [v for v in P['peer_review']['venues'] if year in (v['year'] if isinstance(v['year'], list) else [v['year']])]
        conferences = [v for v in venues if not v.get('open')]
        assert str(len(conferences)) + ' conference edition' in li.get_text(' ', strip=True)
        if any(v.get('open') for v in venues):
            assert 'open preprint reviews' in li.get_text(' ', strip=True)


def test_no_script_disclosures_are_open_for_webkit_printing():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(site_page(), 'html.parser')
    assert all(d.has_attr('open') for d in soup.select('main details'))
    assert len(soup.select('.pf-tl-year[data-default-open]')) == 2
