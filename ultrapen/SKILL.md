---
name: ultrapen
description: Turn a LaTeX/PDF document (cheat sheet, homework, notes) into pages in the user's own handwriting. Builds a handwriting template from the document itself (only the characters it uses, sentences and formulas copied from it) on the user's paper (A4 or Letter), extracts glyphs and writing habits from the filled template, fills gaps with a short supplement template, keeps the original figures/colours or draws the figures in their pen, auto-fits, and checks the result automatically (lossless PDF). Use for handwritten cheat sheets, homework or notes / 手写小抄、手写作业.
---

# UltraPen

Works in any agent harness that can run `python3` (3.9+) and view images (Claude Code, Codex, ...).
`SKILL` = the folder containing this file. If `scripts/` is missing next to this file (only SKILL.md
was installed), ask the user for `ultrapen.zip` and unzip it first.

Two things make the result look like the writer: the **shapes** of their glyphs (boxes on a
template) and their **habits between glyphs** - spacing, slant, wobble, script sizes, brackets,
fractions, limits (sentences and formulas copied naturally, measured into `LIB/style.json`). The
template is generated **from the user's sheet**: boxes only for the characters it uses, sentences
and formulas taken from it. So the typed sheet comes first, the handwriting second.

## 0. Intake - ALWAYS first, before any processing

Ask in ONE message, in the user's language, and wait for the answers and files:

1. **Paper: A4 or US Letter?** (A4 in China, Europe and most countries; Letter in the US and
   Canada.) The templates they print and the finished sheet are both made for this paper - ask even
   when the original sheet names one.
2. **The cheat sheet (or homework, notes: any typed document; "sheet" below), finished or nearly.** The LaTeX source (`.tex` + figure files) is best: the
   math converts exactly. A PDF also works, but you will have to re-type its formulas. Confirm
   pages/sides (default: same as the original) and the header text.
3. **A saved handwriting library** from an earlier run (`*_library.zip`), if they have one. If not,
   nothing else is needed yet: tell them that a handwriting template made for this sheet comes next
   (about 25 minutes of writing the first time; with a saved library only what is new, usually a
   few minutes).
4. **Colours** (default: match the original - ink black, headings in the original heading
   colour).
5. **Figures: keep the original images, or draw them by hand?** Ask this as its own question whenever
   the sheet has figures, with both choices in plain words: *original* = pasted exactly as in the sheet;
   *hand-drawn* = every figure redrawn in their pen with the labels in their handwriting, so the whole
   page looks written (a figure too detailed to redraw can stay original; they can choose per figure).
   No answer means original. Ask now, before the template: hand-drawn labels add characters to it. How:
   [references/figures.md](references/figures.md). Never paste an image model's picture as it is: its
   smooth lines, gradients and lettering read as AI; the hand-drawn route uses only its geometry.

Only if they cannot write a template: a handwriting font file or photos of their own notes (see
[references/by-hand.md](references/by-hand.md)).

## 1. Setup (once per machine)

```bash
python3 -m pip install -r "$SKILL/requirements.txt"      # numpy opencv-python-headless pillow pymupdf (+requests)
python3 "$SKILL/scripts/selftest.py"                       # ~20 s, must print PASS
```

## The commands

Every stage is one command. Each prints its results and a `NEXT:` line; the state is kept in the
work folder `hwcs/` (`$H status` shows it).

```bash
H="python3 $SKILL/scripts/hwcs.py"
$H start sheet.tex --paper A4 [--library X_handwriting_library.zip] [--effort quick|thorough] [--figures original|hand]
$H plan [--preview]                     # plan the template again after editing hwcs/content.md
$H ingest filled.pdf [p2.jpg ...]       # glyphs + habits + library check + coverage
$H supplement [--chars "ψξ"]            # a short template with only what is still missing
$H render [--preview] [--final NAME]    # render + automated check + spot crops (+ zip the library)
$H elements [--find TEXT] [--page P]    # element numbers of the last render (for edits)
$H edit OP_JSON ... | --undo | --list   # apply edits; render shows before | after (step 8)
$H editor [--serve]                     # graphical editor: offline page, or live on this computer
$H edit --import "HWCS1:..."            # apply the code the editor exported
$H sketch NAME.sketch | picture.png     # a hand-drawn figure: draw it alone, or start one from a picture
```

