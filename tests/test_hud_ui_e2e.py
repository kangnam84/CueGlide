"""Opt-in isolated HTTP/SSE HUD UI test; skips without installed browser runtime."""
import os
import unittest

@unittest.skipUnless(os.environ.get('CUEGLIDE_QA_BROWSER')=='1','Set CUEGLIDE_QA_BROWSER=1 for browser E2E')
class HudUIE2E(unittest.TestCase):
    def test_ui_receipt(self):
        try:
            import playwright.sync_api
        except ImportError:
            self.skipTest('Playwright is not installed')
        from benchmark.hud_ui import run
        try: result=run()
        except RuntimeError as exc:
            if 'BROWSER_UNAVAILABLE' in str(exc): self.skipTest(str(exc))
            raise
        self.assertTrue(result['passed'],str([c for c in result['cases'] if not c['passed']]))
