"""
generate_hero_image.py - picture for the daily post.

Runs in the gold-generate job BEFORE generate_post.py. HERO_IMAGE_MODE decides:

  local (default)  scripts/signal_cover.py draws a 1200 x 630 link-preview card from
                   this run's own data. No API, no key, no cost, same bytes every time.
                   It is used for link previews only and is not shown in the article.
  ai               paid or third-party artwork first (Gemini, then FLUX on Hugging Face),
                   then the local card. Turn it on only with a billing decision.
  off              no picture; the post uses the branded default preview.

History: until 2026-12-24 the workflow always tried the AI route. All 147 recorded
requests ended with HTTP 429, because Gemini image output has no free quota, and no
Hugging Face key was set. The step reported success anyway, so nobody noticed.
In `ai` mode three failed days in a row now raise a visible workflow warning.

  Gemini    GEMINI_API_KEY, model from GEMINI_IMAGE_MODEL. Default
            gemini-3.1-flash-lite-image: Google names it as the replacement for
            gemini-2.5-flash-image, which ends on 2027-03-15 at the earliest
            (https://ai.google.dev/gemini-api/docs/deprecations, read 2026-12-24).
            Image output is billed.
  FLUX      HUGGINGFACE_API_KEY, black-forest-labs/FLUX.1-schnell (Apache-2.0).

Every outcome is written to data/runs/YYYY-MM-DD/hero_image.json. generate_post.py
reads that file. Exit code is always 0: a missing picture must not stop the post.
"""

from __future__ import annotations

import base64
import json
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from image_metadata import dimensions
from utils import REPO_ROOT, RUNS_DIR, get_logger, ny_today, read_json, redact, run_dir, write_json

LOG = get_logger("hero_image")

HERO_DIR = REPO_ROOT / "assets" / "img" / "signal"
DEFAULT_GEMINI_IMAGE_MODEL = "gemini-3.1-flash-lite-image"
MODES = ("local", "ai", "off")
WARN_AFTER_DAYS = 3
HF_MODEL = "black-forest-labs/FLUX.1-schnell"
# HF's current serverless endpoint (the old api-inference.huggingface.co
# host still aliases here; router is the documented form since 2025).
HF_URL = f"https://router.huggingface.co/hf-inference/models/{HF_MODEL}"
TIMEOUT = 90

_MAGIC = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}


def _ext_for(data: bytes) -> str:
    for magic, ext in _MAGIC.items():
        if data[: len(magic)] == magic:
            return ext
    return ".png"


def _build_prompt() -> str:
    """Abstract-minimal prompt seeded by the day's validated themes."""
    themes = []
    try:
        payload = read_json(run_dir(ny_today(), create=False) / "news_validated.json")
        seen = set()
        for item in payload.get("items", []):
            for t in item.get("tags", []):
                if t and t.lower() not in seen:
                    seen.add(t.lower())
                    themes.append(t)
    except Exception:
        pass
    theme_str = ", ".join(themes[:5]) or "data engineering and artificial intelligence"
    return (
        "Abstract minimal digital artwork, dark near-black background (#050505) with "
        f"luminous teal (#009e9e) accents, geometric circuit-board lines and nodes evoking {theme_str}, "
        "subtle grid, clean negative space, flat vector style, wide 16:9 composition. "
        "No text, no letters, no numbers, no logos, no people, no faces."
    )


def _try_gemini(prompt: str) -> tuple[Optional[bytes], str]:
    """Returns (image_bytes|None, reason). Reason lands in the audit manifest."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        LOG.info("Gemini: no GEMINI_API_KEY - skipping")
        return None, "skipped: GEMINI_API_KEY not set"
    model = os.environ.get("GEMINI_IMAGE_MODEL", "").strip() or DEFAULT_GEMINI_IMAGE_MODEL
    import requests

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        resp = requests.post(
            url,
            headers={"x-goog-api-key": api_key},  # never in the address: errors would repeat it
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
            },
            timeout=TIMEOUT,
        )
        if resp.status_code != 200:
            reason = f"HTTP {resp.status_code}: {redact(resp.text[:300])}"
            LOG.warning("Gemini [%s] %s", model, reason)
            return None, reason
        data = resp.json()
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data") or {}
                if inline.get("data"):
                    LOG.info("Gemini [%s] served the hero image", model)
                    return base64.b64decode(inline["data"]), "ok"
        # Empty / content-policy-blocked / text-only response - all fall through.
        reason = f"no image part in response (finishReason={ (data.get('candidates') or [{}])[0].get('finishReason') })"
        LOG.warning("Gemini [%s] %s", model, reason)
        return None, reason
    except Exception as exc:
        LOG.warning("Gemini [%s] failed: %s", model, redact(exc))
        return None, f"exception: {redact(exc)}"


def _try_flux(prompt: str) -> tuple[Optional[bytes], str]:
    """Returns (image_bytes|None, reason). Reason lands in the audit manifest."""
    token = os.environ.get("HUGGINGFACE_API_KEY", "").strip()
    if not token:
        LOG.info("FLUX: no HUGGINGFACE_API_KEY - skipping")
        return None, "skipped: HUGGINGFACE_API_KEY not set"
    import requests

    try:
        resp = requests.post(
            HF_URL,
            headers={"Authorization": f"Bearer {token}"},
            json={"inputs": prompt},
            timeout=TIMEOUT,
        )
        ctype = resp.headers.get("content-type", "")
        if resp.status_code == 200 and ctype.startswith("image/"):
            LOG.info("FLUX.1-schnell served the hero image")
            return resp.content, "ok"
        reason = f"HTTP {resp.status_code} ({ctype}): {redact(resp.text[:300])}"
        LOG.warning("FLUX %s", reason)
        return None, reason
    except Exception as exc:
        LOG.warning("FLUX failed: %s", redact(exc))
        return None, f"exception: {redact(exc)}"


def _try_local(today: date) -> tuple[Optional[bytes], str, str]:
    """The card drawn from this run's data. Returns (png|None, reason, alt text)."""
    try:
        import signal_cover

        payload = read_json(run_dir(today, create=False) / "news_validated.json")
        items, checked = payload.get("items") or [], int(payload.get("sources_checked") or 0)
        if not items:
            return None, "skipped: no validated items in this run", ""
        return signal_cover.render(REPO_ROOT, today, items, checked), "ok", signal_cover.alt_text(today, items, checked)
    except Exception as exc:
        LOG.warning("Local card failed: %s", redact(exc))
        return None, f"exception: {redact(exc)}", ""


