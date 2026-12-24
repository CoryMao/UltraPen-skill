# Content markup and render config

## Markup (`content.md`)

One block per line. Consecutive plain lines join into one paragraph (like Markdown).

| Line starts with | Meaning |
|---|---|
| `== 1 Title` | section heading (bigger, `colors.section`, rule underneath) |
| `-- Title` | subsection heading (`colors.subsection`) |
| `** Title` | small bold run-in heading (`colors.bhead`) |
| `* text` or `- text` | bullet item (one line per item) |
| `1. text`, `a) text` | numbered item |
| `$$ latex` | display formula, centred |
| `$$> latex` | continuation line of the display above, right-aligned (use after a long first line) |
| `$$< latex` | display line, left-aligned |
| `[fig name.png 0.7]` | figure at 70% of the column width; options `trim=0` (keep margins), `crop=x0,y0,x1,y1` (pixels; `tex_to_markup.py` turns `\includegraphics[trim=..,clip]` and `viewport=` into it), `hand` (traced and drawn again in the writer's pen), `notext` (with `hand`: without the picture's lettering) |
| `[fig name.sketch 0.8]` | a figure drawn by hand from a short description, labels in the writer's handwriting ([figures.md](figures.md)) |
| `\| a \| b \|` rows | a table (Markdown pipe rows, one per line): every cell boxed; a `\|---\|:-:\|--:\|` line under the header draws a rule there and sets left / centre / right alignment. Cells take inline markup; `\|` inside `$...$` or written `\\|` stays in its cell |
| `[box red fill=yellow]` … `[/box]` | a hand-drawn frame around the blocks between (colour and highlighter fill optional; `[box]` uses `colors.rule`). Boxes nest; a box that runs past a column goes on in the next, open where it is broken. `tex_to_markup.py` turns `tcolorbox` / `mdframed` / `framed` into one |
| `[row 2:1]` … `[next]` … `[/row]` | cells side by side in the column (`[row]` equal cells, `[row 3]` three, `[row 2:1]` width ratios): figures next to each other, a table beside its text. Each cell is laid out at its own width and the row is as high as its tallest cell; a row is not broken over columns, so keep it short |
| `[colbreak]` | start a new column (with `"regions"`: the next region) |
| `[space 0.8]` | vertical space (in x-heights) |
| `%% ...` | comment (ignored) |
| blank line | paragraph break with a small gap |
| `text \\` (at end) | hard line break: ends the paragraph without a gap (table rows, forced breaks) |

Inline: `**bold**`, `$x^2$` math, `` `code` ``, `[[#d01c1c|coloured text]]` (or `[[name|..]]` from
`palette`/`colors`). Escapes: `\$ \* \` \[ \] \\`.

**Chinese / Japanese** text needs no markup: Han characters and kana are written one by one and a line may
break between any two of them, but never before closing punctuation (，。、；：？！）」 …) nor after opening
punctuation (（「“ …); consecutive lines join without a space between two of them. The room between them, next
to Latin words and math, and after full-width punctuation, their size and how evenly they stand in the line are
`"cjk"` and `"mixed"` in `config.json`; nothing measured on the writer's Latin letters is applied to them.
Chinese, English and formulas each have their own layout (**Three scripts on one line**, below).
The writer's own Han characters come from their templates (the box pages label them); until they have written
them, stand-ins from an open handwriting font fill in (SKILL.md step 3), and `qa.py check` lists them.

`**bold**` in text (and `\textbf` from LaTeX) is written in the normal pen with a highlighter stroke behind
it (`"bold": "highlight"`, colour `colors.highlight`): fake-bold handwriting looks unnatural. Headings and
`\mathbf` stay heavy.

### Math (LaTeX subset, rendered in the user's handwriting)

