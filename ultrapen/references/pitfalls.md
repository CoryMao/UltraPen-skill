# QA checklist and known pitfalls

These were all found and fixed in real runs. The engine already handles the "engine" items. The
"library" items depend on the user's samples, so check them on every new library.

## What the checks find, and what to look for

Two automatic checks cover most of the list below, so nobody has to read every column:

- **The library check** (`qa.py glyphs`, run by `extract_template.py` and `hwcs.py ingest`; once per
  library and after glyphs are added): variants that look like another character or unlike their
  own copies, odd heights, stray marks, boxes the writer overflowed. One image,
  `lib/review/check.png`: the flagged variant in orange, its own copies in black, the look-alike in
  blue. Decide each with `libtool.py disable LIB <id>` or `libtool.py ok LIB <id>`.
- **The render check** (`qa.py check`, run by `hwcs.py render`; after every render): missing glyphs,
  unknown commands, overflow, lines touching, ink past a column edge (PROBLEM lines), plus 4 spot
  crops of the places most likely to go wrong (any problem first, then the busiest formulas).

Look at those images; the user reads the finished sheet once. `qa.py tiles` (every column) is for a
full proofread when asked.

1. **Wrong letters at a glance** (the library check's "looks like X"). The known cases:
   - `P(` that looks like `R(`
   - `s` that looks like `5`
   - `c`, `(` or `ι` that looks like `l`
   - `T` that looks like `I`
   - `‖` that looks like `1/` or `Λ`
   - `≻` that looks like `⊃`
   - `*` that looks like a dagger `†`
   - `1` that looks like `I` or `|`
   - `0` that looks like `O`
   - `-` drawn as a dot
   - `′` (prime) drawn as a blob

   Fix: `libtool.py disable LIB <id>` for the offending variant. Its id is on
   `lib/review/check.png` (all variants: `lib/review/contact*.png`); `qa.py line` renders a line big.
   Pairs that most people write alike (`0`/`O`, `1`/`l`/`I`, `c`/`C`, `s`/`S`, `x`/`×` ...) are not
   flagged, since only context tells them apart; watch for them in the spot crops.
2. **Glyphs touching or overlapping** neighbouring lines (descenders into the next line's
   ascenders), or ink past a column edge. `qa.py check` lists them by page and column and puts a
   spot crop on the first; fix with a larger `leading` or by shortening content.
3. **Display formulas.** Look for squeezed displays (listed in `report.json`), a misplaced
   sub/superscript, unbalanced brackets, or a missing `\right`. The spot crops show the riskiest
   places first (squeezed, matrices, cases, stand-in glyphs, deep nesting), then the busiest displays;
   `qa.py math` renders one large.
4. **Content.** Nothing should be missing or duplicated. `hwcs.py start` runs `qa.py text`; re-run
   it after edits. Section numbers must match the original.
5. **Colours.** Headings and coloured spans should match the original, and the background must
   be pure white.
6. **Figures** sit in the right place, are not cut off, and keep their aspect ratio.
7. **Pages.** Exactly the target number of pages (`qa.py check` reports overflow), and the last
   column is not empty or nearly so.
8. **Paper.** The template is made for the paper the user chose (A4 or Letter): print it at 100%
   on that paper. On the other paper the corner markers can be cut off (A4 is 17.6 mm taller than
   Letter). The finished PDF's pages are that paper size too.

## Engine pitfalls (already fixed in hwcs_engine.py; don't regress them)

| Symptom | Cause | Fix in engine |
|---|---|---|
| `P(` reads `R(` | spacing measured only on the x-height band, so the P's bowl overlapped the `(` | optical extents use all ink above the baseline |
| crossbar of T or edges of letters cut off | rotation and shear clipped at the glyph border | pad the glyph alpha before rotating |
| strokes look shaky, as if the hand trembled | a random elastic warp on every glyph (stacked 2-3 times in the simulated tests) | no warp at all; per-letter rotation 1 degree and slant 0.02 (were 2.6 and 0.055) |
| `‖V` reads `1/V`, closing `‖` reads `Λ` | two random `|` glyphs splay apart | draw `‖` as two parallel brush strokes |
| `(1` reads `Λ`, short `(` reads `l` | short parenthesis variants | minimum height 1.9 x-height for `(` `)`, plus disable `l`-like variants |
| minus is a dot | tiny `-` variant | minimum width 0.55 x-height in math |
| superscripts float too high | script raise relative to tall bases | clamp the raise for non-tall bases; scripts 0.74x, digits in scripts 0.84x |
| long bracketed equations broken across lines with gaps | `\left[ ... \right.` splits | single-line `\Big[ ... \Big]`, plus a positive gap for continuation lines |
| page header collides with the first heading at large sizes | fixed header height | header height scales with the x-height |
| table rows or forced `\\` merged into one paragraph | markup joins lines | `text \\` hard break (converter emits it) |
| a table came out as plain rows of words, no rules, columns not aligned | `array` ignored its column spec and `\hline`; the converter wrote a `tabular` as one line per row | tables drawn with their rules, alignment and row heights; the converter keeps a `tabular` (markup.md, Tables) |

## Library pitfalls (check per user)

- **Variants that read as another character.** Disable them. These were the cases with the
  first user:
  - `s` variants with a flat top and vertical stroke read as 5
  - narrow `c` read as l
  - `(` variants without curvature read as l
  - one `)` with a hook
  - a cross-shaped `*` read as †
  - slanted `|`
  - blob-shaped `′`
  - a blocky real `1` (the synthetic one was better)
- **Tall x-height letters** cut from cursive sentences (`top > 1.25` x-height) look oversized.
  Give them a lower weight, or disable them.
- **Missing dots** on `i`/`j` cut from sentences. Extract them with the dot (`label +`), or use
  template glyphs.
- **Template boxes the writer overflowed** are flagged "touches box edge" by the library check,
  because the glyph is probably clipped. Disable it and keep the other copies.
- **Baseline of free-form glyphs.** `label_freeform.py` fits a line through the bottoms of x-height
  letters; check the contact sheet (red line). Letters such as `f`, `Q` and `J` often descend.
- **Mixed sources.** A few image-generated (G) or synthetic (Y) glyphs among real ones are fine.
  If they stand out, lower their weight. They are only used when there is no real variant
  (synthetic weight 0.35 and generated weight 0.7 versus real 1.0, and synthetic glyphs are
  only added for missing characters).

## Calibration (sentence and formula pages / `calibrate.py`)

- **What it does.** Each natural line is rendered by the engine with the same text, and the two are
  measured the same way: word gaps, word widths, slant, wobble for sentences; for formulas every written
  glyph is matched to the rendered one (shape-driven alignment, then a global assignment), and script
  sizes/heights, operator gaps, bracket and norm heights, fraction gaps/size/bar height, big-operator
  size and limit placement are compared. Differences become corrections; three passes converge.
  A test with planted habits recovers them within a few hundredths of an x-height.
- **Lines that mix Chinese and English** (`hwcs_mixed.py`) are read as a whole: the ink is cut into pieces
  and handed, left to right, to the characters and words of the line. A left-out word or a stray mark does
  not matter; "could not follow the line" means that more than a third of it did not fit. Room between
  Chinese and English comes out within a few hundredths of an x-height, room next to formulas and the wobble
  of the words more roughly (few of them in 6 lines).
- **Evidence rules.** Text values need 2+ usable lines; formula values need 2+ different written
  glyphs (one odd glyph cannot move a parameter); small groups are shrunk toward the overall value.
  `style.json` → `evidence` lists what each value rests on, `residual_before/after` the remaining gap.
- **Later sessions refine.** Natural pages extracted into a library that already has `style.json`
  (a template for the next sheet, `calibrate.py --keep`) only update what they show: a habit measured
  before and now becomes the evidence-weighted average, everything else keeps its value
  (`extract_template.py --reset-habits` starts over).
- **Only what the sheet uses is measured.** A sheet template's formulas come from the sheet, so a
  construct the sheet never uses (say, limits under a sum) keeps the default until a later sheet needs
  it; `plan_template.py --library` then asks for formulas with exactly those constructs.
- **Skipped lines** ("could not segment the words", few glyphs matched) are harmless. Typical causes:
  words written without clear spaces, a line that differs from the prompt, a formula with symbols
  added/omitted. Ask for a cleaner rewrite only if most lines were skipped.
- **Check `review/calibration*.png`.** `calibrated` should look closer to `you` than `default`.
  If one value is clearly wrong, override it in `config.json` → `"hand"`.
- **Relaxed vs. dense writing.** Notes written with lots of room have wide word gaps; the template
  asks for cheat-sheet-style writing. If the sheet gets too small, cap `word_space`/`rel_space` in
  `"hand"`. Line tilt is capped (photos add rotation); extra line room is added automatically when
  the writer's wobble exceeds the defaults, so lines don't collide.
- **Natural glyph variants (N).** Cut only from words whose pieces match the letter count, and kept
  only if they look like the writer's own template glyph of that character (max 6 per character).
  The library check compares them like any other variant (an `s` with a flat top can still read as 5).
- **Same photos twice.** If the library's glyphs were cut from the very photos used for calibration,
  run `calibrate.py` with `--no-harvest` (the glyphs are already there).

## When the result looks "too neat"

Fill the sentence and formula pages of the template: the measured wobble (`jit_*`, `word_*`, `line_tilt`) is the writer's own, and the
natural `N` variants add real shape variation. Otherwise raise those values in `config.json` →
`"hand"`, or change `seed`/`render_seed` and pick the best of 2-3 renders. More real variants per
character helps most: `plan_template.py --effort thorough` asks for 3-5 copies.
