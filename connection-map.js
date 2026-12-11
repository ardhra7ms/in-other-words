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
  const world = map.querySelector('[data-map-world]');
  const expand = map.querySelector('[data-map-expand]');
  const pause = map.querySelector('[data-map-pause]');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const print = matchMedia('print');
  const duration = 32000 / 1.3;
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
    return node;
  }

  function currentTime() { return elapsed + (moving ? performance.now() - startedAt : 0); }

  function draw(phase) {
    if (!layout) return;
    const travel = phase < .10 ? 0 : phase < .55 ? smooth((phase - .10) / .45) : phase < .70 ? 1 : 1 - smooth((phase - .70) / .30);
    const approach = smooth((travel - .25) / .65);
    const hornScale = 1.4 - .3 * approach;
    const keralaScale = .6 + .3 * approach;
    const hornX = layout.width * (.5 - .26 * approach);
    const hornY = layout.height * .5;
    const keralaX = layout.entryX + (layout.targetX - layout.entryX) * approach;
    const keralaY = layout.height * .54;
    const onHorn = point => { const [x, y] = layout.horn.at(point); return [hornX + x * hornScale, hornY + y * hornScale]; };
    const onKerala = point => { const [x, y] = layout.india.at(point); return [keralaX + x * keralaScale, keralaY + y * keralaScale]; };
    africa.querySelector('.map-outlines').setAttribute('transform', `translate(${hornX} ${hornY}) scale(${hornScale})`);
    kerala.querySelector('path').setAttribute('transform', `translate(${keralaX} ${keralaY}) scale(${keralaScale})`);
    kerala.style.opacity = smooth(approach / .25);
    const place = (name, [x, y]) => { layout.labels[name].setAttribute('x', x); layout.labels[name].setAttribute('y', y); };
    place('Ethiopia', onHorn([39.3, 8.6]));
    const eritrea = onHorn([38.9, 19.2]);
    place('Eritrea', [eritrea[0] - layout.landSize * 3.2 * (1 - approach), Math.max(layout.landSize, eritrea[1])]);
    const somalia = onHorn([51.8, 6]);
    place('Somalia', [somalia[0] - 18, Math.min(layout.height - layout.landSize, hornY + layout.horn.height * hornScale / 2 + layout.landSize)]);
    const start = onHorn([41.3, 15.5]);
    place('Red Sea', [start[0] + layout.landSize * 3.3, start[1] - layout.landSize * 1.5]);
    const keralaTop = keralaY - layout.india.height * keralaScale / 2;
    place('India', [keralaX, keralaTop - layout.landSize * 2.15]);
    place('Kerala', [keralaX, keralaTop - layout.landSize * .9]);
    place('Arabian Sea', [keralaX - layout.india.width * keralaScale * .3 - 8, keralaY + layout.india.height * keralaScale * .15]);
    place('Indian Ocean', [keralaX, keralaY + layout.india.height * keralaScale / 2 + layout.landSize * 1.2]);
    const gulf = onHorn([44, 12.4]);
    const cape = onHorn([52.5, 11.8]);
    const end = onKerala([75.65, 11.45]);
    end[0] -= 8;
    const d = `M${start} C${onHorn([42.2, 14.4])} ${onHorn([43, 12.6])} ${gulf} C${onHorn([48, 13.2])} ${onHorn([50.8, 13])} ${cape} C${[cape[0] + layout.width * .08, cape[1] + layout.height * .05]} ${[end[0] - layout.width * .08, end[1] + layout.height * .05]} ${end}`;
    trail.setAttribute('d', d);
    reveal.setAttribute('d', d);
    const length = trail.getTotalLength();
    reveal.setAttribute('stroke-dasharray', `${length} ${length}`);
    reveal.setAttribute('stroke-dashoffset', length * (1 - travel));
    const point = trail.getPointAtLength(length * travel);
    boat.setAttribute('transform', `translate(${point.x} ${point.y}) scale(.56)`);
    // Follow the boat so the changing map scale does not pull it backwards onscreen.
    const boatX = layout.startX + (layout.endX - layout.startX) * travel;
    world.setAttribute('transform', `translate(${boatX - point.x} 0)`);
  }

  function rebuild() {
    if (!regions || !map.clientWidth || !map.clientHeight) return;
    const width = map.clientWidth, height = map.clientHeight;
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    const horn = fit(['Ethiopia', 'Eritrea', 'Somalia'], 0, 0, width * .42, height * .66);
    const india = fit(['Kerala'], 0, 0, width * .504, height * .648);
    const targetX = Math.min(width * .77, width - india.width * .9 / 2 - 14);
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
    const labels = kerala.querySelector('[data-map-labels]');
    labels.replaceChildren();
    const labelNodes = {};
    for (const name of ['Ethiopia', 'Eritrea', 'Somalia']) labelNodes[name] = label(africaLabels, name, [0, 0]);
    labelNodes['Red Sea'] = label(africaLabels, 'Red Sea', [0, 0], 'map-sea');
    for (const name of ['India', 'Kerala']) labelNodes[name] = label(labels, name, [0, 0]);
    labelNodes['Arabian Sea'] = label(labels, 'Arabian Sea', [0, 0], 'map-sea', 'end');
    labelNodes['Indian Ocean'] = label(labels, 'Indian Ocean', [0, 0], 'map-sea');
    const landSize = parseFloat(getComputedStyle(labelNodes.Kerala).fontSize);
    const mask = svg.querySelector('mask');
    for (const [key, value] of Object.entries({x: -width, y: -height, width: width * 4, height: height * 3})) mask.setAttribute(key, value);
    layout = {width, height, horn, india, targetX, entryX: width + india.width * .6 / 2 + 24, landSize, labels: labelNodes, startX: width * .5 + horn.at([41.3, 15.5])[0] * 1.4, endX: targetX + india.at([75.65, 11.45])[0] * .9 - 8};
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
