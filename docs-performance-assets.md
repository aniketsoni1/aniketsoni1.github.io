# Portfolio asset maintenance

Responsive photos use `responsive-portrait.html` and `_data/responsive_images.json`.
The original JPEG photographs remain the photo viewer and social-preview sources.
AVIF, WebP and JPEG previews preserve the source framing; the existing CSS alone
controls the displayed crop. `sizes` describes the concrete image object under
`object-fit: cover`, including its landscape width inside a square avatar.

To rebuild previews, install ffmpeg/ffprobe with SVT-AV1 and cwebp, then run:

```
python scripts/build_responsive_assets.py
python scripts/update_asset_versions.py
```

The asset manifest hashes each static asset's contents. Daily posts and dated
Signal images do not invalidate existing CSS, JavaScript or portfolio images.
After any static asset change, regenerate the manifest. Verify it without writes:

```
python scripts/update_asset_versions.py --check
PROFILE_SITE=_site python -m pytest -q tests
```

`assets/css/fonts.css` freezes the same Google Fonts declarations, weights,
styles, unicode ranges and WOFF2 URLs previously requested by the site. The font
files still use the existing fonts.gstatic.com service; no new family or service
was introduced. The stylesheet was retrieved on 2026-12-22 using this existing URL:

https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Plus+Jakarta+Sans:ital,wght@0,300;0,400;0,500;0,600;1,300&family=JetBrains+Mono:wght@300;400;500&display=swap

A future font update should deliberately refresh these declarations, retain
`font-display: swap`, regenerate asset versions and repeat browser, typography,
fallback, print and paired performance checks. Do not silently add or remove
families, weights or language coverage. The current font files and stylesheet
are reused across pages and are independent of daily content publishing.
