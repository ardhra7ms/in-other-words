from datetime import datetime
import json
import math
import os
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright
from .test_browser import BASE_URL, CHROME


class ConnectionMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(executable_path=CHROME if Path(CHROME).exists() else None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width':1440, 'height':1000})
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.clock.install(time=datetime(2026, 1, 1))
        self.page.clock.pause_at(datetime(2026, 1, 1, 0, 0, 1))
        self.page.goto(BASE_URL)
        self.page.wait_for_function('!document.querySelector("[data-map-expand]").disabled')
        self.page.evaluate('document.fonts.ready')
        self.settle_layout()
        self.page.clock.run_for(32)

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.page.close()

    def settle_layout(self):
        self.page.evaluate('''()=>new Promise(resolve=>{
            const observer=new ResizeObserver(()=>{observer.disconnect();resolve();});
            observer.observe(document.querySelector('#connection-map'));
        })''')

    def assert_labels_do_not_overlap(self):
        overlaps = self.page.locator('.map-place,.map-sea').evaluate_all('''nodes=>{
            const overlaps=[];
            for(let i=0;i<nodes.length;i++)for(let j=i+1;j<nodes.length;j++){
                const a=nodes[i].getBoundingClientRect(),b=nodes[j].getBoundingClientRect();
                if(Math.min(a.right,b.right)>Math.max(a.left,b.left)&&Math.min(a.bottom,b.bottom)>Math.max(a.top,b.top))overlaps.push([nodes[i].textContent,nodes[j].textContent]);
            }return overlaps;
        }''')
        self.assertEqual(overlaps, [])

    def test_homepage_placement_readable_type_and_gradient_scope(self):
        for width in [1440, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.settle_layout()
            self.page.clock.run_for(32)
            box = self.page.locator('#connection-map').bounding_box()
            heading = self.page.locator('#tree-heading').bounding_box()
            expand = self.page.locator('[data-map-expand]').bounding_box()
            self.assertAlmostEqual(heading['y'] - box['y'] - box['height'], 20, delta=1)
            self.assertAlmostEqual(expand['y'], box['y'] + 1, delta=1)
            self.assertAlmostEqual(expand['x'] + expand['width'], box['x'] + box['width'] - 1, delta=1)
            self.assertGreaterEqual(expand['width'], 44)
            self.assertGreaterEqual(expand['height'], 44)
            self.assertEqual(self.page.locator('.map-place').first.evaluate('el=>getComputedStyle(el).fontFamily'), 'Syne, sans-serif')
            land_size = self.page.locator('.map-place').first.evaluate('el=>parseFloat(getComputedStyle(el).fontSize)')
            sea_sizes = self.page.locator('.map-sea').evaluate_all('nodes=>nodes.map(el=>parseFloat(getComputedStyle(el).fontSize))')
            for size in sea_sizes:
                self.assertAlmostEqual(size, land_size * .8, places=2)
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).borderTopWidth'), '0px')
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).overflow'), 'hidden')
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).borderTopLeftRadius'), '12px')
            self.assertNotIn('url(', self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").backgroundImage'))
            self.assertIn('radial-gradient', self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").backgroundImage'))
            self.assertEqual(self.page.locator('body').evaluate('el=>getComputedStyle(el).animationName'), 'none')
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_coordinated_scale_entry_and_final_composition(self):
        for width in [1440, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.settle_layout()
            self.page.clock.run_for(32)
            africa = self.page.locator('[data-map-africa] .map-outlines')
            kerala_path = self.page.locator('[data-region="Kerala"]')
            self.assertAlmostEqual(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.4, places=4)
            self.assertAlmostEqual(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .6, places=4)
            self.assertEqual(self.page.locator('[data-map-kerala]').evaluate('el=>getComputedStyle(el).opacity'), '0')
            self.page.clock.fast_forward(8000)
            self.assertGreater(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.1)
            self.assertLess(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.4)
            self.assertGreater(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .6)
            self.assertLess(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .9)
            self.page.clock.fast_forward(7000)
            box = self.page.locator('#connection-map').bounding_box()
            self.assertAlmostEqual(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.1, places=4)
            self.assertAlmostEqual(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .9, places=4)
            self.assertEqual(self.page.locator('[data-map-kerala]').evaluate('el=>getComputedStyle(el).opacity'), '1')
            kerala = self.page.locator('[data-region="Kerala"]').bounding_box()
            self.assertGreater(kerala['x'], box['x'])
            self.assertLess(kerala['x'] + kerala['width'], box['x'] + box['width'])
            self.assert_labels_do_not_overlap()
            india = self.page.get_by_text('India', exact=True).bounding_box()
            name = self.page.get_by_text('Kerala', exact=True).bounding_box()
            self.assertLess(india['y'] + india['height'], name['y'])
            self.page.reload()
            self.page.wait_for_function('!document.querySelector("[data-map-expand]").disabled')
            self.page.clock.run_for(32)
        self.page.locator('[data-map-expand]').click()
        self.page.clock.run_for(32)
        self.page.clock.fast_forward(15000)
        box = self.page.locator('#connection-map').bounding_box()
        land = self.page.locator('[data-region="Kerala"]').bounding_box()
        self.assertGreater(land['x'], box['x'])
        self.assertLess(land['x'] + land['width'], box['x'] + box['width'])
        self.assert_labels_do_not_overlap()
        source = json.loads((Path(__file__).parent.parent / 'assets/map-outlines.json').read_text())['regions']['Kerala']
        points = [point for ring in source for point in ring]
        source_width = (max(p[0] for p in points) - min(p[0] for p in points)) * math.cos(math.pi / 15)
        source_height = max(p[1] for p in points) - min(p[1] for p in points)
        dimensions = self.page.locator('#connection-map').evaluate('el=>({width:el.clientWidth,height:el.clientHeight})')
        old_height = source_height * min(dimensions['width'] * .504 / source_width, dimensions['height'] * .648 / source_height)
        geometry_height = self.page.locator('[data-region="Kerala"]').evaluate('el=>el.getBBox().height*el.transform.baseVal.consolidate().matrix.a')
        self.assertAlmostEqual(geometry_height, old_height * .9, delta=.2)
        ocean = self.page.get_by_text('Indian Ocean', exact=True).bounding_box()
        self.assertLess(ocean['y'] - land['y'] - land['height'], 40)
        self.assertEqual(self.page.locator('[data-map-boat] path').count(), 3)
        self.assertEqual(self.page.locator('[data-region="Eritrea"]').get_attribute('d').count('M'), 1)
        self.assertNotIn('Kozhikode', self.page.locator('#connection-map').text_content())

    def test_paper_boat_faces_touch_and_route_stays_off_land(self):
        start = self.page.locator('[data-map-boat]').get_attribute('transform')
        faces = self.page.locator('[data-map-boat] path').evaluate_all('nodes=>nodes.map(el=>{const box=el.getBBox();return {top:box.y,bottom:box.y+box.height};})')
        self.assertEqual(faces[0]['bottom'], faces[2]['top'])
        self.assertEqual(faces[1]['bottom'], faces[2]['top'])
        previous_x = None
        for advance in [0, *([500] * 30)]:
            self.page.clock.fast_forward(advance)
            lands = self.page.evaluate('''() => {
                const boat=document.querySelector('[data-map-boat]');
                const point=new DOMPoint(0,0).matrixTransform(boat.getScreenCTM());
                return [...document.querySelectorAll('[data-region]')].filter(land=>land.isPointInFill(point.matrixTransform(land.getScreenCTM().inverse()))).map(land=>land.dataset.region);
            }''')
            self.assertEqual(lands, [])
            x = self.page.locator('[data-map-boat]').evaluate('el=>new DOMPoint(0,0).matrixTransform(el.getCTM()).x')
            if previous_x is not None:
                self.assertGreaterEqual(x + .01, previous_x)
            previous_x = x
        self.assertAlmostEqual(self.page.locator('[data-map-boat]').evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .56, places=4)
        self.page.clock.fast_forward(5000)
        scale = self.page.locator('[data-map-africa] .map-outlines').evaluate('el=>el.transform.baseVal.consolidate().matrix.a')
        self.assertGreater(scale, 1.1)
        self.assertLess(scale, 1.4)
        self.page.clock.fast_forward(4700)
        self.assertEqual(self.page.locator('[data-map-boat]').get_attribute('transform'), start)

    def test_expand_escape_focus_route_cleanup_and_pause(self):
        expand = self.page.get_by_role('button', name='Expand map', exact=True)
        expand.focus()
        expand.press('Enter')
        dialog = self.page.get_by_role('dialog', name='Expanded map')
        self.assertTrue(dialog.is_visible())
        self.assertTrue(dialog.evaluate('el=>el.matches(":modal")'))
        self.assertTrue(dialog.locator('[data-map-expand]').evaluate('el=>el===document.activeElement'))
        for _ in range(4):
            self.page.keyboard.press('Tab')
            self.assertFalse(self.page.locator('.site-header').evaluate('el=>el.contains(document.activeElement)'))
        self.page.clock.fast_forward(9000)
        self.page.get_by_role('button', name='Pause map animation').click()
        position = self.page.locator('[data-map-boat]').get_attribute('transform')
        self.page.clock.fast_forward(5000)
        self.assertEqual(self.page.locator('[data-map-boat]').get_attribute('transform'), position)
        self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").animationPlayState'), 'paused')
        self.page.get_by_role('button', name='Play map animation').click()
        self.page.clock.fast_forward(1000)
        self.assertNotEqual(self.page.locator('[data-map-boat]').get_attribute('transform'), position)
        self.page.keyboard.press('Escape')
        self.page.clock.run_for(32)
        self.assertFalse(dialog.is_visible())
        self.assertTrue(self.page.locator('#connection-map-slot > #connection-map').is_visible())
        self.assertTrue(expand.evaluate('el=>el===document.activeElement'))
        expand.click()
        self.page.evaluate('location.hash="#write"')
        self.page.clock.run_for(32)
        self.assertFalse(dialog.is_visible())
        self.assertTrue(self.page.locator('#latin-input').evaluate('el=>el===document.activeElement'))
        self.assertIsNone(self.page.locator('body').get_attribute('data-map-expanded'))
        self.assertEqual(self.page.locator('#connection-map').get_attribute('data-paused'), 'true')

    def test_reduced_motion_errors_and_expanded_accessibility(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.page.evaluate('''()=>new Promise(resolve=>{
            const pause=document.querySelector('[data-map-pause]');
            if(pause.hidden){resolve();return;}
            const observer=new MutationObserver(()=>{if(pause.hidden){observer.disconnect();resolve();}});
            observer.observe(pause,{attributes:true,attributeFilter:['hidden']});
        })''')
        self.page.clock.run_for(32)
        self.assertTrue(self.page.locator('[data-map-pause]').is_hidden())
        position = self.page.locator('[data-map-boat]').get_attribute('transform')
        self.page.clock.fast_forward(3000)
        self.assertEqual(self.page.locator('[data-map-boat]').get_attribute('transform'), position)
        self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").animationName'), 'none')
        frame = self.page.locator('#connection-map').bounding_box()
        kerala = self.page.locator('[data-region="Kerala"]').bounding_box()
        self.assertGreater(kerala['x'], frame['x'])
        self.assertLess(kerala['x'] + kerala['width'], frame['x'] + frame['width'])
        self.page.locator('[data-map-expand]').click()
        self.page.clock.resume()
        for width in [1440, 320]:
            self.page.set_viewport_size({'width':width,'height':1000})
            self.page.add_script_tag(path=os.environ['AXE_SCRIPT_PATH'])
            issues = self.page.evaluate("async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}})).violations.map(issue=>({id:issue.id,nodes:issue.nodes.map(node=>node.target)}))")
            self.assertEqual(issues, [])
        self.page.keyboard.press('Escape')
        self.page.route('**/assets/map-outlines.json*', lambda route: route.fulfill(status=503, body='Unavailable'))
        self.page.reload()
        message = self.page.locator('.map-error')
        message.wait_for(state='visible')
        self.assertIn('could not load', message.inner_text())
        self.assertTrue(self.page.locator('[data-map-expand]').is_disabled())


if __name__ == '__main__':
    unittest.main(verbosity=2)