def failed_ai_days(today: date, runs: Path = RUNS_DIR, limit: int = 30) -> int:
    """How many recorded days in a row, before today, had AI attempts and no AI picture."""
    count = 0
    for back in range(1, limit + 1):
        path = runs / (today - timedelta(days=back)).isoformat() / "hero_image.json"
        if not path.exists():
            break
        try:
            tried = [a for a in read_json(path).get("attempts") or [] if a.get("provider") in ("gemini", "huggingface")]
        except Exception:
            break
        if not tried or any(a.get("ok") for a in tried):
            break
        count += 1
    return count


def main() -> int:
    today = ny_today()
    rundir = run_dir(today)
    mode = os.environ.get("HERO_IMAGE_MODE", "").strip().lower() or "local"
    if mode not in MODES:
        LOG.warning("Unknown HERO_IMAGE_MODE %r - using 'local'", mode)
        mode = "local"

    provider, model, image, prompt = None, None, None, None
    alt = f"Preview image for The Daily Tech Signal, {today:%B} {today.day}, {today.year}"
    attempts: list[dict] = []

    if mode == "ai":
        prompt = _build_prompt()
        LOG.info("Prompt: %s", prompt[:140])
        gemini_model = os.environ.get("GEMINI_IMAGE_MODEL", "").strip() or DEFAULT_GEMINI_IMAGE_MODEL
        for name, used, call in (("gemini", gemini_model, _try_gemini), ("huggingface", HF_MODEL, _try_flux)):
            image, reason = call(prompt)
            if image is not None and not dimensions(image):
                image, reason = None, "unsupported image format"
            attempts.append({"provider": name, "model": used, "ok": image is not None, "reason": reason})
            if image is not None:
                provider, model, alt = name, used, "Abstract teal-on-dark circuit artwork for today's Daily Tech Signal"
                break
        else:
            days = failed_ai_days(today) + 1
            if days >= WARN_AFTER_DAYS:
                print(f"::warning title=AI artwork has failed {days} days in a row::"
                      f"{redact(attempts[0]['reason'])[:160]!r} - set HERO_IMAGE_MODE=local or fix the provider.")

    if image is None and mode in ("local", "ai"):
        image, reason, local_alt = _try_local(today)
        attempts.append({"provider": "local", "model": "signal-cover-1", "ok": image is not None, "reason": reason})
        if image is not None:
            provider, model, alt = "local", "signal-cover-1", local_alt
        else:
            print("::warning title=No preview card today::The post uses the branded default preview.")

    manifest: dict = {
        "post_date": today.isoformat(),
        "mode": mode,
        "provider": provider,
        "model": model,
        "attempts": attempts,  # audit: exactly why each step served or did not
        "prompt": prompt,
        "path": None,
        "alt": alt,
    }
    if image is not None:
        HERO_DIR.mkdir(parents=True, exist_ok=True)
        path = HERO_DIR / f"{today.isoformat()}-{'card' if provider == 'local' else 'hero'}{_ext_for(image)}"
        path.write_bytes(image)
        manifest["path"] = f"/assets/img/signal/{path.name}"
        manifest["width"], manifest["height"] = dimensions(image)
        LOG.info("Preview image (%d KB, %s) -> %s", len(image) // 1024, provider, path)
    write_json(rundir / "hero_image.json", manifest)

    # Show the outcome on the run's summary page.
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            lines = ["### Preview image", "", f"Mode: `{mode}`"]
            lines += [f"- {'served' if a['ok'] else 'failed'}: `{a['provider']}` ({a['model']}): {a['reason']}" for a in attempts]
            lines.append(f"\n**File:** `{manifest['path']}`" if manifest["path"] else "\n**No image in this run.** The post uses the branded default preview.")
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except Exception:
            pass

    return 0  # a missing picture never stops the post


if __name__ == "__main__":
    raise SystemExit(main())
