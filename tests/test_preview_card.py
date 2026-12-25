"""The daily link-preview card: local, free, repeatable, and honest about failures."""
import json
import struct
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
pytest.importorskip("PIL")

import generate_hero_image as hero  # noqa: E402
import signal_cover  # noqa: E402
import utils  # noqa: E402

DAY = date(2026, 12, 24)
RUN = ROOT / "data" / "runs" / "2026-12-24" / "news_validated.json"
ITEMS = json.loads(RUN.read_text(encoding="utf-8"))["items"]


def png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """A private copy of the folders the script writes to, with the network switched off."""
    runs = tmp_path / "runs"
    today = runs / DAY.isoformat()
    today.mkdir(parents=True)
    (today / "news_validated.json").write_text(RUN.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(hero, "ny_today", lambda: DAY)
    monkeypatch.setattr(hero, "run_dir", lambda d=DAY, create=True: runs / d.isoformat())
    monkeypatch.setattr(hero, "HERO_DIR", tmp_path / "img")
    monkeypatch.setattr(hero.failed_ai_days, "__defaults__", (runs, 30))
    for name in ("HERO_IMAGE_MODE", "GEMINI_API_KEY", "HUGGINGFACE_API_KEY", "GEMINI_IMAGE_MODEL", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(name, raising=False)
    import requests

    def no_network(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(requests, "post", no_network)
    return tmp_path


def manifest(box):
    return json.loads((box / "runs" / DAY.isoformat() / "hero_image.json").read_text(encoding="utf-8"))


def test_card_is_repeatable_small_and_the_right_size():
    a = signal_cover.render(ROOT, DAY, ITEMS, 48)
    assert a == signal_cover.render(ROOT, DAY, ITEMS, 48)
    assert png_size(a) == (1200, 630) and len(a) < 60_000


def test_every_item_is_counted_once():
    assert sum(c for _, c in signal_cover.topic_counts(ITEMS)) == len(ITEMS)
    assert signal_cover.topic_counts([]) == []


@pytest.mark.parametrize("day", [date(2026, 9, 30), date(2026, 5, 1), date(2027, 11, 28)])
def test_long_and_short_dates_render(day):
    assert png_size(signal_cover.render(ROOT, day, ITEMS[:3], 5)) == (1200, 630)


def test_default_mode_uses_no_network_and_no_key(sandbox):
    assert hero.main() == 0
    m = manifest(sandbox)
    assert (m["mode"], m["provider"], m["width"], m["height"]) == ("local", "local", 1200, 630)
    assert "48 sources checked, 45 items collected" in m["alt"]
    assert (sandbox / "img" / "2026-12-24-card.png").exists()


def test_off_mode_and_unknown_mode(sandbox, monkeypatch):
    monkeypatch.setenv("HERO_IMAGE_MODE", "off")
    assert hero.main() == 0 and manifest(sandbox)["path"] is None
    monkeypatch.setenv("HERO_IMAGE_MODE", "gemini")
    assert hero.main() == 0 and manifest(sandbox)["mode"] == "local"


def test_a_run_without_items_ships_without_a_card(sandbox, capsys):
    (sandbox / "runs" / DAY.isoformat() / "news_validated.json").write_text('{"items": []}')
    assert hero.main() == 0
    assert manifest(sandbox)["path"] is None and "::warning" in capsys.readouterr().out


class Reply:
    def __init__(self, status, text):
        self.status_code, self.text, self.headers, self.content = status, text, {"content-type": "application/json"}, b""


def test_ai_mode_falls_back_and_warns_after_three_days(sandbox, monkeypatch, capsys):
    import requests

    seen = {}
    monkeypatch.setenv("HERO_IMAGE_MODE", "ai")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-value")

    def quota(url, **kw):
        seen.update(url=url, headers=kw.get("headers"), params=kw.get("params"))
        return Reply(429, "quota exceeded for key unit-test-key-value")

    monkeypatch.setattr(requests, "post", quota)
    for back in ("2026-12-23", "2026-12-22"):
        d = sandbox / "runs" / back
        d.mkdir()
        (d / "hero_image.json").write_text(json.dumps({"attempts": [{"provider": "gemini", "ok": False}]}))
    assert hero.main() == 0
    m = manifest(sandbox)
    assert m["provider"] == "local" and [a["ok"] for a in m["attempts"]] == [False, False, True]
    assert "failed 3 days in a row" in capsys.readouterr().out
    assert "unit-test-key-value" not in seen["url"] and not seen["params"]
    assert seen["headers"]["x-goog-api-key"] == "unit-test-key-value"
    assert "unit-test-key-value" not in json.dumps(m)


def test_errors_never_store_a_key(sandbox, monkeypatch):
    import requests

    monkeypatch.setenv("HERO_IMAGE_MODE", "ai")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-value")

    def broken(url, **kw):
        raise requests.ConnectionError("Max retries exceeded with url: /v1beta/x?key=unit-test-key-value")

    monkeypatch.setattr(requests, "post", broken)
    hero.main()
    assert "unit-test-key-value" not in json.dumps(manifest(sandbox))
    assert "[redacted]" in manifest(sandbox)["attempts"][0]["reason"]


def test_redact_known_shapes(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "abcdefgh12345678")
    text = utils.redact("a abcdefgh12345678 b https://x/y?key=zzz&alt=json AIza" + "B" * 30)
    assert "abcdefgh12345678" not in text and "zzz" not in text and "AIza" not in text and "alt=json" in text


def test_text_provider_sends_the_key_in_a_header(monkeypatch):
    import summarize_with_ai as ai

    got = {}
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-value")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    def post(url, headers, payload):
        got.update(url=url, headers=headers)
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    monkeypatch.setattr(ai, "_post_json", post)
    p = ai.GeminiProvider()
    assert p._raw_complete("s", "p") == "ok" and p.model == "gemini-3.5-flash-lite"
    assert "key=" not in got["url"] and got["headers"]["x-goog-api-key"] == "unit-test-key-value"


def test_template_credits_only_ai_artwork():
    from jinja2 import Environment, FileSystemLoader

    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")), trim_blocks=True, lstrip_blocks=True)
    base = dict(path="/assets/img/signal/x.png", alt="a", width=1200, height=630)
    ctx = dict(title="t", date_fm="2026-12-24", author="a", categories=["AI"], tags=["AI"], description="d", edition="standard",
               opening_summary="s", news_items=[], impact="", events={}, history=None, takeaway="t", disclaimer="d", is_short=False)
    local = env.get_template("daily_signal.md.j2").render(hero_image={**base, "provider": "local"}, **ctx)
    paid = env.get_template("daily_signal.md.j2").render(hero_image={**base, "provider": "gemini"}, **ctx)
    assert "image_credit" not in local and "image_credit" in paid
    front = yaml.safe_load(local.split("---")[1])
    assert front["image"]["width"] == 1200


def test_workflow_uses_the_free_route():
    text = (ROOT / ".github" / "workflows" / "daily-tech-signal.yml").read_text(encoding="utf-8")
    step = text[text.index("- name: Draw the link-preview card"):text.index("- name: Generate Jekyll Markdown Post")]
    assert "HERO_IMAGE_MODE: local" in step and "API_KEY" not in step and "secrets." not in step
    yaml.safe_load(text)
