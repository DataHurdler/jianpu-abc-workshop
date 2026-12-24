# The plain-text jianpu format

Transcription is done in two steps (decided 2026-12-22):

1. The scan is copied, symbol by symbol, into a `.jianpu` text file under
   `jianpu/`. Nothing is converted in the head: a digit with a dot below is
   typed as a digit with a comma, whatever the key is.
2. `tools/jianpu2abc.py` checks that file and writes the ABC file under
   `abc/`, with the name given in the header (`abc-file:`). All pitch arithmetic happens there.

The text file is the thing to proofread against the page. The ABC file is
generated: never edit it by hand.

```
python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu           # check only
python3 tools/jianpu2abc.py jianpu/<book>/<piece>.jianpu --write   # check, then write the ABC file
```

Without `--write` nothing is written. A file that fails a check produces no
ABC at all.

## File layout

```
# comment
abc-file: 雜技音乐曲集/01-开幕式
title: 开幕式
subtitle: 馬戏进行曲
arranger: 季清泉編曲
source: 《雜技音乐曲集》（民乐合奏曲），上海文艺出版社，1959，pp. 6-11
key: 1=G
meter: 2/4
tempo: 进行曲速度 愉快、热烈
status: draft
note: any remark; becomes an N: line (may be repeated)
score: [suona dizi sheng] [yangqin sanxian ruan]

part: suona = 小嗩吶
part: dizi  = 小笛

@ p6 s1
suona: {ff} ^5/// - | >1 >2 | ^3/// - |
dizi:  {ff} ^~5/// - | >1 >2 | ^~3 - |

@ p6 s2
suona: 3_ 1__ 2__ 3_ 5_ | 2_ 2__ 1__ 7,_ 2_ |
dizi:  3_ 1__ 2__ 3_ 5_ | 2_ 2__ 1__ 7,_ 2_ |
```

- `abc-file` is the folder and name of the ABC file under `abc/`, in Chinese,
  without `.abc` and without spaces (the editor, 2026-12-23). The number is that of
  the jianpu file. `--write` refuses a file that lacks this line.
- Header lines are `name: value`. `title`, `key`, and `meter` are required.
  Others: `subtitle`, `composer`, `arranger`, `source`, `tempo` (words,
  `1/4=120`, or words and then a number: `明朗樂觀 1/4=72`), `unit` (default `1/8`), `status`, `number`, `score`,
  `octave-shift` (default 0), `first-bar` (`0` or less when the page leaves an
  opening unnumbered; see "Bar lines"), `tempo-marks`, and any number of `note` lines.
- `tempo-marks: every part` gives every part its own copy of each tempo change,
  hidden in the score. It is for pieces in which some parts miss a tempo change in
  playback; `tools/check_abc.js` finds them (倒垂帘 and 丰收之歌 so far). The reason is
  under "The version for listening" in `docs/jianpu-to-abc.md`.
- `key` is the printed key line: `1=G`, `1=bB`, or `6=E` for minor. An undotted
  `1` is in the octave from middle C up. Where a change of key puts it below
  that, add a comma: `{key:1=bB,}` makes 1 the B flat below middle C. An
  apostrophe puts it an octave higher.
- `part: id = name` defines a part, in score order. The id is a short ASCII
  word and becomes the ABC voice id; the name is printed as the staff label.
  Every part gets `clef=treble` unless `| clef=...` follows the name.
- `@ p6 s1` starts a system: page 6, system 1. Then one line per part, with
  the same bars the page shows. Every part must appear in every system.
- Tokens are separated by spaces. Every part line ends with a bar line.

## Notes

