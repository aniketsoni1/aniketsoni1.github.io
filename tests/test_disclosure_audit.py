"""Late-arriving articles must keep their dates and use the current disclosure."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_blog_disclosures import inspect_post
from disclosures import DAILY_DISCLAIMER, WEEKLY_DISCLAIMER


def post(disclaimer, edition="standard", extra=""):
    return ("---\ntitle: Example\ndate: 2027-01-02 09:00:00 -0500\n"
            f"edition: {edition}\n{extra}---\n\n"
            f'<span class="signal-disclaimer">{disclaimer}</span>\n')


def test_new_daily_and_weekly_disclosures_need_no_historical_clarification():
    assert inspect_post(post(DAILY_DISCLAIMER)) == []
    assert inspect_post(post(WEEKLY_DISCLAIMER, "perspective")) == []


def test_late_article_using_previous_wording_is_reported():
    assert inspect_post(post("Generated automatically; automatically validated."))


def test_backdated_clarification_is_reported():
    assert inspect_post(post(DAILY_DISCLAIMER, extra="disclosure_clarified: 2026-12-22\n")) == ["Clarification predates publication"]


def test_duplicate_disclosure_is_reported():
    assert inspect_post(post(DAILY_DISCLAIMER) + f'<span class="signal-disclaimer">{DAILY_DISCLAIMER}</span>')
