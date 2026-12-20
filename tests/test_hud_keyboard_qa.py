"""Opt-in Edge headless keyboard regression; no real desktop or microphone.

Run: CUEGLIDE_QA_BROWSER=1 python -m unittest discover -s tests
     -p test_hud_keyboard_qa.py -v
Requires an already installed Playwright and Edge; never installs dependencies.
Demo region completion is synthetic, not a test of the native region overlay.
"""
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get('CUEGLIDE_QA_BROWSER') == '1',
                     'Opt in with CUEGLIDE_QA_BROWSER=1; requires existing Playwright/Edge')
class HudKeyboardQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(channel='msedge', headless=True)
        except Exception:
            cls.pw.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1920, 'height': 1080})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(4000)
        self.page.add_init_script("""
          localStorage.setItem('dokkaebi.tour.v2.complete', 'yes');
          localStorage.setItem('dokkaebi.voiceConsent', 'yes');
          window.qaVoice = {starts:0, aborts:0};
          window.SpeechRecognition = class {
            start(){qaVoice.starts++; this.onstart?.();}
            stop(){this.onend?.();}
            abort(){qaVoice.aborts++; this.onend?.();}
          };
          if(navigator.mediaDevices) navigator.mediaDevices.getUserMedia =
            async()=>{throw Error('QA microphone blocked');};
          // Disable only the demo's automatic approval, not UI handlers.
          const realTimeout = window.setTimeout;
          window.setTimeout = (fn,ms,...args) => realTimeout(fn,ms===7000?3600000:ms,...args);
        """)
        self.context.route('http://**/*', lambda route: route.abort())
        self.context.route('https://**/*', lambda route: route.abort())
        self.page.goto((ROOT / 'cueglide/hud/static/index.html').as_uri() + '?demo=1')
        self.page.wait_for_function("typeof approval !== 'undefined' && !!approval")
        self.page.keyboard.press('Escape')
        self.page.wait_for_function("state === 'idle' && !approval")

    def tab_to(self, selector):
        """Never focus/click programmatically: prove sequential keyboard reachability."""
        for _ in range(65):
            if self.page.evaluate('(s)=>document.activeElement.matches(s)', selector):
                return
            self.page.keyboard.press('Tab')
        self.fail('Not reachable by Tab: ' + selector)

    def submit(self):
        self.tab_to('#input')
        self.page.keyboard.insert_text('크롬 열어줘')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!!approval')

    def test_approval_tab_cycle_allow_and_focus_return(self):
        self.submit()
        for expected in ['approvalDeny', 'approvalAllow', 'approvalDeny']:
            self.page.keyboard.press('Tab')
            self.assertEqual(self.page.evaluate('document.activeElement.id'), expected)
        self.page.keyboard.press('Shift+Tab')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'approvalAllow')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!approval')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'input')

    def test_approval_card_enter(self):
        self.submit()
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!approval && state === "idle"')

    def test_approval_escape_restores_input_focus(self):
        self.submit()
        self.page.keyboard.press('Escape')
        self.page.wait_for_function('!approval && state === "idle"')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'input')

    def test_settings_tab_and_escape(self):
        self.tab_to('#settings')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('document.querySelector("#prefs").open')
        for _ in range(24):
            self.page.keyboard.press('Tab')
            # Chromium may visit browser chrome at the native dialog boundary;
            # it reports BODY then. The next Tab must return inside the dialog.
            if self.page.evaluate('document.activeElement === document.body'):
                self.page.keyboard.press('Tab')
            self.assertTrue(self.page.evaluate('!!document.activeElement.closest("#prefs")'))
        self.page.keyboard.press('Escape')
        self.assertFalse(self.page.locator('#prefs').evaluate('(e)=>e.open'))
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'settings')

    def test_model_select_and_escape(self):
        self.tab_to('#modelPicker summary')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('document.querySelector("#modelPicker").open')
        self.tab_to('[data-model="qwen-l40s"]')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!document.querySelector("#modelPicker").open')
        self.assertEqual(self.page.evaluate('selectedModelId'), 'qwen-l40s')
        self.tab_to('#modelPicker summary')
        self.page.keyboard.press('Enter')
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.evaluate('document.activeElement.matches("#modelPicker summary")'))

    def test_auto_ask(self):
        for mode in ('auto', 'ask'):
            self.tab_to('[data-mode="' + mode + '"]')
            self.page.keyboard.press('Enter')
            self.page.wait_for_function('(m)=>mode===m', arg=mode)
            self.assertEqual(self.page.locator('[data-mode="'+mode+'"]').get_attribute('aria-pressed'), 'true')

    def test_region_entry_and_clear_demo_only(self):
        self.tab_to('#selectRegion')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!!document.querySelector("#regionContext")')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'input')
        self.tab_to('.region-chip')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('!document.querySelector("#regionContext")')
        self.page.keyboard.press('Control+Shift+S')
        self.page.wait_for_function('!!document.querySelector("#regionContext")')

    def test_voice_enter_escape_fake_speech(self):
        self.tab_to('#mic')
        self.page.keyboard.press('Enter')
        self.page.wait_for_function('state === "listening"')
        self.assertEqual(self.page.evaluate('qaVoice.starts'), 1)
        self.page.keyboard.press('Escape')
        self.page.wait_for_function('state === "idle"')
        self.assertGreaterEqual(self.page.evaluate('qaVoice.aborts'), 1)

    def test_input_space_shift_enter_and_ime(self):
        self.tab_to('#input')
        self.page.keyboard.insert_text('한글')
        self.page.keyboard.press('Space')
        self.page.keyboard.press('Shift+Enter')
        self.assertEqual(self.page.locator('#input').input_value(), '한글 \n')
        self.assertEqual(self.page.evaluate('qaVoice.starts'), 0)
        # Synthetic IME contract check, not a real OS IME exercise.
        self.page.locator('#input').dispatch_event('keydown', {'key':'Enter','isComposing':True,'bubbles':True})
        self.assertFalse(self.page.evaluate('!!approval'))
        self.assertEqual(self.page.locator('#input').input_value(), '한글 \n')


if __name__ == '__main__':
    unittest.main()
