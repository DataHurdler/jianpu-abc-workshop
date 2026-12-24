# jianpu-abc-workshop

A workshop for Chinese music in number notation (简谱, jianpu). With it you can:

- transcribe scanned scores into [ABC notation](https://abcnotation.com/), with an AI that reads the page
  and a list of doubtful readings for you to decide;
- check a transcription: bars that do not add up, parts that disagree, octave dots, and ranges;
- show any ABC file as staff notation or as number notation, and print it;
- make a plain version of a score for listening, without tremolo and trills.

There is no music here except one short made-up example.

## What needs an AI, and what does not

Only reading a scan does. Everything else is ordinary programs that run on your own computer.

| Step | AI |
|---|---|
| Scan to typed number notation (`.jianpu`) | yes, or type it yourself |
| Typed number notation to ABC, with checks | no |
| ABC to staff notation or number notation | no |
| ABC to a version for listening | no |

## See a score

Open `viewer/index.html` in a browser (a double-click will do), choose an ABC file, and switch between
staff and numbers. It works without a network, and the file stays on your computer. To try it, open
`.claude/skills/transcribe-jianpu/example/example.abc`. Files and folders that begin with a dot can be
hidden: on a Mac, press Command-Shift-period in the file window.

## Transcribe a score

1. Clone or download this repository.
2. Put a scan (PDF or pictures) into `scans/`.
3. Open the folder in [Claude Code](https://claude.com/claude-code) and write, for example:

   > Transcribe scans/book.pdf, pages 6 to 11, into ABC. Collect the doubtful readings for me.

4. Answer the questions in `docs/open-questions.md` or in the chat. What you decide is kept in `CLAUDE.md`,
   and what now differs from the page in `docs/corrections.md`, for your readers and players.

Another AI can do the same if it can look at pictures, edit files, and run programs. `AGENTS.md` tells it
where to begin. So far this has been tried with Claude Code only.

Reading a score is slow and not free of errors. In one collection, a program found nine wrong octave dots
in 78 scores that had already been read and checked once. Compare everything with the page before you
rely on it, and ask who holds the rights before you publish it.

## Type it yourself

Type a page as `docs/jianpu-text-format.md` says, then:

    python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu --write

To see it work on the example:

    python3 tools/jianpu2abc.py .claude/skills/transcribe-jianpu/example/example.jianpu --stdout

## What is here

| Path | Holds |
|---|---|
| `viewer/` | the page that shows ABC as staff or number notation |
| `docs/jianpu-text-format.md` | how to type number notation |
| `docs/jianpu-to-abc.md` | what the signs mean, how they become ABC, and what goes wrong when reading scans |
| `docs/open-questions.md`, `docs/corrections.md` | empty lists to fill |
| `tools/jianpu2abc.py` | checks a typed file and converts it |
| `tools/check_abc.js` | checks the ABC file with abcjs |
| `tools/abc2jianpu.js` | makes a copy of an ABC file that shows as number notation in abc2svg |
| `tools/compare_parts.py`, `tools/find_oddities.py` | find places that deserve a second look |
| `tools/page_crops.py` | cuts and enlarges parts of a page |
| `tools/scan_check/` | compares typed octave dots with the scan |
| `tools/typed_sound.py`, `tools/same_sound.js` | check that two versions sound the same |
| `.claude/skills/transcribe-jianpu/` | the instructions for the AI, with the example |
| `CLAUDE.md` | your decisions; a short outline to begin with |

## What to install

The viewer needs nothing. For the rest:

- Python 3.8 or later, and Node. Run `npm install` once in this folder.
- For scans: Ghostscript, and `python3 -m pip install pillow`. For the scan check also
  `python3 -m pip install numpy scipy scikit-learn`.

## License

MIT; see `LICENSE`. That does not cover the libraries in `viewer/lib/`, which are other people's work and
keep their own licenses: the viewer contains copies of [abcjs](https://github.com/paulrosen/abcjs) (MIT) and
[abc2svg](https://chiselapp.com/user/moinejf/repository/abc2svg) (LGPL, version 3 or later). See
`viewer/lib/README.md`.