Supported:
- **Scripts and primes:** `^ _ '`; a superscript that is one mark (`^*`, `^\prime`, `^\dagger`, `^\circ`) sits at the top-right corner of its base at a size of its own
- **Structures:** `\frac \dfrac \tfrac \binom \sqrt[n]{}`. A root written as the character `√` is drawn like `\sqrt`
  (no glyph needed). Without braces a root covers a whole `(..)` group, a whole number or a minus sign with what
  follows (`√(I/A)`, `\sqrt 10`, `√-1`, as a PDF gives them); otherwise one token, as in TeX
- **Accents:** `\hat \bar \overline \tilde \vec \dot \ddot \underline`
- **Delimiters:** `\left..\right` (any delimiter, incl. `.` `\|` `\{` `\langle`), `\big \Big \bigg \Bigg` (`l`/`r`/`m` variants), `\middle`
- **Big operators:** `\sum \prod \int \bigcup \bigcap`, with limits in displays
- **Operator names:** `\max \min \argmax \argmin \lim \sup \inf \log \exp \Pr \sin`… and `\operatorname{}` / `\operatorname*{}`
- **Text and fonts:** `\text \mathrm \mathbf \boldsymbol \mathbb{R}` (→ ℝ) `\mathcal`, and the plain TeX switches `{\rm ..} {\bf ..} {\it ..} {\cal ..}`
- **Colour:** `\textcolor{c}{..}` and `\color{c}`
- **Environments:** `cases`, `pmatrix bmatrix vmatrix matrix`, `aligned gathered split`, and tables (below)
- **Stacking:** `\overset \underset \stackrel \substack`
- **Spacing:** `\, \; \quad \qquad \!`
- **Symbols:** all Greek letters, and ~120 symbols — `\le \ge \ne \approx \equiv \sim \propto \to \leftarrow \Rightarrow \iff \mapsto \in \notin \subset \subseteq \cup \cap \emptyset \forall \exists \neg \wedge \vee \perp \times \div \cdot \pm \infty \partial \nabla \ell \succ \prec \oplus \otimes \circ \langle \rangle \lfloor \rfloor \lceil \rceil \dots \cdots \mid \|`…

Unknown commands render their argument and are listed in `report.json` → `unknown_cmd`.

**Tables** (`$$ \begin{tabular}{|l|c|} ... \end{tabular}`, one display line; `array` the same with math cells).
The column spec counts: `l c r` alignment, `|` a vertical rule (`||` a double one), `p{3cm}` `m{..}` `b{..}` `X`
a column that wraps its text (lengths read for a 10 pt sheet: 1 cm is about 6.6 x-heights), `*{3}{c}` repeats;
`@{..} >{..}` are dropped. Rows: `\hline` (`\hline\hline` double), booktabs `\toprule \midrule \bottomrule`
(top and bottom a little heavier), `\cline{2-3}` / `\cmidrule(lr){2-3}` a partial rule, `\multicolumn{2}{c}{..}`
a cell across columns (the vertical rules it covers are left out). Every row is as high as its tallest cell; all
rules are drawn in the writer's pen. tabular cells are text with inline markup (`$..$`, `**..**`, `[[red|..]]`,
`\textbf{..}`, `\&`). A table wider than the column is squeezed like any display: give a long column a `p{}` width.
`tex_to_markup.py` keeps a `.tex` tabular this way.

Tips:
- **Display width.** A display wider than the column is squeezed, and `report.json` lists it. Instead, split it over `$$` / `$$>` lines, or write `\Big[ ... \Big]` rather than `\left[ ... \right.` across lines.
- **Delimiters.** Keep `\left`/`\right` pairs on the same line.
- **Inline math.** Inline math breaks only after relations and binary operators.

## Render config (`config.json`)

All keys are optional. The defaults are shown below; `tex_to_markup.py` / `pdf_to_markup.py --config-out` pre-fill them from the original.