A returning writer whose library covers the sheet: `start` (prints `nothing to write`), then
`render --final NAME`. The scripts each command runs, and other ways to build a library (font,
photos of notes, the generic template), are in [references/by-hand.md](references/by-hand.md).

## 2. Sheet -> markup - `start`

`start` converts the sheet into `hwcs/content.md` and `hwcs/config.json`, sets the paper, and
compares the text with the original (`hwcs/text_diff.txt`). From a `.tex` the comparison uses the PDF
compiled from it when it lies next to it (same name, or the only PDF in the folder that is not a figure);
it also sets `pages` to that PDF's page count. Without the PDF the `.tex` is only compared with itself:
then `text_diff.txt` lists just the leftovers (a paragraph that is only a number, a LaTeX command in plain
text), so ask for the compiled PDF if the user has it. Before the template:

- Fix anything the converter lists under "CHECK these".
- From a PDF: re-type in LaTeX the formulas of every paragraph marked `%% CHECK-MATH` (page images in
  `hwcs/pages/`), delete the markers, then `$H plan`. Fractions, sums and scripts never survive PDF
  text extraction.
- Explain (math words, hyphenation, moved headings) or fix every difference and every `suspect` line in
  `text_diff.txt`.
- Pass the figure answer from step 0 as `--figures original|hand`. With `hand`, `start` lists the pictures and
  stops before the template: turn each `[fig f.png ...]` into `[fig f.sketch ...]` (`$H sketch f.png` starts
  one; [references/figures.md](references/figures.md)), then `$H plan`, so the labels are in the template.
- Every `tikzpicture` becomes `[fig tikzN.sketch 0.8]`, its TikZ source in the file as comments: describe
  it there in sketch lines and check it with `$H sketch tikzN.sketch`
  ([references/figures.md](references/figures.md)).
- Check `config.json` against the original: orientation, pages, columns, margins, gutter, header,
  colours (the converter reads them from `geometry`, `\columnsep`, `fancyhdr` and the sheet's own heading
  macros, e.g. `{\large\bfseries\color{blue}#1\par}` -> `==`). Markup and
  config syntax: [references/markup.md](references/markup.md). Keep each display formula on one line
  that fits the column; split long ones with `$$>` continuation lines.

The template's sentences and formulas come from the markup, so it must be right first.

## 3. Template for this sheet - `start` / `plan`

The summary gives the pages and the writing time. Each character gets 2-4 boxes by how often it
appears (`--effort quick` 1-3, `thorough` 3-5), plus a small base set (letters, digits, common
punctuation); 10 sentences and up to 8 formulas come from the sheet.

- **FIX BEFORE WRITING**: unknown LaTeX commands, formulas wider than a column, missing figures,
  content that does not fit. Fix the markup and `$H plan` until the list is gone.
- **With a saved library** it asks only for what the library lacks: characters with too few real
  variants, and formulas for math habits not measured yet (with 3 sentences as a size reference).
  **NOTHING TO WRITE**: go to step 6.
- `--preview` writes `hwcs/template/preview*.png` (the sheet typeset with the library, or printed
  glyphs on a first template): view it for layout problems; the look is not final.