| Printed | Typed |
|---|---|
| digit | `5` |
| rest | `0` |
| whole-bar rest, printed `)0(` | `)0(` (alone in its bar); with a fermata over it, `^)0(` |
| `X` (unpitched: drum, cymbal, gong) | `x`, with underlines, dots, dashes, and tremolo strokes as for a digit |
| dot above (one octave up); two dots | `5'`  `5''` |
| dot below (one octave down); two dots | `5,`  `5,,` |
| one, two, three lines under the digit | `5_`  `5__`  `5___` |
| dot after the digit | `5.` (with a line under it: `5_.`) |
| dash after the digit | `5 -` (each dash is its own token) |
| sharp, flat, natural before the digit | `#4`  `b7`  `=4` |
| digits stacked (chord), as printed from top to bottom | `1'+5+3` |
| chord with a line under the bottom digit | `1'+5+3_` |

Marks are typed in this order: prefix marks, accidental, digit, octave
marks, underlines, dot, tremolo strokes. Example: `>^5,_.///`.

The beaming is not typed. The converter beams notes shorter than a quarter
within each beat.

## Marks on a note

| Printed | Typed | ABC |
|---|---|---|
| accent `>` above | `>5` | `!accent!` |
| fermata | `^5` | `!fermata!` |
| `tr` with a wavy line over one note | `~5` | `!trill!` |
| `tr` with a wavy line over several notes | `{tr(} 5. {tr)} 1'_` | `!trill(!` … `!trill)!` |
| wedge (short staccato) above | `!5` | `!wedge!` |
| tremolo strokes at the lower right | `5///` | `!///!` |

Prefix marks combine: `^~5'///`.

Marks in braces go before the note they belong to:

| Typed | Meaning |
|---|---|
| `{pp}` `{p}` `{mp}` `{mf}` `{f}` `{ff}` `{sf}` `{sfz}` | dynamics (ABC has no `sf`, so `{sf}` also becomes `!sfz!`) |
| `{cresc(}` … `{cresc)}` | hairpin opening; put `{cresc)}` before its last note |
| `{dim(}` … `{dim)}` | hairpin closing |
| `{tr(}` … `{tr)}` | a trill line over several notes |
| `{stacc}` `{ten}` `{breath}` | staccato dot, tenuto, breath mark (it goes before the last note or rest that is printed before the V) |
| `{downbow}` `{upbow}` | the bowing signs over a string part |
| `{arpeggio}` | the strings of a chord struck one after another |
| `{marcato}` | strong accent, printed as ∧ over the note |
| `{uppermordent}` | a short wavy line above the note |
| `{da}` | the sign 扌 (打音) above a hulusi note: a tap of the finger on a hole |
| `{text:【引子】}` | words printed above the note |
| `{w:...}` | words sung on the notes that follow in this bar; see "Sung words" |
| `{below:...}` | words printed below the note. Also used for a hairpin printed under a single held note, which ABC cannot attach to one note: `{below:<>}`, `{below:<}`, `{below:>}`; where the book prints it above the note, `{text:<}`, `{text:>}` |
| `{mark:I}` | rehearsal mark; type it in the top part only |
| `{tempo:...}` | tempo change (words, `1/4=96`, or words and then a number) |
| `{key:1=D}` `{meter:3/4}` | change of key or meter, at the start of a bar, in every part. A key change can also stand inside a bar, before the first note in the new key |
| `{partial}` | this bar is short on purpose (pickup); in every part |
| `{split}` | in this bar the staff is printed as two or more lines joined by a brace; see "Staves shared by several instruments" |
| `{fine}` `{fermata}` `{dsalfine}` `{dcalfine}` `{ds}` `{dc}` `{segno}` `{coda}` | before a note as usual, or as the last thing in a bar, just before the bar line, when the sign is printed on the bar line or at the end of the bar |
| `{??:what is doubtful}` | a doubtful reading; see below |
| `{ed:what was changed and who decided}` | an editorial note; see below |

An unknown mark is an error, so nothing is dropped silently. So is any
other mark left standing before a bar line with no note after it.

Do not put a full-width space inside `{text:...}`.

An `X` printed in place of a note in a part that has pitch (a tap on the instrument, say)
is typed as a rest with the text over it, `{text:X} 0`, and a `note:` line says so.
Playback is silent there.

## Sung words

`{w:好*一朵}` before a note gives the words for the notes from there to the end of the bar.
Added on 2026-12-23 for 茉莉花主题创意曲.

