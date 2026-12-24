# ultrapen (Agent Skill)

This skill turns a LaTeX or PDF cheat sheet, homework or notes into pages written in your own handwriting. It
makes a handwriting template from your sheet itself (only the characters the sheet uses, plus
sentences and formulas taken from it), on A4 or US Letter, cuts your glyphs and measures your
writing habits from the filled template, and asks for anything still missing on a short supplement
template. It keeps the original figures and colours (or redraws the figures by hand in your pen, labels in
your handwriting), fits the writing size automatically, checks
the library and every render automatically, and writes a lossless PDF for printing.

## Install

The folder follows the open Agent Skills format (`SKILL.md` + `scripts/` + `references/` + `assets/`).

| Harness | Where to put the folder `ultrapen/` |
|---|---|
| Codex (CLI / IDE / app) | `~/.agents/skills/` (all projects) or `<repo>/.agents/skills/`; invoke with `$ultrapen` or just describe the task |
| Claude Code | Plugin: `/plugin marketplace add CoryMao/UltraPen-skill`, then `/plugin install ultrapen@ultrapen`. Or the folder in `~/.claude/skills/` (all projects) or `<repo>/.claude/skills/` |
| Claude app (web, desktop) | Turn on code execution (Settings -> Capabilities); zip this folder, then **Customize** -> **Skills** -> **+** -> **Create skill** -> **Upload a skill**. If only `SKILL.md` was installed, the skill asks for the zip when you use it |
| WorkBuddy (Tencent, desktop app) | `~/.workbuddy/skills/` (all projects) or `<project>/.workbuddy/skills/`; restart WorkBuddy and check that the skill is on under Skills (技能管理) |
| ChatGPT (Skills) | Business, Enterprise, Edu and Healthcare workspaces: sidebar **Plugins** -> **Skills** tab -> **Create** -> **Upload from your computer**, the whole folder; ChatGPT scans it before it can be used. On Plus/Pro, or if the scripts cannot run there, use Codex (row above) |
| Anything else (Cursor, Gemini CLI, OpenCode, Copilot, ...) | `npx skills add CoryMao/UltraPen-skill`, or its skills folder if it supports Agent Skills, otherwise add to `AGENTS.md`: *"For handwritten cheat sheets, homework or notes, read `/path/to/ultrapen/SKILL.md` and follow it."* |

The graphical editor (`hwcs.py editor`) is one HTML page that works offline in any browser, so it
works with every row above: the agent sends you `editor.html`, you click the places to change, and
paste the short code it gives you back into the chat. When the agent runs on your own computer
(Claude Code, Codex CLI or app, WorkBuddy), `hwcs.py editor --serve` also applies the changes and
re-renders live in the page. What every control and writing-habit slider means, with example
pictures (in Chinese and English): [references/habits.md](references/habits.md).

| Where the agent runs | Editor |
|---|---|
| On your computer: Claude Code, Codex CLI / app, WorkBuddy | live: `hwcs.py editor --serve` (local page at `http://127.0.0.1:8765/`) |
| In the cloud: Claude app chats, ChatGPT, Codex cloud tasks | offline page: download `editor.html`, open it, send back the code |

Then, once:

```bash
python3 -m pip install -r ultrapen/requirements.txt
python3 ultrapen/scripts/selftest.py        # prints PASS
```

## What the agent will ask you for first

1. **Paper: A4 or US Letter.** The template is made for that paper (print it at 100%), and so is
   the finished sheet.
2. **The cheat sheet.** The `.tex` source plus figures is best. A PDF works too, but its formulas get re-typed.
3. **Your saved `*_library.zip`** from an earlier run, if you have one.
4. **Colours / sides.** By default these match the original.

Then it sends you a handwriting template made for that sheet: boxes for each character it uses
(frequent ones 3-4 times), and lines from your sheet to copy in your normal handwriting, which teach
it your spacing, slant and math layout. In the boxes every character sits on the solid line: small
letters reach the dashed line, capitals, digits and b d f h k l t reach about the top dotted line,
and the tails of g j p q y go below the solid line (each box page shows a small example). The first
time this is about 25 minutes of writing; with a saved library it asks only for what is new. Fill it
on a tablet (export PDF/PNG) or on paper (scan or photograph it flat). If something is still missing
afterwards, you get a one-page supplement template with just those characters.

The agent runs the stages with one command each (`scripts/hwcs.py start / ingest / supplement /
render`). It looks at one review image of your library and a few spot crops of each render; you
read the finished sheet once at the end.

