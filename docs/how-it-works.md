# How UltraPen works

This page is for people who want to know what happens under the hood. "Sheet" below means any typed
document: a cheat sheet, homework, notes. To use UltraPen you only need
the [README](../README.md); your agent follows [`SKILL.md`](../ultrapen/SKILL.md).

Everything runs locally in plain Python (NumPy, OpenCV, Pillow, PyMuPDF). There is no model
training and no network access, except optional image generation for missing characters
(off unless you ask for it).

```
typed sheet ──► markup ──► template made for it ──► you write it ──► glyph library + habits ──► render ──► checks ──► PDF
 (.tex / PDF)   content.md   boxes + lines from        (once)         (cut from your pages)       fit size    automatic
                config.json  your sheet
```

## 1. The sheet comes first

The typed sheet is converted into a small markup (`content.md`: headings, paragraphs, bullets,
inline and display LaTeX, figures) and a layout (`config.json`: paper, orientation, pages, columns,
header, colours). `tex_to_markup.py` converts LaTeX exactly; `pdf_to_markup.py` gets the text from a
PDF and marks every paragraph whose formulas the agent has to retype. The converted text is compared
with the original, and every difference is listed before anything else happens.

## 2. A template made for that sheet

`plan_template.py` typesets the whole sheet once with an empty glyph library. Every character the
sheet needs is recorded with its count, so the template asks only for those (2 to 4 boxes each, more
for frequent ones, plus a small base set so later edits rarely need a new session). It also picks:

- **About 10 sentences** taken from the sheet itself, chosen to cover its letters;
- **Up to 8 formulas** taken from the sheet, chosen to cover the math constructs it uses at least
  twice: superscripts, subscripts, fractions, big operators and their limits, brackets, norm bars,
  spacing around relations and operators.

Before the template is sent, a dry run lays out the whole sheet and lists anything that would go
wrong later: unknown LaTeX commands, formulas wider than a column, missing figures, overflow.

The template is a PDF for A4 or US Letter with corner marks and a page code, so pages can be read
in any order, from a tablet export, a scan or a photo. With a saved library the template asks only
for what is new.

## 3. Your glyphs and your habits

`extract_template.py` finds the corner marks, corrects perspective, reads the page code and cuts
every box into a glyph variant with its baseline and x-height.

Few people keep every box on the guide lines: capitals on one page come out twice as tall as on
another, a `p` gets lifted so its tail ends on the baseline. `hwcs_align.py` brings each variant in
line with its kind (x-height letters, tall letters, capitals, digits, letters with tails): the bottom
on the baseline, the height pulled toward your usual height for that character and kind, a tail
letter's top at the x-height. Only the library's index changes, and it can be undone. The agent
then looks at one image of every variant on its guide lines and corrects by hand what still looks
off.

`calibrate.py` then measures **how you write between glyphs** from the sentence and formula lines,
whose content is known: letter and word spacing, slant, size and baseline wobble, how a line drifts
off the rule, script sizes and offsets, fraction size and gaps, limits under sums and max/min,
bracket sizes, spacing around `=` and `+`. Every measurement is taken twice, on your line and on the
engine's own rendering of the same line, so the difference is a direct correction. The result is
`style.json`; each measurement keeps its evidence, so a later session refines the values instead of
replacing them. Natural variants cut from these lines are added to the library too.

A sheet that mixes Chinese and English a lot also gets 6 lines that mix them. The ink of such a line is
handed, left to right, to its characters and words, which gives the room you leave between the two scripts
and how large your Chinese characters are next to your letters.

## 4. Rendering

`hwcs_engine.py` is a small typesetter for text and LaTeX math (scripts, fractions, roots, big
operators with limits, matrices, cases, accents, stretched brackets). Each glyph is one of your
variants, chosen so that repeats are avoided, with small changes of size, position, rotation and
slant. Shapes are never warped.

Chinese has a layout of its own: lines break between characters but never put a closing mark first or an
opening mark last, and every character is brought to the size and height it has in print, at your own scale.
Chinese, English and formulas each keep their own spacing (`"cjk"`, `"hand"`, `"math"`), with a fourth set for
where they meet (`"mixed"`).

`render_sheet.py` finds the largest handwriting size that fits the target pages and columns (binary
search), then writes PNG pages and a PDF that holds exactly the PNG pixels (the PNG stream is copied
into the PDF unchanged). Figures are pasted unchanged, or drawn by hand (below); colours come from the config.

### Hand-drawn figures

A picture from an image model looks machine-made next to handwriting: even lines, smooth gradients, typeset
lettering. `hwcs_sketch.py` draws a figure with the same stroke code as the writing instead: from a short
`.sketch` description (axes, `plot pdf(x)`, hatching, arrows, nodes and edges, labels in markup), or by tracing
a picture to its centre lines and grey areas to hatching. Every line is drawn in the writer's pen with their
sliding-line habit, a small bow and overshoot, arrowheads as one V, circles that do not quite close; labels
are written with their glyphs. Drawing is seeded by the figure, so a figure looks the same on every render.
`hwcs.py sketch` previews one alone with a grid for placing labels. See `ultrapen/references/figures.md`.

### Realism

- **No outlier gaps.** Every random draw is clipped at 2 standard deviations, and the gap between two
  letters' ink is kept inside the range measured for the writer, so one stray long gap never gives a
  word away.