```json
{
  "paper": "A4",                 // "A4" | "Letter" | "A3" | "Legal" | [width_mm, height_mm]
  "orientation": "landscape",    // or "portrait"
  "pages": 2,                    // target page count (2 = both sides of one sheet)
  "columns": 4,
  "margins_mm": {"left": 6, "right": 6, "top": 5, "bottom": 5},
  "gutter_mm": 5,
  "header": {"text": "Math & Stats Cheat Sheet", "page_numbers": true, "size": 1.3, "number_size": 1.2},
                                 // no header at all (and no room kept for it): {"text": "", "page_numbers": false}
  "regions": null,               // a mosaic instead of equal columns (below), e.g. "30% 2:1 / 70% 3"
  "column_rules": true,          // thin hand-drawn lines between columns (and between regions)
  "fill_max": 0.93,              // the last column may be at most this full
  "xh_range_mm": [0.6, 3.0],     // handwriting x-height search range
  "search_steps": 14,
  "colors": {"body": "#000000", "section": "#493878", "subsection": "#493878", "bhead": "#000000",
             "rule": "#000000", "header": "#000000", "highlight": "#ffe45c"},
  "palette": {"accent": "#d01c1c"},            // names usable in [[accent|text]] and \textcolor{accent}
  "sizes": {"section": 1.32, "subsection": 1.1, "bhead": 1.0},
  "leading": 2.78,               // line spacing in x-heights; dense Chinese 2.45 (below about 2.4 lines touch: tall
                                 // formulas in a line always keep their room)
  "seed": 11, "render_seed": 99, // change to get a different random handwriting realisation
  "neat": 0,                     // 0..1: tidier than the writer measured: size and baseline wobble times (1 - neat)
  "bold": "highlight",           // **bold** text: "highlight" (highlighter behind normal writing), "heavy", "plain"
  "pen": "even",                 // "even": one pen width at every size (scripts, headings, rescaled variants);
                                 // "scaled": strokes grow and shrink with each glyph (the old look)
  "pen_mm": null,                // e.g. 0.25: every stroke this wide on paper at any handwriting size (a normal
                                 // pen writing small: the dense, inky look); null: the writer's pen, as wide
                                 // relative to the letters as they wrote it, so small writing gets thin strokes
  "cjk": {"size": 1.0, "gap": 0.16, "punct": 0.55, "grid": 0.5, "even": 0.85,
          "jit_size": 0.03, "jit_y": 0.03, "jit_rot": 0.8, "jit_space": 0.03},
                                 // Chinese / Japanese has its own layout; the "hand" habits, measured on Latin
                                 // letters, do not apply to it.  size: factor of their glyphs; gap, punct: room
                                 // (x-heights) between two of them, more after full-width punctuation; grid 0..1: room of a normal character for a narrow one; even 0..1:
                                 // bring every character to its size and height in print, at the writer's scale
                                 // (0: as written in the box); jit_*: what still differs between characters
  "mixed": {"cjk_latin": 0.48, "cjk_math": 0.52, "number": 1.0, "limit": "auto",
            "word_space": 0.5, "word_size": 0.03, "word_dy": 0.03, "word_shear": 0.015,
            "jit_size": 0.03, "jit_y": 0.03, "rel_space": 0.45, "bin_space": 0.3},
                                 // where the three meet (below)
  "hand": {},                    // English: override single handwriting habits (below), e.g. {"word_space": 0.9}
  "math": {}                     // formulas: the same for their own habits, e.g. {"size": 0.95, "slant": 0,
                                 // "rel_space": 0.5, "sub_drop": 0.45}
}
```

**Three scripts on one line.** Chinese, English and formulas do not share a layout:

| | Where its values come from | Set by hand in |
|---|---|---|
| Chinese | print proportions at the writer's own scale | `"cjk"` |
| English | measured on the writer's sentences | `"hand"` |
| Formulas | measured on the writer's formulas: raises, spacing, and the width and slant of the glyphs | `"math"` |
| Where they meet | `cjk_latin`, `cjk_math`: room (x-heights) between a Chinese character and English / a formula | `"mixed"` |

