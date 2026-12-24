---
name: transcribe-jianpu
description: Transcribe Chinese music in number notation (简谱, jianpu) from scans, PDFs, or page images into ABC notation, with a list of doubtful readings for the editor to decide; and show ABC files as number notation. Use when the user asks to transcribe, type, or check a jianpu score or part, or wants an ABC file or an arrangement in jianpu.
---

# Transcribing number notation

The work goes in two steps: the page is copied into a plain-text `.jianpu` file, and a program turns
that file into ABC. The `.jianpu` file is what a person proofreads against the page, so it says what
is printed, not what should have been printed.

Read these first, in every session:

1. `CLAUDE.md`: the editor's decisions. They win over everything here.
2. `docs/jianpu-text-format.md`: how to type a page.
3. `docs/jianpu-to-abc.md`: what the signs mean, and what has gone wrong when reading scans.

`example/` in this folder has a small made-up piece, typed and converted. All commands below run from
the top folder of the repository.

## What is needed

- Python 3.8 or later. The converter needs nothing else.
- Node, and `npm install` once, for the checks with abcjs.
- For scans: Ghostscript (`gs`) and `python3 -m pip install pillow`. For the scan check also
  `numpy scipy scikit-learn`.
- Anything made along the way (page pictures, crops, trial scripts) goes in `tmp/`, which git ignores.

## Before typing

1. Count the pages and read the printed page numbers. Missing, doubled, and upside-down pages are
   common, and only the numbers show them. Tell the editor before starting, not after.
2. Look for pages that explain the notation: tunings, performance notes, a table of instruments. Read
   them before the music. They settle octaves and signs that cannot be guessed.
3. Make one overview of all pages, then look at the first page as a whole: title, credits, key line,
   meter, tempo, parts, repeats, anything unusual.

       python3 tools/page_crops.py render scans/book.pdf --pages 6-11 --dpi 264 --out tmp/pages
       python3 tools/page_crops.py sheet tmp/pages/*.png --columns 3 --out tmp/overview.jpg

## Typing

4. Read the music from enlarged crops, never from the whole page: half a system wide, at most six
   staves, with clear room above the top line, or its high dots are cut off. Go closer wherever a dot
   sits near a fermata, an accent, a wedge, or a dynamic sign.

       python3 tools/page_crops.py crop tmp/pages/p006.png:0,300,720,760 tmp/pages/p006.png:680,300,1400,760 --out tmp/s1.jpg

5. Type one system at a time, every part, line for line as printed.
6. A reading that is not certain gets a mark, `{??:what is seen, and what else it could be}`. Never
   correct a suspected misprint silently, and never guess in silence.
7. After each page run `python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu`. When a bar does not
   add up, look at the page again. Do not adjust the numbers until they fit.

What misleads most often:

- The dots. A fermata, a staccato wedge, an accent, and an `ff` under the digit all hide or imitate
  an octave dot. Specks look like dots. Most typing errors found later were octave dots.
- The digit 2 has a flat base that looks like an underline.
- 3, 5, 6, and 8 look alike in chords on a coarse scan.
- Parts that move together are the best check, but only when they really double. In heterophonic
  music (江南丝竹, for example) every part varies the tune, and a difference proves nothing.

## Checking

8. Compare the parts that double each other, and look at the page for each difference that was not
   seen while typing:

       python3 tools/compare_parts.py jianpu/<book>/<piece>.jianpu erhu:zhonghu
       python3 tools/find_oddities.py jianpu/<book>/<piece>.jianpu
       python3 tools/find_oddities.py --dots jianpu/<book>/<piece>.jianpu

9. Let a program look at the octave dots a second time. Add the book to `tools/scan_check/pages.json`,
   then:

       python3 tools/scan_check/scan_check.py jianpu/<book>/*.jianpu

   It works on clean print, not on handwriting, small pictures, or separate parts, and it says which
   lines it could not find. Look at the page before changing anything: many of its reports are false alarms.
10. Convert, and check the result:

        python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu --write
        node tools/check_abc.js abc/<book>/<piece>.abc

    There must be no warnings, the same number of bars in every voice, and a played range that fits each
    instrument. A wrong octave gives no warning. Only the range shows it.

## Questions, corrections, and the report

11. Every `{??}` and every other question goes into `docs/open-questions.md` with page, system, and bar,
    a suggestion, and the reason for it. Under them goes a table "Decided without asking": every place
    settled by an earlier decision of the editor, and every place kept as printed although another part
    or passage differs.
12. When the editor decides, change the `.jianpu` file, write the ABC again, and turn the `{??}` into an
    `{ed}` note if the score now differs from the page. Every `{ed}` note gets a row in
    `docs/corrections.md`, for readers and players. A decision that will come up again goes into
    `CLAUDE.md`.
13. Say what was reached and nothing more. "Checked" means that the file is consistent. Only a person
    who has compared it with the page can call it proofread.

Questions that nearly every score raises: in which octave each instrument sounds (the print puts them
all in the same one), what the percussion should sound like, where a D.S. without a segno goes, and
what an unexplained sign means. Ask; do not settle them by inference without saying so.

## Work that should not be handed out

Read a piece from beginning to end yourself. A reading depends on the rest of the piece and on what
the editor has decided so far, and a helper that sees one page knows neither. What can be split up is
work that a program checks.

## ABC as staff or number notation

`viewer/index.html`, opened in a browser, shows an ABC file both ways and prints it. For Moine's editor:

    node tools/abc2jianpu.js <file.abc>             says what it would do
    node tools/abc2jianpu.js <file.abc> --write     writes the copy

This makes a copy for abc2svg, the program behind <http://moinejf.free.fr/js/edit-1.xhtml>. Paste the
copy there. Both take any ABC file, so an arrangement made in ABC can be printed as jianpu.
`--octave <part>=+1` prints a part with fewer dots without changing its sound.

An arrangement needs a file name of its own. The files in `abc/` are written again by the converter.

## Listening

    python3 tools/typed_sound.py jianpu/<book>/<piece>.jianpu > tmp/typed.json
    node tools/same_sound.js --typed tmp/typed.json

This works out from the digits what each voice should play and compares it with what abcjs plays.
`--write` also makes a version of each piece for listening, in `abc-playback/`, without tremolo, trills,
and dynamics.
