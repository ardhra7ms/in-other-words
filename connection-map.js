export function setupConnectionMap() {
  const map = document.querySelector('#connection-map');
  const slot = document.querySelector('#connection-map-slot');
  const dialog = document.querySelector('#connection-map-dialog');
  const svg = map.querySelector('svg');
  const africa = map.querySelector('[data-map-africa]');
  const kerala = map.querySelector('[data-map-kerala]');
  const boat = map.querySelector('[data-map-boat]');
  const trail = map.querySelector('[data-map-trail]');
  const reveal = map.querySelector('[data-map-reveal]');
  const expand = map.querySelector('[data-map-expand]');
  const pause = map.querySelector('[data-map-pause]');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const print = matchMedia('print');
  const duration = 32000;
  const restingPhase = .62;
  const clamp = value => Math.max(0, Math.min(1, value));
  const smooth = value => { const t = clamp(value); return t * t * (3 - 2 * t); };
  const project = ([lon, lat]) => [lon * Math.cos(Math.PI / 15), -lat];
  let regions;
  let layout;
  let elapsed = 0;
  let startedAt = 0;
  let moving = false;
  let userPaused = false;
  let frame;
  let restoreFocus = true;

  function fit(names, cx, cy, width, height) {
    const points = names.flatMap(name => regions[name].flat().map(project));
    const xs = points.map(point => point[0]), ys = points.map(point => point[1]);
    const left = Math.min(...xs), top = Math.min(...ys);
    const sourceWidth = Math.max(...xs) - left, sourceHeight = Math.max(...ys) - top;
    const scale = Math.min(width / sourceWidth, height / sourceHeight);
    return {
      width: sourceWidth * scale, height: sourceHeight * scale,
      at(point) { const [x, y] = project(point); return [cx + (x - left - sourceWidth / 2) * scale, cy + (y - top - sourceHeight / 2) * scale]; },
    };
  }

  function outline(name, transform) {
    return regions[name].map(ring => 'M' + ring.map(point => transform.at(point).join(',')).join('L') + 'Z').join('');
  }

  function label(parent, text, [x, y], type = 'map-place', anchor = 'middle') {
    const node = document.createElementNS(svg.namespaceURI, 'text');
    for (const [key, value] of Object.entries({class: type, x, y, 'text-anchor': anchor, 'dominant-baseline': 'middle'})) node.setAttribute(key, value);
    node.textContent = text;
    parent.append(node);
  }

  function currentTime() { return elapsed + (moving ? performance.now() - startedAt : 0); }

  function draw(phase) {
    if (!layout) return;
    const travel = phase < .10 ? 0 : phase < .55 ? smooth((phase - .10) / .45) : phase < .70 ? 1 : 1 - smooth((phase - .70) / .30);
    const shift = layout.shift * travel;
    const entry = layout.entry * (1 - travel);
    africa.setAttribute('transform', `translate(${shift} 0)`);
    kerala.setAttribute('transform', `translate(${entry} 0)`);
    const translated = point => [point[0] + shift, point[1]];
    const start = translated(layout.horn.at([41.3, 15.5]));
    const gulf = translated(layout.horn.at([44, 12.4]));
    const cape = translated(layout.horn.at([52.5, 11.8]));
    const end = [layout.end[0] + entry, layout.end[1]];
    const d = `M${start} C${translated(layout.horn.at([42.2, 14.4]))} ${translated(layout.horn.at([43, 12.6]))} ${gulf} C${translated(layout.horn.at([48, 13.2]))} ${translated(layout.horn.at([50.8, 13]))} ${cape} C${[cape[0] + layout.width * .08, cape[1] + layout.height * .05]} ${[end[0] - layout.width * .08, end[1] + layout.height * .05]} ${end}`;
    trail.setAttribute('d', d);
    reveal.setAttribute('d', d);
    const length = trail.getTotalLength();
    reveal.setAttribute('stroke-dasharray', `${length} ${length}`);
    reveal.setAttribute('stroke-dashoffset', length * (1 - travel));
    const point = trail.getPointAtLength(length * travel);
    boat.setAttribute('transform', `translate(${point.x} ${point.y}) scale(.7)`);
  }

  function rebuild() {
    if (!regions || !map.clientWidth || !map.clientHeight) return;
    const width = map.clientWidth, height = map.clientHeight;
    const expanded = dialog.open;
    const narrow = width < 500;
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    const horn = fit(['Ethiopia', 'Eritrea', 'Somalia'], width * .5, height * .50, width * .42, height * .66);
    const shift = -width * .26;
    const keralaSize = fit(['Kerala'], 0, 0, width * .504, height * .648);
    const targetX = Math.min(width * .77, width - keralaSize.width / 2 - 14);
    const india = fit(['Kerala'], targetX, height * .49, width * .504, height * .648);
    const paths = africa.querySelector('.map-outlines');
    paths.replaceChildren();
    for (const name of ['Ethiopia', 'Eritrea', 'Somalia']) {
      const path = document.createElementNS(svg.namespaceURI, 'path');
      path.dataset.region = name;
      path.setAttribute('d', outline(name, horn));
      paths.append(path);
    }
    kerala.querySelector('path').setAttribute('d', outline('Kerala', india));
    const africaLabels = africa.querySelector('[data-map-labels]');
    africaLabels.replaceChildren();
    label(africaLabels, 'Ethiopia', horn.at([39.3, 8.6]));
    label(africaLabels, 'Eritrea', horn.at([38.9, 19.2]));
    const somalia = horn.at([51.8, 6]);
    label(africaLabels, 'Somalia', [somalia[0] - 18, height * .5 + horn.height / 2 + 14]);
    const departure = horn.at([41.3, 15.5]);
    label(africaLabels, 'Red Sea', [departure[0] + 54, departure[1] - 18], 'map-sea');
    const labels = kerala.querySelector('[data-map-labels]');
    labels.replaceChildren();
    label(labels, 'Kerala', [targetX, height * .49 - india.height / 2 - (expanded ? 24 : 13)]);
    label(labels, 'Arabian Sea', [targetX - india.width * .15, height * .60], 'map-sea', 'end');
    label(labels, 'Indian Ocean', [Math.min(targetX, width - 49), height * .49 + india.height / 2 + (narrow ? 16 : 20)], 'map-sea');
    const end = india.at([75.65, 11.45]);
    end[0] -= 8;
    const mask = svg.querySelector('mask');
    for (const [key, value] of Object.entries({x: -width, y: -height, width: width * 4, height: height * 3})) mask.setAttribute(key, value);
    layout = {width, height, horn, shift, entry: width * .75, end};
    draw(reduced.matches || print.matches ? restingPhase : (currentTime() % duration) / duration);
  }

  function tick() {
    draw((currentTime() % duration) / duration);
    frame = requestAnimationFrame(tick);
  }

  function synchronize() {
    elapsed = currentTime();
    moving = false;
    cancelAnimationFrame(frame);
    const still = reduced.matches || print.matches;
    const inactive = document.body.dataset.view !== 'tree' || document.hidden;
    map.dataset.paused = `${still || userPaused || inactive}`;
    pause.hidden = reduced.matches;
    const action = userPaused ? 'Play map animation' : 'Pause map animation';
    pause.setAttribute('aria-label', action);
    pause.title = action;
    pause.dataset.play = String(userPaused);
    draw(still ? restingPhase : (elapsed % duration) / duration);
    if (layout && !still && !userPaused && !inactive) {
      startedAt = performance.now();
      moving = true;
      frame = requestAnimationFrame(tick);
    }
  }

  function restore() {
    if (dialog.open || map.parentElement === slot) return;
    slot.append(map);
    delete document.body.dataset.mapExpanded;
    map.classList.remove('is-expanded');
    expand.setAttribute('aria-expanded', 'false');
    expand.setAttribute('aria-label', 'Expand map');
    expand.title = 'Expand map';
    rebuild();
    if (restoreFocus && document.body.dataset.view === 'tree') expand.focus({preventScroll: true});
    synchronize();
  }

  function close(returnFocus = true) {
    restoreFocus = returnFocus;
    if (dialog.open) dialog.close();
    restore();
  }

  expand.addEventListener('click', () => {
    if (dialog.open) { close(); return; }
    restoreFocus = true;
    dialog.append(map);
    map.classList.add('is-expanded');
    dialog.showModal();
    document.body.dataset.mapExpanded = 'true';
    expand.setAttribute('aria-expanded', 'true');
    expand.setAttribute('aria-label', 'Close expanded map');
    expand.title = 'Close expanded map';
    expand.focus({preventScroll: true});
    rebuild();
    synchronize();
  });
  dialog.addEventListener('close', restore);
  pause.addEventListener('click', () => { userPaused = !userPaused; synchronize(); });
  reduced.addEventListener('change', synchronize);
  print.addEventListener('change', synchronize);
  document.addEventListener('visibilitychange', synchronize);
  new MutationObserver(synchronize).observe(document.body, {attributes: true, attributeFilter: ['data-view']});
  new ResizeObserver(rebuild).observe(map);

  async function load() {
    let payload;
    try {
      const response = await fetch(new URL('./assets/map-outlines.json?v=590f0ddc4e42', import.meta.url));
      if (!response.ok) throw new Error(`Map outlines request failed: ${response.status}`);
      payload = await response.json();
    } catch (error) {
      console.error('Could not load map outlines:', error);
      const message = map.querySelector('.map-error');
      message.textContent = 'The map could not load. Reload the page to try again.';
      message.hidden = false;
      return;
    }
    regions = payload.regions;
    rebuild();
    expand.disabled = false;
    pause.disabled = false;
    synchronize();
  }
  load();
  return close;
}
