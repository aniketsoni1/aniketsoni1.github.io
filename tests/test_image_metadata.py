"""Optional publishing artwork needs real dimensions and descriptive metadata."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from image_metadata import dimensions

ROOT=Path(__file__).resolve().parents[1]


def test_real_existing_portrait_dimensions():
    assert dimensions((ROOT/'assets/img/headshot_1.jpeg').read_bytes()) == (1600,1067)


def test_real_responsive_png_jpeg_and_webp_dimensions():
    assert dimensions((ROOT/'assets/img/optimized/github-icon.png').read_bytes()) == (64,64)
    for file in ['headshot_1-240.jpg','headshot_1-240.webp']:
        assert dimensions((ROOT/'assets/img/responsive'/file).read_bytes())[0] == 240


def test_invalid_or_truncated_headers_are_not_guessed():
    for data in [b'',b'not an image',b'\xff\xd8\xff\xc0\x00\x01',b'\x89PNG\r\n\x1a\n',b'RIFF\x00\x00\x00\x00WEBPVP8X']:
        assert dimensions(data) is None


def test_optional_artwork_fallback_is_offline_and_keeps_dimensions(tmp_path, monkeypatch):
    import json
    import generate_hero_image as module
    image=(ROOT/'assets/img/optimized/github-icon.png').read_bytes()
    monkeypatch.setattr(module,'_try_gemini',lambda _: (None,'fixture skip'))
    monkeypatch.setattr(module,'_try_flux',lambda _: (image,'fixture success'))
    monkeypatch.setenv('HERO_IMAGE_MODE','ai')  # the AI route is opt-in since Dec 2026
    monkeypatch.setattr(module,'run_dir',lambda *a,**k:tmp_path/'run')
    monkeypatch.setattr(module,'HERO_DIR',tmp_path/'assets')
    monkeypatch.delenv('GITHUB_STEP_SUMMARY',raising=False)
    assert module.main()==0
    manifest=json.loads((tmp_path/'run/hero_image.json').read_text())
    assert manifest['provider']=='huggingface'
    assert (manifest['width'],manifest['height'])==(64,64)


def test_invalid_optional_artwork_does_not_break_publication(tmp_path, monkeypatch):
    import json
    import generate_hero_image as module
    monkeypatch.setattr(module,'_try_gemini',lambda _: (b'not an image','fixture'))
    monkeypatch.setenv('HERO_IMAGE_MODE','ai')  # the AI route is opt-in since Dec 2026
    monkeypatch.setattr(module,'run_dir',lambda *a,**k:tmp_path/'run')
    monkeypatch.setattr(module,'HERO_DIR',tmp_path/'assets')
    monkeypatch.delenv('GITHUB_STEP_SUMMARY',raising=False)
    assert module.main()==0
    assert json.loads((tmp_path/'run/hero_image.json').read_text())['path'] is None
