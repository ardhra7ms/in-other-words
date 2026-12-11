import { alphabet, vowels, referenceAlphabet, doubtfulLetters, variants, discoveryLetters } from './alphabet.js?v=e8c4a2279b4c';
import { setupTypingGuide } from './typing-guide.js?v=83948806e7dd';
import { compose } from './script-converter.js?v=93dc59707d8b';
import { setupConnectionMap } from './connection-map.js?v=bb3d835a50fa';

const $ = selector => document.querySelector(selector);
const closeConnectionMap = setupConnectionMap();
const exhibit = $('#tree-exhibit');
const stage = $('#tree-stage');
const field = $('#butterflies');
const note = $('#letter-note');
const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
const compactScene = matchMedia('(max-width: 700px)');
const butterflySpeed = 0.7;
const speaker = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 9h4l5-4v14l-5-4H4zM17 8q5 4 0 8M19 4q9 8 0 16"/></svg>';
const butterflyDrawing = '<svg aria-hidden="true" viewBox="0 0 64 64"><g class="wing-left"><path class="wing rear-wing" d="M31 35C18 27 10 38 16 47 21 55 33 47 31 35Z"/><path class="wing" d="M31 35C16 39 7 24 14 14 23 3 36 20 31 35Z"/><path class="wing-accent" d="M29 31C19 34 12 24 17 17"/></g><g class="wing-right"><path class="wing rear-wing" d="M33 35C46 27 54 38 48 47 43 55 31 47 33 35Z"/><path class="wing" d="M33 35C48 39 57 24 50 14 41 3 28 20 33 35Z"/><path class="wing-accent" d="M35 31C45 34 52 24 47 17"/></g><path class="body-line" d="M32 43Q30 35 32 27"/><path class="antennae" d="M31 27C29 20 24 19 24 10Q24 6 21 7M33 27C35 20 40 19 40 10Q40 6 43 7"/><circle class="butterfly-head" cx="32" cy="27" r="1.7"/></svg>';
let activeButton = null;
let pinned = false;
let suppressFocus = false;
let currentAudio = null;
let audioButton = null;
let audioRequest = 0;
let printReady = false;
let revealTimer;
let revealQueue = [];
let pointerEngaged = false;

function sceneHasFocus() {
  return field.contains(document.activeElement) || note.contains(document.activeElement);
}

function cancelReveals() {
  clearTimeout(revealTimer);
  revealTimer = undefined;
}

function canRevealAutomatically() {
  return document.body.dataset.view === 'tree' && !document.hidden &&
    !motionPreference.matches && !pinned &&
    !pointerEngaged && !sceneHasFocus();
}

function nextButterfly() {
  if (!revealQueue.length) {
    revealQueue = [...field.querySelectorAll('.butterfly')];
    for (let index = revealQueue.length - 1; index > 0; index--) {
      const other = Math.floor(Math.random() * (index + 1));
      [revealQueue[index], revealQueue[other]] = [revealQueue[other], revealQueue[index]];
    }
    if (revealQueue[0] === activeButton) {
      [revealQueue[0], revealQueue[1]] = [revealQueue[1], revealQueue[0]];
    }
  }
  return revealQueue.shift();
}

function scheduleReveal(delay = 10000 + Math.floor(Math.random() * 5001)) {
  cancelReveals();
  if (!canRevealAutomatically()) return;
  revealTimer = setTimeout(() => {
    if (!canRevealAutomatically()) return;
    const button = nextButterfly();
    const entry = alphabet.find(letter => letter.id === button.dataset.letter);
    openLetter(entry, button, false, true);
    scheduleReveal();
  }, delay);
}

function positionLetterNote() {
  if (note.hidden) return;
  if (compactScene.matches) {
    note.style.removeProperty('left');
    note.style.removeProperty('top');
    return;
  }
  const sceneBounds = exhibit.getBoundingClientRect();
  const bounds = stage.getBoundingClientRect();
  const target = activeButton.getBoundingClientRect();
  const gap = 12;
  let left = target.right - bounds.left + gap;
  if (left + note.offsetWidth > bounds.width - gap) left = target.left - bounds.left - note.offsetWidth - gap;
  left = Math.max(gap, Math.min(left, bounds.width - note.offsetWidth - gap));
  let top = target.top - bounds.top - 20;
  if (left < target.right - bounds.left && left + note.offsetWidth > target.left - bounds.left) {
    top = target.bottom - bounds.top + gap;
    if (top + note.offsetHeight > bounds.height - gap) top = target.top - bounds.top - note.offsetHeight - gap;
  }
  top = Math.max(gap, Math.min(top, bounds.height - note.offsetHeight - gap));
  note.style.left = `${bounds.left - sceneBounds.left + left}px`;
  note.style.top = `${bounds.top - sceneBounds.top + top}px`;
}