A writer's habits come from lines of English alone. Between evenly set characters the same word space and wobble
tear a phrase apart ("batch   size" wider inside than around it), so on a sheet with more Chinese characters than
English words (`"limit": "auto"`; `true` always, `false` never) the other keys of `"mixed"` are upper limits:
`word_space`, `word_size`, `word_dy`, `word_shear`, `jit_size`, `jit_y` for English and the glyphs of formulas,
`rel_space`, `bin_space` for formulas in a line (displays keep the writer's own), `number` the room after a
heading's number. A habit set in `"hand"`, `"math"` or the editor wins over the limit.

**Measured instead of limited:** when a sheet mixes the two a lot, its template also has lines that mix them
(`plan_template.py`, 6 lines). Calibration reads from them the room between Chinese characters (`cjk.gap`),
between them and English or a formula, between English words there, the size of the characters next to the letters
(`cjk.size`) and how much English words vary there, and stores them in `LIB/style.json` under `"cjk"` and
`"mixed"`. They replace the defaults and, on a Chinese sheet, the limits. A key set in `config.json` still wins.

**No header:** `"header": {"text": "", "page_numbers": false}` draws no header line and keeps no room for it,
so the columns start at the top margin. With either a text or page numbers the header takes its line.
`tex_to_markup.py` sets it from `fancyhdr` (`\fancyhead`, `\thepage`) or `\pagestyle{empty}`.

**Regions (a mosaic page):** `"regions"` replaces the equal columns with rectangles that the content fills
in order, each at its own width (a paragraph that goes on into a narrower region is broken into lines again
there). Rows as a string, top to bottom: `"30% 2:1 / 70% 3"` is a top band 30% high split 2:1, then three
equal columns (a row without `%` shares what is left). The same as `{"rows": [{"h": 30, "cols": [2, 1]},
{"h": 70, "cols": 3}]}`, or any rectangles `[[x, y, w, h], ...]` as fractions of the writing area (filled in
list order). A list of these goes page by page and the last one repeats: `["30% 2:1 / 70% 3", "4"]`. Regions
next to each other keep the gutter between them and get a hand-drawn line there (`column_rules`). `[colbreak]`
moves on to the next region. The fit counts regions like columns (`pages` pages of them).

### Handwriting habits (`LIB/style.json`, `"hand"`)

`calibrate.py` measures the writer's habits from natural sentences and formulas and stores them in
`LIB/style.json` (`params`; `evidence` says how many glyphs/lines each value rests on). `render_sheet.py`
applies them automatically (a library calibrated by an older version: `calibrate.py --missing --library LIB`
measures what it lacks from the lines it kept) and prints `handwriting habits: calibrated`; `--uncalibrated` renders with the
defaults for comparison. `"hand"` in `config.json` overrides single values on top of that. All values are in
x-heights unless noted. Every habit with its Chinese name, an explanation and example pictures:
[habits.md](habits.md).

| Key | Default | Meaning |
|---|---|---|
| `word_space`, `letter_space` | 0.58, 0.09 | space between words / extra advance after each letter |
| `width_scale`, `slant` | 1.0, 0.0 | horizontal glyph scale; extra shear (tan of angle, + leans right) |
| `jit_size`, `jit_y`, `word_dy`, `word_size`, `line_tilt` | 0.045, 0.05, 0.05, 0.025, 0.004 | per-letter / per-word / per-line randomness (every draw clipped at 2 standard deviations) |
| `drift_share`, `drift_len` | 0.5, 12 | share of the word-level wobble (`word_dy`) that is a smooth drift of the line off the rule; how many x-heights the drift takes to forget where it was |
| `line_slide` | 0.14 | how far a drawn line (rules, fraction bars, overlines) slides up and down along its length, with the same `drift_len`; 0 = straight |
| `letter_gap_lo`, `letter_gap_hi`, `word_gap_lo`, `word_gap_hi` | 0 | the writer's range of ink gaps between letters / words, around the median gap; gaps outside it are pulled in (0 = not measured: ±2 standard deviations of the engine's own gaps) |
| `math_play` | 0.05 | relative noise on every use of a math layout value (raises, drops, script sizes, fraction gaps, operator spacing), so a formula never repeats exactly; 0 = off |
| `script_scale`, `sub_factor`, `script_digit` | 0.74, 1.0, 0.84 | script size; subscripts relative to superscripts; digits in scripts |
| `sup_min`, `sup_max`, `sub_drop`, `sub_drop_op` | 0.62, 1.0, 0.38, 0.55 | superscript raise (min / cap for short bases); subscript drop. The measured raise usually rests on a few exponents of digits, so calibration keeps n/(n+4) of it and at most ±0.3 (`style.json` evidence `sup_raise`: `measured` / `applied`); `*`, `′`, `†` as superscripts do not use it |
| `rel_space`, `bin_space` | 0.42, 0.32 | space around `= ≤ →` … / around `+ − ×` … |
| `inline_rel_space`, `inline_bin_space` | none | the same for a formula in a line of text; none = as in displays |
| `math_size` | 1.0 | size of formulas relative to the text around them |
| `math_width_scale`, `math_slant`, `math_letter_space`, `math_jit_*` | none | width, slant, room and wobble of the glyphs of formulas; none = as in the text. Calibration measures the first two |
| `paren_min`, `paren_drop` | 1.9, 0.38 | minimum `( )` height and how far it reaches below the baseline |
| `bracket_min`, `bracket_drop` | 0, 0.38 | same for `[ ]` (0 = natural glyph height) |
| `norm_top`, `norm_bot`, `norm_gap` | 1.6, 0.36, 0.3 | `‖` strokes: top, depth, distance |
| `frac_scale`, `frac_gap`, `frac_over`, `axis` | 0.72, 0.16, 0.25, 0.55 | fraction size, gaps to the bar, bar overhang, bar height |
| `bigop_display`, `limit_scale` | 2.1, 0.74 | ∑ ∏ height in displays; size of limits |
| `limits`, `op_limits` | `"auto"` | limits of ∑ / of max, argmax…: `"auto"` (below in displays), `"below"`, `"side"` |