- **A baseline that wanders and comes back.** Each line gets a smooth drift over its words (an AR(1)
  series along the line), which together with each word's own offset keeps the measured wobble.
- **A little play in math layout.** Script sizes, offsets, fraction gaps and operator spacing vary by
  a few percent each time, so a formula that appears twice is not a copy.
- **Lines in the writer's pen.** Fraction bars, the root sign, over- and underlines, arrows and the
  header, section and column rules are drawn at the stroke width measured from the writer's own
  glyphs, with round ends. Fraction bars and overlines are drawn freehand: the ends land a little
  apart in length and the line bows slightly.
- **One pen for every letter.** A real pen has one width, however small or large you write. Each glyph
  is thickened or thinned to the writer's pen at the size it is drawn, so superscripts, headings and
  variants that were rescaled during alignment do not turn thin or heavy (`"pen": "scaled"` turns this
  off). `**bold**` in text is not faked by thickening the strokes: it is written normally with a
  highlighter stroke behind it (`"bold": "highlight"`), with chisel ends, a slight tilt and streaks.
  Headings stay heavy.
- **Drawn lines slide like a line of writing.** A hand pivots as it draws, so a line drifts off its
  course in long arcs and comes back (Haines et al. 2015 on baselines). Every drawn line, rules
  included, starts where the pen lands and then slides up and down (column rules: left and right) by
  the same kind of AR(1) drift as a baseline, with knots about one `drift_len` apart that the stroke's
  spline turns into smooth arcs. `line_slide` sets its spread (default 0.14 x-height): a page-wide
  rule visibly wanders, a short bar barely moves. Lines inside a formula keep their slide within
  half the clear space around them, so a fraction bar never runs into its numerator.
- **Look where generation breaks.** Rare symbols, stand-in glyphs, deep nesting, matrices and squeezed
  displays are ranked as risky, and the spot crops show those places first.

All randomness is keyed by the element and its position, so editing one element leaves the rest of
the sheet exactly as it was.

## 5. Checks

- **Library check** (`qa.py glyphs`, once per library): every variant gets a stroke-direction
  descriptor; variants that look like another character, are unlike their other copies, sit at an odd
  height, carry a stray mark or touch the box edge are shown on one review image.
- **Render check** (`qa.py check`, after every render): missing glyphs, unknown commands, overflow,
  lines whose ink touches, ink past a column edge. It ends with a few spot crops of the riskiest
  places, so the agent looks at 4 images instead of the whole sheet.

## 6. Editing

Every element (heading, paragraph, bullet, formula, figure) has a number that survives edits. Changes
such as colour, size, spacing, column or page breaks, another glyph variant, drawing a word anew, or
changing text are kept in an edit record (`hwcs/edits.json`) with undo. After an edit the handwriting
size is locked, so the rest of the sheet keeps its look, and `out/qa/compare.png` shows before and
after.

The graphical editor (`hwcs.py editor`) is one offline HTML page: hover to see numbers, click to pick
changes, and copy a short code back to the agent. When the agent runs on your computer,
`hwcs.py editor --serve` applies the changes and re-renders live on `127.0.0.1`. The live server keeps
the sheet in memory: every block's shape is stored under a key of everything it depends on (its text,
the edits that reach it, the habits, the library), and every drawn line is kept and pasted at whole
pixels, so a change to one element shapes and draws only that element (about 0.3 s instead of 6 s;
the result equals a render from scratch, pixel for pixel). A change the sheet cannot be drawn with is
taken back. The live pages are 200-dpi previews; `hwcs.py render` makes the final pages. Every slider
and habit is explained, with pictures, in `ultrapen/references/habits.md`.

## Privacy

Your library (`*_library.zip`), the editor page and every render contain pictures of your
handwriting. They stay in the work folder; the scripts send nothing anywhere. Treat them like a signature.

## Tests

`tests/` simulates a writer with font glyphs and planted habits, then checks that the whole loop
measures those habits back and renders without problems:

| Test | What it covers | Time |
|---|---|---|
| `ultrapen/scripts/selftest.py` | installation check: plan, fill, extract, render a small sheet | ~20 s |
| `tests/test_sheet_first.py` | the template loop for a first and a returning writer (`--paper Letter` for US Letter) | ~1 min |
| `tests/test_hwcs.py` | the one-command flow on Letter, lossless PDF, library and render checks | ~15 s |
| `tests/test_editing.py` | element numbers, edits that change only their target, undo, the editor and its live server | ~15 s |
| `tests/test_realism.py` | clipped gaps, baseline drift, math play, risky spot crops, lines in the pen, sliding lines | ~20 s |
| `tests/test_align.py` | boxes written off the guide lines: every variant aligned with its kind, manual corrections, undo | ~30 s |
| `tests/test_pen.py` | one pen width at every size; `**bold**` as a highlighter stroke behind normal writing | ~5 s |
| `tests/test_sketch.py` | `.sketch` figures in the writer's pen, mistakes reported by line, tracing a picture (glow, vignette, lettering), TikZ import | ~25 s |
| `tests/test_import.py` | a real-world `.tex` to markup (macros, headings, page setup), unknown commands reported, superscript placement, a template page read again | ~20 s |
| `tests/test_roots.py` | roots without braces as a PDF gives them (`√(I/A)`, `\sqrt 10`, `√-1`) drawn and covered by the bar, with no `√` glyph | ~2 s |
