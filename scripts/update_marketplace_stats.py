#!/usr/bin/env python3
"""Refresh _data/marketplace.json from the Visual Studio Marketplace.

The data file is both the list of verified extensions (their ids, in display
order) and the last good set of figures. This script asks the Marketplace's
public Gallery API for those ids only, validates the answer and rewrites the
file only when every extension came back complete and something changed.

Safeguards
  - Standard library only; no credentials (the Gallery API is public).
  - One POST request for all extensions; 20 s timeout; two retries with
    backoff on network errors, HTTP 429 and HTTP 5xx.
  - All or nothing: a missing extension, a wrong publisher, an unpublished
    extension or a missing or invalid install figure leaves the file untouched.
  - Decreases: install figures are normally cumulative, but the Marketplace can
    correct them downwards, so counts are never forced to rise.
      * A small decrease (at most max(2, 10%) per extension) in a complete,
        valid response is accepted and reported as a warning.
      * A larger decrease is a suspicious observation. The script asks the
        Marketplace once more (independent retry, live runs only). If the
        retry does not show the same drop, nothing changes. If it does, the
        observation is recorded in the data file under "pending_review" and
        the site keeps showing the last accepted figures.
      * On a later run at least CONFIRM_HOURS after the first observation, a
        drop that is still there is accepted as a sustained genuine decrease
        (warning); if the figures have recovered, the pending record is
        cleared.
      * A drop to zero is never accepted automatically (it is held until a
        manual run with --allow-decrease after checking the Marketplace).
  - The file is rewritten only when a figure, version or date changed, so a
    scheduled run with nothing new produces no commit.
  - Deterministic output: extensions keep the order of the existing file,
    keys are written in a fixed order, UTF-8, trailing newline, atomic replace.

Metric: the Marketplace statistic "install" - the figure the Marketplace item
page shows as "installs". It counts installations, not unique or active users.
The API's "downloadCount" is a different figure and is not used.

Exit codes: 0 updated or unchanged; 2 request or response failure (file kept);
3 suspect decrease (file kept); 4 data-file problem.
In GitHub Actions (GITHUB_ACTIONS=true) or with --ci, problems are reported as
workflow warnings and the script exits 0, so an optional statistics refresh can
never fail the daily article publication; the data file is still left untouched.

Usage:
  python3 scripts/update_marketplace_stats.py [--data _data/marketplace.json]
          [--dry-run] [--response-file saved_response.json] [--allow-decrease]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API_URL = "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
ITEM_URL = "https://marketplace.visualstudio.com/items?itemName={id}"
ICON_ASSET = "Microsoft.VisualStudio.Services.Icons.Default"
# 0x1 versions | 0x80 asset URIs | 0x100 statistics | 0x200 latest version only
FLAGS = 0x1 | 0x80 | 0x100 | 0x200
TIMEOUT_S = 20
RETRIES = 2
USER_AGENT = "aniketsoni.com-marketplace-stats/1.2 (+https://aniketsoni.com/profile/)"
# A decrease is accepted (with a warning) when it is at most this large; larger
# drops and drops to zero are held as suspect.
DECREASE_ABS = 2
DECREASE_REL = 0.10
CONFIRM_HOURS = 6     # a suspicious drop must still be there on a run at least this much later
RETRY_WAIT_S = 20     # pause before the independent retry of a suspicious response
# Only these fields decide whether the file changes.
TRACKED = ("name", "installs", "version", "published", "updated", "icon", "status")


class UpdateError(Exception):
    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def log(msg: str) -> None:
    print(f"[marketplace] {msg}", flush=True)


CI = False  # set by main(): GitHub Actions annotations instead of failing


def annotate(level: str, msg: str) -> None:
    """A GitHub Actions annotation (warning/notice) when running in CI; a plain log line otherwise."""
    if CI:
        clean = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::{level} title=Marketplace statistics::{clean}", flush=True)
    else:
        log(f"{level}: {msg}")


def plausible_decrease(before: int, after: int) -> bool:
    """True for a small downward correction; False for a drop that looks like a bad response."""
    if after <= 0 < before:
        return False
    return before - after <= max(DECREASE_ABS, int(before * DECREASE_REL))


def build_query(ids: list[str]) -> bytes:
    criteria = [{"filterType": 8, "value": "Microsoft.VisualStudio.Code"}]
    criteria += [{"filterType": 7, "value": i} for i in ids]
    body = {"filters": [{"criteria": criteria, "pageNumber": 1, "pageSize": max(10, len(ids)), "sortBy": 0, "sortOrder": 0}],
            "assetTypes": [], "flags": FLAGS}
    return json.dumps(body).encode("utf-8")


def fetch(ids: list[str]) -> dict:
    """POST the query with a timeout and limited retries; return the parsed JSON."""
    data = build_query(ids)
    last = None
    for attempt in range(RETRIES + 1):
        if attempt:
            time.sleep(min(30, 5 * 2 ** (attempt - 1)))
        req = urllib.request.Request(API_URL, data=data, method="POST", headers={
            "Content-Type": "application/json",
            "Accept": "application/json;api-version=3.0-preview.1",
            "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code != 429 and e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"network error: {e}"
        except json.JSONDecodeError as e:
            last = f"response was not JSON: {e}"
            break
        log(f"attempt {attempt + 1} failed ({last})")
    raise UpdateError(f"Marketplace request failed: {last}")


def day(ts: str | None) -> str | None:
    return ts[:10] if isinstance(ts, str) and len(ts) >= 10 else None


def parse(response: dict, expected: list[dict]) -> list[dict]:
    """Validate the response against the expected records; return fresh records."""
    try:
        found = response["results"][0]["extensions"]
        assert isinstance(found, list)
    except Exception:
        raise UpdateError("unexpected response shape (no results[0].extensions)")
    by_id = {}
    for e in found:
        try:
            key = f"{e['publisher']['publisherName']}.{e['extensionName']}".lower()
        except Exception:
            raise UpdateError("an extension in the response has no publisher or name")
        if key in by_id:
            raise UpdateError(f"duplicate extension in response: {key}")
        by_id[key] = e
    out = []
    for rec in expected:
        rid = rec["id"]
        e = by_id.get(rid.lower())
        if e is None:
            raise UpdateError(f"{rid}: missing from the response (unavailable, renamed or unpublished?)")
        pub, name = rid.split(".", 1)
        if e["publisher"]["publisherName"] != pub or e["extensionName"].lower() != name.lower():
            raise UpdateError(f"{rid}: publisher or name does not match the response")
        if "public" not in str(e.get("flags", "")).lower():
            raise UpdateError(f"{rid}: not flagged public (flags: {e.get('flags')})")
        stats = {s.get("statisticName"): s.get("value") for s in e.get("statistics") or []}
        installs = stats.get("install")
        if isinstance(installs, float) and installs.is_integer():
            installs = int(installs)
        if not isinstance(installs, int) or isinstance(installs, bool) or installs < 0:
            raise UpdateError(f"{rid}: no valid 'install' statistic ({installs!r})")
        versions = e.get("versions") or []
        version = versions[0].get("version") if versions else None
        if not version:
            raise UpdateError(f"{rid}: no version in the response")
        asset = versions[0].get("assetUri")
        out.append({
            "id": rid,
            "name": e.get("displayName") or rec.get("name") or rid,
            "installs": installs,
            "version": version,
            "published": day(e.get("publishedDate")),
            "updated": day(e.get("lastUpdated")),
            "url": ITEM_URL.format(id=rid),
            "icon": f"{asset}/{ICON_ASSET}" if asset else rec.get("icon"),
            "status": "public",
        })
    return out


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert isinstance(data.get("extensions"), list) and data["extensions"]
        ids = [r["id"] for r in data["extensions"]]
        assert all(isinstance(i, str) and "." in i for i in ids) and len(set(i.lower() for i in ids)) == len(ids)
        return data
    except (OSError, ValueError, AssertionError, KeyError, TypeError) as e:
        raise UpdateError(f"cannot read a valid extension list from {path}: {e}", code=4)


def render(data: dict, records: list[dict], now: datetime, pending: dict | None = None) -> dict:
    """The full file, keys in a fixed order (pending_review last, only when present)."""
    out = {
        "_comment": data.get("_comment", "Generated by scripts/update_marketplace_stats.py. Edit only the extension ids."),
        "source": "Visual Studio Marketplace",
        "source_url": data.get("source_url"),
        "api": API_URL,
        "metric": "install",
        "metric_label": "installs",
        "metric_note": "Marketplace installation counts, not unique or active users.",
        "as_of": now.strftime("%Y-%m-%d"),
        "retrieved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_installs": sum(r["installs"] for r in records),
        "extensions": records,
    }
    if pending:
        out["pending_review"] = pending
    return out


def suspicious(expected: list[dict], fresh: list[dict]) -> dict:
    """{id: new installs} for every extension whose drop is too large to accept at once."""
    out = {}
    for old, new in zip(expected, fresh):
        before = old.get("installs")
        if isinstance(before, int) and new["installs"] < before and not plausible_decrease(before, new["installs"]):
            out[new["id"]] = new["installs"]
    return out


def write(path: str, out: dict) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".marketplace-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def stamp(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def keep_snapshot(data: dict, records: list[dict], pending: dict | None) -> dict:
    """The file with the displayed snapshot (figures and dates) unchanged; only the pending record differs."""
    out = render(data, records, datetime.now(timezone.utc), pending=pending)
    out["as_of"], out["retrieved_at"] = data.get("as_of", out["as_of"]), data.get("retrieved_at", out["retrieved_at"])
    return out


def update(path: str, response: dict | None = None, allow_decrease: bool = False, dry_run: bool = False,
           now: datetime | None = None, confirm_fetch=None) -> str:
    """Returns 'updated', 'unchanged', 'pending' or 'dry-run'; raises UpdateError otherwise.
    confirm_fetch: callable returning a second response for the independent retry of a suspicious drop
    (live runs use a fresh fetch after RETRY_WAIT_S; offline runs with a saved response skip the retry)."""
    data = load(path)
    expected = data["extensions"]
    now = now or datetime.now(timezone.utc)
    ids = [r["id"] for r in expected]
    if response is None:
        response = fetch(ids)
        if confirm_fetch is None:
            confirm_fetch = lambda: (time.sleep(RETRY_WAIT_S), fetch(ids))[1]
    fresh = parse(response, expected)
    pending = data.get("pending_review")
    sus = {} if allow_decrease else suspicious(expected, fresh)
    zero = sorted(i for i, v in sus.items() if v == 0)
    if zero:
        raise UpdateError(f"{', '.join(zero)}: installs fell to zero - never accepted automatically; kept the last good figures "
                          "(check the Marketplace and rerun with --allow-decrease if it is genuine)", code=3)
    confirmed = False
    if sus:
        same_as_pending = bool(pending) and set(pending.get("installs", {})) == set(sus)
        if not same_as_pending and confirm_fetch is not None:
            again = suspicious(expected, parse(confirm_fetch(), expected))
            if set(again) != set(sus):
                annotate("warning", "a large decrease was not repeated by an immediate retry - treated as a transient error; "
                                    "kept the last good figures (" + ", ".join(f"{k} {v}" for k, v in sorted(sus.items())) + ")")
                return "unchanged"
        first = pending.get("first_observed") if same_as_pending else None
        age_h = (now - datetime.strptime(first, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600 if first else 0
        if first and age_h >= CONFIRM_HOURS:
            confirmed = True
            annotate("warning", f"large decrease confirmed {age_h:.0f} h after it was first seen ({first}) - accepted: "
                                + ", ".join(f"{k} {v}" for k, v in sorted(sus.items())))
        else:
            record = {"first_observed": first or stamp(now), "last_observed": stamp(now), "installs": dict(sorted(sus.items())),
                      "reason": "decrease larger than max(2, 10%); the site keeps the last accepted figures until a run at least "
                                f"{CONFIRM_HOURS} h later still shows it"}
            annotate("warning", "large decrease held for confirmation (site keeps the last accepted figures): "
                                + ", ".join(f"{r['id']} {r['installs']} -> {sus[r['id']]}" for r in expected if r["id"] in sus))
            if same_as_pending and pending.get("installs") == record["installs"]:
                log("pending decrease unchanged - file left as is")
                return "pending"
            if dry_run:
                return "dry-run"
            write(path, keep_snapshot(data, expected, record))
            log(f"recorded a pending decrease in {path}; displayed figures unchanged")
            return "pending"
    if not confirmed:
        for old, new in zip(expected, fresh):
            before = old.get("installs")
            if isinstance(before, int) and new["installs"] < before:
                annotate("warning", f"{new['id']}: installs decreased from {before} to {new['installs']} (accepted as a Marketplace correction)")
    had_pending = "pending_review" in data
    changed = [n["id"] for o, n in zip(expected, fresh) if any(o.get(k) != n.get(k) for k in TRACKED)]
    if not changed and not had_pending:
        log("no change - file left as is")
        return "unchanged"
    if dry_run:
        print(json.dumps(render(data, fresh, now) if changed else keep_snapshot(data, expected, None), indent=2, ensure_ascii=False))
        return "dry-run"
    if not changed:  # figures recovered: clear the pending record, keep the displayed snapshot and its dates
        write(path, keep_snapshot(data, expected, None))
        log(f"figures back to the accepted level - cleared the pending decrease record in {path}")
        return "updated"
    out = render(data, fresh, now)
    for o, n in zip(expected, fresh):
        if o.get("installs") != n["installs"]:
            log(f"{n['id']}: installs {o.get('installs')} -> {n['installs']}")
    log(f"total installs {out['total_installs']} across {len(fresh)} extensions")
    write(path, out)
    log(f"updated {path} ({', '.join(changed)})")
    annotate("notice", f"figures updated: total {out['total_installs']} installs across {len(fresh)} extensions")
    return "updated"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--data", default=os.path.join(root, "_data", "marketplace.json"))
    ap.add_argument("--dry-run", action="store_true", help="print the new file instead of writing it")
    ap.add_argument("--response-file", help="use a saved API response instead of calling the Marketplace")
    ap.add_argument("--allow-decrease", action="store_true", help="accept a large decrease (check the Marketplace by hand first)")
    ap.add_argument("--ci", action="store_true", help="report problems as workflow warnings and exit 0 (automatic in GitHub Actions)")
    ap.add_argument("--now", help=argparse.SUPPRESS)  # fixed timestamp for reproducible snapshots and tests
    a = ap.parse_args(argv)
    global CI
    CI = a.ci or os.environ.get("GITHUB_ACTIONS") == "true"
    try:
        response = None
        if a.response_file:
            with open(a.response_file, encoding="utf-8") as f:
                response = json.load(f)
        now = datetime.strptime(a.now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if a.now else None
        update(a.data, response, allow_decrease=a.allow_decrease, dry_run=a.dry_run, now=now)
        return 0
    except UpdateError as e:
        log(f"not updated: {e}")
        if CI:
            annotate("warning", f"not updated, last good figures kept: {e}")
            return 0
        return e.code
    except (OSError, ValueError) as e:
        log(f"not updated: {e}")
        if CI:
            annotate("warning", f"not updated, last good figures kept: {e}")
            return 0
        return 2


if __name__ == "__main__":
    sys.exit(main())
