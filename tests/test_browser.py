import base64
import json
import os
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


BASE_URL = os.environ.get('TEST_URL', 'http://127.0.0.1:4173')
CHROME = os.environ.get(
    'CHROME_PATH', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
)


class ExhibitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=CHROME if Path(CHROME).exists() else None,
            headless=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1000})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.goto(BASE_URL)
        self.page.wait_for_function("document.querySelectorAll('.butterfly').length === 36")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.context.close()

    def navigate(self, name):
        if self.page.locator('body').get_attribute('data-view') == name:
            return
        self.page.locator(f'[data-route="{name}"]').click()
        self.page.locator(f'#{name}-view').wait_for(state='visible')

    def wait_for_home_icon(self, name):
        self.page.wait_for_function('(name) => getComputedStyle(document.querySelector(".home-art-" + name)).opacity === "1"', arg=name)

    def test_hover_keyboard_dismissal_and_motion(self):
        first = self.page.locator('.butterfly').first
        tree_before = self.page.locator('.tree-art').bounding_box()
        first.hover(force=True)
        self.assertTrue(self.page.locator('#letter-note').is_visible())
        self.assertNotIn('A letter, up close', self.page.locator('#letter-note').inner_text())
        card_background = self.page.locator('#letter-note').evaluate('el => getComputedStyle(el).backgroundColor')
        self.assertEqual(card_background, 'rgb(230, 220, 243)')
        self.assertEqual(self.page.locator('#note-glyph').evaluate('el => getComputedStyle(el).backgroundColor'), 'rgba(0, 0, 0, 0)')
        self.assertEqual(first.get_attribute('aria-expanded'), 'true')
        self.assertTrue(self.page.locator('#note-audio').is_disabled())
        self.assertEqual(self.page.locator('#note-audio-state').text_content(), '')
        self.assertTrue(self.page.locator('#note-audio-state').is_hidden())
        self.assertEqual(first.locator('svg').evaluate("el => getComputedStyle(el).animationPlayState"), 'paused')
        self.page.locator('#letter-note').hover()
        self.assertTrue(self.page.locator('#letter-note').is_visible())
        self.assertEqual(self.page.locator('.tree-art').bounding_box(), tree_before)
        note_bounds = self.page.locator('#letter-note').bounding_box()
        stage_bounds = self.page.locator('#tree-stage').bounding_box()
        self.assertGreaterEqual(note_bounds['x'], stage_bounds['x'])
        self.assertLessEqual(note_bounds['x'] + note_bounds['width'], stage_bounds['x'] + stage_bounds['width'])
        target_bounds = first.bounding_box()
        self.assertTrue(
            note_bounds['x'] >= target_bounds['x'] + target_bounds['width'] or
            note_bounds['x'] + note_bounds['width'] <= target_bounds['x'] or
            note_bounds['y'] >= target_bounds['y'] + target_bounds['height'] or
            note_bounds['y'] + note_bounds['height'] <= target_bounds['y'],
            'The full letter card must not cover its butterfly',
        )
        self.assertTrue(self.page.locator('#note-audio').is_visible())
        self.assertLessEqual(self.page.locator('#letter-note').bounding_box()['height'], 145)
        self.assertEqual(self.page.locator('#letter-note').bounding_box()['width'], 220)
        self.assertEqual(self.page.locator('#letter-note').evaluate('el => getComputedStyle(el,"::before").filter'), 'none')
        self.assertEqual(self.page.locator('#letter-note').evaluate('el => getComputedStyle(el,"::before").clipPath'), 'polygon(100% 0px, 100% 100%, 0px 100%)')
        first.focus()
        first.press('Enter')
        self.assertTrue(self.page.locator('.close-note').evaluate('el => el === document.activeElement'))
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.locator('#letter-note').is_hidden())
        self.assertTrue(first.evaluate('el => el === document.activeElement'))
        self.page.emulate_media(reduced_motion='reduce')
        self.page.wait_for_function("document.querySelector('#tree-stage').dataset.paused === 'true'")
        self.assertEqual(first.locator('svg').evaluate("el => getComputedStyle(el).animationName"), 'none')

    def test_fold_reveals_page_background_instead_of_another_card_corner(self):
        self.page.locator('.butterfly').first.focus()
        self.page.locator('#letter-note').wait_for(state='visible')
        self.page.evaluate('document.body.style.background = "#102030"')
        card = self.page.locator('#letter-note')
        encoded = base64.b64encode(card.screenshot()).decode()
        pixels = self.page.evaluate('''async encoded => {
            const image = new Image();
            image.src = `data:image/png;base64,${encoded}`;
            await image.decode();
            const canvas = document.createElement('canvas');
            canvas.width = image.width; canvas.height = image.height;
            const context = canvas.getContext('2d');
            context.drawImage(image, 0, 0);
            return [[4,4],[10,10],[20,20]].map(([x,y]) => [...context.getImageData(x,y,1,1).data]);
        }''', encoded)
        self.assertEqual(pixels, [[16,32,48,255], [184,170,196,255], [230,220,243,255]])
        self.assertTrue(card.evaluate('''el => {
            const box = el.getBoundingClientRect();
            return !el.contains(document.elementFromPoint(box.left + 4, box.top + 4))
                && el.contains(document.elementFromPoint(box.left + 10, box.top + 10));
        }'''))
        close = card.locator('.close-note')
        close.focus()
        self.assertEqual(close.evaluate('el => getComputedStyle(el).outlineOffset'), '-4px')
        self.assertGreaterEqual(close.bounding_box()['width'], 44)
        self.assertEqual(self.page.locator('#tree-heading br').count(), 1)
        self.assertEqual(self.page.locator('#tree-heading em').inner_text(), 'words')

    def test_wordmark_is_the_only_home_link_in_the_header(self):
        home = self.page.get_by_role('link', name='In other words, home', exact=True)
        self.assertEqual(self.page.locator('nav a').count(), 3)
        self.assertEqual(self.page.locator('nav a').all_text_contents(), ['The script', 'Write your own', 'Behind the letters'])
        home.focus()
        for route in ['script', 'write', 'story']:
            self.page.keyboard.press('Tab')
            self.assertTrue(self.page.locator(f'nav [data-route="{route}"]').evaluate('el => el === document.activeElement'))
        self.assertEqual(self.page.locator('nav [data-route="tree"]').count(), 0)
        self.assertEqual(home.get_attribute('aria-current'), 'page')
        self.assertGreaterEqual(home.bounding_box()['height'], 44)
        self.assertEqual(home.locator('.home-art-leaf').get_attribute('viewBox'), '294 338 114 121')
        self.assertEqual(home.locator('.home-art-swirl').get_attribute('viewBox'), '165 225 68 67')
        self.assertEqual(home.locator('image').evaluate_all('els => els.map(el => el.getAttribute("href"))'), ['assets/tree.png'] * 2)
        self.assertTrue(home.locator('svg').evaluate_all('els => els.every(el => el.getAttribute("aria-hidden") === "true" && el.getAttribute("focusable") === "false")'))
        self.navigate('write')
        self.assertIsNone(home.get_attribute('aria-current'))
        home.focus()
        self.page.keyboard.press('Shift+Tab')
        self.page.keyboard.press('Tab')
        self.assertTrue(home.evaluate('el => el.matches(":focus-visible")'))
        self.wait_for_home_icon('swirl')
        self.page.keyboard.press('Enter')
        self.page.locator('#tree-view').wait_for(state='visible')
        self.assertEqual(home.get_attribute('aria-current'), 'page')
        self.assertTrue(self.page.locator('.tree-art').is_visible())
        self.assertTrue(self.page.locator('#tree-heading').evaluate('el => el === document.activeElement'))
        self.wait_for_home_icon('leaf')

    def test_home_logo_hover_reverses_without_shifting_header(self):
        home = self.page.locator('.wordmark')
        swirl = self.page.locator('.home-art-swirl')
        self.page.evaluate('document.fonts.ready')
        self.wait_for_home_icon('leaf')
        bounds = home.bounding_box()
        home.hover()
        durations = swirl.evaluate('''el => {
            const animations = el.getAnimations();
            animations.forEach(animation => {animation.pause(); animation.currentTime = 120});
            return animations.map(animation => animation.effect.getTiming().duration);
        }''')
        self.assertIn(320, durations)
        self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        opacity = float(swirl.evaluate('el => getComputedStyle(el).opacity'))
        self.assertGreater(opacity, 0)
        self.assertLess(opacity, 1)
        swirl.evaluate('el => el.getAnimations().forEach(animation => animation.play())')
        self.wait_for_home_icon('swirl')
        self.assertEqual(home.bounding_box(), bounds)
        self.assertEqual(home.inner_text(), 'In other words')
        self.page.mouse.move(700, 300)
        self.wait_for_home_icon('leaf')
        self.assertEqual(home.bounding_box(), bounds)

    def test_home_logo_reduced_motion_and_forced_colors(self):
        home = self.page.locator('.wordmark')
        swirl = self.page.locator('.home-art-swirl')
        self.page.emulate_media(reduced_motion='reduce')
        home.hover()
        self.wait_for_home_icon('swirl')
        self.assertEqual(swirl.evaluate('el => getComputedStyle(el).transitionDuration'), '0s')
        self.assertEqual(swirl.evaluate('el => el.getAnimations().length'), 0)
        self.page.mouse.move(700, 300)
        self.wait_for_home_icon('leaf')
        self.page.emulate_media(forced_colors='active')
        self.page.keyboard.press('Tab')
        self.page.keyboard.press('Tab')
        self.assertTrue(home.evaluate('el => el.matches(":focus-visible") && getComputedStyle(el).outlineStyle !== "none"'))

    def test_home_logo_stays_leaf_on_touch(self):
        context = self.browser.new_context(viewport={'width':320, 'height':750}, is_mobile=True, has_touch=True)
        try:
            page = context.new_page()
            page.on('pageerror', lambda error: self.errors.append(str(error)))
            page.goto(BASE_URL + '/#script')
            page.locator('.home-mark').wait_for()
            page.get_by_role('link', name='In other words, home').tap()
            page.wait_for_function('document.body.dataset.view === "tree"')
            self.assertEqual(page.locator('.home-art-leaf').evaluate('el => getComputedStyle(el).opacity'), '1')
            self.assertEqual(page.locator('.home-mark').bounding_box()['width'], 44)
            page.wait_for_function('document.documentElement.scrollWidth <= innerWidth')
        finally:
            context.close()

    def test_no_future_recording_or_conversion_placeholders(self):
        for route in ['tree', 'write', 'script', 'story']:
            self.navigate(route)
            if route == 'tree':
                self.page.locator('.butterfly').first.focus()
                self.assertTrue(self.page.locator('#note-audio-state').is_hidden())
            if route == 'write':
                self.page.locator('#latin-input').fill('Afaan Oromoo')
                self.assertEqual(self.page.locator('#writing-status').inner_text(), 'Draft conversion.')
            text = self.page.locator('body').inner_text().lower()
            for phrase in ['recording to come', 'coming soon', 'not set up yet', 'will be added here']:
                self.assertNotIn(phrase, text)
        self.assertTrue(self.page.locator('#script-view .audio-state').evaluate_all('els => els.every(el => el.hidden && !el.textContent)'))

    def test_inventory_slots_and_print_reference(self):
        self.navigate('script')
        self.assertEqual(self.page.locator('#vowels-grid .letter-tile').count(), 9)
        self.assertEqual(self.page.locator('#alphabet-grid .letter-tile').count(), 32)
        self.assertEqual(self.page.locator('#doubtful-grid .letter-tile').count(), 2)
        self.assertEqual(self.page.locator('#variants-grid .letter-tile').count(), 9)
        self.assertEqual(self.page.locator('#script-view .glyph-placeholder').count(), 0)
        self.assertEqual(self.page.locator('#script-view .audio-button:disabled').count(), 52)
        self.assertEqual(self.page.locator('#script-view .letter-kind').count(), 0)
        self.assertNotRegex(' '.join(self.page.locator('#script-view .letter-tile').all_text_contents()).lower(), r'\b(?:consonant|vowel)\b')
        self.assertEqual(self.page.locator('#script-view .letter-tile img.custom-glyph').count(), 52)
        self.assertTrue(self.page.locator('#script-view .letter-tile').evaluate_all('''tiles => tiles.every(tile =>
            tile.querySelector('.audio-button').getAttribute('aria-label') ===
            `Play pronunciation of ${tile.querySelector('h3').textContent}`
        )'''))
        self.assertNotIn('apostrophe', self.page.locator('#script-view').inner_text().lower())
        self.assertEqual(self.page.locator('#vowels-grid h3').all_text_contents(), ['A', 'Aa', 'I', 'Ee', 'U', 'Ooh', 'E (É)', 'O', 'Oh'])
        self.assertEqual(self.page.locator('[data-letter="ts"] h3').inner_text(), 'Ts')
        self.assertEqual(self.page.locator('#alphabet-grid .letter-tile').evaluate_all('tiles => tiles.map(tile => tile.dataset.letter)'), [
            'a', 'b', 'c', 'ch', 'd', 'dh', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'ny',
            'o', 'p', 'ph', 'q', 'r', 's', 'sh', 't', 'ts', 'u', 'v', 'w', 'x', 'y', 'z',
        ])
        self.assertEqual(self.page.locator('#doubtful-grid .letter-tile').evaluate_all('tiles => tiles.map(tile => tile.dataset.letter)'), ['chcha', 'jy'])
        self.assertEqual(self.page.locator('#script-view h2').all_text_contents(), ['The old and the new', 'Doubtful entries', 'Vowels', 'Vowel symbols'])
        self.assertEqual(self.page.locator('#script-view .letter-tile .field-note').count(), 2)
        self.assertEqual(self.page.locator('.inventory-note').count(), 0)
        self.assertEqual(self.page.locator('#script-view .page-intro .eyebrow').count(), 0)
        self.assertEqual(self.page.locator('#story-view .paper > .eyebrow').count(), 0)
        self.page.evaluate('window.print = () => window.printRequested = true')
        self.page.locator('#print-script').click()
        self.assertTrue(self.page.evaluate('window.printRequested'))
        self.page.emulate_media(media='print')
        self.assertTrue(self.page.locator('.site-header').is_hidden())
        self.assertTrue(self.page.locator('#alphabet-grid').is_visible())
        self.assertTrue(self.page.locator('#variants-grid').is_visible())
        self.assertTrue(self.page.locator('.site-footer').is_visible())
        self.assertIn('No copying or AI training.', self.page.locator('.site-footer').inner_text())

    def test_writing_converts_whole_words_without_token_boxes(self):
        self.navigate('write')
        self.assertTrue(self.page.locator('#latin-input').evaluate('el => el === document.activeElement'))
        self.assertEqual(self.page.locator('#script-output').inner_text(), 'എഴുതുക')
        text = "  Afaan Oromoo  CHaa’dh\nba, 123 — മലയാളത്തിൽ 👩🏽‍💻\n"
        expected = "  അഫാന് ഒറൊമോ  റ്റാ’ഢ്\nബ, 123 — മലയാളത്തിൽ 👩🏽‍💻\n"
        self.page.locator('#latin-input').fill(text)
        self.assertEqual(self.page.locator('#latin-input').input_value(), text)
        self.assertEqual(self.page.locator('#script-output').text_content(), expected)
        self.assertEqual(self.page.locator('#script-output > *').count(), 0)
        self.assertEqual(self.page.locator('.pending-token, .unsupported-token').count(), 0)
        self.assertEqual(self.page.locator('#writing-status').inner_text(), 'Draft conversion.')
        self.assertEqual(self.page.locator('#script-output img').count(), 0)
        self.assertTrue(self.page.locator('#print-writing').is_enabled())
        self.page.evaluate('window.print = () => window.printRequested = true')
        self.page.locator('#print-writing').click()
        self.assertTrue(self.page.evaluate('window.printRequested'))
        self.assertEqual(self.page.locator('#script-output').text_content(), expected)
        self.page.locator('#clear-input').click()
        self.assertEqual(self.page.locator('#latin-input').input_value(), '')
        self.assertTrue(self.page.locator('#clear-input').is_disabled())
        self.assertEqual(self.page.locator('#script-output').inner_text(), 'എഴുതുക')
        self.assertTrue(self.page.locator('#print-writing').is_disabled())
        self.assertTrue(self.page.locator('#latin-input').evaluate('el => el === document.activeElement'))

    def test_converter_vowels_digraphs_and_gemination(self):
        pairs = {
            'a aa i ii u uu e o oo': 'അ ആ ഇ ഈ ഉ ഊ എ ഒ ഓ',
            'b ba bi bii bu buu be bo boo': 'ബ് ബ ബി ബീ ബു ബൂ ബെ ബൊ ബോ',
            'bba': 'ബ്ബ',
            'BA BII': 'ബ ബീ',
            'nya sha tsa cha dha qa ka': 'ഞ ഷ ത്സ റ്റ ഢ ക ഖ',
            "ba'aa ba’aa": "ബ'ആ ബ’ആ",
        }
        for value, expected in pairs.items():
            with self.subTest(value=value):
                result = self.page.evaluate("async text => (await import('./script-converter.js')).compose(text)", value)
                self.assertEqual(''.join(part['text'] for part in result['parts']), expected)
                self.assertEqual(result['pendingKeys'], [])
                self.assertEqual(result['unsupported'], [])

    def test_converter_preserves_unassigned_forms_and_unicode_graphemes(self):
        for value, keys in [('ta', ['t']), ('xaa', ['x']), ('pha', ['ph']), ('wa', ['w']), ('za', ['z']), ('ee', ['ee']), ('BEE', ['ee'])]:
            with self.subTest(value=value):
                result = self.page.evaluate("async text => (await import('./script-converter.js')).compose(text)", value)
                self.assertEqual(result['parts'], [{'kind': 'pending', 'text': value}])
                self.assertEqual(result['pendingKeys'], keys)
        value = ' \t\nമലയാളത്തിൽ ക\u0d46\u0d3e 123 — 👩🏽‍💻 e\u0301 é K'
        result = self.page.evaluate("async text => (await import('./script-converter.js')).compose(text)", value)
        self.assertEqual(''.join(part['text'] for part in result['parts']), value)
        self.assertEqual(result['unsupported'], ['e\u0301', 'é', 'K'])

    def test_unassigned_conversion_is_visible_safe_and_printable(self):
        self.navigate('write')
        self.page.locator('#latin-input').fill('ba bee za pha fa')
        self.assertEqual(self.page.locator('#script-output').text_content(), 'ബ bee za pha ഫ')
        unresolved = self.page.locator('#script-output .unresolved-input')
        self.assertEqual(unresolved.all_text_contents(), ['bee', 'za', 'pha'])
        self.assertTrue(unresolved.evaluate_all("nodes => nodes.every(node => getComputedStyle(node).textDecorationStyle === 'dotted' && getComputedStyle(node).borderStyle === 'none')"))
        self.assertEqual(self.page.locator('#writing-status').inner_text(), 'Draft conversion. Forms not assigned: ee, z, ph.')
        self.page.emulate_media(media='print')
        self.assertTrue(self.page.locator('#writing-status').is_visible())
        self.assertTrue(unresolved.first.is_visible())
        self.page.emulate_media(media='screen', forced_colors='active')
        self.assertEqual(unresolved.first.evaluate('el=>getComputedStyle(el).textDecorationStyle'), 'dotted')
        self.page.emulate_media(forced_colors='none')
        text = '<img src=x onerror=alert(1)> é'
        self.page.locator('#latin-input').fill(text)
        self.assertEqual(self.page.locator('#latin-input').input_value(), text)
        self.assertEqual(self.page.locator('#script-output img').count(), 0)
        self.assertIn('Unmapped input: é.', self.page.locator('#writing-status').inner_text())

    def test_writing_preserves_whitespace_without_enabling_empty_prints(self):
        self.navigate('write')
        self.page.locator('#latin-input').fill(' \t\n  ')
        self.assertEqual(self.page.locator('#script-output').text_content(), ' \t\n  ')
        self.assertEqual(self.page.locator('.output-placeholder').count(), 0)
        self.assertTrue(self.page.locator('#print-writing').is_disabled())

    def test_native_glyph_assets_and_complete_butterfly_inventory(self):
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / 'assets/glyphs/source-map.json').read_text())
        self.navigate('script')
        assets = self.page.locator('#script-view .letter-tile').evaluate_all("""async tiles => {
            await Promise.all(tiles.map(tile => tile.querySelector('img').decode()));
            return tiles.map(tile => {
                const image = tile.querySelector('img');
                const bounds = image.getBoundingClientRect();
                return {id: tile.dataset.letter, width: image.naturalWidth, height: image.naturalHeight,
                    displayedWidth: bounds.width, displayedHeight: bounds.height};
            });
        }""")
        self.assertEqual({asset['id'] for asset in assets}, set(manifest['glyphs']))
        letter_ink_heights = []
        for asset in assets:
            with self.subTest(glyph=asset['id']):
                self.assertEqual([asset['width'], asset['height']], manifest['glyphs'][asset['id']]['size'])
                self.assertLessEqual(asset['displayedWidth'], asset['width'])
                self.assertLessEqual(asset['displayedHeight'], asset['height'])
                self.assertAlmostEqual(asset['displayedWidth'] / asset['displayedHeight'], asset['width'] / asset['height'], delta=.015)
                if not asset['id'].startswith('sign-') and asset['id'] not in ['chcha', 'jy']:
                    letter_ink_heights.append((asset['height'] - 16) * asset['displayedHeight'] / asset['height'])
        self.assertLessEqual(max(letter_ink_heights) / min(letter_ink_heights), 1.4, 'Balance ink sizes, not differently padded image canvases')
        expected = set(manifest['glyphs']) - {'chcha', 'jy'} - {
            name for name in manifest['glyphs'] if name.startswith('sign-')
        }
        self.navigate('tree')
        buttons = self.page.locator('.butterfly')
        self.assertEqual(set(buttons.evaluate_all('buttons => buttons.map(button => button.dataset.letter)')), expected)
        for index in range(buttons.count()):
            target = buttons.nth(index)
            target.focus()
            image = self.page.locator('#note-glyph img')
            self.assertTrue(image.is_visible())
            self.assertEqual(image.get_attribute('src'), f"assets/glyphs/{target.get_attribute('data-letter')}.png")
            self.assertTrue(self.page.locator('#note-audio').is_disabled())
            self.assertLessEqual(self.page.locator('#letter-note').bounding_box()['height'], 180)
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.locator('#letter-note').is_hidden())

    def test_card_labels_are_centered_in_equal_columns(self):
        self.page.emulate_media(reduced_motion='reduce')
        for width in [1440, 320]:
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.page.goto(BASE_URL)
            for letter in ['ph', 'e', 'aa', 'i', 'ooh']:
                with self.subTest(width=width, letter=letter):
                    self.page.locator(f'.butterfly[data-letter="{letter}"]').focus()
                    geometry = self.page.locator('#letter-note').evaluate("""card => {
                        const heading = card.querySelector('h2');
                        const h = heading.getBoundingClientRect();
                        const g = card.querySelector('.note-glyph').getBoundingClientRect();
                        const c = card.getBoundingClientRect();
                        const text = document.createRange(); text.selectNodeContents(heading);
                        const t = text.getBoundingClientRect();
                        return {columnsMatch: Math.abs(h.width - g.width) < 1,
                            textIsCentered: Math.abs((t.left + t.right) / 2 - (h.left + h.right) / 2) < 1,
                            textInside: t.left >= h.left && t.right <= h.right,
                            symmetric: Math.abs((h.left + h.right + g.left + g.right) / 2 - c.left - c.right) < 1,
                            compact: c.height <= 180,
                            fitsScreen: c.left >= 0 && c.right <= innerWidth};
                    }""")
                    self.assertTrue(all(geometry.values()), geometry)

    def test_story_pieces_frame_the_paper_in_opposite_orders(self):
        self.navigate('story')
        self.assertIn('repeating-radial-gradient', self.page.locator('body').evaluate('el => getComputedStyle(el).backgroundImage'))
        self.assertEqual(self.page.locator('.story-arrangement').get_attribute('aria-hidden'), 'true')
        for width in [1440, 1920, 1024, 768, 390, 320]:
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 1000})
                self.page.evaluate('() => document.fonts.ready')
                layout = self.page.locator('.story-arrangement').evaluate('''art => {
                    const paper = document.querySelector('.paper');
                    const p = paper.getBoundingClientRect();
                    const tiles = [...art.children];
                    const [tl, bl, tr, br] = tiles.map(tile => tile.getBoundingClientRect());
                    const near = (a,b) => Math.abs(a-b) < 1;
                    return {
                        framesBothSides: near(tl.right,p.left) && near(bl.right,p.left)
                            && near(tr.left,p.right) && near(br.left,p.right),
                        oppositeOrders: tl.height > bl.height && tr.height < br.height,
                        matchingSizes: near(tl.width,br.width) && near(tl.height,br.height)
                            && near(bl.width,tr.width) && near(bl.height,tr.height),
                        flippedPositions: near(tr.top,p.top+p.bottom-bl.bottom)
                            && near(tr.bottom,p.top+p.bottom-bl.top)
                            && near(br.top,p.top+p.bottom-tl.bottom)
                            && near(br.bottom,p.top+p.bottom-tl.top),
                        matchingGaps: bl.top > tl.bottom && br.top > tr.bottom
                            && near(bl.top-tl.bottom,br.top-tr.bottom),
                        insideHeight: [tl,bl,tr,br].every(b => b.top >= p.top-1 && b.bottom <= p.bottom+1),
                        behindText: Number(getComputedStyle(paper).zIndex) > Number(getComputedStyle(art).zIndex),
                        ignoresPointer: getComputedStyle(art).pointerEvents === 'none',
                        fitsScreen: document.documentElement.scrollWidth <= innerWidth,
                        backgrounds: tiles.map(tile => getComputedStyle(tile).backgroundColor)
                    };
                }''')
                backgrounds = layout.pop('backgrounds')
                self.assertEqual(backgrounds, ['rgba(0, 0, 0, 0)'] * 4)
                self.assertTrue(all(layout.values()), layout)
        self.page.emulate_media(forced_colors='active')
        self.assertFalse(self.page.locator('.story-arrangement').is_visible())
        self.page.emulate_media(forced_colors='none', media='print')
        self.assertFalse(self.page.locator('.story-arrangement').is_visible())

    def test_expanded_butterflies_have_nonoverlapping_targets(self):
        self.page.emulate_media(reduced_motion='reduce')
        for width in [320, 390, 701, 1050, 1440]:
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 900})
                self.page.wait_for_function("""() => {
                    const stage = document.querySelector('#tree-stage');
                    return stage.clientHeight >= parseFloat(stage.style.getPropertyValue('--butterfly-height'));
                }""")
                self.page.wait_for_timeout(50)
                geometry = self.page.locator('.butterfly').evaluate_all("""buttons => {
                    const stage = document.querySelector('#tree-stage').getBoundingClientRect();
                    const boxes = buttons.map(button => button.getBoundingClientRect());
                    return {
                        overlapping: boxes.some((a, i) => boxes.slice(i + 1).some(b =>
                            a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top)),
                        outside: boxes.some(b => b.left < stage.left || b.right > stage.right ||
                            b.top < stage.top || b.bottom > stage.bottom),
                        tooSmall: boxes.some(b => b.width < 44 || b.height < 44)
                    };
                }""")
                self.assertEqual(geometry, {'overlapping': False, 'outside': False, 'tooSmall': False})
        self.page.set_viewport_size({'width': 320, 'height': 900})
        last = self.page.locator('.butterfly[data-letter="ts"]')
        last.click()
        self.assertEqual(self.page.locator('#letter-heading').inner_text(), 'Ts')

    def test_navigation_deep_links_and_local_fonts(self):
        for route in ['write', 'script', 'story', 'tree']:
            self.navigate(route)
            self.assertEqual(self.page.locator('.site-header [aria-current="page"]').count(), 1)
            focused = '#latin-input' if route == 'write' else f'#{route}-view h1'
            self.assertTrue(self.page.locator(focused).evaluate('el => el === document.activeElement'))
        self.page.goto(BASE_URL + '/#write')
        self.assertTrue(self.page.locator('#latin-input').evaluate('el => el === document.activeElement'))
        self.page.goto(BASE_URL + '/#script')
        self.assertTrue(self.page.locator('#script-view').is_visible())
        loaded = self.page.evaluate("""async () => {
            await document.fonts.ready;
            return ['500 32px Cormorant', 'italic 500 32px Cormorant', '400 14px Syne']
                .map(font => document.fonts.check(font));
        }""")
        self.assertEqual(loaded, [True, True, True])

    def test_narrow_reflow_and_touch(self):
        touch_context = self.browser.new_context(viewport={'width': 320, 'height': 800}, has_touch=True, is_mobile=True)
        try:
            page = touch_context.new_page()
            for route in ['tree', 'write', 'script', 'story']:
                page.goto(BASE_URL + '/#' + route)
                page.locator(f'#{route}-view').wait_for(state='visible')
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            page.goto(BASE_URL + '/#tree')
            overlapping = page.locator('.butterfly').evaluate_all("""buttons => {
                const boxes = buttons.map(button => button.getBoundingClientRect());
                return boxes.some((a, i) => boxes.slice(i + 1).some(b =>
                    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top));
            }""")
            self.assertFalse(overlapping, 'Butterfly touch targets must not overlap')
            for index in [0, 4, 9]:
                target = page.locator('.butterfly').nth(index)
                tree_position = 'el => ({top: el.getBoundingClientRect().top + scrollY, left: el.getBoundingClientRect().left + scrollX})'
                tree_before = page.locator('.tree-art').evaluate(tree_position)
                target.tap(force=True)
                self.assertTrue(page.locator('#letter-note').is_visible())
                self.assertTrue(page.locator('#tree-subtitle').is_visible())
                bounds = page.locator('#letter-note').bounding_box()
                self.assertGreaterEqual(bounds['x'], 0)
                self.assertLessEqual(bounds['x'] + bounds['width'], 320)
                self.assertEqual(page.locator('.tree-art').evaluate(tree_position), tree_before)
                stage = page.locator('#tree-stage').bounding_box()
                self.assertGreaterEqual(bounds['y'], stage['y'] + stage['height'])
                page.locator('.close-note').tap()
        finally:
            touch_context.close()

    def test_typing_guide_is_plain_alphabetical_latin_reference(self):
        self.navigate('write')
        self.page.locator('#open-typing-guide').click()
        self.assertEqual(self.page.locator('.typing-guide-letters kbd').all_text_contents(), ['a', 'b', 'c', 'ch', 'd', 'dh', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'ny', 'o', 'p', 'ph', 'q', 'r', 's', 'sh', 't', 'ts', 'u', 'v', 'w', 'x', 'y', 'z'])
        self.assertEqual(self.page.locator('.typing-guide-vowels kbd').all_text_contents(), ['a', 'aa', 'e', 'ee', 'i', 'ii', 'o', 'oo', 'u', 'uu'])
        self.assertEqual(self.page.locator('.typing-guide-patterns kbd').all_text_contents(), ['b', 'ba', 'bi', 'bii', 'bba'])
        guide = self.page.locator('#typing-guide')
        self.assertFalse(guide.evaluate(r'el => /[\u0d00-\u0d7f]/u.test(el.textContent)'))
        for phrase in ['Dashed', 'review', 'pending', 'needs a form', 'Needs a decision']:
            self.assertNotIn(phrase.lower(), guide.inner_text().lower())
        self.assertEqual(self.page.locator('#write-view .example-strip').count(), 0)
        self.assertTrue(self.page.locator('kbd').evaluate_all("keys => keys.every(key => getComputedStyle(key).borderStyle === 'solid')"))
        self.assertFalse(guide.evaluate("el => el.matches(':modal')"))
        self.assertTrue(self.page.locator('.close-typing-guide').evaluate('el => el === document.activeElement'))
        bounds = self.page.locator('#script-output').bounding_box()
        self.assertLessEqual(bounds['x'] + bounds['width'], guide.bounding_box()['x'])
        self.page.locator('#latin-input').fill('ba bi bii')
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.locator('#latin-input').evaluate('el => el === document.activeElement'))
        self.assertEqual(self.page.locator('#latin-input').input_value(), 'ba bi bii')

    def test_typing_guide_modal_reflow_resize_and_route_cleanup(self):
        self.navigate('write')
        opener = self.page.locator('#open-typing-guide')
        opener.click()
        for width in [320, 390, 1200, 768, 1440]:
            self.page.set_viewport_size({'width': width, 'height': 700})
            self.page.wait_for_function("document.body.dataset.typingGuideMode === (innerWidth < 1200 ? 'modal' : 'docked')")
            self.assertEqual(self.page.locator('#typing-guide').evaluate("el => el.matches(':modal')"), width < 1200)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            self.assertTrue(self.page.locator('.typing-guide-content').evaluate('el => el.scrollWidth <= el.clientWidth'))
            self.assertTrue(self.page.locator('kbd').evaluate_all('keys => keys.every(key => parseFloat(getComputedStyle(key).fontSize) >= 20)'))
        self.page.set_viewport_size({'width': 320, 'height': 700})
        self.page.wait_for_function("document.querySelector('#typing-guide').matches(':modal')")
        self.page.locator('#latin-input').evaluate('el => el.focus()')
        self.assertTrue(self.page.evaluate("document.querySelector('#typing-guide').contains(document.activeElement)"))
        self.page.locator('.typing-guide-content').focus()
        self.page.keyboard.press('End')
        self.page.wait_for_function("document.querySelector('.typing-guide-content').scrollTop > 0")
        self.page.keyboard.press('Escape')
        self.page.wait_for_function("!document.body.dataset.typingGuideMode")
        self.assertEqual(opener.get_attribute('aria-expanded'), 'false')
        self.assertTrue(opener.evaluate('el => el === document.activeElement'))
        opener.click()
        self.page.evaluate("location.hash = 'script'")
        self.page.locator('#script-view').wait_for(state='visible')
        self.assertTrue(self.page.locator('#typing-guide').is_hidden())
        self.assertIsNone(self.page.locator('body').get_attribute('data-typing-guide-mode'))

    def test_typing_guide_accessibility_and_print(self):
        self.navigate('write')
        self.page.locator('#open-typing-guide').click()
        for width in [1440, 320]:
            self.page.set_viewport_size({'width': width, 'height': 1000})
            self.page.wait_for_function("document.body.dataset.typingGuideMode === (innerWidth < 1200 ? 'modal' : 'docked')")
            self.page.add_script_tag(path=os.environ['AXE_SCRIPT_PATH'])
            issues = self.page.evaluate("async () => (await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(issue => ({id:issue.id,nodes:issue.nodes.map(node=>node.target)}))")
            self.assertEqual(issues, [])
        self.page.emulate_media(media='print')
        self.assertTrue(self.page.locator('#typing-guide').is_hidden())
        self.assertEqual(self.page.locator('body').evaluate('el => getComputedStyle(el).paddingRight'), '0px')
        self.assertEqual(self.page.locator('.site-footer').evaluate('el => getComputedStyle(el).position'), 'fixed')

    def test_cached_previous_script_does_not_break_writing_page(self):
        root = Path(__file__).resolve().parents[1]
        requests = []

        class UpgradeHandler(SimpleHTTPRequestHandler):
            upgraded = False

            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root), **kwargs)

            def do_GET(self):
                requests.append(self.path)
                path = urlsplit(self.path).path
                if not self.upgraded and path in ['/', '/app.js']:
                    if path == '/':
                        content = b'<button id="motion-toggle">Pause</button><script type="module" src="app.js"></script>'
                    else:
                        content = b'document.querySelector("#motion-toggle").disabled = false; document.body.dataset.legacy = "loaded";'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html' if path == '/' else 'text/javascript')
                    self.send_header('Cache-Control', 'no-store' if path == '/' else 'public, max-age=31536000')
                    self.send_header('Content-Length', str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                    return
                super().do_GET()

            def log_message(self, format, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), UpgradeHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            address = f'http://127.0.0.1:{server.server_port}'
            self.page.goto(address)
            self.page.wait_for_function('document.body.dataset.legacy === "loaded"')
            UpgradeHandler.upgraded = True
            self.page.goto(address + '/?updated#write')
            self.page.locator('#write-view').wait_for(state='visible', timeout=5000)
            self.assertEqual(self.page.locator('body').get_attribute('data-view'), 'write')
            self.assertEqual(requests.count('/app.js'), 1)
            self.assertTrue(any(path.startswith('/app.js?') for path in requests))
            self.assertTrue(any(path.startswith('/styles.css?') for path in requests))
            self.page.locator('#latin-input').fill('Afaan Oromoo')
            self.page.locator('[data-route="tree"]').click()
            self.page.locator('[data-route="write"]').click()
            self.assertEqual(self.page.locator('#latin-input').input_value(), 'Afaan Oromoo')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_shuffled_reveals_yield_to_interaction_and_reduced_motion(self):
        self.page.clock.install(time=0)
        self.page.clock.pause_at(1000)
        self.page.reload()
        self.page.evaluate('Math.random = () => 0.5')
        self.page.clock.fast_forward(800)
        sequence = []
        for index in range(36):
            if index:
                self.page.clock.fast_forward(12500)
            selected = self.page.locator('.butterfly[aria-expanded="true"]')
            self.assertEqual(selected.count(), 1)
            sequence.append(selected.get_attribute('data-letter'))
            self.assertEqual(self.page.locator('#letter-note').get_attribute('data-reveal'), 'automatic')
            self.assertTrue(self.page.locator('#letter-note').is_visible())
            self.assertTrue(self.page.locator('#note-audio').is_visible())
            self.assertTrue(self.page.locator('#note-glyph').is_visible())
        self.assertEqual(len(set(sequence)), 36, 'Visit every confirmed standalone entry before repeating')
        self.page.clock.fast_forward(12500)
        self.assertNotEqual(self.page.locator('.butterfly[aria-expanded="true"]').get_attribute('data-letter'), sequence[-1])

        first = self.page.locator('.butterfly').first
        first.hover(force=True)
        manual_heading = self.page.locator('#letter-heading').inner_text()
        self.page.clock.fast_forward(20000)
        self.assertEqual(self.page.locator('#letter-heading').inner_text(), manual_heading)
        self.assertEqual(self.page.locator('#letter-note').get_attribute('data-reveal'), 'manual')
        stage = self.page.locator('#tree-stage').bounding_box()
        self.page.mouse.move(stage['x'] + stage['width'] * .5, stage['y'] + stage['height'] * .6)
        self.page.clock.fast_forward(12500)
        self.assertEqual(self.page.locator('#letter-note').get_attribute('data-reveal'), 'automatic')

        self.page.emulate_media(reduced_motion='reduce')
        self.page.wait_for_function("document.querySelector('#tree-stage').dataset.paused === 'true'")
        self.page.mouse.click(10, 10)
        self.page.clock.fast_forward(20000)
        self.assertTrue(self.page.locator('#letter-note').is_hidden())
        self.page.emulate_media(reduced_motion='no-preference')
        self.page.wait_for_function("document.querySelector('#tree-stage').dataset.paused === 'false'")
        self.page.clock.fast_forward(12500)
        self.assertTrue(self.page.locator('#letter-note').is_visible())
        self.navigate('write')
        self.page.locator('#latin-input').fill('Afaan Oromoo')
        self.page.clock.fast_forward(20000)
        self.assertTrue(self.page.locator('#letter-note').is_hidden())

        self.page.emulate_media(reduced_motion='reduce')
        self.navigate('tree')
        self.page.clock.fast_forward(20000)
        self.assertTrue(self.page.locator('#letter-note').is_hidden())
        self.assertEqual(first.evaluate('el => getComputedStyle(el).animationName'), 'none')
        self.assertEqual(first.locator('.wing-left').evaluate('el => getComputedStyle(el).animationName'), 'none')

    def test_landing_subtitle_follows_title_without_removed_notices(self):
        for width in [1440, 390, 320]:
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 1000})
                self.page.evaluate('document.fonts.ready')
                subtitle = self.page.locator('#tree-subtitle')
                self.page.wait_for_selector('#tree-subtitle[data-ready="true"]')
                self.assertEqual(subtitle.locator('.subtitle-accessible [lang="en"]').inner_text(), 'Afaan Oromoo in Malayalam')
                self.assertEqual(subtitle.locator('.subtitle-accessible [lang="ml"]').inner_text(), 'അഫാൻ ഓറോമോ, മലയാളത്തിൽ')
                self.assertTrue(subtitle.evaluate("el => el.previousElementSibling.id === 'tree-heading' && el.nextElementSibling.classList.contains('intro-copy')"))
                heading_bounds = self.page.locator('#tree-heading').bounding_box()
                subtitle_bounds = subtitle.bounding_box()
                copy_bounds = self.page.locator('.intro-copy').bounding_box()
                self.assertGreaterEqual(subtitle_bounds['y'], heading_bounds['y'] + heading_bounds['height'])
                self.assertLessEqual(subtitle_bounds['y'] + subtitle_bounds['height'], copy_bounds['y'])
                content = self.page.locator('#tree-view').text_content()
                self.assertNotIn('Hover over or select a butterfly to see its letter.', content)
                self.assertNotIn('Pronunciation recordings to come.', content)
                self.assertEqual(content.count('Afaan Oromoo in Malayalam'), 2)

    def test_selected_design_and_type_are_consistent_across_routes(self):
        self.assertEqual(self.page.locator('.ink-blot, .ink-definitions').count(), 0)
        for width in [1512, 768, 390, 320]:
            self.page.set_viewport_size({'width': width, 'height': 1000})
            h1_sizes = []
            for route in ['tree', 'write', 'script', 'story']:
                self.navigate(route)
                self.page.evaluate('document.fonts.ready')
                h1_sizes.append(self.page.locator(f'#{route}-view h1').evaluate('el => getComputedStyle(el).fontSize'))
                self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, route))
                header = self.page.locator('.site-header')
                self.assertIn('repeating-radial-gradient', header.evaluate('el => getComputedStyle(el).backgroundImage'))
                description = self.page.locator('.intro-copy' if route == 'tree' else '.story-lead' if route == 'story' else f'#{route}-view .page-intro p')
                self.assertEqual(description.evaluate('el => getComputedStyle(el).fontSize'), '16.8px')
                if route in ['tree', 'story']:
                    self.assertEqual(self.page.locator('body').evaluate('el => getComputedStyle(el).backgroundColor'), 'rgb(24, 10, 5)')
                    self.assertIn('repeating-radial-gradient', self.page.locator('body').evaluate('el => getComputedStyle(el).backgroundImage'))
            self.assertEqual(len(set(h1_sizes)), 1, (width, h1_sizes))
            self.assertEqual(h1_sizes[0], '96px' if width >= 768 else f'{max(68, width * .18):g}px')
            self.assertEqual(self.page.locator('#story-heading em').evaluate('''el => {
                const text = el.firstChild, range = document.createRange();
                range.setStart(text, text.textContent.lastIndexOf(' ') + 1);
                range.setEnd(text, text.length);
                return range.getClientRects().length;
            }'''), 1)
        self.assertEqual(self.page.locator('.site-header nav a').first.evaluate('el => getComputedStyle(el).fontSize'), '16.8px')
        self.assertEqual(self.page.locator('.typing-guide-content h3').first.evaluate('el => getComputedStyle(el).fontSize'), '25px')
        self.assertEqual(self.page.locator('#script-heading em').inner_text(), 'Oromoo')
        self.assertEqual(self.page.locator('#story-heading em').inner_text(), 'a bond uncovered.')
        self.assertTrue(self.page.locator('.letter-note').evaluate('el => ["borderTopLeftRadius","borderTopRightRadius","borderBottomLeftRadius","borderBottomRightRadius"].every(corner => getComputedStyle(el)[corner] === "5%") && getComputedStyle(el,"::before").content !== "none" && getComputedStyle(el,"::before").pointerEvents === "none"'))
        self.assertTrue(self.page.locator('.letter-tile').evaluate_all('els => els.every(el => getComputedStyle(el).backgroundColor === "rgba(0, 0, 0, 0)" || getComputedStyle(el).backgroundColor === "rgb(255, 255, 255)" )'))

    def test_brown_page_titles_and_single_line_script_heading(self):
        for width in [1440, 1024, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            for route, title in [('write', 'Write your own.'), ('script', 'The Oromoo alphabet')]:
                with self.subTest(width=width, route=route):
                    self.navigate(route)
                    self.page.evaluate('document.fonts.ready')
                    heading = self.page.locator(f'#{route}-heading')
                    self.assertEqual(heading.inner_text(), title)
                    gradient = heading.locator('.page-title-gradient')
                    background = gradient.evaluate('el=>getComputedStyle(el).backgroundImage')
                    self.assertIn('linear-gradient', background)
                    self.assertIn('rgb(24, 10, 5)', background)
                    self.assertIn('rgb(116, 72, 42)', background)
                    self.assertEqual(gradient.evaluate("el=>getComputedStyle(el,'::selection').webkitTextFillColor"), 'rgb(24, 10, 5)')
                    self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
                    if route == 'script' and width >= 1024:
                        self.assertEqual(gradient.evaluate('''el=>{
                            const range=document.createRange(); range.selectNodeContents(el);
                            return new Set([...range.getClientRects()].map(rect=>Math.round(rect.top))).size;
                        }'''), 1)
        for route in ['write', 'script']:
            self.navigate(route)
            gradient = self.page.locator(f'#{route}-heading .page-title-gradient')
            self.page.emulate_media(forced_colors='active')
            self.assertEqual(gradient.evaluate('el=>getComputedStyle(el).backgroundImage'), 'none')
            self.assertNotEqual(gradient.evaluate('el=>getComputedStyle(el).webkitTextFillColor'), 'rgba(0, 0, 0, 0)')
            self.page.emulate_media(forced_colors='none', media='print')
            self.assertEqual(gradient.evaluate('el=>getComputedStyle(el).backgroundImage'), 'none')
            self.assertEqual(gradient.evaluate('el=>getComputedStyle(el).webkitTextFillColor'), 'rgb(0, 0, 0)')
            self.page.emulate_media(media='screen')

    def test_script_grid_is_unfolded_and_speakers_are_blue_icon_only(self):
        self.navigate('script')
        cards = self.page.locator('.letter-tile')
        self.assertEqual(cards.count(), 52)
        self.assertTrue(cards.evaluate_all('els => els.every(el => getComputedStyle(el).clipPath === "none" && getComputedStyle(el).borderTopLeftRadius === "0px" && getComputedStyle(el,"::before").content === "none")'))
        self.assertIn(self.page.locator('#alphabet-grid').evaluate('el => getComputedStyle(el).columnGap'), ['normal', '0px'])
        speakers = cards.locator('.audio-button')
        self.assertTrue(speakers.evaluate_all('els => els.every(el => !el.textContent.trim() && el.querySelector("svg") && el.getAttribute("aria-label").startsWith("Play pronunciation of ") && getComputedStyle(el).color === "rgb(20, 71, 255)" && el.getBoundingClientRect().width >= 44 && el.getBoundingClientRect().height >= 44)'))
        self.assertEqual(speakers.locator(':scope > span').count(), 0)
        self.assertNotIn('Listen', self.page.locator('#script-view').inner_text())

    def test_only_first_script_speaker_gently_pulses_for_fifteen_seconds(self):
        self.page.goto(BASE_URL + '/#script')
        first = self.page.locator('#alphabet-grid .audio-button svg').first
        first.wait_for(state='visible')
        timing = first.evaluate('''el => {
            const animation = el.getAnimations()[0];
            const timing = animation.effect.getComputedTiming();
            animation.pause(); animation.currentTime = 750;
            return {duration: timing.duration, iterations: timing.iterations, endTime: timing.endTime};
        }''')
        self.assertEqual(timing, {'duration':1500, 'iterations':10, 'endTime':15000})
        self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        self.assertAlmostEqual(first.evaluate('el => new DOMMatrixReadOnly(getComputedStyle(el).transform).a'), 1.08, places=3)
        self.assertTrue(self.page.locator('.letter-tile .audio-button svg').evaluate_all('els => els.slice(1).every(el => el.getAnimations().length === 0)'))
        first.evaluate('el => el.getAnimations()[0].currentTime = 15001')
        self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        self.assertEqual(first.evaluate('el => getComputedStyle(el).transform'), 'none')
        self.page.emulate_media(reduced_motion='reduce')
        self.assertEqual(first.evaluate('el => getComputedStyle(el).animationName'), 'none')

    def test_shared_small_text_across_routes_and_viewports(self):
        selectors = {
            'tree': ['.exhibit-bottom .script-link-label', '#note-audio span'],
            'write': ['label[for="latin-input"]', '#script-output-heading', '#save-draft', '#clear-input', '#open-typing-guide', '#print-writing'],
            'script': ['#print-script .script-link-label', '#speaker-hint-text'],
            'story': [],
        }
        for width in [1440, 900, 390, 320]:
            self.page.set_viewport_size({'width': width, 'height': 1000})
            for route, labels in selectors.items():
                self.navigate(route)
                if route == 'tree':
                    self.page.locator('.butterfly').first.focus()
                    self.page.locator('#letter-note').wait_for(state='visible')
                for selector in ['.site-footer p', *labels]:
                    with self.subTest(width=width, route=route, selector=selector):
                        label = self.page.locator(selector)
                        self.assertTrue(label.is_visible())
                        self.assertEqual(label.evaluate('el=>getComputedStyle(el).fontSize'), '14px')

    def test_chart_print_button_and_small_underlined_script_link(self):
        link = self.page.locator('.exhibit-bottom > a')
        self.assertEqual(link.locator('.script-link-label').inner_text(), 'See the script')
        self.assertEqual(link.evaluate('el => getComputedStyle(el).fontSize'), '14px')
        self.assertEqual(link.evaluate('el => getComputedStyle(el).borderTopWidth'), '0px')
        self.assertEqual(link.evaluate('el => getComputedStyle(el).paddingLeft'), '0px')
        self.assertGreaterEqual(link.bounding_box()['height'], 44)
        self.assertEqual(link.evaluate('el => getComputedStyle(el).backgroundColor'), 'rgba(0, 0, 0, 0)')
        label = link.locator('.script-link-label')
        self.assertEqual(label.evaluate('el => getComputedStyle(el).textDecorationLine'), 'underline')
        arrow = link.locator('[aria-hidden="true"]')
        self.assertEqual(arrow.inner_text(), '↗')
        self.assertEqual(arrow.evaluate('el => getComputedStyle(el).fontSize'), '16.8px')
        self.assertEqual(arrow.evaluate('el => getComputedStyle(el).borderTopWidth'), '0px')
        self.assertEqual(arrow.evaluate('el => getComputedStyle(el).borderTopLeftRadius'), '0px')
        link.hover()
        self.assertEqual(link.evaluate('el => getComputedStyle(el).textDecorationLine'), 'none')
        self.assertEqual(link.locator('.script-link-label').evaluate('el => getComputedStyle(el).textDecorationLine'), 'underline')
        self.assertEqual(link.locator('[aria-hidden="true"]').evaluate('el => getComputedStyle(el).textDecorationLine'), 'none')
        self.page.keyboard.press('Tab')
        link.focus()
        self.assertTrue(link.evaluate('el => el.matches(":focus-visible") && getComputedStyle(el).outlineStyle !== "none"'))
        link.press('Enter')
        self.page.locator('#script-view').wait_for(state='visible')
        action = self.page.locator('#print-script')
        self.assertEqual(action.locator('.script-link-label').inner_text(), 'Print the script')
        for property in ['fontSize', 'fontFamily', 'fontWeight', 'lineHeight', 'gap', 'borderTopWidth', 'paddingLeft', 'backgroundColor', 'textDecorationLine']:
            self.assertEqual(action.evaluate('(el,key)=>getComputedStyle(el)[key]', property), link.evaluate('(el,key)=>getComputedStyle(el)[key]', property), property)
        self.assertEqual(action.locator('.script-link-label').evaluate('el=>getComputedStyle(el).textDecorationLine'), 'underline')
        self.assertEqual(action.locator('[aria-hidden="true"]').evaluate('el=>getComputedStyle(el).textDecorationLine'), 'none')
        self.page.evaluate('window.print=()=>window.printRequested=true')
        action.focus()
        action.press('Enter')
        self.assertTrue(self.page.evaluate('window.printRequested'))
        for width in [1512, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            button = self.page.locator('#print-script').bounding_box()
            grid = self.page.locator('#alphabet-grid').bounding_box()
            self.assertAlmostEqual(grid['y'] - button['y'] - button['height'], 16, delta=1)
            self.assertTrue(self.page.locator('#print-script').evaluate('el => el.parentElement.classList.contains("alphabet-toolbar")'))
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_script_description_and_shared_title_typography(self):
        home = self.page.locator('#tree-heading')
        properties = ['fontSize', 'fontFamily', 'fontWeight', 'letterSpacing', 'lineHeight']
        italic_weight = home.locator('em').evaluate('el=>getComputedStyle(el).fontWeight')
        for width in [1440, 1366, 1220, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            expected = home.evaluate('(el,keys)=>Object.fromEntries(keys.map(key=>[key,getComputedStyle(el)[key]]))', properties)
            for route in ['write', 'script']:
                self.navigate(route)
                heading = self.page.locator(f'#{route}-heading')
                self.assertEqual(heading.evaluate('(el,keys)=>Object.fromEntries(keys.map(key=>[key,getComputedStyle(el)[key]]))', properties), expected)
                self.assertEqual(heading.locator('em').evaluate('el=>getComputedStyle(el).fontWeight'), italic_weight)
        description = self.page.locator('.script-intro p')
        self.assertEqual(description.inner_text(), 'Afaan Oromoo in Latin letters, alongside its new Malayalam form.\nSee the letters here, then write something of your own.')
        self.assertEqual(description.locator('em').all_text_contents(), ['Afaan Oromoo', 'Malayalam'])
        self.assertEqual(description.locator('br').count(), 1)
        self.assertTrue(description.locator('em').evaluate_all('nodes=>nodes.every(el=>getComputedStyle(el).fontStyle==="italic")'))
        self.assertEqual(self.page.locator('#script-view h2').evaluate_all('nodes=>[...new Set(nodes.map(el=>getComputedStyle(el).fontSize))]'), ['28px'])

    def test_title_reference_glyphs_render_identically_at_both_pixel_densities(self):
        for density in [1, 2]:
            with self.browser.new_context(viewport={'width':1366, 'height':900}, device_scale_factor=density) as context:
                page = context.new_page()
                page.on('pageerror', lambda error: self.errors.append(str(error)))
                page.goto(BASE_URL)
                page.wait_for_function("document.querySelectorAll('.butterfly').length === 36")
                page.evaluate('document.fonts.ready')
                for width in [1366, 390]:
                    page.set_viewport_size({'width':width, 'height':900})
                    for italic in [False, True]:
                        references = []
                        for route in ['tree', 'script', 'write']:
                            page.locator(f'[data-route="{route}"]').click()
                            page.locator(f'#{route}-view').wait_for(state='visible')
                            heading = page.locator(f'#{route}-heading')
                            original = heading.evaluate('el=>({html:el.innerHTML,style:el.getAttribute("style")})')
                            # Normalize colors and position while preserving each title's typography.
                            page.add_style_tag(content='.page-title em::before { content: none !important; }')
                            heading.evaluate('''(el,italic)=>{
                                el.innerHTML=italic?'<em>Hh</em>':'Hh';
                                Object.assign(el.style,{position:'fixed',left:'0',top:'0',margin:'0',padding:'0',width:'max-content',background:'white',color:'black',webkitTextFillColor:'black',zIndex:'100'});
                                const bounds=el.getBoundingClientRect();
                                el.style.width=Math.ceil(bounds.width)+'px';
                                el.style.height=Math.ceil(bounds.height)+'px';
                            }''', italic)
                            references.append(heading.screenshot())
                            heading.evaluate('''(el,original)=>{el.innerHTML=original.html;if(original.style===null)el.removeAttribute('style');else el.setAttribute('style',original.style);}''', original)
                        self.assertEqual(references[0], references[1], (density, width, italic, 'script title glyphs differ'))
                        self.assertEqual(references[0], references[2], (density, width, italic, 'writing title glyphs differ'))

    def test_speaker_hint_is_small_dismissible_and_stays_dismissed(self):
        self.assertTrue(self.page.locator('.speaker-hint').is_hidden())
        self.page.goto(BASE_URL + '/#script')
        hint = self.page.locator('.speaker-hint')
        self.assertEqual(hint.locator('span').inner_text(), 'Hear the letter')
        self.assertEqual(hint.count(), 1)
        first = self.page.locator('#alphabet-grid .audio-button').first
        self.assertEqual(first.get_attribute('aria-describedby'), 'speaker-hint-text')
        for width in [2000, 1512, 1050, 768, 480, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.page.evaluate('document.fonts.ready')
            self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            bounds = hint.bounding_box()
            close_bounds = hint.get_by_role('button', name='Close pronunciation hint').bounding_box()
            self.assertAlmostEqual(close_bounds['y'] - bounds['y'], 3, delta=1)
            self.assertAlmostEqual(bounds['x'] + bounds['width'] - close_bounds['x'] - close_bounds['width'], 3, delta=1)
            self.assertEqual(hint.locator('#speaker-hint-text').evaluate('el => getComputedStyle(el).fontSize'), self.page.locator('#print-script').evaluate('el => getComputedStyle(el).fontSize'))
            icon = first.locator('svg').bounding_box()
            grid = self.page.locator('#alphabet-grid').bounding_box()
            self.assertLessEqual(bounds['height'], 60)
            self.assertLessEqual(bounds['x'] + bounds['width'], grid['x'] - 8)
            self.assertAlmostEqual(bounds['y'] + bounds['height'] / 2, icon['y'] + icon['height'] / 2, delta=1)
            self.assertEqual(hint.evaluate('el => getComputedStyle(el).borderTopLeftRadius'), '8px')
            self.assertTrue(hint.evaluate('el => !el.closest(".alphabet-grid")'))
            needle = hint.evaluate('el => parseFloat(getComputedStyle(el, "::before").borderLeftWidth)')
            self.assertGreater(needle, 0)
            self.assertAlmostEqual(bounds['x'] + bounds['width'] + needle, icon['x'] - 6, delta=2)
            self.assertLessEqual(bounds['x'] + bounds['width'], width)
            self.assertGreaterEqual(bounds['x'], 0)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        close = hint.get_by_role('button', name='Close pronunciation hint')
        self.assertGreaterEqual(close.bounding_box()['width'], 24)
        self.assertGreaterEqual(close.bounding_box()['height'], 24)
        close.focus()
        close.press('Enter')
        self.assertTrue(hint.is_hidden())
        self.assertIsNone(first.get_attribute('aria-describedby'))
        self.assertEqual(first.locator('svg').evaluate('el => getComputedStyle(el).animationName'), 'none')
        self.assertTrue(self.page.locator('#alphabet-grid h3').first.evaluate('el => el === document.activeElement'))
        self.assertEqual(self.page.locator('.script-reference').evaluate('el => getComputedStyle(el).marginInlineStart'), '0px')
        self.assertEqual(len(self.page.locator('#alphabet-grid').evaluate('el => getComputedStyle(el).gridTemplateColumns.split(" ")')), 2)
        self.navigate('tree')
        self.navigate('script')
        self.assertTrue(hint.is_hidden())
        self.page.reload()
        self.assertTrue(hint.is_visible())
        hint.get_by_role('button', name='Close pronunciation hint').click()
        self.assertTrue(hint.is_hidden())

    def test_speaker_hint_escape_reduced_motion_and_print(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.navigate('script')
        hint = self.page.locator('.speaker-hint')
        self.assertTrue(hint.is_visible())
        self.assertEqual(self.page.locator('#alphabet-grid .audio-button svg').first.evaluate('el => getComputedStyle(el).animationName'), 'none')
        self.page.emulate_media(media='print')
        self.assertTrue(hint.is_hidden())
        self.assertEqual(self.page.locator('.script-reference').evaluate('el => getComputedStyle(el).marginInlineStart'), '0px')
        self.assertEqual(len(self.page.locator('#alphabet-grid').evaluate('el => getComputedStyle(el).gridTemplateColumns.split(" ")')), 6)
        self.page.emulate_media(media='screen', forced_colors='active')
        self.assertTrue(hint.is_visible())
        self.assertNotEqual(hint.evaluate('el => getComputedStyle(el).backgroundColor'), hint.evaluate('el => getComputedStyle(el).color'))
        self.assertNotEqual(hint.evaluate('el => getComputedStyle(el, "::before").borderLeftColor'), hint.evaluate('el => getComputedStyle(el, "::after").borderLeftColor'))
        self.page.keyboard.press('Escape')
        self.assertTrue(hint.is_hidden())
        self.assertTrue(self.page.locator('#script-heading').evaluate('el => el === document.activeElement'))

    def test_typed_malayalam_uses_manjari_without_changing_latin_type(self):
        self.navigate('write')
        client = self.context.new_cdp_session(self.page)
        client.send('DOM.enable')
        client.send('CSS.enable')
        for value, converted in [('മലയാളത്തിൽ', 'മലയാളത്തിൽ'), ('Afaan', 'അഫാന്')]:
            self.page.locator('#latin-input').fill(value)
            self.page.evaluate('document.fonts.ready')
            self.assertEqual(self.page.locator('#script-output').inner_text(), converted)
            root = client.send('DOM.getDocument')['root']['nodeId']
            node = client.send('DOM.querySelector', {'nodeId':root, 'selector':'#script-output'})['nodeId']
            fonts = client.send('CSS.getPlatformFontsForNode', {'nodeId':node})['fonts']
            self.assertTrue(fonts)
            self.assertTrue(all('Manjari-Thin' in font['postScriptName'] for font in fonts), fonts)
        self.assertEqual(self.page.locator('#latin-input').evaluate("el=>getComputedStyle(el).fontFamily.split(',')[0].trim()"), 'Cormorant')
        for selector in ['#latin-input', '#script-output']:
            self.assertIn('Manjari', self.page.locator(selector).evaluate('el => getComputedStyle(el).fontFamily'))
            self.assertEqual(self.page.locator(selector).evaluate('el => getComputedStyle(el).fontSynthesis'), 'none')
        client.detach()

    def test_subtitle_helix_colours_graphemes_keyboard_pause_and_reduced_motion(self):
        subtitle = self.page.locator('#tree-subtitle')
        self.page.wait_for_selector('#tree-subtitle[data-ready="true"]')
        subtitle.focus()
        subtitle.press('Enter')
        self.assertEqual(subtitle.get_attribute('data-paused'), 'true')
        self.assertEqual(subtitle.get_attribute('aria-label'), 'Resume letter animation')
        clusters = subtitle.locator('[lang="ml"] .subtitle-glyph').all_text_contents()
        for cluster in ['ത്തി', 'ഫാ', 'റോ']:
            self.assertIn(cluster, clusters)
        self.assertEqual(''.join(clusters), 'അഫാൻഓറോമോ,മലയാളത്തിൽ')
        self.assertEqual(subtitle.locator('.subtitle-visual').get_attribute('aria-hidden'), 'true')
        for time, language, neutral in [(1000, 'en', True), (4400, 'en', False), (5400, 'ml', False), (7500, 'ml', True), (12400, 'ml', False), (13200, 'en', False), (15000, 'en', True)]:
            subtitle.evaluate('(el, time) => el.getAnimations({subtree:true}).forEach(animation => animation.currentTime = time)', time)
            self.page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            glyph = subtitle.locator(f'.subtitle-face[lang="{language}"] .subtitle-glyph').first
            self.assertEqual(glyph.evaluate('el => getComputedStyle(el).webkitTextFillColor'), 'rgb(244, 238, 232)' if neutral else 'rgba(0, 0, 0, 0)', (time, language))
            self.assertGreater(float(glyph.evaluate('el => getComputedStyle(el).opacity')), 0)
        subtitle.press('Space')
        self.assertEqual(subtitle.get_attribute('data-paused'), 'false')
        self.page.emulate_media(reduced_motion='reduce')
        self.page.wait_for_function('document.querySelector("#tree-subtitle").disabled')
        self.assertTrue(subtitle.is_disabled())
        self.assertTrue(subtitle.locator('.subtitle-glyph').evaluate_all('els => els.every(el => getComputedStyle(el).animationName === "none" && getComputedStyle(el).opacity === "1" && getComputedStyle(el).transform === "none")'))

    def test_typeset_malayalam_uses_real_thin_font_without_filtering_drawings(self):
        self.page.wait_for_selector('#tree-subtitle[data-ready="true"]')
        client = self.context.new_cdp_session(self.page)
        client.send('DOM.enable')
        client.send('CSS.enable')
        for route, selector in [('tree', '.subtitle-face[lang="ml"] .subtitle-glyph'), ('write', '.output-placeholder')]:
            self.navigate(route)
            self.page.evaluate('document.fonts.ready')
            root = client.send('DOM.getDocument')['root']['nodeId']
            node = client.send('DOM.querySelector', {'nodeId': root, 'selector': selector})['nodeId']
            fonts = client.send('CSS.getPlatformFontsForNode', {'nodeId': node})['fonts']
            self.assertEqual([font['postScriptName'] for font in fonts], ['Manjari-Thin'])
            self.assertIn('subtitle-fine-strokes', self.page.locator(selector).first.evaluate('el => getComputedStyle(el).filter'))
        client.detach()
        self.navigate('script')
        self.assertTrue(self.page.locator('.tile-glyph img').evaluate_all('els => els.every(el => getComputedStyle(el).filter === "none")'))
        self.page.emulate_media(forced_colors='active')
        self.assertEqual(self.page.locator('.output-placeholder').evaluate('el => getComputedStyle(el).filter'), 'none')

    def test_approved_copy_and_noninteractive_invitation(self):
        self.assertEqual(self.page.locator('.wordmark').inner_text(), 'In other words')
        self.assertEqual(' '.join(self.page.locator('#tree-heading').inner_text().split()), 'In other words')
        self.assertEqual(self.page.locator('.intro-copy').inner_text(), "Languages evolve as they lend and borrow.\nHere's Afaan Oromoo, the mouth of the Oromoo people of Ethiopia, reimagined in Malayalam from Southern India.")
        self.assertEqual(self.page.locator('.intro-copy em').all_text_contents(), ['Afaan Oromoo', 'Malayalam'])
        self.assertEqual(self.page.locator('#motion-toggle').count(), 0)
        self.assertEqual(self.page.locator('.scene-invitation').count(), 0)
        self.assertNotIn('chase a butterfly', self.page.locator('#tree-view').inner_text())
        self.assertIn('See the script', self.page.locator('.exhibit-bottom > a').inner_text())
        self.assertIn('cursor-pen-v4.png', self.page.locator('body').evaluate('el => getComputedStyle(el).cursor'))
        for selector in ['nav a', '.butterfly']:
            self.assertEqual(self.page.locator(selector).first.evaluate('el => getComputedStyle(el).cursor'), 'pointer')
        for route in ['tree', 'write', 'script', 'story']:
            self.navigate(route)
            self.assertTrue(self.page.locator('.site-footer').is_visible())
            self.assertIn('© 2026 Ardhra Sivasankaran', self.page.locator('.site-footer').inner_text())
        self.navigate('write')
        self.assertNotIn('The old and the new', self.page.locator('#write-view').inner_text())
        self.assertEqual(self.page.locator('#write-heading').evaluate('el => getComputedStyle(el).color'), 'rgb(24, 10, 5)')
        for selector in ['label[for="latin-input"]', '#script-output-heading']:
            self.assertEqual(self.page.locator(selector).evaluate('el => getComputedStyle(el).color'), 'rgb(20, 71, 255)')
        self.assertEqual(self.page.locator('#latin-input').get_attribute('placeholder'), 'Start typing')
        self.assertEqual(self.page.locator('label[for="latin-input"]').inner_text(), 'Latin script')
        self.assertEqual(self.page.locator('#input-help').count(), 0)
        self.assertIsNone(self.page.locator('#latin-input').get_attribute('aria-describedby'))
        self.assertEqual(self.page.locator('#writing-status').inner_text(), '')
        self.assertEqual(self.page.locator('#latin-input').evaluate('el => getComputedStyle(el).cursor'), 'text')
        self.assertEqual(self.page.locator('#script-output-heading').inner_text(), 'Preview')
        self.assertEqual(self.page.locator('#script-output').inner_text(), 'എഴുതുക')
        self.assertEqual(self.page.locator('.output-placeholder').get_attribute('lang'), 'ml')
        self.page.locator('#latin-input').click()
        self.assertEqual(self.page.locator('#latin-input').evaluate('el => getComputedStyle(el).outlineStyle'), 'none')
        self.assertTrue(self.page.locator('#latin-input').evaluate('el => el === document.activeElement'))
        self.page.keyboard.press('Shift+Tab')
        self.assertNotEqual(self.page.locator(':focus').evaluate('el => getComputedStyle(el).outlineStyle'), 'none')
        self.navigate('script')
        self.assertEqual(self.page.locator('#alphabet-heading').inner_text(), 'The old and the new')
        heading = self.page.locator('#alphabet-heading').bounding_box()
        grid = self.page.locator('#alphabet-grid').bounding_box()
        self.assertLessEqual(heading['y'] + heading['height'], grid['y'])

    def test_brown_page_selection_is_purple_with_white_text(self):
        selection = self.page.locator('.intro-copy').evaluate("el => { const style = getComputedStyle(el, '::selection'); return {background: style.backgroundColor, color: style.color}; }")
        self.assertEqual(selection, {'background': 'rgb(166, 0, 255)', 'color': 'rgb(255, 255, 255)'})
        self.navigate('write')
        self.assertEqual(self.page.locator('#latin-input').evaluate("el => getComputedStyle(el, '::selection').backgroundColor"), 'rgb(173, 255, 0)')

    def test_landing_gradient_has_readable_selection_and_forced_colors(self):
        heading = self.page.locator('#tree-heading')
        gradient = heading.locator('.title-gradient')
        background = gradient.evaluate('el => getComputedStyle(el).backgroundImage')
        self.assertIn('linear-gradient', background)
        self.assertIn('rgb(184, 51, 255)', background)
        self.assertIn('rgb(173, 255, 0)', background)
        self.assertIn('110deg', background)
        self.assertEqual(heading.evaluate('el => getComputedStyle(el).backgroundImage'), 'none')
        self.assertEqual(self.page.locator('#tree-heading em').evaluate('el => getComputedStyle(el).backgroundImage'), 'none')
        for selector in ['#tree-heading', '.title-gradient', '#tree-heading em']:
            self.assertEqual(self.page.locator(selector).evaluate("el => getComputedStyle(el, '::selection').webkitTextFillColor"), 'rgb(255, 255, 255)')
        self.page.emulate_media(forced_colors='active')
        self.assertEqual(heading.evaluate('el => getComputedStyle(el).backgroundImage'), 'none')
        self.assertEqual(gradient.evaluate('el => getComputedStyle(el).backgroundImage'), 'none')
        self.assertNotEqual(gradient.evaluate('el => getComputedStyle(el).webkitTextFillColor'), 'rgba(0, 0, 0, 0)')
        self.page.emulate_media(forced_colors='none', media='print')
        self.assertEqual(heading.evaluate('el => getComputedStyle(el).backgroundImage'), 'none')
        self.assertEqual(gradient.evaluate('el => getComputedStyle(el).webkitTextFillColor'), 'rgb(0, 0, 0)')

    def test_wrapped_title_matches_the_original_single_line_gradient(self):
        self.page.evaluate('document.body.style.background = "black"')
        heading = self.page.locator('#tree-heading')

        def sample_words():
            boxes = heading.evaluate('''el => {
                const origin=el.getBoundingClientRect(), run=el.querySelector('.title-gradient');
                return [[run.firstChild,0,2],[run.firstChild,3,8],[run.querySelector('em').firstChild,0,5]].map(([node,start,end]) => {
                    const range=document.createRange(); range.setStart(node,start); range.setEnd(node,end);
                    const box=range.getBoundingClientRect();
                    return {x:box.x-origin.x,y:box.y-origin.y,width:box.width,height:box.height};
                });
            }''')
            encoded = base64.b64encode(heading.screenshot()).decode()
            return self.page.evaluate('''async ({encoded,boxes}) => {
                    const image = new Image(); image.src = `data:image/png;base64,${encoded}`; await image.decode();
                    const canvas = document.createElement('canvas'); canvas.width=image.width; canvas.height=image.height;
                    const context=canvas.getContext('2d'); context.drawImage(image,0,0);
                    const pixels=context.getImageData(0,0,image.width,image.height).data;
                    return boxes.map(box => {
                        const bands=[[],[],[]];
                        // Sample glyph centres so adjacent lines cannot contaminate the colours.
                        for(let y=Math.max(0,Math.floor(box.y+box.height*.2));y<Math.min(image.height,Math.ceil(box.y+box.height*.7));y++) {
                            for(let x=Math.max(0,Math.floor(box.x));x<Math.min(image.width,Math.ceil(box.x+box.width));x++) {
                                const index=(y*image.width+x)*4;
                                const [r,g,b]=pixels.slice(index,index+3);
                                if(Math.max(r,g,b)<120) continue;
                                const band=Math.min(2,Math.max(0,Math.floor((x-box.x)/box.width*3)));
                                bands[band].push((g-b)/(r+g+b));
                            }
                        }
                        return bands.map(values=>values.reduce((sum,value)=>sum+value,0)/values.length);
                    });
                }''', {'encoded':encoded, 'boxes':boxes})

        for width in [1440, 700, 390, 320]:
            with self.subTest(width=width):
                self.page.set_viewport_size({'width':width, 'height':1000})
                self.page.evaluate('document.fonts.ready')
                wrapped = sample_words()
                font_size = heading.evaluate('el=>getComputedStyle(el).fontSize')
                reference = self.page.add_style_tag(content=f'''
                    #tree-heading {{ width:max-content; max-width:none; white-space:nowrap; font-size:{font_size}; }}
                    #tree-heading br {{ display:none; }}
                    #tree-heading em::before {{ content:' '; }}
                    #tree-heading .title-gradient {{
                        background:linear-gradient(110deg,#b833ff,var(--lime));
                        background-clip:text; -webkit-background-clip:text;
                        box-decoration-break:clone; -webkit-box-decoration-break:clone;
                    }}
                ''')
                try:
                    single_line = sample_words()
                finally:
                    reference.evaluate('el=>el.remove()')
                for actual_word, expected_word in zip(wrapped, single_line):
                    for actual_band, expected_band in zip(actual_word, expected_word):
                        self.assertAlmostEqual(actual_band, expected_band, delta=.025)
                means = [sum(bands)/3 for bands in wrapped]
                self.assertLess(means[0], means[1] - .1)
                self.assertLess(means[1], means[2] - .1)

    def test_selected_landing_type_spacing_and_raised_left_content(self):
        for width, height in [(1440, 900), (1512, 800), (1512, 982)]:
            with self.subTest(width=width, height=height):
                self.page.set_viewport_size({'width': width, 'height': height})
                self.page.evaluate('document.fonts.ready')
                heading = self.page.locator('#tree-heading')
                self.assertAlmostEqual(float(heading.evaluate('el => parseFloat(getComputedStyle(el).fontSize)')), 96, delta=.01)
                for selector, property, expected in [('#tree-heading', 'marginBottom', 22 * 1.2), ('.exhibit-subtitle', 'marginBottom', 16 * 1.2), ('.exhibit-bottom', 'marginTop', 16), ('.exhibit-subtitle', 'fontSize', 26.4), ('.intro-copy', 'fontSize', 16.8)]:
                    self.assertAlmostEqual(float(self.page.locator(selector).evaluate('(el, key) => parseFloat(getComputedStyle(el)[key])', property)), expected, delta=.01)
                self.assertAlmostEqual(heading.bounding_box()['y'], height * .43 * .8, delta=1)
                self.assertAlmostEqual(float(self.page.locator('.exhibit-bottom > a').evaluate('el => parseFloat(getComputedStyle(el).fontSize)')), 14, delta=.01)
                self.assertEqual(self.page.locator('.exhibit-intro .exhibit-bottom > a').count(), 1)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)

    def test_tree_copyright_is_centered_below_content(self):
        for width, height in [(2000, 1200), (1440, 1000), (1000, 900), (390, 844), (320, 640)]:
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': height})
                self.page.evaluate('document.fonts.ready')
                self.page.wait_for_function('document.documentElement.scrollWidth <= innerWidth')
                footer = self.page.locator('.site-footer p')
                footer_bounds = footer.bounding_box()
                tree = self.page.locator('.tree-stage').bounding_box()
                self.assertGreaterEqual(footer_bounds['y'], tree['y'] + tree['height'])
                self.assertEqual(footer.evaluate('el => getComputedStyle(el).textAlign'), 'center')
                self.assertAlmostEqual(footer_bounds['x'] + footer_bounds['width'] / 2, self.page.evaluate('document.documentElement.clientWidth') / 2, delta=1)
                self.assertEqual(footer.evaluate('el => getComputedStyle(el).fontSize'), '14px')
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)

    def test_copyright_follows_content_and_scrolls_on_every_route(self):
        for width, height in [(1440, 900), (1280, 650), (390, 844), (320, 640)]:
            self.page.set_viewport_size({'width': width, 'height': height})
            for route in ['tree', 'write', 'script', 'story']:
                with self.subTest(width=width, route=route):
                    self.navigate(route)
                    self.page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
                    footer = self.page.locator('.site-footer')
                    self.assertEqual(footer.inner_text(), '© 2026 Ardhra Sivasankaran. Hand-drawn script and artwork. No copying or AI training.')
                    self.assertTrue(footer.is_visible())
                    self.assertEqual(footer.evaluate('el => getComputedStyle(el).position'), 'static')
                    self.assertLess(float(footer.evaluate('el => parseFloat(getComputedStyle(el).fontSize)')), 16)
                    before = footer.bounding_box()
                    if route == 'script':
                        self.assertGreaterEqual(before['y'], height)
                    self.page.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
                    main = self.page.locator('main').bounding_box()
                    after = footer.bounding_box()
                    scroll_y = self.page.evaluate('window.scrollY')
                    self.assertAlmostEqual(before['y'] - after['y'], scroll_y, delta=1)
                    self.assertGreaterEqual(after['y'], 0)
                    self.assertLessEqual(after['y'] + after['height'], height + 1)
                    self.assertLessEqual(main['y'] + main['height'], after['y'] + 1)

    def test_cursor_uses_reduced_png_at_both_pixel_ratios(self):
        for scale in [1, 2]:
            with self.subTest(pixel_ratio=scale):
                context = self.browser.new_context(device_scale_factor=scale)
                try:
                    page = context.new_page()
                    name = 'cursor-pen-v4.png' if scale == 1 else 'cursor-pen-v4@2x.png'
                    with page.expect_response(lambda response: response.url.endswith(name) and response.ok):
                        page.goto(BASE_URL)
                        page.mouse.move(400, 200)
                    cursor = page.evaluate("""async name => {
                        const image = new Image(); image.src = 'assets/' + name; await image.decode();
                        const canvas = document.createElement('canvas');
                        canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
                        const ctx = canvas.getContext('2d'); ctx.drawImage(image, 0, 0);
                        const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
                        let left = canvas.width, top = canvas.height, right = -1, bottom = -1;
                        for (let y = 0; y < canvas.height; y++) for (let x = 0; x < canvas.width; x++) {
                            if (pixels[(y * canvas.width + x) * 4 + 3] > 0) {
                                left = Math.min(left, x); top = Math.min(top, y);
                                right = Math.max(right, x); bottom = Math.max(bottom, y);
                            }
                        }
                        return {
                            width: image.naturalWidth / devicePixelRatio,
                            paintedSize: Math.min(right - left + 1, bottom - top + 1) / devicePixelRatio
                        };
                    }""", name)
                    self.assertAlmostEqual(cursor['width'], 48 * .6, delta=.25)
                    self.assertGreaterEqual(cursor['paintedSize'], 26)
                    self.assertLessEqual(cursor['paintedSize'], 29)
                finally:
                    context.close()

    def test_drafts_save_only_on_request_restore_and_clear(self):
        self.navigate('write')
        input_field = self.page.locator('#latin-input')
        input_field.fill('Afaan Oromoo')
        self.assertIsNone(self.page.evaluate("localStorage.getItem('in-other-words:draft')"))
        self.page.locator('#save-draft').click()
        self.assertEqual(self.page.locator('#draft-status').inner_text(), 'Saved in this browser.')
        input_field.fill('Unsaved words')
        self.page.reload()
        self.assertEqual(input_field.input_value(), 'Afaan Oromoo')
        self.assertEqual(self.page.locator('#script-output').text_content(), 'അഫാന് ഒറൊമോ')
        self.assertEqual(self.page.locator('#draft-status').inner_text(), 'Saved draft restored.')
        self.assertTrue(self.page.locator('#save-draft').is_disabled())
        input_field.fill('')
        self.assertTrue(self.page.locator('#clear-input').is_enabled())
        self.page.locator('#clear-input').click()
        self.assertIsNone(self.page.evaluate("localStorage.getItem('in-other-words:draft')"))
        self.page.reload()
        self.assertEqual(input_field.input_value(), '')
        self.assertTrue(self.page.locator('#clear-input').is_disabled())
        self.assertTrue(self.page.locator('#save-draft').is_disabled())

    def test_draft_storage_failures_do_not_claim_success_or_lose_input(self):
        self.navigate('write')
        self.page.locator('#latin-input').fill('Afaan Oromoo')
        self.page.evaluate("() => { Storage.prototype.setItem = () => { throw new DOMException('Full', 'QuotaExceededError'); }; }")
        self.page.locator('#save-draft').click()
        self.assertIn('Could not save', self.page.locator('#draft-error').inner_text())
        self.assertEqual(self.page.locator('#draft-status').inner_text(), '')
        self.assertEqual(self.page.locator('#latin-input').input_value(), 'Afaan Oromoo')
        self.page.add_init_script("Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('Blocked', 'SecurityError'); }});")
        self.page.reload()
        self.assertIn('Could not open', self.page.locator('#draft-error').inner_text())
        self.page.locator('#latin-input').fill('Still editable')
        self.assertEqual(self.page.locator('#latin-input').input_value(), 'Still editable')
        self.assertTrue(self.page.locator('#clear-input').is_enabled())
        self.page.locator('#clear-input').click()
        self.assertEqual(self.page.locator('#latin-input').input_value(), '')
        self.assertIn('Could not remove', self.page.locator('#draft-error').inner_text())

    def test_automatic_cards_use_ten_to_fifteen_second_intervals(self):
        self.page.clock.install(time=0)
        self.page.clock.pause_at(1000)
        for random_value, interval in [(0, 10000), (0.5, 12500), (0.999999, 15000)]:
            with self.subTest(interval=interval):
                self.page.reload()
                self.page.evaluate(f'Math.random = () => {random_value}')
                self.page.clock.fast_forward(800)
                selected = self.page.locator('.butterfly[aria-expanded="true"]')
                first_letter = selected.get_attribute('data-letter')
                self.assertTrue(self.page.locator('#note-audio').is_visible())
                self.page.clock.fast_forward(interval - 1)
                self.assertEqual(selected.get_attribute('data-letter'), first_letter)
                self.page.clock.fast_forward(1)
                self.assertNotEqual(selected.get_attribute('data-letter'), first_letter)
                self.assertEqual(selected.count(), 1)
                self.assertTrue(self.page.locator('#note-audio').is_visible())

    def test_flight_wing_flutter_and_readable_supporting_text(self):
        first = self.page.locator('.butterfly').first
        transform = 'el => getComputedStyle(el).transform'
        flight_before = first.evaluate(transform)
        wing_before = first.locator('.wing-left').evaluate(transform)
        self.page.wait_for_timeout(150)
        self.assertNotEqual(first.evaluate(transform), flight_before)
        self.assertNotEqual(first.locator('.wing-left').evaluate(transform), wing_before)
        duration = 'el => parseFloat(getComputedStyle(el).animationDuration)'
        self.assertAlmostEqual(first.evaluate(duration) * .7, 9, places=4)
        self.assertAlmostEqual(first.locator('.wing-left').evaluate(duration) * .7, .36, places=4)
        self.assertAlmostEqual(first.locator('svg').evaluate(duration) * .7, 1.7, places=4)
        self.assertGreaterEqual(first.bounding_box()['width'], 44)
        visual_width = first.locator('svg').evaluate('el => parseFloat(getComputedStyle(el).width)')
        self.assertLess(visual_width, first.bounding_box()['width'])
        samples = {
            'tree': ['nav a', '.intro-copy', '.exhibit-subtitle'],
            'write': ['#writing-status', '.field-heading label'],
            'script': ['.field-note', '.audio-state'],
            'story': ['.book-note'],
        }
        for route, selectors in samples.items():
            self.navigate(route)
            for selector in selectors:
                sizes = self.page.locator(f'#{route}-view {selector}' if selector != 'nav a' else selector).evaluate_all(
                    'elements => elements.map(el => parseFloat(getComputedStyle(el).fontSize))'
                )
                self.assertTrue(sizes and min(sizes) >= 13, f'{route}: {selector} should be readable')

    def test_automated_accessibility(self):
        axe_path = os.environ.get('AXE_SCRIPT_PATH')
        self.assertTrue(axe_path and Path(axe_path).is_file(), 'Set AXE_SCRIPT_PATH to axe-core 4.10.3 axe.min.js')
        for width in [1440, 320]:
            self.page.set_viewport_size({'width': width, 'height': 1000})
            for route in ['tree', 'write', 'script', 'story']:
                self.navigate(route)
                if route == 'write':
                    self.page.locator('#latin-input').fill('Afaan Oromoo\nba bee za é')
                self.page.add_script_tag(path=axe_path)
                result = self.page.evaluate("""async () => {
                    await document.fonts.ready;
                    return axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']}});
                }""")
                issues = [{'id': issue['id'], 'nodes': [node['target'] for node in issue['nodes']]} for issue in result['violations']]
                self.assertEqual(issues, [], f'{route} at {width}px: {json.dumps(issues)}')
                if route == 'tree':
                    for letter, motion in [('a', 'no-preference'), ('ph', 'reduce')]:
                        self.page.emulate_media(reduced_motion=motion)
                        self.page.locator(f'.butterfly[data-letter="{letter}"]').focus()
                        opened = self.page.evaluate("""async () => axe.run(document, {
                            runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']}
                        })""")
                        self.assertEqual([issue['id'] for issue in opened['violations']], [], f'{letter} at {width}px')


if __name__ == '__main__':
    unittest.main(verbosity=2)
