// Shows an ABC file as staff notation (drawn by abcjs) or as number notation (drawn by abc2svg
// from the copy that tools/abc2jianpu.js makes). Everything happens on this computer: the page
// has no network access, and the file that is opened is never changed.
(() => {
  const $ = (id) => document.getElementById(id);
  const state = { text: '', tune: 0, view: 'staff', octaves: {} };
  // All of abc2svg that is needed is loaded by index.html. It must not look for more.
  abc2svg.loadjs = (name, done) => { if (done) done(); };

  // abc2svg measures text with this element. Without it, it takes a Chinese character to be as wide
  // as the letter a, and brackets cover the names of the parts.
  function ruler() {
    if (abc2svg.styles) { abc2svg.styles.remove(); delete abc2svg.styles; }
    if (abc2svg.el) abc2svg.el.remove();
    abc2svg.el = document.createElement('div');
    abc2svg.el.style.cssText = 'position:absolute;top:-10000px;visibility:hidden;white-space:pre';
  }

  // An ABC file: lines for all tunes, then the tunes, each from its X: line on.
  function split(text) {
    const parts = text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n').split(/^(?=X:)/m);
    const head = /^X:/.test(parts[0]) ? '' : parts.shift();
    if (!parts.length && /^K:/m.test(head)) return ['X:1\n' + head];
    return parts.map((t) => head + t);
  }

  // ABC files can carry scripts and web pages for abc2svg. They are left out.
  const harmless = (tune) => tune
    .replace(/^%%begin(js|ml)\b[\s\S]*?^%%end\1\b.*$/gm, '')
    .replace(/^%%(loadjs|abc-include|abcinclude|format)\b.*$/gm, '');

  // Where the music comes from (S:) and notes about it (N:) are shown in a box of their own. abcjs
  // would print them under the music, on lines that run off the page.
  const NOTE = /^[NS]:\s*(.*\S)?.*\n?/gm;

  function showNotes(tune) {
    const found = [...tune.matchAll(NOTE)].map((m) => m[1]).filter(Boolean);
    $('notes').replaceChildren(...found.map((text) => {
      const p = document.createElement('p');
      p.textContent = text;
      return p;
    }));
    $('notebox').hidden = !found.length;
  }

  const title = (tune) => (tune.match(/^T:\s*(.*\S)/m) || [0, 'without a title'])[1];

  function parts(tune) {
    const seen = {};
    for (const m of tune.matchAll(/^V:\s*(\S+)(.*)$/gm)) {
      if (seen[m[1]]) continue;
      const name = m[2].match(/\b(?:name|nm)="([^"]*)"/);
      seen[m[1]] = { id: m[1], name: name ? name[1] : m[1], percussion: /clef=perc/.test(m[2]) };
    }
    return Object.values(seen);
  }

  function say(text, error) {
    const li = document.createElement('li');
    li.textContent = text;
    if (error) li.className = 'error';
    $('messages').append(li);
  }

  // The messages of both libraries contain markup. Only their words are shown.
  function words(markup) {
    return new DOMParser().parseFromString(String(markup), 'text/html').body.textContent.trim();
  }

  function drawStaff(tune) {
    const box = document.createElement('div');
    $('paper').append(box);
    const [drawn] = ABCJS.renderAbc(box, tune.replace(NOTE, ''), { oneSvgPerLine: true, add_classes: true });
    // abcjs gives the box, and the frame around each line, a fixed height and hides what goes beyond
    // it. That is wrong once the lines are scaled to the page.
    box.removeAttribute('style');
    for (const svg of box.querySelectorAll('svg')) {
      const w = parseFloat(svg.getAttribute('width'));
      const h = parseFloat(svg.getAttribute('height'));
      if (!svg.getAttribute('viewBox') && w && h) svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
      if (svg.parentElement !== box) svg.parentElement.removeAttribute('style');
    }
    for (const w of drawn.warnings || []) say(words(w), true);
  }

  function drawNumbers(tune) {
    const { text, notes } = abc2jianpu.convert(tune, state.octaves);
    const out = [];
    const errors = new Set();
    ruler();
    try {
      new abc2svg.Abc({
        img_out: (s) => out.push(s),
        errmsg: (m) => errors.add('abc2svg: ' + words(m).replace(/^tune:\d+:\d+\s*/, '')),
        read_file: () => '',
      }).tosvg('tune', text);
    } catch (e) {
      say(`abc2svg stopped before the end of this piece (${e.message}). What it had drawn by then is shown.`, true);
    }
    $('paper').innerHTML = out.join('\n');
    for (const e of errors) say(e, !/^abc2svg: Warning/.test(e));
    // In this page the choice of octaves is under its own heading, not an option of a program.
    for (const n of notes) say(n.replace(/--octave (\S+)=(\S+) would print it with fewer/, 'Printing it $2 would give fewer; see “Octave of the printed digits”'));
  }

  function showOctaves(tune) {
    const box = $('octaves');
    box.replaceChildren();
    for (const p of parts(tune).filter((x) => !x.percussion)) {
      const label = document.createElement('label');
      const choice = document.createElement('select');
      for (const [value, name] of [['', 'as in the source'], ['2', '+2'], ['1', '+1'], ['0', 'as in the ABC file'], ['-1', '−1'], ['-2', '−2']]) choice.add(new Option(name, value));
      choice.value = p.id in state.octaves ? String(state.octaves[p.id]) : '';
      choice.onchange = () => {
        if (choice.value === '') delete state.octaves[p.id]; else state.octaves[p.id] = Number(choice.value);
        draw();
      };
      label.append(p.name + ' ', choice);
      box.append(label);
    }
    $('octavebox').hidden = state.view !== 'numbers' || !box.children.length;
  }

  function draw() {
    const tunes = split(state.text);
    $('messages').replaceChildren();
    $('paper').replaceChildren();
    $('print').disabled = !tunes.length;
    $('tune').hidden = tunes.length < 2;
    $('staff').setAttribute('aria-pressed', state.view === 'staff');
    $('numbers').setAttribute('aria-pressed', state.view === 'numbers');
    if (!tunes.length) {
      if (state.text.trim()) say('This is not an ABC file: it has no line that begins with X: or K:.', true);
      showOctaves('');
      showNotes('');
      return;
    }
    const tune = harmless(tunes[Math.min(state.tune, tunes.length - 1)]);
    document.title = title(tune);           // also the name that "save as PDF" suggests
    showOctaves(tune);
    showNotes(tune);
    say('Drawing…');
    // Large scores take a few seconds. Let the page show the message first.
    clearTimeout(draw.timer);
    draw.timer = setTimeout(() => {
      $('messages').replaceChildren();
      try { (state.view === 'staff' ? drawStaff : drawNumbers)(tune); } catch (e) { say(`This piece could not be drawn: ${e.message}`, true); }
      document.body.dataset.drawn = `${state.view} ${state.tune}`;
    }, 30);
  }

  function take(text) {
    state.text = text;
    state.tune = 0;
    state.octaves = {};
    const list = $('tune');
    list.replaceChildren();
    split(text).forEach((t, i) => list.add(new Option(title(t), i)));
    draw();
  }

  // viewer/index.html#example opens the example at once, in number notation.
  function example() {
    state.view = 'numbers';
    $('text').value = window.EXAMPLE;
    take(window.EXAMPLE);
  }

  async function open(file) {
    if (!file) return;
    const text = await file.text();
    $('text').value = text;
    take(text);
  }

  $('file').onchange = (e) => { open(e.target.files[0]); e.target.value = ''; };
  $('tune').onchange = (e) => { state.tune = Number(e.target.value); state.octaves = {}; draw(); };
  $('staff').onclick = () => { state.view = 'staff'; draw(); };
  $('numbers').onclick = () => { state.view = 'numbers'; draw(); };
  $('print').onclick = () => window.print();
  $('example').onclick = example;
  $('text').oninput = () => { clearTimeout(take.timer); take.timer = setTimeout(() => take($('text').value), 600); };
  document.addEventListener('dragover', (e) => { e.preventDefault(); $('paper').classList.add('drop'); });
  document.addEventListener('dragleave', () => $('paper').classList.remove('drop'));
  document.addEventListener('drop', (e) => { e.preventDefault(); $('paper').classList.remove('drop'); open(e.dataTransfer.files[0]); });
  if (location.hash === '#example') example();
})();
