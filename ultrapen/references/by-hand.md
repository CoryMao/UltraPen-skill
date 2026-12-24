# Running the stages by hand, and other ways to build the library

`hwcs.py` runs the scripts below in this order. Use them directly for anything its commands do not
cover. `S="$SKILL/scripts"`; every script prints its options with `--help`.

## `start`: convert, compare the text, plan the template

```bash
python3 $S/tex_to_markup.py sheet.tex --out hwcs/content.md --config-out hwcs/config.json --figures-out hwcs/figures
python3 $S/pdf_to_markup.py sheet.pdf --out hwcs/content.md --config-out hwcs/config.json --figures-out hwcs/figures --pages-out hwcs/pages
python3 $S/qa.py text --content hwcs/content.md --source sheet.pdf          # or sheet.tex
python3 $S/plan_template.py --content hwcs/content.md --config hwcs/config.json --figures hwcs/figures \
    --out hwcs/template [--library hwcs/lib] [--effort quick|standard|thorough] [--extra "chars"] [--preview]
```

- `pdf_to_markup.py` gets headings, colours, bullets, bold, reading order, header and figures right,
  but not formulas: re-type every `%% CHECK-MATH` paragraph from the page images.
- Set `"paper": "A4"` or `"Letter"` in `hwcs/config.json` (the user's answer, whatever the
  original used). `plan_template.py --paper` overrides it for the template alone.
- `--extra "chars"` adds characters the sheet does not use yet. `--sentences N`, `--mixed N` (lines that
  mix Chinese and English) and `--formulas N` change how many lines to copy.
- Keep `hwcs/template/template_layout.json` (extraction needs it) and `plan.json` (what was asked
  and why).

## `ingest`: glyphs, habits, library check, coverage

```bash
python3 $S/extract_template.py filled.pdf [p2.jpg ...] --library hwcs/lib \
    --layout hwcs/template/template_layout.json [--layout hwcs/supplement1/template_layout.json] [--fresh]
python3 $S/qa.py coverage --content hwcs/content.md --library hwcs/lib --config hwcs/config.json --out hwcs/missing.txt
```

- `--fresh` starts a new library. Without it, glyphs are added and the new sentences and formulas
  refine `style.json`: a habit measured before and now becomes the evidence-weighted average, and
  habits the new lines do not show keep their values (`--reset-habits` measures from scratch).
- Without `--layout` it reads the generic templates (A4 and Letter). A page whose template's
  layout was not given is skipped with a message.
- It runs the library check last. After adding glyphs any other way, run it yourself:
  `python3 $S/qa.py glyphs --library hwcs/lib`.
- A saved library: `unzip X_handwriting_library.zip -d hwcs`, then use the folder that contains
  `index.json`.

## `supplement`: a short template with only the gaps

```bash
python3 $S/plan_template.py --content hwcs/content.md --config hwcs/config.json --figures hwcs/figures \
    --library hwcs/lib --out hwcs/supplement1                    # whatever the sheet still lacks
python3 $S/make_template.py --chars "ψξ" --paper A4 --out hwcs/extra/template.pdf --id my-extra-1   # exactly these
```

`make_template.py` writes the layout next to the PDF (`template_layout.json` here); give the id a
name not used before, and pass that layout to `extract_template.py`.

## `render`: render, check, save the library

```bash
python3 $S/render_sheet.py --content hwcs/content.md --library hwcs/lib --config hwcs/config.json \
    --figures hwcs/figures --out hwcs/out [--preview] [--uncalibrated]
python3 $S/qa.py check --report hwcs/out/report.json [--spots 4]
python3 $S/libtool.py zip hwcs/lib NAME_handwriting_library.zip
```

`--uncalibrated` renders with the default habits, for comparison.

## Other ways to build the library

- **Generic template**, when there is no sheet yet or the user wants to write once for future
  courses: `assets/handwriting_template.pdf` (A4) or `assets/handwriting_template_letter.pdf`
  (Letter). 5 pages, about 30 minutes: every common character plus standard sentences and formulas.
  `extract_template.py` reads them without `--layout`.
- **Font** (.ttf/.otf, e.g. from Calligraphr; fast, less varied):
  `python3 $S/libtool.py add-font hwcs/lib font.ttf`. Then the sentence and formula pages alone
  give the habits: `plan_template.py ... --library hwcs/lib --natural-only`.
- **Free-form photos** of their writing (manual labelling, usually leaves gaps):
  `label_freeform.py segment img.jpg --out hwcs/ff1`, view `tiles*.png`/`overlay*.png`, write
  `labels.txt` lines like `46+33 i`, then `label_freeform.py build hwcs/ff1 --library hwcs/lib`.
  Lines, baselines and x-height are estimated automatically.
- **Habits from photos of their notes** (no template pages): view each photo and write a
  transcription, one line per written line, top to bottom, plain text or a whole-line formula as
  `$...$`; then
  `calibrate.py --freeform notes.jpg --text notes.txt [--freeform more.jpg --text more.txt] --library hwcs/lib`
  (`--no-harvest` if the library's glyphs were cut from these same photos).
- **Synthetic fallback**: `libtool.py add-synth hwcs/lib --missing hwcs/missing.txt`. The renderer
  also does this for any remaining gaps and lists them.
- **Image generation**: [imagegen.md](imagegen.md), only when the user asks for it or cannot write.
