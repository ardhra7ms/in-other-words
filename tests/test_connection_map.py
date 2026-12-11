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
        self.page.clock.run_for(32)

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.page.close()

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
            self.page.clock.run_for(32)
            box = self.page.locator('#connection-map').bounding_box()
            heading = self.page.locator('#tree-heading').bounding_box()
            expand = self.page.locator('[data-map-expand]').bounding_box()
            self.assertAlmostEqual(heading['y'] - box['y'] - box['height'], 20, delta=1)
            self.assertAlmostEqual(expand['y'], box['y'] + 1, delta=1)
            self.assertAlmostEqual(expand['x'] + expand['width'], box['x'] + box['width'] - 1, delta=1)
            self.assertGreaterEqual(expand['width'], 44)
            self.assertGreaterEqual(expand['height'], 44)
            self.assertTrue(self.page.locator('.map-place,.map-sea').evaluate_all('nodes=>nodes.every(el=>parseFloat(getComputedStyle(el).fontSize)>=parseFloat(getComputedStyle(document.querySelector(".script-action")).fontSize))'))
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).overflow'), 'hidden')
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).borderTopLeftRadius'), '12px')
            self.assertNotIn('url(', self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").backgroundImage'))
            self.assertIn('radial-gradient', self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").backgroundImage'))
            self.assertEqual(self.page.locator('body').evaluate('el=>getComputedStyle(el).animationName'), 'none')
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_entire_regions_stay_in_view_and_kerala_is_ten_percent_smaller(self):
        for width in [1440, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.page.clock.run_for(32)
            for advance in [0, 6000, 6000, 7000]:
                self.page.clock.fast_forward(advance)
                box = self.page.locator('#connection-map').bounding_box()
                for land in self.page.locator('[data-map-africa] [data-region]').all():
                    bounds = land.bounding_box()
                    self.assertGreater(bounds['x'], box['x'])
                    self.assertLess(bounds['x'] + bounds['width'], box['x'] + box['width'])
                    self.assertGreater(bounds['y'], box['y'])
                    self.assertLess(bounds['y'] + bounds['height'], box['y'] + box['height'])
            kerala = self.page.locator('[data-region="Kerala"]').bounding_box()
            self.assertGreater(kerala['x'], box['x'])
            self.assertLess(kerala['x'] + kerala['width'], box['x'] + box['width'])
            self.assert_labels_do_not_overlap()
            self.page.reload()
            self.page.wait_for_function('!document.querySelector("[data-map-expand]").disabled')
            self.page.clock.run_for(32)
        self.page.locator('[data-map-expand]').click()
        self.page.clock.run_for(32)
        self.page.clock.fast_forward(19000)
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
        old_height = source_height * min(dimensions['width'] * .56 / source_width, dimensions['height'] * .72 / source_height)
        geometry_height = self.page.locator('[data-region="Kerala"]').evaluate('el=>el.getBBox().height')
        self.assertAlmostEqual(geometry_height, old_height * .9, delta=.2)
        ocean = self.page.get_by_text('Indian Ocean', exact=True).bounding_box()
        self.assertLess(ocean['y'] - land['y'] - land['height'], 30)
        self.assertEqual(self.page.locator('[data-map-boat] path').count(), 3)
        self.assertEqual(self.page.locator('[data-region="Eritrea"]').get_attribute('d').count('M'), 1)
        self.assertNotIn('Kozhikode', self.page.locator('#connection-map').text_content())

    def test_paper_boat_faces_touch_and_route_stays_off_land(self):
        start = self.page.locator('[data-map-boat]').get_attribute('transform')
        faces = self.page.locator('[data-map-boat] path').evaluate_all('nodes=>nodes.map(el=>{const box=el.getBBox();return {top:box.y,bottom:box.y+box.height};})')
        self.assertEqual(faces[0]['bottom'], faces[2]['top'])
        self.assertEqual(faces[1]['bottom'], faces[2]['top'])
        for advance in [0, 4000, 4000, 4000, 4000, 3000]:
            self.page.clock.fast_forward(advance)
            lands = self.page.evaluate('''() => {
                const boat=document.querySelector('[data-map-boat]');
                const point=new DOMPoint(0,0).matrixTransform(boat.getScreenCTM());
                return [...document.querySelectorAll('[data-region]')].filter(land=>land.isPointInFill(point.matrixTransform(land.getScreenCTM().inverse()))).map(land=>land.dataset.region);
            }''')
            self.assertEqual(lands, [])
        self.page.clock.fast_forward(7000)
        returning = self.page.locator('[data-map-africa]').bounding_box()
        frame = self.page.locator('#connection-map').bounding_box()
        self.assertGreater(returning['x'], frame['x'])
        self.assertLess(returning['x'] + returning['width'], frame['x'] + frame['width'])
        self.page.clock.fast_forward(6000)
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
