#!/usr/bin/env node
// Make a copy of an ABC file that shows as number notation (jianpu) in abc2svg,
// the program behind Jean-François Moine's editor:
//   http://moinejf.free.fr/js/edit-1.xhtml
//
// Usage:
//   node tools/abc2jianpu.js <file.abc>                     dry run: says what it would do
//   node tools/abc2jianpu.js <file.abc> --write             writes the copy
//   node tools/abc2jianpu.js <file.abc> --octave dihu=+1    prints the part dihu one octave higher
//   node tools/abc2jianpu.js <file.abc> --out copy.abc      names the copy
//
// The copy of abc/<book>/<name>.abc goes to abc-jianpu/<book>/<name>.abc. The copy of
// any other file goes beside it, as <name>-简谱.abc. The file you give is never changed,
// and a file that this program did not make is never overwritten.
//
// What it changes, and why (tested on 2026-12-24 with abc2svg as served on that page):
//   - "jianpu=1" on every part with pitches. Percussion stays in ordinary notes,
//     because abc2svg would print drum sounds as digits.
//   - A spacer (y) at the start of each part. Without it abc2svg stops with an error when
//     a part other than the first opens with a half note, a half rest, or anything longer.
//   - Tremolo strokes as slashes beside the digit. abc2svg draws them under the digit,
//     where they look like the underlines of a short note.
//   - One line for each part. abc2svg stops with an error at some staves with two parts.
//   - Drum sounds: the %%percmap lines move into the first percussion part. In the heading,
//     abc2svg applies them to every part, and pitched notes would sound as drums.
//   - Bar numbers: %%barnumbers is the abcjs name of the setting, %%measurenb that of abc2svg.
//   - Octave dots: a part whose notes stand lower or higher in the ABC file than in the
//     printed source is printed as in the source. The sound does not change. The program
//     knows such parts from the comment that jianpu2abc.py writes ("... is written 2
//     octave(s) lower than the source prints it."). Use --octave for any other part.
//   - The key of a part that begins in a key of its own, after its name ("定音鼓 1=C"). abc2svg
//     prints one key for the whole score, and the digits of such a part would be misread.
//
// Known limit: where the source moves "1" down an octave at a change of key ("1=G,"), the copy
// prints the notes after it an octave lower than the source (鲜花舞, 龙腾虎跃, and 高胡 in 打盅盘).
//
// The key line decides the digits: 1 is the note named by K:. A part in another key needs its own.
//
// The functions work in a web page too; there they are in the global abc2jianpu.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.abc2jianpu = factory();
})(typeof self !== 'undefined' ? self : this, () => {
  const MARK = '% Number notation (jianpu) copy for abc2svg, made by tools/abc2jianpu.js. Do not edit this copy.';
  // Steps of the key note above C, by the number of sharps (or flats, below 0).
  const TONIC = { '-7': 0, '-6': 4, '-5': 1, '-4': 5, '-3': 2, '-2': 6, '-1': 3, 0: 0, 1: 4, 2: 1, 3: 5, 4: 2, 5: 6, 6: 3, 7: 0 };
  const FIFTHS = { C: 0, G: 1, D: 2, A: 3, E: 4, B: 5, F: -1 };
  const MODES = { maj: 0, ion: 0, mix: -1, dor: -2, m: -3, min: -3, aeo: -3, phr: -4, loc: -5, lyd: 1 };

  const ONE = ['Cb', 'Gb', 'Db', 'Ab', 'Eb', 'Bb', 'F', 'C', 'G', 'D', 'A', 'E', 'B', 'F#', 'C#'];

  // The number of sharps of a K: field (flats below 0), or null if the field names no key (K:clef=...).
  function sharpsOf(field) {
    const m = field.trim().match(/^([A-G])([#b]?)\s*(maj|ion|mix|dor|min|aeo|phr|loc|lyd|m)?[a-z]*/i);
    if (!m || !/^[A-G]/.test(field.trim())) return null;
    const sharps = FIFTHS[m[1]] + (m[2] === '#' ? 7 : m[2] === 'b' ? -7 : 0) + MODES[(m[3] || 'maj').toLowerCase()];
    return sharps in TONIC ? sharps : null;
  }

  // The note that 1 stands for: as steps above C, and by name.
  const tonic = (field) => { const n = sharpsOf(field); return n === null ? null : TONIC[n]; };
  const one = (field) => { const n = sharpsOf(field); return n === null ? null : ONE[n + 7]; };

  // The key that a part's first line of music sets before its first note or rest, or null.
  function ownKey(music) {
    const before = music.match(/^(?:\s|\[[A-Za-z]:[^\]]*\]|"[^"]*"|![^! ]*!)*/)[0];
    const keys = [...before.matchAll(/\[K:([^\]]*)\]/g)].map((m) => one(m[1])).filter(Boolean);
    return keys.length ? keys[keys.length - 1] : null;
  }

  // The octave dots of every note in a line of music: +1 for a dot above, -1 for a dot below.
  function dots(line, key) {
    const out = [];
    const text = line.replace(/"[^"]*"|![^! ]*!|%.*$/g, '');
    for (const m of text.matchAll(/\[K:([^\]]*)\]|\[[A-Za-z]:[^\]]*\]|([A-Ga-g])([,']*)/g)) {
      if (m[1] !== undefined) { const t = tonic(m[1]); if (t !== null) key.now = t; continue; }
      if (!m[2]) continue;
      const step = 'CDEFGAB'.indexOf(m[2].toUpperCase()) + (m[2] >= 'a' ? 7 : 0)
        + 7 * ((m[3].match(/'/g) || []).length - (m[3].match(/,/g) || []).length);
      out.push(Math.floor((step - key.now) / 7));
    }
    return out;
  }

  const scoreShift = (n) => (n > 0 ? 'C' + ','.repeat(n) + 'C' : 'CC' + ','.repeat(-n));

  // Returns { text, notes }: the copy, and what a person should know about it.
  // octaves: { voice id: octaves to move the printed notes up }.
  function convert(source, octaves = {}) {
    const notes = [];
    const lines = source.replace(/\r\n?/g, '\n').split('\n');
    const out = [];
    let tune = null;
    const known = new Set();

    const close = () => {
      if (!tune) return;
      // A tune without V: lines has one part.
      if (!tune.order.length) out.splice(tune.top + 1, 0, '%%jianpu 1');
      for (const id of tune.order) {
        const v = tune.voices[id];
        known.add(id);
        if (v.percussion) {
          tune.drums.push(id);
          if (tune.percmap.length) out[v.line] = out[v.line].replace(/\s*$/, '') + ' perc=MIDIdrum';
          continue;
        }
        const up = id in octaves ? octaves[id] : v.lowered;
        let add = ' jianpu=1';
        if (up) { add += ` score=${scoreShift(up)}`; notes.push(`${v.name} (${id}): printed ${Math.abs(up)} octave(s) ${up > 0 ? 'higher' : 'lower'} than it stands in the ABC file; the sound does not change`); }
        if (v.own && v.own !== tune.one) {
          const named = /\b(name|nm)="([^"]*)"/;
          if (named.test(out[v.line])) out[v.line] = out[v.line].replace(named, (_, a, b) => `${a}="${b} 1=${v.own}"`);
          else add += ` name="1=${v.own}"`;
          notes.push(`${v.name} (${id}): in a key of its own, 1=${v.own}, which is printed after its name`);
        }
        out[v.line] = out[v.line].replace(/\s*$/, '') + add;
        const d = v.dots.map((x) => x + up);
        if (d.length > 7) {
          const load = (k) => d.reduce((s, x) => s + Math.abs(x + k), 0) / d.length;
          const best = [1, -1, 2, -2].sort((a, b) => load(a) - load(b))[0];
          if (load(0) > 1.2 && load(best) < load(0) / 2) notes.push(`${v.name} (${id}): most notes have octave dots. --octave ${id}=${up + best > 0 ? '+' : ''}${up + best} would print it with fewer`);
        }
      }
      if (tune.percmap.length && tune.drums.length) out.splice(tune.keyLine + 1, 0, `V:${tune.drums[0]}`, ...tune.percmap);
      if (tune.drums.length) notes.push(`percussion stays in ordinary notes: ${tune.drums.map((i) => tune.voices[i].name).join(', ')}`);
      if (tune.joined) notes.push('parts that share a staff get a line each');
      tune = null;
    };

    for (const raw of lines) {
      let line = raw;
      if (/^X:/.test(line)) {
        close();
        tune = { top: out.length, order: [], voices: {}, body: false, now: '', begun: new Set(), key: 0, one: 'C', drums: [], joined: false, lowered: {}, percmap: [], keyLine: 0 };
        out.push(line);
        continue;
      }
      if (!tune) { out.push(line); continue; }
      let m = line.match(/^%.*\((\S+)\) is written (\d+) octave\(s\) (lower|higher) than the source prints it/);
      if (m) {
        const n = Number(m[2]) * (m[3] === 'lower' ? 1 : -1);
        tune.lowered[m[1]] = n;
        if (tune.voices[m[1]]) tune.voices[m[1]].lowered = n;
      }
      if (/^%%barnumbers\b/.test(line)) line = line.replace('%%barnumbers', '%%measurenb');
      if (/^%%percmap\b/.test(line) && !tune.body) { tune.percmap.push(line); continue; }
      if (/^%%setbarnb\s+0\s*$/.test(line)) continue;       // abc2svg refuses bar 0
      if (/^%%(score|staves)\b/.test(line) && /[()]/.test(line)) { line = line.replace(/[()]/g, ' '); tune.joined = true; }
      m = line.match(/^V:\s*(\S+)(.*)$/);
      if (m) {
        tune.now = m[1];
        if (!tune.voices[m[1]]) {
          const name = m[2].match(/\b(?:name|nm)="([^"]*)"/);
          tune.order.push(m[1]);
          tune.voices[m[1]] = { line: out.length, name: name ? name[1] : m[1], percussion: /clef=perc/.test(m[2]), lowered: tune.lowered[m[1]] || 0, dots: [], key: { now: tune.key } };
        }
        out.push(line);
        continue;
      }
      if (/^K:/.test(line)) {
        const t = tonic(line.slice(2));
        if (!tune.body) {
          if (t !== null) { tune.key = t; tune.one = one(line.slice(2)); }
          Object.values(tune.voices).forEach((v) => { v.key.now = tune.key; });
          tune.body = true;
          tune.keyLine = out.length;
        } else if (tune.voices[tune.now] && t !== null) tune.voices[tune.now].key.now = t;
        out.push(line);
        continue;
      }
      if (!tune.body || /^%/.test(line) || /^[A-Za-z+]:/.test(line) || !line.trim()) {
        if (!line.trim()) close();
        out.push(line);
        continue;
      }
      // A line of music.
      m = line.match(/^\s*\[V:\s*([^\]\s]+)[^\]]*\]\s*/);
      if (m) tune.now = m[1];
      const head = m ? m[0] : '';
      let music = line.slice(head.length);
      const v = tune.voices[tune.now];
      if (v && v.percussion) { out.push(line); continue; }
      if (v) v.dots.push(...dots(music, v.key));
      music = music.replace(/!(\/{1,3})!/g, (_, s) => `"@9,2${s}"`);
      if (!tune.begun.has(tune.now)) { tune.begun.add(tune.now); if (v) v.own = ownKey(music); music = 'y ' + music; }
      out.push(head.trimEnd() + (head ? ' ' : '') + music);
    }
    close();
    for (const id of Object.keys(octaves)) if (!known.has(id)) throw new Error(`no part ${id}; the parts are: ${[...known].join(', ')}`);
    const first = /^%abc/.test(out[0] || '') ? 1 : 0;
    out.splice(first, 0, MARK);
    return { text: out.join('\n'), notes };
  }
  return { convert, MARK };
});

if (typeof require === 'function' && require.main === module) {
  const fs = require('fs');
  const path = require('path');
  const { convert, MARK } = module.exports;
  const fail = (message) => { console.error(message); process.exit(2); };
  const args = process.argv.slice(2);
  const octaves = {};
  let file; let to; let write = false;
  while (args.length) {
    const a = args.shift();
    if (a === '--write') write = true;
    else if (a === '--out') to = args.shift();
    else if (a === '--octave') {
      const m = (args.shift() || '').match(/^(.+)=([+-]?[0-3])$/);
      if (!m) fail('--octave needs a part and a number, such as dihu=+1');
      octaves[m[1]] = Number(m[2]);
    } else if (a.startsWith('--') || file) fail('usage: node tools/abc2jianpu.js <file.abc> [--octave part=+1] [--out copy.abc] [--write]');
    else file = a;
  }
  if (!file) fail('usage: node tools/abc2jianpu.js <file.abc> [--octave part=+1] [--out copy.abc] [--write]');
  let result;
  try { result = convert(fs.readFileSync(file, 'utf8'), octaves); } catch (e) { fail(e.message); }
  if (!to) {
    const rel = path.relative(path.join(__dirname, '..', 'abc'), path.resolve(file));
    to = rel.startsWith('..') || path.isAbsolute(rel) ? file.replace(/(\.abc)?$/, '-简谱.abc') : path.join(__dirname, '..', 'abc-jianpu', rel);
  }
  if (path.resolve(to) === path.resolve(file)) fail('the copy cannot replace the file itself');
  if (fs.existsSync(to) && !fs.readFileSync(to, 'utf8').includes(MARK)) fail(`${to} exists and was not made by this program; nothing written`);
  result.notes.forEach((n) => console.log('  ' + n));
  if (write) {
    fs.mkdirSync(path.dirname(to), { recursive: true });
    fs.writeFileSync(to, result.text);
    console.log('wrote ' + path.relative(process.cwd(), to));
  } else console.log(`dry run: would write ${path.relative(process.cwd(), to)} (add --write)`);
}
