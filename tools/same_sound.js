#!/usr/bin/env node
// Do two versions of a score sound the same? Compares the notes that abcjs would play.
//
//   node tools/same_sound.js one.abc other.abc
//       two files, voice by voice in the order of the score
//   node tools/same_sound.js --library build.js file.abc [more files]
//       the same files in another build of abcjs, such as the one of Michael Eskin's
//       ABC Transcription Tools (download abcjs-basic-eskin.js from its repository,
//       https://github.com/seisiuneer/abc-transcription-tools)
//   node tools/same_sound.js --typed typed.json [--folder abc-playback]
//       the listening versions against the typed digits (see tools/typed_sound.py)
//
// It compares the start and the pitch of every note; with --length also how long it sounds.
// Tremolo, trills, and grace notes are left out, because each build plays them in its own way.
// Exit code 1 if something differs.
const fs = require('fs');
const path = require('path');
const abcjs = require('abcjs');

const usage = 'usage: node tools/same_sound.js one.abc other.abc | --library build.js files | --typed typed.json [--folder abc-playback]';
const fail = (message) => { console.error(message); process.exit(2); };

// The Eskin build expects globals that the tool's app.js defines; these are its defaults (read on 2026-12-22).
function library(file) {
  Object.assign(globalThis, {
    gVoiceTuning: null, gChordIntervals: {}, gUseCustomGMSounds: true, gLastPlayerRepeat: false,
    gOverrideCustomGMSounds: false, gMIDIInitStillWaiting: false, gCustomGMSoundsOverride: false,
    gTheActiveSoundFont: 'default', gShowABCJSRenderProgress: false, gLastWarp: 100, gIsIOS: false,
    gTheActiveBodhranPitch: 'a', gTheActiveBanjoStyle: '0', gLocalStorageAvailable: false,
  });
  return require(path.resolve(file));
}

const plain = (text) => text.replace(/!trill[()]?!|!\/+!/g, '')
  .replace(/^(?!%|[A-Za-z]:)(.*)$/gm, (line) => line.replace(/\{[^}]*\}/g, ''));
const noTempo = (text) => text.replace(/\[Q:[^\]]*\]/g, '').replace(/^Q:.*\n/gm, '');

// [[ [start in quarter notes, pitch, length], ... ] for each voice], sorted by start and pitch
function play(lib, text) {
  const tune = lib.parseOnly(plain(text))[0];
  const order = (a, b) => a[0] - b[0] || a[1] - b[1];
  return tune.setUpAudio().tracks.map((t) => t.filter((e) => e.cmd === 'note')
    .map((e) => [e.start * 4, e.pitch, e.duration * 4]).sort(order));
}

// The first difference between two voices, or null. "x" stands for any drum sound.
function difference(a, b, length) {
  const same = (x, y) => Math.abs(x[0] - y[0]) < 0.02 && (x[1] === y[1] || y[1] === 'x')
    && (!length || Math.abs(x[2] - y[2]) < 0.02);
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if (!a[i] || !b[i] || !same(a[i], b[i])) return { i, a: a[i], b: b[i] };
  }
  return null;
}

const show = (n) => (n ? `pitch ${n[1]} at quarter note ${Math.round(n[0] * 1000) / 1000}, length ${Math.round(n[2] * 1000) / 1000}` : 'nothing');

function compare(name, one, two, length, voices) {
  const wrong = [];
  let notes = 0;
  for (let v = 0; v < Math.max(one.length, two.length); v++) {
    const a = one[v] || []; const b = two[v] || [];
    notes += a.length;
    const d = difference(a, b, length);
    if (d) wrong.push(`    voice ${voices ? voices[v] : v + 1}: ${a.length} and ${b.length} notes; note ${d.i + 1} is ${show(d.a)} in the first, ${show(d.b)} in the second`);
  }
  console.log(`${name}: ${wrong.length ? 'DIFFERENT' : 'the same'}, ${notes} notes`);
  wrong.forEach((w) => console.log(w));
  return !wrong.length;
}

const args = process.argv.slice(2);
const option = (name) => { const i = args.indexOf(name); return i < 0 ? null : args.splice(i, 2)[1] || fail(usage); };
const flag = (name) => { const i = args.indexOf(name); if (i < 0) return false; args.splice(i, 1); return true; };
const length = flag('--length');
const build = option('--library');
const typed = option('--typed');
const folder = option('--folder') || 'abc-playback';
const read = (f) => { try { return fs.readFileSync(f, 'utf8'); } catch (e) { return fail(e.message); } };
let good = 0; let all = 0;
const count = (ok) => { all += 1; if (ok) good += 1; };
if (typed) {
  const order = (a, b) => a[0] - b[0] || (a[1] > b[1] ? 1 : a[1] < b[1] ? -1 : 0);
  for (const [name, voices] of Object.entries(JSON.parse(read(typed)))) {
    const text = noTempo(read(path.join(folder, `${name}.abc`)));
    count(compare(name, play(abcjs, text), voices.map((v) => v[1].sort(order)), length, voices.map((v) => v[0])));
  }
} else if (build) {
  if (!args.length) fail(usage);
  const other = library(build);
  for (const f of args) count(compare(f, play(abcjs, read(f)), play(other, read(f)), length));
} else {
  if (args.length !== 2) fail(usage);
  count(compare(args.map((f) => path.basename(f)).join(' and '), play(abcjs, read(args[0])), play(abcjs, read(args[1])), length));
}
if (all > 1) console.log(`${good} of ${all} the same`);
process.exit(good === all ? 0 : 1);
