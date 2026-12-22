"""Guards for original-photo preservation, full-size viewing and cache stability."""
import hashlib,importlib.util,json,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('asset_versions',ROOT/'scripts/update_asset_versions.py');versions_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(versions_module)
class PerformanceAssets(unittest.TestCase):
 def test_registry_matches_originals_and_delivered_image_formats(self):
  records=json.loads((ROOT/'_data/responsive_images.json').read_text())
  self.assertEqual(set(records),{'headshot_1','headshot_2','headshot_3'})
  for item in records.values():
   original=ROOT/item['original'].lstrip('/')
   self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),item['sha256'])
   self.assertEqual(set(item['formats']),{'jpg','webp','avif'})
   for fmt,rows in item['formats'].items():
    self.assertTrue(rows)
    for row in rows:
     self.assertLessEqual(row['width'],item['width'])
     data=(ROOT/row['path'].lstrip('/')).read_bytes()
     self.assertGreater(len(data),100)
     if fmt=='jpg':self.assertTrue(data.startswith(b'\xff\xd8'))
     if fmt=='webp':self.assertEqual(data[8:12],b'WEBP')
     if fmt=='avif':self.assertIn(b'avif',data[:32])
 def test_committed_versions_match_every_static_asset(self):
  self.assertEqual(versions_module.versions(ROOT),json.loads((ROOT/'_data/asset_versions.json').read_text()))
 def test_daily_content_does_not_invalidate_unchanged_assets(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'assets/css').mkdir(parents=True);(root/'assets/img/signal').mkdir(parents=True);(root/'_posts').mkdir()
   (root/'assets/css/a.css').write_text('a{}');(root/'assets/css/b.css').write_text('b{}');before=versions_module.versions(root)
   (root/'_posts/2027-01-01-post.md').write_text('A new article');(root/'assets/img/signal/new.jpg').write_bytes(b'new daily image')
   self.assertEqual(before,versions_module.versions(root))
   (root/'assets/css/b.css').write_text('b{color:red}')
   after=versions_module.versions(root)
   self.assertEqual([key for key in before if before[key]!=after[key]],['/assets/css/b.css'])
if __name__=='__main__':unittest.main()
