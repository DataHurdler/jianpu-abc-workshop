#!/usr/bin/env node
// Check ABC files with abcjs: parse warnings, bar lines per voice, the bar number
// at the start of each line, tempo changes that a voice would miss in playback,
// and the range each voice plays.
//
// Usage:
//   node tools/check_abc.js abc/<书名>/<曲名>.abc [more files]
//
// Read-only: it writes nothing. Exit status is 1 if any file has a parse
// warning, voices with different numbers of bar lines, or a line whose bar
// number in abcjs (%%barnumbers 0) is not the one in the comment above that
// line ("% p. 3, system 1, bars 18-24"), or a voice that misses a tempo change.
// abcjs gives a tempo change to the other voices only where their time is the
// same to the last decimal, and triplets put the time a little off. The cure is
// the header line "tempo-marks: every part" in the jianpu file. The played ranges are
// printed for a person to compare with the instruments; a wrong octave is
// not an error the program can know about.
//
// Needs abcjs: run "npm install" once in the repository root.
const fs = require('fs');
let abcjs;
try {
  abcjs = require('abcjs');
} catch (e) {
  console.error('abcjs is not installed. Run "npm install" in the repository root.');
  process.exit(2);
}
// The sequencer inside abcjs: it is where the tempo changes are handed to the voices.
const path = require('path');
const sequence = require(path.join(path.dirname(require.resolve('abcjs/package.json')), 'src/synth/abc_midi_sequencer'));
const tempos = (voice) => {
  let now = null;
  const found = [];
  for (const el of voice) {
    if (el.el_type !== 'tempo' || el.qpm === now) continue;
    now = el.qpm;
    found.push(`${now} at ${Math.round((el.timing || 0) * 1000) / 1000}`);
  }
  return found.join(', ');
};
const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const noteName = (m) => NAMES[m % 12] + (Math.floor(m / 12) - 1);

const files = process.argv.slice(2);
if (!files.length) {
  console.error('usage: node tools/check_abc.js <file.abc> [more files]');
  process.exit(2);
}
console.log('abcjs ' + require('abcjs/package.json').version);
let failed = false;
for (const file of files) {
  const src = fs.readFileSync(file, 'utf8');
  const voices = [...src.matchAll(/^V:(\S+) name="([^"]*)"(.*)$/gm)].map((m) => ({ id: m[1], name: m[2], opts: m[3].trim() }));
  for (const tune of abcjs.parseOnly(src)) {
    const warnings = (tune.warnings || []).map((w) => w.replace(/<[^>]+>/g, ''));
    const bars = [];
    for (const line of tune.lines) {
      if (!line.staff) continue;
      let i = 0;
      for (const staff of line.staff) {
        for (const voice of staff.voices) {
          bars[i] = (bars[i] || 0) + voice.filter((el) => el.el_type === 'bar').length;
          i++;
        }
      }
    }
    const tracks = tune.setUpAudio().tracks;
    const sameBars = new Set(bars).size <= 1;
    // abcjs prints no number on the first line, so a missing number there is bar 1.
    // It prints none for bar 0 either (an opening that the book leaves unnumbered);
    // a longer opening is bars -4 to 0, say, and counts as bar 0 here.
    const zero = /^%%setbarnb 0$/m.test(src);
    const counted = [...src.matchAll(/^% .*, bars? (-?\d+)(?:(?:-| to )-?\d+)?$/gm)].map((m) => Math.max(0, Number(m[1])));
    const printed = tune.lines.filter((l) => l.staff)
      .map((l, i) => l.staff[0].barNumber || (zero && counted[i] === 0 ? 0 : 1));
    const wrongNumbers = !/^%%barnumbers 0$/m.test(src) ? ['no %%barnumbers 0 line']
      : printed.length !== counted.length ? [`${printed.length} lines, ${counted.length} system comments`]
        : printed.map((n, i) => (n === counted[i] ? '' : `line ${i + 1}: ${n}, not ${counted[i]}`)).filter(Boolean);
    const heard = sequence(tune, {}).map(tempos);
    const missed = heard.map((t, i) => (t === heard[0] ? '' : `${(voices[i] || { id: i }).id}: ${t}; the first voice: ${heard[0]}`)).filter(Boolean);
    const ok = warnings.length === 0 && sameBars && wrongNumbers.length === 0 && missed.length === 0;
    if (!ok) failed = true;
    console.log(`${file}: ${tune.metaText.title} | ${ok ? 'OK' : 'PROBLEM'} | warnings ${warnings.length} | voices ${bars.length} | bar lines per voice ${sameBars ? bars[0] : bars.join(',')}`);
    warnings.forEach((w) => console.log('  warning: ' + w.trim()));
    wrongNumbers.forEach((w) => console.log('  bar number: ' + w));
    missed.forEach((w) => console.log('  tempo (quarter notes a minute, at whole notes from the start) ' + w));
    tracks.forEach((track, i) => {
      const pitches = track.filter((ev) => ev.cmd === 'note').map((ev) => ev.pitch);
      const v = voices[i] || { id: String(i), name: '', opts: '' };
      let range = pitches.length ? `${noteName(Math.min(...pitches))} to ${noteName(Math.max(...pitches))}` : 'no notes';
      // A percussion voice plays General MIDI drum numbers, not pitches.
      if (/clef=perc/.test(v.opts) && pitches.length) range = 'drums ' + [...new Set(pitches)].sort((x, y) => x - y).join(',');
      console.log(`  ${(v.id + ' ' + v.name).padEnd(18)} plays ${range.padEnd(12)} ${v.opts}`);
    });
  }
}
process.exit(failed ? 1 : 0);