- One Chinese character is one syllable, and so is one word in letters.
- Each syllable takes one note. Rests take none, and neither do small (grace) notes.
- `*` stands for a note without a syllable of its own: the later notes under an arc, a
  tied note, or a note that is played and not sung. At the end of the bar it can be left
  out.
- Punctuation stays with the character before it, and an opening quotation mark or
  bracket with the one after it.
- Type a new `{w:...}` in every bar that has words. More syllables than notes is an error.
- The converter writes a `w:` line under the line of the voice, with `~` for each note
  that has no syllable.

## Arcs, triplets, grace notes

- `(` … `)`: an arc, as printed. Do not decide whether it is a tie or a
  slur. The converter makes it a tie when every note under it has the same
  pitch, and a slur otherwise. A small (grace) note before a later note under
  the arc makes it a slur too, because that note is then played again. So does
  `{da}` or `{uppermordent}` on a later note.
- `s(` … `)`: an arc over equal notes that are played again, such as two strokes in
  one bow. It is always a slur. Type it only where the page shows that the notes are
  not tied (bow signs on both, or the same figure without arcs in another part), and
  say so in a `note:`.
- `)(`: one arc ends on a note and the next arc starts on the same note
  (a chain of ties). Type it after that note: `( 5 - | 5 - )( | 5 - )`.
- An arc may run across a bar line and from one system to the next.
- `3(` … `)`: a triplet. `5(` … `)`: five notes in the time of four
  (also `6(`, `7(`, and `9(`, in the time of four). The notes inside are typed
  with the underlines printed.
- `g(` … `)`: small grace notes before the next note: `g( 1' 2' ) 3' -`.
- `a(` … `)`: small notes printed after a note, before the bar line. Type
  the group after the note, its dashes, and the end of any arc on it:
  `3 - ) a( 2__ 3__ ) |`. They take no time in the bar.

## Bar lines

| Typed | Meaning |
|---|---|
| `\|` | bar line |
| `\|\|` | double bar |
| `\|]` | final bar line |
| `\|:` | start of a repeat (at the start of a bar) |
| `:\|` | end of a repeat |
| `:\|:` | end of one repeat and start of the next |
| `[1` `[2` | first and second ending, right after a bar line. An ending printed for several times through is typed with commas: `[1,2` for `1, 2.`, then `[3` |
| `.\|` | no bar line is printed here; only at the end of a line |

**Music without bar lines** (a free introduction, say): type each line of the
page as one bar, with `{partial}` at its start in every part, and end the line
with `.|`. The bar then goes on in the next system and is counted once. Its
length is not checked against a meter, only against the other parts, so count
the dashes on the page twice. If the page does not number that opening, add
`first-bar: 0` to the header: the opening is bar 0, and the next bar is bar 1,
as printed. The ABC gets `[|]`, an invisible bar line, and `%%setbarnb 0`.

An unnumbered opening of several bars counts back from 0: with `first-bar: -4`,
five bars are bars -4 to 0, and the next is bar 1. The converter's comments, the
questions, and the corrections use these numbers. The ABC prints no number at the
start of those lines.

## Bars printed as a sign

Some scores print a sign or a few words in place of the notes. Type the sign;
the converter writes the notes out in the ABC.

| Printed | Typed | Meaning |
|---|---|---|
| `٪` | `%` | the bar before, once more. It also works in the first bar of a system |
| `同"1"`, `各部同上` | `=di` | in this bar, the same notes as the part `di` |
| the same, for a whole system | `gaohu: =di` | the whole line is the same as `di` |

- `%` or `=di` stands alone in its bar. Marks in braces may stand beside it
  (`{pp} %`), and so may the signs of a repeat (`|: % | % :|`).
- `=di` must come after the line of `di` in the same system.
- The copy takes the notes, their arcs, and marks for how they are played
  (accents, tremolo, staccato, trills). It does not take dynamics, words, or
  `{??}` and `{ed}` notes from the bar it copies.