Send `hwcs/template/template.pdf` with the page count, the writing time and these instructions:
- Box pages: one character per box, placed like the small example at the top of each page. Every
  character sits on the solid line; small letters (a c e m n o ...) reach the dashed line;
  capitals, digits and b d f h k l t reach about the top dotted line; the tails of g j p q y go
  below the solid line, toward the bottom dotted line. The lines are guides (the engine keeps the
  writer's own proportions), but a tail written above the solid line makes that letter float.
  Fill every box, writing each copy anew (no copy-paste).
- Sentence and formula pages: copy each line from their sheet onto the ruled line under it, **the
  way they will write the cheat sheet** - their usual size, spacing, slant, script sizes, fractions
  and brackets; not imitating the print.
- All pages: the same pen and size as wanted on the final sheet, any dark ink (the colour is set
  later).
- Tablet: import the PDF into GoodNotes/Notability/Procreate etc., write, and export as PDF or PNG of
  300 dpi or more. Paper: print at 100% on their paper (A4 or Letter, as the template), then scan,
  or photograph flat in good light with all 4 black corner squares visible.

## 4. Library - `ingest`

`ingest` cuts the glyphs from the filled pages (any order or rotation, every template of this work
folder), measures the habits from the sentence and formula pages (prints default -> theirs, and adds
natural variants, source `N`), then runs the library check and the coverage check. Into a saved
library the glyphs are added and the habits refined. Running `ingest` again on pages it has read before
replaces their glyphs (disable/ok choices kept) instead of adding every glyph a second time.

**Review: one image**, `hwcs/lib/review/check.png`. The library check lists only the variants that
may read as **another character**, are **unlike their other copies**, sit at an **odd height**,
carry a **stray mark** or **touch the box edge**. Each row shows the variant (orange), its other
copies (black) and the character it looks like (blue). Decide every row:
- wrong, cut or ugly: `python3 "$SKILL/scripts/libtool.py" disable hwcs/lib <id> ...`
- fine (another way of writing it): `libtool.py ok hwcs/lib <id> ...` - not shown again.

**Easily confused pairs**, `hwcs/lib/review/confusable.png`: one row per pair the library has (x/π,
n/u, v/r, a/α, t/+ ...), every variant of both side by side. The check above cannot see these (an `x`
with a flat top reads as `π` in "max"); look along each row and disable a variant that reads as the
other character.

**Alignment: one more image**, `hwcs/lib/review/align*.png`. Writers rarely keep every box on the
guide lines: capitals on one page twice as tall as on another, a `p` lifted so its tail ends on the
solid line. On the sheet such variants make letters jump up and down and change size. The library
check therefore first aligns every variant with its kind (x-height letters, tall letters, capitals,
digits, letters with tails): the bottom on the baseline, the height pulled toward the writer's usual
height, a tail letter's top at the x-height. Only `index.json` changes; `libtool.py align hwcs/lib
--off` undoes it. The image shows every variant on its guide lines (red baseline, blue x-height,
green the row's usual height), numbered, in grey where its box had it. Look along each row like a
reader would: one that still sits clearly higher or lower than the others, or looks clearly bigger
or smaller, gets
- `python3 "$SKILL/scripts/libtool.py" adjust hwcs/lib <id> --up 0.1` (x-heights; negative = lower)
  and/or `--scale 0.9`; `--reset` drops the correction. Kept when the library is aligned again.
- or `libtool.py disable hwcs/lib <id>` when it is also badly written.
Then view the image again. Natural variation is fine; only fix what a reader would notice.

`review/calibration*.png` shows each natural line as `you` / `default` / `calibrated`; the calibrated
row should be closer to `you`. A value that is clearly wrong can be overridden in `config.json` ->
`"hand"`. `review/contact*.png` shows every variant, for browsing only.

## 5. Gaps - `supplement`

After a template made for the sheet, usually nothing is missing. If `ingest` prints `NO GLYPH for`
(a box left empty, a variant disabled, the sheet edited afterwards):

1. **Supplement template** (the default: their real handwriting): `$H supplement` makes one short
   template on the same paper with only the gaps (`--chars "ψξ"`: exactly these). The user fills it
   (a few minutes), then `$H ingest filled_supplement.pdf`.
2. **Image generation** only when the user asks for it or cannot write:
   [references/imagegen.md](references/imagegen.md).
3. Anything still missing is drawn with synthetic stand-ins, and the render check lists them.

## 6. Render - `render`

`$H render --preview` is a fast 200-dpi draft while fixing; `$H render --final NAME` renders at 600
dpi for delivery (about 5 s for 2 pages) and zips the library. It finds the largest handwriting size
that fits the target pages and writes `hwcs/out/page*.png`, `sheet.pdf` (lossless: exactly the PNG
pixels, on their paper) and `report.json`. It should print `handwriting habits: calibrated`. If the
content overflows, shorten it or allow more pages/columns. If the writer's measured spacing is too
airy for a dense sheet, cap it in `config.json`, e.g. `"hand": {"word_space": 0.8}`.

## 7. Check - `render` runs it

1. **PROBLEM** lines (missing glyphs, unknown LaTeX commands, overflow, lines touching, ink past a
   column edge): fix every one. The notes (synthetic stand-ins, small size, library check not done
   or undecided) are for you to judge.
2. View the **spot crops** it lists (`hwcs/out/qa/spot*.png`, 4: places with problems first, then
   the riskiest places: squeezed formulas, matrices, cases, stand-in glyphs, deep nesting; then the
   busiest formulas): misplaced sub/superscripts, unbalanced brackets, a glyph that reads wrong,
   letters that jump up or down or change size within a word. Compare with the original.
3. Fix, then render again:
   - a glyph that reads wrong: `libtool.py disable` (its id: `qa.py line --report
     hwcs/out/report.json "<words>"` or `qa.py math --library hwcs/lib "<latex>"`);
   - a letter too high, low, big or small: `libtool.py adjust hwcs/lib <id> --up/--scale` (step 4);
   - wrong text: edit `content.md`; a display too wide: split it;
   - a habit that looks off on the sheet: override it in `config.json` -> `"hand"` (which habit does
     what, with pictures: [references/habits.md](references/habits.md));
   - letters that bounce in size or height more than the user wants (their own natural lines may
     wobble a lot): `config.json` -> `"neat": 0.5` (0 as measured, 1 none).
   - strokes: every glyph is drawn with the writer's one pen width whatever its size (`"pen":
     "even"`); `**bold**` text gets a highlighter stroke behind normal writing (`"bold":
     "highlight"`; `"heavy"` thickens the strokes instead, `"plain"` drops it). Black-and-white
     print: the highlighter prints light grey; `"bold": "heavy"` may read better.
4. The user reads the final pages (they know the content best); fix what they report the same way.
   A full proofread on request: `qa.py tiles --report hwcs/out/report.json`. The checklist is in
   [references/pitfalls.md](references/pitfalls.md).

## 8. Edit - `elements` / `edit`

When the user asks for changes ("this formula in blue", "start Statistics on page 2", "the word
'variance' looks off", a number they read off the graphical editor), turn the request into edit
ops; the ops, examples and rules are in [references/edits.md](references/edits.md).

1. Find the element numbers: `$H elements --find "Bayes"` (or `--page 1 --col 3`). If the
   request could mean more than one element or more than one change, ask, listing the candidates
   (number and first words). Do not guess.
2. State the ops with their numbers in one line, apply them in one call (one undo step):
   `$H edit '{"op": "color", "id": 41, "color": "blue"}'`. The first edit locks the handwriting
   size, so the rest of the sheet keeps its size and look.
3. `$H render --preview`, look at `hwcs/out/qa/compare.png` (before | after of the changed
   elements) and send it. Fix any PROBLEM the render check reports (overflow after an edit: undo
   it with `$H edit --undo`, or `$H edit --unlock` to fit the size again).
4. When the user is happy: `$H render --final NAME`.

**Graphical editor.** Offer it when the user wants to point at things rather than describe them.
`$H editor` writes `hwcs/out/editor.html`: one page (about 3 MB) that works offline in any browser.
Send it; the user clicks elements, picks changes (colour, size, spacing, column/page break, draw a
block or word anew, glyph variant, text, move, delete, insert, habits, size lock) and copies a code
`HWCS1:...` or downloads a file. Apply it with `$H edit --import "CODE"` (or the file), then step 3.
When you run on the user's own computer (Claude Code, Codex CLI/app, WorkBuddy), `$H editor --serve
--open` serves the page at `http://127.0.0.1:8765/` and applies and re-renders live; it runs until
stopped, so start it in the background or ask the user to run it in their terminal. Live changes
leave 200-dpi previews in `out/`: when the user is done, run `$H render` for the final pages. In a cloud
chat, use the offline page. The page shows pictures of their glyphs: it is as personal as the library.
When the user asks what a control or a habit means ("what is word_dy?"), answer from
[references/habits.md](references/habits.md) and send its example picture.

### Optional formula review and print proof

- Start `hwcs.py --work DIR editor --serve` after a preview. Use **STEM** for taller nested fractions,
  ascenders and paired parentheses/brackets, extra punctuation spacing and independently adjustable integral
  limits. Use `\pd{u}{x}` for a full first partial. In a display, double-click to edit the markup, keeping
  the `$$` prefix on each line. The preview shows up to four lines. Check every proposed comma derivative
  before saving. Commas can also separate coordinates.
- Select a block and drag the lower-right handle to resize. Drag a block onto the top or bottom half of
  another to reorder. Shift-drag selects a rectangle. Apply pending changes before **Balance columns**.
  It stages modest size increases, giving priority to displays, and can narrow large figures in full
  columns. It declines split blocks and checks that the block order and column assignments still match.
  Inspect the result after applying. Use Undo or restore a numbered snapshot if necessary.
- Letter and A4 stage a new paper size, safety margin and refit. Equivalent presentation operations are
  `{"op":"paper","format":"Letter","margin":9}` and `{"op":"legibility","enabled":true}`.
  Unlock any old size when importing these manually. Guides and grayscale only affect the preview.
  Pending operations and block text drafts use browser local storage, scoped to the same origin, work folder
  and revision. On a shared machine clear drafts and site data. Applied edits and history live in the work folder.
- **Review** links to suspect blocks. The render report includes ink margins, unplaced blocks, radical
  and script checks. Defaults in config are `safe_mm` 8, `min_ink_mm` 0.65 and `max_script_ratio` 0.80.
  These are visual heuristics. They cannot establish mathematical correctness or detect a missing source
  paragraph that was never transcribed. Check the original and inspect the marked spots.
- Compare the suggested glyph variants before accepting global replacements. For targeted practice run
  `hwcs.py --work DIR supplement --confusable --copies 4 --threshold 0.90` and ingest the filled pages
  into the same library. Similarity is a shape score, not a probability.
- Run `hwcs.py --work DIR proof --dpi 300 --mono --contrast 1.15 --stroke 0.025 --safe 9 --flip short`.
  This writes a separate `proof/300/proof.pdf` and `proof.json` with page margins measured after processing,
  review findings, nominal x-height and a duplex recommendation for side-to-side reading. Use 300 or 600 dpi,
  contrast 1–2, stroke increase 0–0.15 mm, short or long edge. Collision checks use the original geometry at
  200 dpi. Inspect fine characters again after enhancing strokes. Test one physical sheet at actual size
  on matching paper before a full run. Printer margins vary.

## 9. Deliver

- Send `hwcs/out/page1.png`, `page2.png` and `sheet.pdf` (600 dpi, lossless, on their paper). Print
  at 100% (actual size) and double-sided; landscape sheets usually need "flip on short edge".
- Give them the library zip (`render --final NAME` writes `hwcs/NAME_handwriting_library.zip`): it
  carries the glyphs, `style.json`, the natural lines and the review decisions, so their next sheet
  needs only a short template with what is new.
- Say plainly which glyphs are not their real handwriting (image-generated `G`, synthetic `Y`, font
  `O`) and that a supplement template replaces them (step 5). Say whether the habits were
  calibrated, and which ones kept the defaults because the sheet does not use them.

## Notes

- Variation comes mainly from the writer's own variants: the same letter picks different variants
  and repeats are avoided. Every glyph also gets a small random size, baseline, rotation and slant
  change; shapes are never warped (that made strokes look shaky), and rotation and slant stay small
  (1 degree, 0.02). With the sentence and formula pages, the size and baseline wobble are the
  writer's own.
- Background is pure white. Ink and heading colours come from `config.json`, and `[[#hex|text]]`
  colours inline text.
- Figures are pasted unchanged (auto-trimmed; `[fig f.png 0.7 trim=0]` or `crop=x0,y0,x1,y1`), or drawn
  by hand in the writer's pen: a `.sketch` description (`[fig f.sketch 0.8]`, best) or a picture traced
  (`[fig f.png 0.8 hand notext]`); `$H sketch` previews one alone. How, and the prompt for an image model:
  [references/figures.md](references/figures.md).
- A complete worked example (math and statistics, 2 pages, A4 landscape, 4 columns) is in `examples/math-stats/`.
