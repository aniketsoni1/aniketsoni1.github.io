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