- An arc that runs out of the copied bar into a bar that is not copied is
  dropped.
- Not supported: "the last eight bars once more" (`八小節同上`). Type those
  bars in full.

## Doubtful readings

Write what the page shows, and put `{??:...}` in that bar saying what is
doubtful. The converter lists every one in its report and copies them into
the ABC file as `%??` comment lines. Do not correct a suspected misprint.
The one exception is rhythm that the page leaves out but the bar cannot do
without (a missing dot after a digit): type the dot so the bar adds up, and
mark it `{??}`.

## Editorial notes

When the editor rules on a doubtful reading, the `{??}` goes away:

- If the ruling keeps what is printed, delete the mark.
- If the ruling changes what is printed, type the new reading and replace
  the mark with `{ed:...}`, saying what the page shows, what is typed, and
  who decided and when.
- Something added because the bar cannot do without it (a missing dot or
  dash) is an `{ed}` note too, once the editor has seen it.

Every `{ed}` note also gets a row in `docs/corrections.md`, the list of
corrections for readers and players. That file has its own fixed wording; its
opening sections define it.

The converter lists `{ed}` notes in its report and copies them into the ABC
file as `%ed` comment lines. Only `{??}` marks count as open.

## What the converter checks

- Every bar of every part adds up to the meter (bars marked `{partial}`
  excepted, but they must have the same length in every part).
- All parts have the same number of bars in every system.
- Bar lines, repeats, endings, and meter agree across the parts.
- Every token and every mark is one it knows.

It does not check that the file matches the page. Only proofreading does.

## What the converter does with pitch

- An undotted `1` is placed in the octave from middle C up (see
  `docs/jianpu-to-abc.md`). `octave-shift: -1` moves the whole piece down
  an octave. A comma or an apostrophe after the letter of a key (`1=bB,`) moves
  what follows that key line.
- An accidental changes the scale degree and lasts to the end of the bar
  for that digit in that octave. In the ABC it is written out on every
  later note with the same letter in the bar, in any octave, so that the
  reading does not depend on the program.
- Chords are sorted from low to high.

## Staves shared by several instruments

When one staff is labeled with two or three instruments (揚琴 and 琵琶 on
one line), type it once, as one part named with all of them, exactly as the
page has it. Then give each instrument its own `voice:` line in the header:

```
part: yangqin  = 揚琴 琵琶
voice: yangqin = 揚琴 | staff=yangqin
voice: pipa    = 琵琶 | staff=yangqin
```

The converter writes one ABC voice per `voice:` line, each with the notes of
that staff (decided 2026-12-22). A part with no `voice:` lines is written as
itself. A voice id may be the same as its staff's id. The `score:` line must
name every voice that is written, once each.

Where a shared staff splits into braced lines for a bar or two, with one
line per instrument, put `{split}` at the start of each such bar and type the
lines as chords, top line first: `{split} 0_ 3+1_ 0_ 3+1_`. The first
`voice:` of the staff takes the first digit of every chord, the second voice
the second, and so on (decided 2026-12-22). Every chord in the bar needs one
digit per voice, and the lines must share one rhythm.

Where the braced lines have different rhythms, type the whole bar once per
line, top line first, with `//` between them:
`1' - // 1'__ 2'__ 3'__ 5'__ 2'__ 3'__ 2'__ 1'__`. The first `voice:` gets
the first line. There must be as many lines as the staff has voices, and
each line must fill the bar. An arc may run on into the next bar: every line keeps
its own arcs (`( 6_ 3'_ 6_ 3'_ // ( 3 - | 6_ 2'_ 6_ 2'_ ) // 2 ) -`).

**A dashed line marked 8 over the notes** has no sign here. Type the notes one octave
higher than the digits show, and say so in a `note:` line of the header.

**One instrument with two lines.** A 箏, 揚琴, or 琵琶 may have two lines of
different rhythm in some bars: a tune above, long notes below. Give the staff a
second voice with the option `second-line`, and put the two voices in round
brackets in the `score:` line, so that they are printed on one staff:

