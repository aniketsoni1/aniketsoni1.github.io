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

`assets/css/fonts.css` preserves the existing Google Fonts families, weights,
styles and unicode ranges. The same WOFF2 binaries are now served locally from
`assets/fonts/`, with content hashes in their filenames and the original SIL
Open Font License notices beside them (trailing whitespace normalized; license text unchanged). No font family or language subset was removed.
The three normal Latin fonts are preloaded with URLs matching the stylesheet.
Font requests no longer depend on fonts.gstatic.com.

For a deliberate font update, preserve the licenses and language coverage,
use content-hashed filenames, refresh `_data/font_preloads.json` and asset
versions, then repeat typography, browser and print checks.
