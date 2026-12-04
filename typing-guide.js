export function setupTypingGuide(letters) {
  const dialog = document.querySelector('#typing-guide');
  const opener = document.querySelector('#open-typing-guide');
  const narrowScreen = matchMedia('(max-width: 1199px)');

  function keycap(key) {
    const cap = document.createElement('kbd');
    cap.className = 'typing-guide-key';
    cap.textContent = key;
    return cap;
  }

  for (const letter of letters) {
    const item = document.createElement('li');
    item.append(keycap(letter.latin));
    dialog.querySelector('.typing-guide-letters').append(item);
  }
  for (const key of 'aeiou') {
    const pair = document.createElement('li');
    pair.append(keycap(key), keycap(key + key));
    dialog.querySelector('.typing-guide-vowels').append(pair);
  }
  for (const [key, meaning] of [['b', 'Bare'], ['ba', '+ a'], ['bi', '+ i'], ['bii', 'Long i'], ['bba', 'Double b']]) {
    const item = document.createElement('li');
    const hint = document.createElement('span');
    hint.className = 'typing-guide-hint';
    hint.textContent = meaning;
    item.append(keycap(key), hint);
    dialog.querySelector('.typing-guide-patterns').append(item);
  }

  function syncState() {
    opener.setAttribute('aria-expanded', String(dialog.open));
    if (dialog.open) document.body.dataset.typingGuideMode = narrowScreen.matches ? 'modal' : 'docked';
    else delete document.body.dataset.typingGuideMode;
  }

  function open() {
    if (narrowScreen.matches) dialog.showModal();
    else dialog.show();
    syncState();
  }

  function close() {
    if (dialog.open) dialog.close();
    syncState();
  }

  opener.addEventListener('click', () => {
    if (dialog.open) close();
    else open();
  });
  dialog.querySelector('.close-typing-guide').addEventListener('click', close);
  dialog.addEventListener('close', () => {
    if (!dialog.open) syncState();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && dialog.open && !dialog.matches(':modal')) {
      event.preventDefault();
      close();
    }
  });
  narrowScreen.addEventListener('change', () => {
    if (!dialog.open) return;
    const previous = document.activeElement;
    dialog.close();
    open();
    if (dialog.contains(previous)) previous.focus({ preventScroll: true });
  });
  opener.disabled = false;
  return close;
}
