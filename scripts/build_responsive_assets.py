#!/usr/bin/env python3
"""Rebuild deterministic previews without touching source photos/icons.

Requires ffmpeg/ffprobe (SVT-AV1) and cwebp on PATH. After rebuilding, run
python scripts/update_asset_versions.py and commit both generated registries.
Resizes preserve source framing; the existing CSS alone controls displayed crops.
"""
from pathlib import Path
import hashlib,json,subprocess,shutil,math
ROOT=Path(__file__).resolve().parents[1]
FF=shutil.which('ffmpeg');PROBE=shutil.which('ffprobe');WEBP=shutil.which('cwebp')
if not all([FF,PROBE,WEBP]):raise SystemExit('ffmpeg, ffprobe and cwebp are required')
out=ROOT/'assets/img/responsive';out.mkdir(exist_ok=True)
registry={}
def run(cmd):subprocess.run([str(c) for c in cmd],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
for filename in ['headshot_1.jpeg','headshot_2.jpg','headshot_3.jpg']:
 source=ROOT/'assets/img'/filename;name=source.stem
 info=json.loads(subprocess.check_output([PROBE,'-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(source)]))['streams'][0]
 width,height=info['width'],info['height'];ratio=width/height
 r={'original':'/assets/img/'+filename,'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'width':width,'height':height,'formats':{},'sizes':{'hero':f'(max-width: 860px) {math.ceil(64*max(1,ratio))}px, {math.ceil(80*max(1,ratio))}px','profile':f'(max-width: 760px) {math.ceil(140*max(1,ratio))}px, {math.ceil(220*max(1,ratio))}px','gallery':f'{math.ceil(max(208,152*ratio))}px'}}
 for fmt in ['avif','webp','jpg']:
  variants=[]
  for w in [160,240,360,480,720]:
   if w>width:continue
   target=out/f'{name}-{w}.{fmt}'
   common=[FF,'-hide_banner','-loglevel','error','-y','-i',source,'-vf',f'scale={w}:-2:flags=lanczos','-frames:v','1','-map_metadata','-1']
   if fmt=='webp':run([WEBP,'-quiet','-q','86','-m','6','-resize',str(w),'0',source,'-o',target])
   elif fmt=='jpg':run(common+['-q:v','2','-pix_fmt','yuvj420p','-fflags','+bitexact','-flags:v','+bitexact',target])
   else:run(common+['-c:v','libsvtav1','-preset','6','-crf','24','-pix_fmt','yuv420p','-svtav1-params','lp=1','-fflags','+bitexact','-flags:v','+bitexact',target])
   variants.append({'path':'/'+str(target.relative_to(ROOT)),'width':w})
  r['formats'][fmt]=variants
 registry[name]=r;print('Built',name,flush=True)
icons=ROOT/'assets/img/optimized';icons.mkdir(exist_ok=True)
for name in ['ResearchGate_logo.png','ORCID_iD.png','Google_Scholar_logo.png','linkedin-icon.png','github-icon.png']:
 source=ROOT/'assets/img'/name
 run([FF,'-hide_banner','-loglevel','error','-y','-i',source,'-vf','scale=64:-1:flags=lanczos','-frames:v','1','-map_metadata','-1','-pix_fmt','rgba','-compression_level','9',icons/name])
(ROOT/'_data/responsive_images.json').write_text(json.dumps(registry,indent=2,sort_keys=True)+'\n')
print('Built five identity icons; originals preserved')