To change the finished sheet, say what you want ("this formula in blue", "start Statistics on page
2", "the word 'variance' looks off"), or use the graphical editor. Every element has a number
(shown when you hover over it in the editor). The agent applies the change, re-renders, and sends
you a before | after picture. Each change can be undone, and the rest of the sheet stays as it was.

## Files

- `SKILL.md`: the workflow the agent follows. Start here.
- `scripts/hwcs.py`: one command per stage (start, ingest, supplement, render, status); it runs the scripts below in order and says what comes next. `elements` and `edit` change a rendered sheet (see `references/edits.md`).
- `scripts/editor.py` and `assets/editor_template.html`: the graphical editor (offline page; live mode with a local server).
- `references/habits.md`: what every editor control and writing habit means, with example pictures (Chinese and English); `scripts/hwcs_habits.py` holds the names and explanations the editor shows.
- `scripts/render_sheet.py`: fits the size and renders the PNG pages and a lossless PDF (the PDF holds exactly the PNG pixels).
- `scripts/plan_template.py`: makes the handwriting template for a sheet on A4 or Letter (inventory, copies per character, sentences, formulas and lines that mix Chinese and English from the sheet, dry run of the layout).
- `scripts/extract_template.py`: reads a filled template from a scan, photo or tablet export and builds the glyph library automatically (the sentence and formula pages go to calibration), then runs the library check.
- `scripts/calibrate.py`: measures your habits (spacing, slant, wobble, script sizes, brackets, fractions, limits) from natural sentences and formulas with known content - the template's natural-writing pages or photos of your notes plus a transcription - into `style.json`, and adds natural glyph variants.
- `scripts/label_freeform.py`: builds a glyph library from free-form handwriting photos (segment, label, build).
- `scripts/libtool.py`: library tools: list, review sheets, disable/weight variants, mark a flagged variant ok, align variants with their kind and correct one by hand, import a font, add synthetic glyphs, merge, zip.
- `scripts/tex_to_markup.py` and `scripts/pdf_to_markup.py`: convert the cheat sheet to markup and config.
- `scripts/hwcs_sketch.py`: hand-drawn figures: draws a short `.sketch` description (axes, curves, hatching, arrows, nodes, labels) or traces a picture, in your pen with your labels (`references/figures.md`).
- `scripts/imagegen.py`: generates missing glyphs via the harness's image tool or the OpenAI/Gemini API, only if you ask for it or cannot write a supplement template.
- `scripts/han_fill.py` and `scripts/sdt_write.py`: the simplified Chinese characters you have not written, written in your style by the SDT model from 15 of your own (optional; the model is not included and is for academic use only; `references/chinese.md`).
- `scripts/qa.py`: checks: the library check (variants that may read as another character, bad cuts; once per library), coverage, text diff, the render check (overflow, lines touching, ink past the column edges, plus a few spot crops), full-proofread tiles, math/line zoom.
- `scripts/make_template.py`: draws template pages (used by `plan_template.py`); also regenerates the generic template or makes box pages for given characters.
- `scripts/selftest.py`: installation check (plans, fills, extracts and renders a small sample sheet).
- `scripts/hwcs_*.py`: the engine (layout, math typesetting, rendering), the edit record and element numbers (`hwcs_edit.py`), the before | after comparison (`hwcs_compare.py`), glyph alignment (`hwcs_align.py`), practice lines that mix Chinese and English (`hwcs_mixed.py`), the character set, library I/O and synthetic fallback glyphs.
- `references/`: markup and config syntax, editing a rendered sheet (`edits.md`), the QA checklist and pitfalls, running the stages by hand (and other ways to build a library), the image-generation guide, hand-drawn figures (`figures.md`).
- `assets/`: the generic handwriting template on A4 (`handwriting_template.pdf`) and US Letter (`handwriting_template_letter.pdf`), 5 pages each, for writing a library before there is a sheet; their natural-writing pages alone (`*_natural.pdf`); their layouts; and the label font (DejaVu Sans; licence included).
- `examples/math-stats/`: a complete 2-page A4 landscape cheat sheet (content, config, figures, and the two figures as `.sketch` descriptions).
- `examples/homework/`: one A4 portrait homework page in one column at a normal writing size.

PolyForm Noncommercial License 1.0.0 (personal and other noncommercial use): see [`LICENSE`](../LICENSE) at the root of the repository. The DejaVu Sans font has its own licence (`assets/DejaVuSans-LICENSE.txt`).