Lines get extra room automatically when the measured wobble/tilt exceeds the defaults, so calibrated
habits do not make lines collide. A writer's relaxed notes can be airier than a dense cheat sheet: if the
calibrated spacing costs too much size, cap it with e.g. `"hand": {"word_space": 0.8}`.

Readability: the default fit aims for maximum size. An x-height below about 1.0 mm (A4, 600 dpi) gets hard to read when printed. In that case, cut content or add pages/columns.

## Glyph library (`lib/`)

`index.json` lists every variant: `{"id","ch","file","base","ppu","src","w","on","note"[,"mw"]}`.
- **base** — baseline row in the PNG, in px from the top.
- **ppu** — pixels per x-height.
- **w** — pick weight (0 means never picked).
- **mw** — weight in math mode.
- **base0**, **ppu0**, **norm**, **adj** — alignment (`hwcs_align.py`, run by the library check): the
  values the box gave, the change that brought the variant in line with its kind (`dy` in x-heights,
  `f` size factor), and a manual correction (`libtool.py adjust`: `up`, `scale`). `"align_off": true`
  at the top of the file: alignment turned off for this library (`libtool.py align --off`).
- **src** — where the glyph came from:
  - T: template
  - F: free-form
  - N: natural writing (cut automatically from calibration lines, shape-checked against T)
  - O: font
  - G: image-generated
  - Y: synthetic
  - A, S, M, Ms: hand-labelled legacy photos

PNGs are 8-bit grayscale, where 255 is full ink. Use `libtool.py` to list, review, disable, reweight, merge and zip libraries.

Also in the library folder: `style.json` (measured habits, above), `natural/*.png` (the writer's real
lines; the image-generation style reference) and `review/` (contact sheets, `calibration*.png`:
you / default / calibrated). `libtool.py zip` keeps everything except `review/`.