function releasePointer() {
  pointerEngaged = false;
  if (!pinned && !sceneHasFocus()) stage.dataset.inspecting = 'false';
  scheduleReveal();
}

function glyphElement(entry, glyph = entry.glyph, balanceSize = false) {
  if (!glyph) {
    const placeholder = document.createElement('span');
    placeholder.className = 'glyph-placeholder';
    placeholder.textContent = 'Handwritten form to come';
    return placeholder;
  }
  const image = document.createElement('img');
  image.className = 'custom-glyph';
  if (balanceSize) {
    image.addEventListener('load', () => {
      // Crops have 8px padding per edge; annotations must not set the letter size.
      const inkHeight = entry.bodyInkHeight ?? image.naturalHeight - 16;
      const scale = Math.min(1, 28 / inkHeight);
      image.style.maxWidth = `min(100%, ${image.naturalWidth * scale}px)`;
      image.style.maxHeight = `min(100%, ${image.naturalHeight * scale}px)`;
    }, { once: true });
  }
  image.src = glyph;
  image.alt = `Handwritten form of ${entry.label}`;
  image.addEventListener('error', () => {
    const error = document.createElement('span');
    error.className = 'error-message';
    error.textContent = `The handwritten form of ${entry.label} could not load.`;
    image.replaceWith(error);
    printReady = false;
    $('#print-writing').disabled = true;
  }, { once: true });
  return image;
}

function stopAudio() {
  audioRequest++;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }
  if (audioButton) {
    audioButton.removeAttribute('aria-pressed');
    audioButton = null;
  }
}

async function playRecording(entry, button, error) {
  stopAudio();
  if (!entry.audio) return;
  error.textContent = '';
  const request = audioRequest;
  const recording = new Audio(entry.audio);
  currentAudio = recording;
  audioButton = button;
  button.setAttribute('aria-pressed', 'true');
  recording.addEventListener('ended', () => {
    if (currentAudio === recording) stopAudio();
  }, { once: true });
  recording.addEventListener('error', () => {
    if (request !== audioRequest) return;
    error.textContent = 'The recording could not play. Please try again.';
    stopAudio();
  }, { once: true });
  try {
    await recording.play();
  } catch (failure) {
    if (request !== audioRequest) return;
    error.textContent = 'The recording could not play. Please try again.';
    console.error('Pronunciation recording playback failed:', failure);
    stopAudio();
  }
}

function openLetter(entry, button, pin = false, automatic = false) {
  if (!automatic) cancelReveals();
  stage.dataset.inspecting = `${!automatic}`;
  note.dataset.reveal = automatic ? 'automatic' : 'manual';
  if (activeButton === button && !note.hidden) {
    pinned ||= pin;
    positionLetterNote();
    return;
  }
  stopAudio();
  if (activeButton) activeButton.setAttribute('aria-expanded', 'false');
  activeButton = button;
  pinned = pin;
  button.setAttribute('aria-expanded', 'true');
  $('#letter-heading').textContent = entry.label;
  $('#note-glyph').replaceChildren(glyphElement(entry, entry.glyph, true));
  const play = $('#note-audio');
  play.disabled = !entry.audio;
  play.setAttribute('aria-label', `Play pronunciation of ${entry.label}`);
  play.onclick = () => playRecording(entry, play, $('#note-audio-error'));
  $('#note-audio-state').textContent = entry.audio ? 'Recorded pronunciation' : '';
  $('#note-audio-state').hidden = !entry.audio;
  $('#note-audio-error').textContent = '';
  note.hidden = false;
  positionLetterNote();
}

function closeLetter(restoreFocus = false) {
  if (note.hidden) return;
  stopAudio();
  const previous = activeButton;
  note.hidden = true;
  delete note.dataset.reveal;
  stage.dataset.inspecting = 'false';
  if (previous) previous.setAttribute('aria-expanded', 'false');
  activeButton = null;
  pinned = false;
  if (restoreFocus && previous) {
    suppressFocus = true;
    previous.focus({ preventScroll: true });
    suppressFocus = false;
  }
}

