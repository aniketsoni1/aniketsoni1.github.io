#!/usr/bin/env python3
"""Browser checks for the built site. Real layout, CSS and JavaScript; nothing is sent anywhere.

  python3 -m pip install playwright && python3 -m playwright install chromium webkit firefox
  npm install --prefix /tmp/axe axe-core                                  # optional, for the accessibility rules
  python3 tests/browser/site_check.py --site _site --out /tmp/site-check --axe /tmp/axe/node_modules/axe-core/axe.min.js
  python3 tests/browser/site_check.py --site _site --out /tmp/site-check-safari --browser webkit

Writes report.json, report.md and screenshots to --out. Exit code 1 when a check fails.
The site is served from 127.0.0.1. All requests to other hosts are blocked, so analytics never sees a test.

Not covered here: VoiceOver, real phones, Safari itself (WebKit is close, not identical), printing on paper.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import sys
import threading
import time

WIDTHS = [1440, 1280, 1024, 768, 390, 375]
HEIGHT = {1440: 900, 1280: 800, 1024: 768, 768: 1024, 390: 844, 375: 812, 320: 640}

OVERFLOW = """() => {
  const w = document.documentElement.clientWidth, bad = [];
  if (document.documentElement.scrollWidth <= w + 1) return [];
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (r.width && r.right > w + 1) {
      let p = e.parentElement, inside = false;
      while (p && p !== document.body) { const o = getComputedStyle(p).overflowX; if (o !== 'visible') { inside = true; break; } p = p.parentElement; }
      if (!inside) bad.push(e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + String(e.className).slice(0, 40) + ' to ' + Math.round(r.right));
    }
  }
  return bad.length ? bad.slice(0, 5) : ['page is ' + document.documentElement.scrollWidth + ' px wide'];
}"""

IMAGES = """async () => {
  const all = [...document.images];
  all.forEach(i => { i.loading = 'eager'; });
  await Promise.all(all.map(i => i.complete ? 1 : new Promise(r => { i.onload = i.onerror = r; setTimeout(r, 4000); })));
  return all.filter(i => !i.naturalWidth && i.src.startsWith(location.origin)).map(i => i.src).slice(0, 5);
}"""

FOCUS = """() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const s = getComputedStyle(e), r = e.getBoundingClientRect();
  const line = c => c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0;
  const ring = line(s) || line(getComputedStyle(e, '::after')) || s.boxShadow !== 'none' ||
    [...document.querySelectorAll('label[for="' + CSS.escape(e.id || '-') + '"]')].some(l => getComputedStyle(l).outlineStyle !== 'none');
  return { name: (e.tagName.toLowerCase() + ' ' + (e.getAttribute('aria-label') || e.textContent || e.name || '').trim().replace(/\\s+/g, ' ')).slice(0, 60),
    ring, seen: r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight };
}"""

HIDDEN_TEXT = """() => {
  const out = [];
  for (const e of document.querySelectorAll('main h1, main h2, main h3, main p, section h2, section h3, section p, section li')) {
    if (!e.textContent.trim() || !e.getClientRects().length) continue;
    let o = 1, p = e; while (p) { o *= parseFloat(getComputedStyle(p).opacity); p = p.parentElement; }
    if (o < 0.05) out.push(e.textContent.trim().slice(0, 50));
  }
  return out.slice(0, 5);
}"""

META = """() => {
  const g = s => document.querySelector(s), c = (s, a) => (g(s) || { getAttribute() { return null; } }).getAttribute(a);
  const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => { try { JSON.parse(s.textContent); return true; } catch (e) { return false; } });
  return { title: document.title, h1: document.querySelectorAll('h1').length, lang: document.documentElement.lang, description: c('meta[name=description]', 'content'),
    canonical: c('link[rel=canonical]', 'href'), image: c('meta[property="og:image"]', 'content'), card: c('meta[name="twitter:card"]', 'content'), ld };
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_error(self, code, message=None, explain=None):
        page = os.path.join(self.directory, "404.html")
        if code != 404 or not os.path.exists(page):
            return super().send_error(code, message, explain)
        body = open(page, "rb").read()
        self.send_response(404)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Check:
    def __init__(self, page, base, args):
        self.page, self.base, self.a, self.results, self.errors = page, base, args, [], []
        page.set_default_timeout(20000)
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load" not in m.text else None)
        page.on("requestfailed", lambda r: self.errors.append("failed: " + r.url) if r.url.startswith(base) and "ABORTED" not in str(r.failure) else None)
        page.on("response", lambda r: self.errors.append(f"{r.status}: {r.url}") if r.url.startswith(base) and r.status >= 400 and "/missing-page" not in r.url else None)

    def add(self, name, where, problems, note=""):
        self.results.append({"check": name, "where": where, "ok": not problems, "problems": problems if isinstance(problems, list) else [str(problems)] if problems else [], "note": note})
        if problems:
            print("  FAIL", name, where, str(problems)[:200])

    def open(self, path, width=1280, dark=False, reduced=True, theme=None):
        p = self.page
        p.set_viewport_size({"width": width, "height": HEIGHT.get(width, 800)})
        p.emulate_media(color_scheme="dark" if dark else "light", reduced_motion="reduce" if reduced else "no-preference", media="screen")
        p.goto("about:blank")                                # a new #section alone would not load the page again
        self.errors.clear()
        p.goto(self.base + path, wait_until="load")
        if theme:                                           # the site keeps the chosen theme in localStorage
            p.evaluate("t => localStorage.setItem('theme', t)", theme)
            p.reload(wait_until="load")
        p.wait_for_timeout(350)

    def shot(self, name, full=False):
        if self.a.shots:
            self.page.screenshot(path=os.path.join(self.a.out, name + ".jpg"), type="jpeg", quality=80, full_page=full)

    # ---------------------------------------------------------------- checks
    def layout(self, pages):
        for path in pages:
            for theme in ("light", "dark"):
                for w in WIDTHS + [320]:
                    self.open(path, w, theme=theme)
                    where = f"{path} {w} {theme}"
                    self.add("no sideways scrolling" if w != 320 else "reflow at 320 px (400% zoom)", where, self.page.evaluate(OVERFLOW))
                    self.add("no script or loading errors", where, list(self.errors))
                    if w in (1280, 390):
                        self.add("images load", where, self.page.evaluate(IMAGES))
                    if w != 320:
                        self.shot(f"{re.sub('[^a-z0-9]+', '-', path.lower()).strip('-') or 'home'}-{w}-{theme}")

    def keyboard(self, pages, limit=400):
        for path in pages:
            self.open(path)
            self.page.keyboard.press("Tab")
            seen, noring, unseen, last = [], [], [], None
            for _ in range(limit):
                f = self.page.evaluate(FOCUS)
                if f is None:
                    break
                seen.append(f["name"])
                if not f["ring"]:
                    noring.append(f["name"])
                if not f["seen"]:
                    unseen.append(f["name"])
                self.page.keyboard.press("Tab")
            trapped = len(seen) >= 12 and len(set(seen[-12:])) <= 2
            self.add("focus is visible", path, sorted(set(noring))[:6], f"{len(seen)} stops")
            self.add("focused element is on screen", path, sorted(set(unseen))[:6])
            self.add("no keyboard trap", path, ["focus stays on " + seen[-1]] if trapped else [])

    def motion(self, pages):
        for path in pages:
            self.open(path, reduced=True)
            self.page.wait_for_timeout(600)
            run = self.page.evaluate("() => document.getAnimations().filter(a => a.playState === 'running' && a.effect.getComputedTiming().duration > 50).map(a => (a.animationName || a.transitionProperty) + ' on ' + (a.effect.target ? a.effect.target.className : '')).slice(0, 5)")
            self.add("reduced motion is respected", path, run)

    def no_script(self, pages, opener):
        for path in pages:
            self.open(path)
            full = len(self.page.evaluate("() => document.body.innerText"))
            page, close = opener()
            page.goto(self.base + path, wait_until="load")
            plain = len(page.locator("body").inner_text())
            hidden = page.evaluate(HIDDEN_TEXT) if self.a.connect else []
            self.add("content without JavaScript", path, ([f"{plain} of {full} characters"] if plain < 0.9 * full else []) + hidden, f"{plain} of {full} characters")
            close()

    def print_view(self, pages):
        for path in pages:
            self.open(path)
            self.page.emulate_media(media="print")
            self.page.wait_for_timeout(200)
            nav = self.page.evaluate("() => [...document.querySelectorAll('nav, #theme-toggle, #cursor')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.closest('main')).map(e => e.id || e.className).slice(0, 4)")
            self.add("print hides navigation", path, nav)
            self.add("print shows the text", path, self.page.evaluate(HIDDEN_TEXT))
            self.page.emulate_media(media="screen")

    def axe(self, pages):
        if not self.a.axe:
            print("  axe-core not given; accessibility rules skipped")
            return
        source = open(self.a.axe, encoding="utf-8").read()
        for path in pages:
            for w, theme in ((1280, "light"), (1280, "dark"), (390, "light")):
                self.open(path, w, theme=theme)
                # Sections outside the window are skipped by the browser (content-visibility). Draw them all, so that sizes and distances are real.
                self.page.add_style_tag(content="* { content-visibility: visible !important; }")
                self.page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                self.page.wait_for_timeout(200)
                self.page.evaluate(source + ";0")
                r = self.page.evaluate("async () => { const r = await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] }); return r.violations.map(v => v.id + ' (' + v.impact + ') x' + v.nodes.length + ': ' + v.nodes.slice(0, 2).map(n => n.target.join(' ') + ' ' + (n.any[0] ? n.any[0].message : '')).join(' | ').slice(0, 260)); }")
                self.add("WCAG 2.2 AA rules (axe)", f"{path} {w} {theme}", r)

    def metadata(self, pages):
        for path in pages:
            self.open(path)
            m, bad = self.page.evaluate(META), []
            if m["h1"] != 1: bad.append(f"{m['h1']} h1 headings")
            if not m["lang"]: bad.append("no language")
            if not m["title"] or len(m["title"]) > 80: bad.append(f"title has {len(m['title'])} characters")
            if not m["description"]: bad.append("no description")
            if not (m["canonical"] or "").endswith(path.split("#")[0]): bad.append(f"canonical is {m['canonical']}")
            if m["image"] and "aniketsoni.com" in m["image"] and not os.path.exists(os.path.join(self.a.site, re.sub(r"^https?://[^/]+/|\?.*$", "", m["image"]))): bad.append("preview image is missing")
            if not all(m["ld"]): bad.append("structured data does not parse")
            self.add("metadata", path, bad)

    def functions(self):
        p = self.page
        self.open("/", theme="light")
        self.add("theme button exists", "/", [] if p.locator("#theme-toggle").count() else ["no button"])
        self.open("/profile/#map")
        p.locator(".pm-mapwrap").scroll_into_view_if_needed()
        p.locator(".pm-canvas .pm-mk").first.wait_for(state="attached")
        m = p.evaluate("""() => ({ legend: (document.querySelector('.pm-legend') || {}).textContent || '', inPerson: document.querySelectorAll('.pm-canvas .pm-s-in').length,
          remote: document.querySelectorAll('.pm-canvas .pm-s-rm').length, place: document.querySelectorAll('.pm-canvas .pm-s-lo').length,
          shape: [...document.querySelectorAll('.pm-canvas .pm-s-lo')].every(e => e.tagName === 'rect'), rows: document.querySelectorAll('.pm-table tbody tr').length })""")
        self.add("map keeps circle, ring and square", "/profile/#map", [k for k in ("In person", "Remote", "Geographic association only") if k not in m["legend"]] +
                 ([] if m["inPerson"] and m["remote"] and m["place"] and m["shape"] else [json.dumps(m)]), f"{m['inPerson']} in person, {m['remote']} remote, {m['place']} place only, {m['rows']} table rows")
        p.locator("#pm-country").select_option(index=1)
        p.wait_for_timeout(300)
        self.add("map opens a country panel", "/profile/#map", [] if p.locator("#pm-country-panel").is_visible() else ["panel stays closed"])
        p.keyboard.press("Escape")
        p.wait_for_timeout(200)
        self.add("Escape closes the panel", "/profile/#map", ["panel stays open"] if p.locator("#pm-country-panel").is_visible() else [])
        self.open("/profile/#timeline")
        count = "() => [...document.querySelectorAll('#timeline li, #timeline article')].filter(e => e.getClientRects().length).length"
        p.get_by_role("button", name="Expand all").first.click()
        before = p.evaluate(count)
        p.locator("#timeline").get_by_role("button", name="Career").first.click()
        p.wait_for_timeout(300)
        after = p.evaluate(count)
        self.add("timeline filter works", "/profile/#timeline", [] if 0 < after < before else [f"{before} entries before, {after} after"], f"{before} entries, {after} in Career")
        self.open("/blog/")
        box = p.locator("input[type=search]").first
        if box.count():
            box.fill("databricks")
            p.wait_for_timeout(1500)
            text = p.evaluate("() => { const s = document.querySelector('[role=status], [aria-live]'); return s ? s.textContent.trim() : ''; }")
            self.add("archive search answers", "/blog/", [] if re.search(r"\d", text) else [text or "no result text"], text)
        self.open("/missing-page/")
        self.add("404 page helps", "/missing-page/", [] if p.locator("a[href='/']").count() else ["no link home"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default="_site"); ap.add_argument("--out", default="browser-report"); ap.add_argument("--axe", help="path to axe.min.js")
    ap.add_argument("--browser", default="chromium", choices=["chromium", "firefox", "webkit"]); ap.add_argument("--no-shots", dest="shots", action="store_false")
    ap.add_argument("--only", help="comma list: layout,keyboard,motion,noscript,print,axe,meta,functions"); ap.add_argument("--pages", help="comma list of paths")
    ap.add_argument("--connect", help="address of a running Chromium-based browser instead of a Playwright one")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    a.site = os.path.abspath(a.site)
    os.makedirs(a.out, exist_ok=True)
    posts = sorted(os.path.relpath(d, a.site) for d, _, f in os.walk(os.path.join(a.site, "blog")) if "index.html" in f and re.search(r"/\d{4}/", d))
    latest = [next((f"/{x}/" for x in reversed(posts) if k in x), None) for k in ("daily-tech-signal", "signal-perspective")]
    pages = a.pages.split(",") if a.pages else ["/", "/profile/", "/profile/#all", "/extensions/", "/extensions/pipeline-failure-agent/", "/blog/", *filter(None, latest)]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=a.site))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, want, t0 = f"http://127.0.0.1:{srv.server_port}", set((a.only or "layout,keyboard,motion,noscript,print,axe,meta,functions").split(",")), time.time()
    with sync_playwright() as pw:
        kind = getattr(pw, a.browser)
        browser = kind.connect_over_cdp(a.connect) if a.connect else kind.launch()
        ctx = browser.contexts[0] if a.connect else browser.new_context()
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith((base, "data:", "blob:")) else r.abort())
        page = ctx.pages[0] if a.connect else ctx.new_page()

        def without_script():
            if a.connect:
                s = ctx.new_cdp_session(page)
                s.send("Emulation.setScriptExecutionDisabled", {"value": True})
                return page, lambda: s.send("Emulation.setScriptExecutionDisabled", {"value": False})
            c = browser.new_context(java_script_enabled=False)
            return c.new_page(), c.close

        c = Check(page, base, a)
        for name, run in (("layout", lambda: c.layout(pages)), ("keyboard", lambda: c.keyboard(pages)), ("motion", lambda: c.motion(pages)), ("noscript", lambda: c.no_script(pages, without_script)),
                          ("print", lambda: c.print_view(pages)), ("axe", lambda: c.axe(pages)), ("meta", lambda: c.metadata(pages)), ("functions", c.functions)):
            if name in want:
                print(name, flush=True)
                run()
        about = {"browser": a.browser, "version": browser.version, "system": sys.platform, "pages": pages, "seconds": round(time.time() - t0)}
        if not a.connect:
            browser.close()
    bad = [r for r in c.results if not r["ok"]]
    json.dump({"about": about, "results": c.results}, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(f"# Browser checks\n\n{about['browser']} {about['version']} on {about['system']}, {len(c.results)} checks, {len(bad)} failed\n\n| Check | Where | Result |\n|---|---|---|\n")
        for r in c.results:
            f.write(f"| {r['check']} | {r['where']} | {'ok ' + r['note'] if r['ok'] else '**' + '; '.join(r['problems']).replace('|', '/')[:400] + '**'} |\n")
    print(f"{len(c.results)} checks, {len(bad)} failed. Report: {os.path.join(a.out, 'report.md')}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
