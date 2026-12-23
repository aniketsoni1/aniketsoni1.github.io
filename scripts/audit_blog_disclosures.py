"""Read-only release check, including posts generated after a release branch began.

Run after locally integrating new main commits and before publishing. This does
not invoke generation, network services, the scheduler or any credential store.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path
import re

import yaml

from disclosures import DAILY_DISCLAIMER, WEEKLY_DISCLAIMER

ROOT = Path(__file__).resolve().parents[1]


def inspect_post(text: str) -> list[str]:
    fm = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not fm:
        return ["Missing front matter"]
    metadata = yaml.safe_load(fm[1]) or {}
    errors = []
    clarified = metadata.get("disclosure_clarified")
    if clarified:
        try:
            c = date.fromisoformat(str(clarified)[:10])
            published = date.fromisoformat(str(metadata["date"])[:10])
            if c < published:
                errors.append("Clarification predates publication")
        except (ValueError, KeyError):
            errors.append("Invalid clarification or publication date")
    if metadata.get("edition") == "meta":
        return errors
    expected = WEEKLY_DISCLAIMER if metadata.get("edition") == "perspective" else DAILY_DISCLAIMER
    owned = re.findall(r'<span class="signal-disclaimer">(.*?)</span>', text[fm.end():], re.S)
    if owned != [expected]:
        errors.append("Missing, duplicate or stale publishing disclosure")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posts", type=Path, default=ROOT / "_posts")
    args = parser.parse_args()
    paths = sorted(args.posts.glob("*.md"))
    if not paths:
        parser.error("No posts found")
    bad = [(p.name, inspect_post(p.read_text(encoding="utf-8"))) for p in paths]
    bad = [(p, errors) for p, errors in bad if errors]
    for filename, errors in bad:
        print(filename + ": " + "; ".join(errors))
    print(f"Checked {len(paths)} posts; {len(bad)} require correction.")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