discoveryLetters.forEach((entry, index) => {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'butterfly';
  button.dataset.letter = entry.id;
  button.setAttribute('aria-label', `Discover ${entry.label}`);
  button.setAttribute('aria-expanded', 'false');
  button.setAttribute('aria-controls', 'letter-note');
  button.style.setProperty('--angle', `${(index * 47 % 65) - 32}deg`);
  button.style.setProperty('--scale', `${0.64 + (index % 5) * 0.07}`);
  button.style.setProperty('--duration', `${(9 + (index % 5) * 1.1) / butterflySpeed}s`);
  button.style.setProperty('--delay', `${-index * 1.7}s`);
  button.style.setProperty('--beat', `${(0.36 + (index % 4) * 0.04) / butterflySpeed}s`);
  button.style.setProperty('--flutter-duration', `${1.7 / butterflySpeed}s`);
  button.innerHTML = butterflyDrawing;
  button.addEventListener('pointerenter', event => {
    if (event.pointerType !== 'mouse') return;
    pointerEngaged = true;
    cancelReveals();
    if (!pinned && !note.contains(document.activeElement)) openLetter(entry, button);
  });
  button.addEventListener('focus', () => {
    if (!suppressFocus) openLetter(entry, button, true);
  });
  button.addEventListener('pointerleave', releasePointer);
  button.addEventListener('click', event => {
    openLetter(entry, button, true);
    if (event.detail === 0) note.querySelector('.close-note').focus();
  });
  field.append(button);
});

function layoutButterflies() {
  const width = stage.clientWidth;
  if (!width) return;
  const columns = Math.max(1, Math.min(8, Math.floor((width - 16) / 72)));
  const rows = Math.ceil(discoveryLetters.length / columns);
  stage.style.setProperty('--butterfly-height', `${rows * 72 + 16}px`);
  const cellWidth = (width - 16) / columns;
  const cellHeight = (stage.clientHeight - 16) / rows;
  for (const [index, button] of [...field.children].entries()) {
    const row = Math.floor(index / columns);
    const rowCount = Math.min(columns, discoveryLetters.length - row * columns);
    const jitterX = Math.sin(index * 2.4) * Math.max(0, (cellWidth - 64) / 2);
    const jitterY = Math.cos(index * 3.7) * Math.max(0, (cellHeight - 64) / 2);
    const x = 8 + (columns - rowCount) * cellWidth / 2 + (index % columns + 0.5) * cellWidth + jitterX;
    const y = 8 + (row + 0.5) * cellHeight + jitterY;
    button.style.setProperty('--x', `${x}px`);
    button.style.setProperty('--y', `${y}px`);
  }
  positionLetterNote();
}
new ResizeObserver(layoutButterflies).observe(stage);

exhibit.addEventListener('pointerleave', releasePointer);
note.addEventListener('pointerenter', event => {
  if (event.pointerType === 'mouse') {
    pointerEngaged = true;
    cancelReveals();
  }
});
note.addEventListener('pointerleave', releasePointer);
exhibit.addEventListener('focusin', cancelReveals);
exhibit.addEventListener('focusout', () => {
  queueMicrotask(() => {
    if (!sceneHasFocus()) {
      closeLetter();
      scheduleReveal();
    }
  });
});
exhibit.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !note.hidden) {
    event.preventDefault();
    closeLetter(true);
  }
  if (event.key === 'ArrowDown' && activeButton && !note.hidden && field.contains(event.target)) {
    event.preventDefault();
    note.querySelector('button').focus();
  }
});
document.addEventListener('pointerdown', event => {
  if (!exhibit.contains(event.target)) {
    pointerEngaged = false;
    closeLetter();
    scheduleReveal();
  }
});
note.querySelector('.close-note').addEventListener('click', () => {
  cancelReveals();
  closeLetter(true);
});
window.addEventListener('resize', positionLetterNote);
new ResizeObserver(positionLetterNote).observe(note);
document.fonts.ready.then(positionLetterNote);

function updateMotion() {
  stage.dataset.paused = `${motionPreference.matches}`;
  scheduleReveal();
}
motionPreference.addEventListener('change', updateMotion);
updateMotion();
document.addEventListener('visibilitychange', () => {
  stage.dataset.suspended = `${document.hidden}`;
  scheduleReveal();
});

