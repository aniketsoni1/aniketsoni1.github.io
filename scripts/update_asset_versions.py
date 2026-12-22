#!/usr/bin/env python3
"""Content versions for portfolio assets; daily Signal images use dated URLs.

Run after changing CSS, JavaScript, fonts or portfolio images. --check is read-only.
Uses ordinary Jekyll data/Liquid, compatible with safe GitHub Pages builds.
"""
from pathlib import Path
import hashlib,json,argparse
ROOT=Path(__file__).resolve().parents[1]
def versions(root=ROOT):
 return {'/'+str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()[:16]
         for p in sorted((root/'assets').rglob('*')) if p.is_file()
         and '/img/signal/' not in str(p.relative_to(root)) and not p.name.startswith('.')}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args();target=ROOT/'_data/asset_versions.json';expected=versions()
 if a.check:
  if not target.exists() or json.loads(target.read_text())!=expected:raise SystemExit('Asset versions are stale. Run python scripts/update_asset_versions.py')
  print('Asset versions match static contents')
 else:target.write_text(json.dumps(expected,indent=2,sort_keys=True)+'\n');print('Versioned',len(expected),'static assets')
if __name__=='__main__':main()
