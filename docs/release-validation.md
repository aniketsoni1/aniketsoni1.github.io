# Local release checks

After incorporating any newer daily publishing commits, run:

```sh
python scripts/audit_blog_disclosures.py
python scripts/update_asset_versions.py --check
PROFILE_SITE=/absolute/path/to/production-build python -m pytest -q
```

The disclosure audit is read-only. It detects old or duplicate disclosures in
new daily and weekly posts and rejects a clarification dated before publication.
Correct only publishing-process language, retain the article's original date,
and use the actual correction date if a dated clarification is needed. New
articles using the current generator need no historical clarification field.
Never run the production workflow as a release test.

Optional generated artwork carries its actual image dimensions and alternative
text in the `image` front-matter map. A missing or unsupported image header uses
the branded preview and does not block publication. New manually supplied images
should likewise use `image: {path, alt, width, height}`; supply `image_credit` when
the image should also appear as an article hero. The branded default is a social
preview and is not inserted as a repeated article illustration.

`tests/test_site_hygiene.py` lists intended non-article routes. Add an intentional
new page to that list when adding its source. Maintenance notes belong in
`docs/`, which Jekyll excludes from publication.

Direct profile links use `person.profiles` in `_data/profile.yml`. A held link is
omitted from the homepage, detailed profile and structured data. Individual
article links remain independent of the profile hold. Restore a held profile
only after reviewing its current public biography and works.

## Checks in a real browser

`tests/browser/site_check.py` opens the built site at 1440, 1280, 1024, 768, 390, 375 and 320 pixels in light and dark
theme and checks sideways scrolling, script errors, images, keyboard focus, reduced motion, content without JavaScript,
the print view, WCAG 2.2 AA rules (axe-core), metadata, the map markers, the timeline filter and the archive search. It
serves the site from 127.0.0.1 and blocks every other host, so analytics never counts a test.

```sh
python3 -m pip install playwright && python3 -m playwright install chromium webkit firefox
npm install --prefix /tmp/axe axe-core
python3 tests/browser/site_check.py --site _site --out /tmp/site-check --axe /tmp/axe/node_modules/axe-core/axe.min.js
python3 tests/browser/site_check.py --site _site --out /tmp/site-check-webkit --browser webkit
```

Check by hand in addition: Safari on a Mac and on a phone, VoiceOver, 200% zoom, and the print dialog.