function renderTile(entry, headingLevel) {
  const article = document.createElement('article');
  article.className = 'letter-tile';
  article.dataset.letter = entry.id;
  const top = document.createElement('div');
  top.className = 'tile-top';
  const heading = document.createElement(`h${headingLevel}`);
  heading.lang = 'om';
  heading.textContent = entry.label;
  top.append(heading);
  const glyph = document.createElement('div');
  glyph.className = 'tile-glyph';
  glyph.append(glyphElement(entry, entry.glyph, true));
  if (!entry.confirmed) {
    const pending = document.createElement('p');
    pending.className = 'field-note';
    pending.textContent = 'Marked ? in the source.';
    article.append(pending);
  }
  const audio = document.createElement('div');
  audio.className = 'audio-row';
  const play = document.createElement('button');
  play.type = 'button';
  play.className = 'audio-button';
  play.innerHTML = speaker;
  play.setAttribute('aria-label', `Play pronunciation of ${entry.label}`);
  play.disabled = !entry.audio;
  const state = document.createElement('span');
  state.className = 'audio-state';
  state.textContent = entry.audio ? 'Recorded pronunciation' : '';
  state.hidden = !entry.audio;
  const error = document.createElement('p');
  error.className = 'error-message';
  error.setAttribute('role', 'alert');
  play.addEventListener('click', () => playRecording(entry, play, error));
  audio.append(play, state);
  article.prepend(top, glyph);
  article.append(audio, error);
  return article;
}
$('#alphabet-grid').replaceChildren(...referenceAlphabet.map(entry => renderTile(entry, 3)));
$('#doubtful-grid').replaceChildren(...doubtfulLetters.map(entry => renderTile(entry, 3)));
$('#vowels-grid').replaceChildren(...vowels.map(entry => renderTile(entry, 3)));
$('#variants-grid').replaceChildren(...variants.map(entry => renderTile(entry, 3)));

const firstTile = $('#alphabet-grid .letter-tile');
const firstSpeaker = firstTile.querySelector('.audio-button');
const speakerHint = document.createElement('div');
speakerHint.className = 'speaker-hint';
speakerHint.innerHTML = '<span id="speaker-hint-text">Hear the letter</span><button type="button" class="close-speaker-hint" aria-label="Close pronunciation hint">&times;</button>';
firstSpeaker.setAttribute('aria-describedby', 'speaker-hint-text');
const scriptReference = $('.script-reference');
$('#alphabet-grid').before(speakerHint);
function positionSpeakerHint() {
  if (speakerHint.hidden || $('#script-view').hidden || !speakerHint.getClientRects().length) return;
  const anchor = firstSpeaker.querySelector('svg').getBoundingClientRect();
  const reference = scriptReference.getBoundingClientRect();
  speakerHint.style.top = `${anchor.top + anchor.height / 2 - reference.top}px`;
  speakerHint.style.setProperty('--hint-needle', `${anchor.left - speakerHint.getBoundingClientRect().right - 6}px`);
}
const speakerHintLayout = new ResizeObserver(positionSpeakerHint);
speakerHintLayout.observe(scriptReference);
speakerHintLayout.observe(firstTile);
document.fonts.ready.then(positionSpeakerHint);
function closeSpeakerHint() {
  const restoreFocus = speakerHint.contains(document.activeElement);
  speakerHint.hidden = true;
  firstTile.dataset.hintDismissed = 'true';
  firstSpeaker.removeAttribute('aria-describedby');
  if (restoreFocus) {
    const target = firstSpeaker.disabled ? firstTile.querySelector('h3') : firstSpeaker;
    if (target !== firstSpeaker) target.tabIndex = -1;
    target.focus({ preventScroll: true });
  }
}
speakerHint.querySelector('button').addEventListener('click', closeSpeakerHint);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && document.body.dataset.view === 'script' && !speakerHint.hidden) {
    event.preventDefault();
    closeSpeakerHint();
  }
});

const input = $('#latin-input');
const closeTypingGuide = setupTypingGuide(referenceAlphabet);
const draftKey = 'in-other-words:draft';
let savedDraft = null;

function updateWritingControls() {
  $('#clear-input').disabled = input.value.length === 0 && savedDraft === null;
  $('#save-draft').disabled = input.value.length === 0 || input.value === savedDraft;
}

