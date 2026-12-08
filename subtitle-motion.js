const subtitle = document.querySelector('#tree-subtitle');
const languages = [
  ['en', 'Afaan Oromoo in Malayalam'],
  ['ml', 'അഫാൻ ഓറോമോ, മലയാളത്തിൽ'],
];
const preference = matchMedia('(prefers-reduced-motion: reduce)');
let manuallyPaused = false;

subtitle.classList.add('subtitle-motion');
subtitle.dataset.ready = 'false';
subtitle.replaceChildren();
const accessible = document.createElement('span');
accessible.id = 'subtitle-accessible';
accessible.className = 'subtitle-accessible';
const visual = document.createElement('span');
visual.className = 'subtitle-visual';
visual.setAttribute('aria-hidden', 'true');

for (const [language, text] of languages) {
  const readable = document.createElement('span');
  readable.lang = language;
  readable.textContent = text;
  accessible.append(readable, document.createTextNode(' '));
  const face = document.createElement('span');
  face.className = 'subtitle-face';
  face.lang = language;
  const segmenter = new Intl.Segmenter(language, { granularity: 'grapheme' });
  for (const word of text.split(/(\s+)/u)) {
    if (/^\s+$/u.test(word)) {
      face.append(document.createTextNode(word));
      continue;
    }
    const group = document.createElement('span');
    group.className = 'subtitle-word';
    for (const { segment } of segmenter.segment(word)) {
      const glyph = document.createElement('span');
      glyph.className = 'subtitle-glyph';
      glyph.textContent = segment;
      group.append(glyph);
    }
    const baseline = document.createElement('span');
    baseline.className = 'subtitle-baseline';
    group.append(baseline);
    face.append(group);
  }
  visual.append(face);
}
subtitle.append(accessible, visual);

function syncPause() {
  subtitle.dataset.paused = `${manuallyPaused || document.hidden || preference.matches}`;
  subtitle.setAttribute('aria-pressed', `${manuallyPaused}`);
  subtitle.setAttribute('aria-label', manuallyPaused ? 'Resume letter animation' : 'Pause letter animation');
  subtitle.disabled = preference.matches;
}
subtitle.addEventListener('click', () => {
  manuallyPaused = !manuallyPaused;
  syncPause();
});
document.addEventListener('visibilitychange', syncPause);
preference.addEventListener('change', syncPause);
syncPause();

document.fonts.ready.then(() => {
  for (const face of visual.children) {
    const glyphs = [...face.querySelectorAll('.subtitle-glyph')];
    face.style.setProperty('--glyph-count', glyphs.length);
    glyphs.forEach((glyph, index) => {
      const baseline = glyph.parentElement.querySelector('.subtitle-baseline');
      const origin = baseline.getBoundingClientRect().top - glyph.getBoundingClientRect().top;
      glyph.style.setProperty('--baseline', `${origin}px`);
      glyph.style.setProperty('--phase', `${index / Math.max(1, glyphs.length - 1)}`);
    });
  }
  subtitle.dataset.ready = 'true';
});