```
score: [(zheng zheng_b) yangqin]
part: zheng    = 箏
voice: zheng   = 箏 | staff=zheng
voice: zheng_b = 箏 | staff=zheng | second-line
```

Type those bars with `//`, as above. In every other bar the second voice gets
invisible rests (ABC `x`), so nothing is printed or played twice. ABC has a sign
for this (`&`), but abcjs then plays the voices below it on the wrong tracks in
that line, so it is not used.

Section marks, tempo words, and signs such as the segno, Fine, and D.S. are
written in the first voice of a shared staff only.

## An instrument that shares a staff in some systems only

When an instrument is named on a staff for part of a piece only (琵琶 beside
揚琴 on one page of 走鋼絲), give it its own `part:` line. In the systems
where it shares the staff, write `=` and the id of that staff's part as its
line, after that part's own line:

```
yangqin: 5,/// - | 1_ 5,_ ( 7,/// | 7, - ) |
pipa:    =yangqin
```

It gets the same notes. Doubts, editorial notes, section marks, and tempo
words stay with the staff they were typed on. In the other systems write
`absent`.

## A staff that is not printed in a system

When a part has no staff in a system (a percussion line that only appears on
the last page, say), write `absent` as its line: `luo: absent`. The converter
fills the system with whole-bar rests for that part, copying the bar lines
and repeats of the first part that is printed in that system. A key change is
copied only from parts that were in the same key as the absent one, because a
part such as the timpani may have a key of its own.
A part line that is simply
missing is still an error.

## A piece printed as separate parts

Some books print no score, only a part for each player (月光下的凤尾竹 in
张笑葫芦丝教程). Line the parts up by their bar numbers and type them as one
score. Take the pages and lines of the first part for the `@` lines, and say in
a `note:` which pages hold the other parts. Small notes in parentheses under a
part are cues from another part: do not type them, but compare them with that
part. Passages that every part prints in full size inside parentheses belong to
the accompaniment; type them as a part of their own.

## Percussion

```
percmap: E acoustic-bass-drum
percmap: e chinese-cymbal x
part: dagu = 大鼓 小鼓 | clef=perc | perc=E
part: dabo = 大鈸 小鈸 | clef=perc | perc=e
```

- `perc=E` on the part line says which ABC note every `x` of that part is
  written as. `{perc:B}` inside the music changes it from the next note on,
  for a staff that changes instruments (大鼓 to 小鼓).
- A triangle (△) or a T on a percussion staff is typed as `x` too. Where it
  means another instrument than the X beside it, give it another ABC note with
  `{perc:...}`, or a part of its own.
- `x'` is an X with a dot above it, a damped stroke in 歡樂組曲. The ABC gets
  a staccato dot; playback does not damp the sound.
- Each `percmap:` line becomes a `%%percmap` line in the ABC: the ABC note,
  the General MIDI drum name it plays, and optionally a note head (`x`).
  Both abcjs 6.7.3 and the Eskin tool's build accept it.
- The book does not say what the drums sound like. The drum names are a
  choice made for playback, and each piece says so in a `note:` line.

## Clef and octave of a voice

Options after `|` on a `part:` or `voice:` line:

| Option | Effect |
|---|---|
| `clef=treble` | the default |
| `clef=treble-8` | same notes on the page; playback one octave lower |
| `clef=treble+8` | same notes on the page; playback one octave higher |
| `clef=bass` | bass clef; abcjs does not transpose it, so add `shift=` |
| `shift=-1`, `shift=-2`, `shift=1` | the converter writes this voice's notes that many octaves lower or higher than typed |

The typed digits never change for this: they stay as printed. The ABC file
gets a comment line for every shifted voice. The clef effects were checked
in abcjs 6.7.3 on 2026-12-22; `treble-15` is accepted but does not change
playback there.

## Not supported yet

Tuplets other than those of 3, 5, 6, and 7 notes, and more than one verse of words. Add
them to the converter when a scan needs them, and document them here in the same session.