function reportDraftError(error, message) {
  if (!(error instanceof DOMException) || !['SecurityError', 'QuotaExceededError'].includes(error.name)) throw error;
  console.error('Browser draft storage failed:', error);
  $('#draft-status').textContent = '';
  $('#draft-error').textContent = message;
}

function renderWriting() {
  const output = $('#script-output');
  const status = $('#writing-status');
  status.dataset.unresolved = 'false';
  if (!input.value) {
    const placeholder = document.createElement('span');
    placeholder.className = 'output-placeholder';
    placeholder.lang = 'ml';
    placeholder.textContent = 'എഴുതുക';
    output.replaceChildren(placeholder);
    status.textContent = '';
  } else {
    const result = compose(input.value);
    output.replaceChildren(...result.parts.map(part => {
      if (part.kind === 'script' || part.kind === 'literal') return document.createTextNode(part.text);
      const unresolved = document.createElement('span');
      unresolved.className = 'unresolved-input';
      unresolved.lang = part.kind === 'pending' ? 'om' : '';
      unresolved.textContent = part.text;
      return unresolved;
    }));
    output.normalize();
    const notes = ['Draft conversion.'];
    if (result.pendingKeys.length) notes.push(`Forms not assigned: ${result.pendingKeys.join(', ')}.`);
    if (result.unsupported.length) notes.push(`Unmapped input: ${result.unsupported.join(', ')}.`);
    status.dataset.unresolved = String(Boolean(result.pendingKeys.length || result.unsupported.length));
    status.textContent = input.value.trim() ? notes.join(' ') : '';
  }
  updateWritingControls();
  printReady = input.value.trim().length > 0;
  $('#print-writing').disabled = !printReady;
}
input.addEventListener('input', () => {
  renderWriting();
  $('#draft-status').textContent = savedDraft === null ? '' : input.value === savedDraft ? 'Saved in this browser.' : 'Changes not saved.';
});
$('#save-draft').addEventListener('click', () => {
  try {
    localStorage.setItem(draftKey, input.value);
    savedDraft = input.value;
    $('#draft-error').textContent = '';
    $('#draft-status').textContent = 'Saved in this browser.';
    updateWritingControls();
  } catch (error) {
    reportDraftError(error, "Could not save your draft in this browser. Your words are still in the text box.");
  }
});
$('#clear-input').addEventListener('click', () => {
  $('#draft-status').textContent = '';
  try {
    localStorage.removeItem(draftKey);
    savedDraft = null;
    $('#draft-error').textContent = '';
  } catch (error) {
    reportDraftError(error, 'Could not remove the saved draft from this browser.');
  }
  input.value = '';
  renderWriting();
  input.focus();
});
$('#print-writing').addEventListener('click', () => {
  renderWriting();
  if (printReady) window.print();
});
$('#print-script').addEventListener('click', () => window.print());

try {
  savedDraft = localStorage.getItem(draftKey);
  if (savedDraft !== null) {
    input.value = savedDraft;
    $('#draft-status').textContent = 'Saved draft restored.';
  }
} catch (error) {
  reportDraftError(error, 'Could not open saved drafts in this browser. You can still type here.');
}
renderWriting();

const routes = new Set(['tree', 'write', 'script', 'story']);
let firstRoute = true;
function route() {
  cancelReveals();
  pointerEngaged = false;
  const requested = location.hash.slice(1);
  const current = routes.has(requested) ? requested : 'tree';
  if (requested && !routes.has(requested)) history.replaceState(null, '', '#tree');
  if (current !== 'write') closeTypingGuide();
  if (current !== 'tree') closeConnectionMap(false);
  closeLetter();
  stopAudio();
  for (const name of routes) {
    $(`#${name}-view`).hidden = name !== current;
    const link = $(`[data-route='${name}']`);
    if (name === current) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  document.body.dataset.view = current;
  if (current === 'script') positionSpeakerHint();
  if (current === 'tree') layoutButterflies();
  document.title = current === 'tree' ? 'In Other Words' : `${$(`[data-route='${current}']`).textContent} - In Other Words`;
  if (!firstRoute) {
    window.scrollTo({ top: 0, behavior: 'instant' });
  }
  if (current === 'write') input.focus({ preventScroll: true });
  else if (!firstRoute) $(`#${current}-view h1`).focus({ preventScroll: true });
  firstRoute = false;
  scheduleReveal(800);
}
window.addEventListener('hashchange', route);
route();
