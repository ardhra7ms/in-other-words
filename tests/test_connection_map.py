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
            intro = self.page.locator('.exhibit-intro').bounding_box()
            self.assertAlmostEqual(box['width'], intro['width'] * .85, delta=1)
            self.assertAlmostEqual(box['height'], (220 if width <= 700 else 200) * .85, delta=1)
            self.assertAlmostEqual(expand['y'], box['y'] + 1, delta=1)
            self.assertAlmostEqual(expand['x'] + expand['width'], box['x'] + box['width'] - 1, delta=1)
            self.assertGreaterEqual(expand['width'], 44)
            self.assertGreaterEqual(expand['height'], 44)
            self.assertEqual(self.page.locator('.map-place').first.evaluate('el=>getComputedStyle(el).fontFamily'), 'Syne, sans-serif')
            self.assert_map_type_matches_shared_scale()
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).borderTopWidth'), '0px')
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).overflow'), 'hidden')
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el).borderTopLeftRadius'), '12px')
            self.assertIn('map-waves.png', self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").backgroundImage'))
            self.assertEqual(self.page.locator('#connection-map').evaluate('el=>getComputedStyle(el,"::before").animationTimingFunction'), 'linear')
            self.assertEqual(self.page.locator('[data-map-pause]').count(), 0)
            self.assertEqual(self.page.locator('body').evaluate('el=>getComputedStyle(el).animationName'), 'none')
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_coordinated_scale_entry_and_final_composition(self):
        for width in [1440, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.settle_layout()
            self.page.clock.run_for(32)
            africa = self.page.locator('[data-map-africa] .map-outlines')
            kerala_path = self.page.locator('[data-region="Kerala"]')
            self.assertGreater(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.39)
            self.assertLess(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.4)
            self.assertGreater(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .6)
            self.assertLess(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .61)
            self.page.clock.fast_forward(8000)
            self.assertGreater(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.1)
            self.assertLess(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.4)
            self.assertGreater(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .6)
            self.assertLess(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .9)
            self.page.clock.fast_forward(4200)
            box = self.page.locator('#connection-map').bounding_box()
            self.assertAlmostEqual(africa.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.1, delta=.003)
            self.assertAlmostEqual(kerala_path.evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .9, delta=.003)
            self.assertEqual(self.page.locator('[data-map-kerala]').evaluate('el=>getComputedStyle(el).opacity'), '1')
            kerala = self.page.locator('[data-region="Kerala"]').bounding_box()
            self.assertGreater(kerala['x'], box['x'])
            self.assertLess(kerala['x'] + kerala['width'], box['x'] + box['width'])
            self.assert_labels_do_not_overlap()
            name = self.page.get_by_text('Kerala, India', exact=True).bounding_box()
            self.assertLess(name['y'] + name['height'], kerala['y'])
            self.assertGreaterEqual(name['x'], box['x'])
            self.assertLessEqual(name['x'] + name['width'], box['x'] + box['width'])
            self.page.reload()
            self.page.wait_for_function('!document.querySelector("[data-map-expand]").disabled')
            self.page.clock.run_for(32)
        self.page.locator('[data-map-expand]').click()
        self.page.clock.run_for(32)
        self.page.emulate_media(reduced_motion='reduce')
        self.wait_for_reduced_motion()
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

    def test_sine_wave_gradients_are_soft_dark_and_move_right(self):
        result = self.page.locator('#connection-map').evaluate(r'''async map=>{
            const css=getComputedStyle(map,'::before');
            const url=css.backgroundImage.match(/url\("?([^"\\)]+)"?\)/)[1];
            const image=new Image();image.src=url;await image.decode();
            const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
            const context=canvas.getContext('2d');context.drawImage(image,0,0);
            const pixels=context.getImageData(0,0,canvas.width,canvas.height).data;
            let purple=0,brown=0,maxEdge=0,maxPurpleContrast=0;
            for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++){
                const i=(y*canvas.width+x)*4;
                if(pixels[i+2]>pixels[i+1]&&pixels[i+2]>pixels[i]*.6)purple++;
                maxPurpleContrast=Math.max(maxPurpleContrast,pixels[i+2]-pixels[i+1]);
                if(pixels[i]>pixels[i+2]*1.3&&pixels[i]>pixels[i+1])brown++;
                for(const next of [x+1<canvas.width?i+4:i,y+1<canvas.height?i+canvas.width*4:i])for(let channel=0;channel<3;channel++)maxEdge=Math.max(maxEdge,Math.abs(pixels[i+channel]-pixels[next+channel]));
            }
            const centre=x=>{let weighted=0,total=0;for(let y=0;y<canvas.height;y++){const i=(y*canvas.width+x)*4;const weight=Math.max(0,pixels[i+2]-pixels[i+1]);weighted+=y*weight;total+=weight;}return weighted/total;};
            const wave=map.getAnimations({subtree:true}).find(animation=>animation.animationName==='map-colour-drift');
            wave.pause();wave.currentTime=0;
            const from=parseFloat(getComputedStyle(map,'::before').backgroundPositionX);
            wave.currentTime=1000;
            const to=parseFloat(getComputedStyle(map,'::before').backgroundPositionX);
            return {purple,brown,maxEdge,maxPurpleContrast,waveRise:centre(canvas.width*3/4)-centre(canvas.width/4),height:canvas.height,shift:to-from,period:parseFloat(getComputedStyle(map).getPropertyValue('--map-wave-period')),direction:css.animationDirection};
        }''')
        self.assertGreater(result['purple'], 0)
        self.assertGreater(result['brown'], 0)
        self.assertLessEqual(result['maxPurpleContrast'], 5)
        self.assertLessEqual(result['maxEdge'], 4)
        self.assertGreater(result['waveRise'], result['height'] * .15)
        self.assertAlmostEqual(result['shift'], result['period'] / 6, delta=.1)
        self.assertEqual(result['direction'], 'normal')

    def assert_map_type_matches_shared_scale(self):
        sizes = self.page.evaluate('''()=>{
            const style=el=>{const css=getComputedStyle(el);return [css.fontFamily,css.fontSize,css.fontWeight,css.fontStyle];};
            const footer=style(document.querySelector('.site-footer'));
            const caption=getComputedStyle(document.documentElement).getPropertyValue('--text-caption').trim();
            return {footer,primary:[...document.querySelectorAll('.map-place:not(.map-place-secondary)')].map(style),
                secondary:[...document.querySelectorAll('.map-place-secondary,.map-sea')].map(style),caption};
        }''')
        self.assertEqual(sizes['footer'][1], '14px')
        self.assertEqual(len(sizes['primary']), 2)
        for style in sizes['primary']:
            self.assertEqual(style, sizes['footer'])
        self.assertEqual(len(sizes['secondary']), 5)
        for style in sizes['secondary']:
            self.assertEqual(style, [sizes['footer'][0], sizes['caption'], sizes['footer'][2], sizes['footer'][3]])

    def test_expanded_map_keeps_shared_type_hierarchy(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.wait_for_reduced_motion()
        self.page.locator('[data-map-expand]').click()
        for width in [1440, 768, 390, 320]:
            self.page.set_viewport_size({'width':width, 'height':1000})
            self.settle_layout()
            self.page.clock.run_for(32)
            self.assert_map_type_matches_shared_scale()
            self.assert_labels_do_not_overlap()

    def test_paper_boat_faces_touch_and_route_stays_off_land(self):
        start = self.page.locator('[data-map-boat]').get_attribute('transform')
        faces = self.page.locator('[data-map-boat] path').evaluate_all('nodes=>nodes.map(el=>{const box=el.getBBox();return {top:box.y,bottom:box.y+box.height};})')
        self.assertEqual(faces[0]['bottom'], faces[2]['top'])
        self.assertEqual(faces[1]['bottom'], faces[2]['top'])
        positions = []
        for advance in [0, *([500] * 24)]:
            self.page.clock.fast_forward(advance)
            lands = self.page.evaluate('''() => {
                const boat=document.querySelector('[data-map-boat]');
                const point=new DOMPoint(0,0).matrixTransform(boat.getScreenCTM());
                return [...document.querySelectorAll('[data-region]')].filter(land=>land.isPointInFill(point.matrixTransform(land.getScreenCTM().inverse()))).map(land=>land.dataset.region);
            }''')
            self.assertEqual(lands, [])
            x = self.page.locator('[data-map-boat]').evaluate('el=>new DOMPoint(0,0).matrixTransform(el.getCTM()).x')
            positions.append(x)
        steps = [b - a for a, b in zip(positions, positions[1:])]
        self.assertGreater(min(steps), 0)
        for step in steps:
            self.assertAlmostEqual(step, steps[0], delta=.01)
        self.assertAlmostEqual(self.page.locator('[data-map-boat]').evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), .504, places=4)
        self.page.clock.fast_forward(8000)
        scale = self.page.locator('[data-map-africa] .map-outlines').evaluate('el=>el.transform.baseVal.consolidate().matrix.a')
        self.assertGreater(scale, 1.1)
        self.assertLess(scale, 1.4)
        self.page.clock.fast_forward(4700)
        self.assertNotEqual(self.page.locator('[data-map-boat]').get_attribute('transform'), start)
        self.assertLess(self.page.locator('[data-map-africa] .map-outlines').evaluate('el=>el.transform.baseVal.consolidate().matrix.a'), 1.4)

    def test_expand_escape_focus_and_route_cleanup(self):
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
        self.assertEqual(dialog.get_by_role('button').count(), 1)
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

    def wait_for_reduced_motion(self):
        self.page.evaluate('''()=>new Promise(resolve=>{
            const map=document.querySelector('#connection-map');
            if(map.dataset.paused==='true'){resolve();return;}
            const observer=new MutationObserver(()=>{if(map.dataset.paused==='true'){observer.disconnect();resolve();}});
            observer.observe(map,{attributes:true,attributeFilter:['data-paused']});
        })''')
        self.page.clock.run_for(32)

    def test_reduced_motion_errors_and_expanded_accessibility(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.wait_for_reduced_motion()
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
