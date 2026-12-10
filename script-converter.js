const virama = '\u0d4d';

const vowels = {
  a: { base: 'അ', sign: '' }, aa: { base: 'ആ', sign: 'ാ' },
  i: { base: 'ഇ', sign: 'ി' }, ii: { base: 'ഈ', sign: 'ീ' },
  u: { base: 'ഉ', sign: 'ു' }, uu: { base: 'ഊ', sign: 'ൂ' },
  e: { base: 'എ', sign: 'െ' }, ee: { base: null, sign: null },
  o: { base: 'ഒ', sign: 'ൊ' }, oo: { base: 'ഓ', sign: 'ോ' },
};

// Typeset matches from the existing review draft; null forms remain undecided.
const consonants = {
  b: 'ബ', c: 'ച', ch: 'റ്റ', d: 'ഡ', dh: 'ഢ', f: 'ഫ',
  g: 'ഗ', h: 'ഹ', j: 'ജ', k: 'ഖ', l: 'ല', m: 'മ',
  n: 'ന', ny: 'ഞ', q: 'ക', r: 'റ', s: 'സ', sh: 'ഷ',
  v: 'വ', y: 'യ', p: 'പ', ts: 'ത്സ',
  ph: null, t: null, x: null, w: null, z: null,
};

const keys = [
  ...Object.entries(vowels).map(([key, value]) => ({ kind: 'vowel', key, value })),
  ...Object.entries(consonants).map(([key, base]) => ({ kind: 'consonant', key, value: { base } })),
].sort((a, b) => b.key.length - a.key.length);
const segmenter = new Intl.Segmenter('om', { granularity: 'grapheme' });

export function compose(text) {
  const graphemes = new Map([...segmenter.segment(text)].map(({ index, segment }) => [index, segment]));
  const boundaries = new Set([...graphemes.keys(), text.length]);
  const tokens = [];
  let offset = 0;
  while (offset < text.length) {
    const token = /[a-z]/i.test(text[offset]) && keys.find(item => boundaries.has(offset + item.key.length) &&
      text.slice(offset, offset + item.key.length).toLowerCase() === item.key);
    if (token) {
      tokens.push({ ...token, raw: text.slice(offset, offset + token.key.length) });
      offset += token.key.length;
    } else {
      const raw = graphemes.get(offset);
      const literal = !/\p{L}/u.test(raw) || /^[\p{Script=Malayalam}\u200c\u200d]+$/u.test(raw);
      tokens.push({ kind: literal ? 'literal' : 'unmapped', raw });
      offset += raw.length;
    }
  }

  const parts = [];
  const pendingKeys = new Set();
  const unsupported = new Set();
  function append(kind, text) {
    const previous = parts.at(-1);
    if (previous?.kind === kind) previous.text += text;
    else parts.push({ kind, text });
  }
  for (let index = 0; index < tokens.length; index++) {
    const token = tokens[index];
    if (token.kind === 'literal' || token.kind === 'unmapped') {
      append(token.kind, token.raw);
      if (token.kind === 'unmapped') unsupported.add(token.raw);
    } else if (token.kind === 'vowel') {
      if (token.value.base !== null) append('script', token.value.base);
      else { pendingKeys.add(token.key); append('pending', token.raw); }
    } else {
      const vowel = tokens[index + 1]?.kind === 'vowel' ? tokens[index + 1] : null;
      if (token.value.base !== null && (!vowel || vowel.value.sign !== null)) {
        append('script', token.value.base + (vowel ? vowel.value.sign : virama));
      } else {
        if (token.value.base === null) pendingKeys.add(token.key);
        if (vowel?.value.sign === null) pendingKeys.add(vowel.key);
        append('pending', token.raw + (vowel?.raw ?? ''));
      }
      if (vowel) index++;
    }
  }
  return { parts, pendingKeys: [...pendingKeys], unsupported: [...unsupported] };
}
