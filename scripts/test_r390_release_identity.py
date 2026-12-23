"""Static cross-file release badge/cache identity guard (not deployment proof)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD = 'r390-20261223-session-gate'


class R390ReleaseConsistency(unittest.TestCase):
    def test_version_label_and_shell_cache_match(self):
        html=(ROOT/'index.html').read_text(encoding='utf-8')
        detail=(ROOT/'app-detail-swipe-v222.js').read_text(encoding='utf-8')
        sw=(ROOT/'sw.js').read_text(encoding='utf-8')
        self.assertIn('r390 · 盤後檢查',html)
        self.assertIn('程式：r390 ·',html)
        self.assertIn('r390 · 盤後資料',html)
        self.assertIn("const BUILD_ID='R390-20261223-session-gate'",detail)
        self.assertIn('chaopan-static-'+BUILD,sw)
        for asset in ('app-detail-swipe-v222.js','market-intel-v311.js'):
            token=asset+'?v='+BUILD
            self.assertIn(token,html)
            self.assertIn(token,sw)
        self.assertIn('CHAOPAN_RADAR_BUILD: R390-',detail)
        self.assertNotIn('r385 · 盤後檢查',html)
        self.assertNotIn('r389-20261223-ui-align',sw)
        self.assertNotIn('r389-20261223-ui-align',html)

    def test_service_worker_preserves_network_first_and_push(self):
        sw=(ROOT/'sw.js').read_text(encoding='utf-8')
        self.assertIn("event.respondWith(fetch(request))",sw)
        self.assertIn("self.addEventListener('push'",sw)
        self.assertIn("self.addEventListener('notificationclick'",sw)
        self.assertIn("cache: 'reload'",sw)


if __name__=='__main__': unittest.main()
