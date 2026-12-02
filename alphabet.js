function makeEntry(latin, label, kind, confirmed = true) {
  return {
    id: latin,
    latin,
    label,
    kind,
    confirmed,
    glyph: `assets/glyphs/${latin}.png`,
    bodyInkHeight: { chcha: 39, jy: 46 }[latin],
    // Reference forms are not syllable-composition rules for the writing tool.
    writingGlyph: null,
    audio: null,
    recordingRequired: true,
  };
}

// Labels and reading order follow the supplied sheets, including alternatives.
export const vowels = [
  ['a', 'A'], ['aa', 'Aa'], ['i', 'I'], ['ee', 'Ee'],
  ['u', 'U'], ['ooh', 'Ooh'], ['e', 'E (É)'], ['o', 'O'], ['oh', 'Oh'],
].map(([latin, label]) => makeEntry(latin, label, 'vowel'));

export const consonants = [
  ['b', 'B'], ['c', 'C'], ['ch', 'Ch'], ['d', 'D'], ['dh', 'Dh'], ['f', 'F'],
  ['g', 'G'], ['h', 'H'], ['j', 'J'], ['z', 'Z'], ['k', 'K'], ['l', 'L'],
  ['chcha', 'Chcha'], ['m', 'M'], ['n', 'N'], ['ny', 'Ny'], ['ph', 'Ph'], ['q', 'Q'],
  ['r', 'R'], ['s', 'S'], ['sh', 'Sh'], ['t', 'T'], ['jy', 'Jy'], ['v', 'V'],
  ['w', 'W'], ['x', 'X'], ['y', 'Y'], ['p', 'P'], ['ts', 'Ts'],
].map(([latin, label]) => makeEntry(latin, label, 'consonant', !['chcha', 'jy'].includes(latin)));

export const alphabet = [...vowels, ...consonants];

export const referenceAlphabet = [
  'a', 'b', 'c', 'ch', 'd', 'dh', 'e', 'f', 'g', 'h', 'i',
  'j', 'k', 'l', 'm', 'n', 'ny', 'o', 'p', 'ph', 'q', 'r',
  's', 'sh', 't', 'ts', 'u', 'v', 'w', 'x', 'y', 'z',
].map(latin => alphabet.find(entry => entry.latin === latin));

export const doubtfulLetters = alphabet.filter(entry => !entry.confirmed);

export const variants = [
  ['a', 'A'], ['i', 'I'], ['aa', 'Aa'], ['ee', 'Ee'], ['u', 'U'],
  ['ae', 'Ae'], ['ooh', 'Ooh'], ['o', 'O'], ['oh', 'Oh'],
].map(([latin, label]) => makeEntry(`sign-${latin}`, label, 'vowel symbol'));

export const discoveryLetters = alphabet.filter(entry => entry.confirmed);

export function tokenize(text, entries = discoveryLetters) {
  const keys = new Map(entries.map(entry => [entry.latin.toLowerCase(), entry]));
  const lengths = [...new Set(entries.map(entry => entry.latin.length))].sort((a, b) => b - a);
  const tokens = [];
  const normalized = text.normalize('NFC').replace(/[\u2018\u2019\u02bc]/g, "'");
  let offset = 0;
  while (offset < normalized.length) {
    const character = String.fromCodePoint(normalized.codePointAt(offset));
    if (/\s/u.test(character)) {
      tokens.push({ type: 'space', text: character });
      offset += character.length;
      continue;
    }
    let matched = false;
    for (const length of lengths) {
      const text = normalized.slice(offset, offset + length);
      const entry = keys.get(text.toLowerCase());
      if (entry) {
        tokens.push({ type: 'letter', text, entry });
        offset += length;
        matched = true;
        break;
      }
    }
    if (!matched) {
      tokens.push({ type: 'unsupported', text: character });
      offset += character.length;
    }
  }
  return tokens;
}
