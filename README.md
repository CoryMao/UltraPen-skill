<div align="center">

# UltraPen

**Turn typed documents into pages in your own handwriting.**

An [Agent Skill](https://agentskills.io) for Claude Code, Codex, the Claude app, ChatGPT, WorkBuddy and any
agent that can run Python. Cheat sheets, homework, notes: give it a LaTeX or PDF file, fill in one
template made for it, and get print-ready pages written in your hand.

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2.svg)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-2ea44f.svg)

English · [简体中文](README.zh-CN.md)

<img src="docs/images/hero.png" alt="The same cheat sheet typed (left) and handwritten by UltraPen (right)" width="100%">

<sub>Left: the typed sheet. Right: the same sheet written by UltraPen. The handwriting is the author's own,
from one filled template; with your template, every glyph is yours.</sub>

</div>

## 🤖 Let your agent set it up

Paste this into Claude Code, Codex, Cursor, Gemini CLI or any other coding agent:

```text
Install the UltraPen skill by following https://raw.githubusercontent.com/CoryMao/UltraPen-skill/main/AGENTS.md
then use it to turn my document (a cheat sheet, homework or notes) into pages in my own handwriting.
```

The agent installs the skill, runs a 20-second self-test, and asks you for your paper size (A4 or US
Letter) and your document. Everything else it explains as it goes.

## Why UltraPen

- ✍️ **Your handwriting, not a font.** Glyph shapes come from boxes you fill in; your habits between
  glyphs (spacing, slant, wobble, script sizes, fractions, brackets) are measured from lines you copy.
- 📄 **A template made for your document.** It asks only for the characters your document uses, plus
  about ten of its sentences and a few of its formulas. About 25 minutes the first time; a saved library
  means the next document asks only for what is new, usually a few minutes.
- ∑ **Real math.** LaTeX formulas are typeset by hand: fractions, sums with limits, roots, matrices,
  cases, accents, stretched brackets.
- 📐 **Fits itself.** A dense two-sided cheat sheet or a one-column homework page at your normal size: it
  finds the largest handwriting size that fits your pages and columns, keeps your figures and colours
  (or redraws the figures in your pen, labels in your handwriting), and writes a lossless 600-dpi PDF
  on A4 or US Letter.
- 🔍 **Checks its own work.** A library check flags glyphs that read as another character; a render check
  finds overflow, touching lines and ink past the column edge, and shows the riskiest spots.
- 🖱️ **Edit by talking or clicking.** "Make this formula blue", "start Statistics on page 2", or point and
  click in an offline editor page. Every change can be undone; the rest of the page stays as it was.
- 🔒 **Private.** Plain Python: no API key, no model download, nothing sent anywhere by the scripts. With an
  agent on your own computer (Claude Code, Codex, WorkBuddy), your handwriting never leaves it.

## How it works

<img src="docs/images/how-it-works.png" alt="Typed sheet, then a template made for it (boxes and lines to copy), then the handwritten sheet" width="100%">

1. **Send your typed document.** The `.tex` source is best (formulas convert exactly); a PDF works too.
2. **Fill in the template made for it.** On a tablet (GoodNotes, Notability, ...) or on paper (scan or
   photograph it). Boxes teach it your glyph shapes; copied lines teach it your habits.
3. **Get your pages.** PNG pages and a lossless PDF, checked automatically. Ask for changes in plain
   words or in the editor. Keep the library zip for next time.

More detail: [docs/how-it-works.md](docs/how-it-works.md).

### Not just cheat sheets

Anything you can typeset in LaTeX or export as a PDF: homework, problem sets, lab write-ups, study
notes, letters. A one-column page at your normal writing size works the same way as a dense
four-column cheat sheet; the layout comes from your original.

<img src="docs/images/homework.png" alt="A homework page with proofs, a matrix and a probability, handwritten by UltraPen" width="60%">

## Install

> [!TIP]
> The fastest way is the agent prompt above. These are the same steps by hand.

**Claude Code** (plugin, recommended)

```text
/plugin marketplace add CoryMao/UltraPen-skill
/plugin install ultrapen@ultrapen
```

**Codex**

```text
$skill-installer install https://github.com/CoryMao/UltraPen-skill/tree/main/ultrapen
```

**Any agent with a skills folder**

```bash
git clone --depth 1 https://github.com/CoryMao/UltraPen-skill.git
cp -r UltraPen-skill/ultrapen ~/.claude/skills/      # or the folder from the table below
python3 -m pip install -r UltraPen-skill/ultrapen/requirements.txt
python3 UltraPen-skill/ultrapen/scripts/selftest.py  # prints PASS
```

<details>
<summary><b>Where the skill goes in each app</b></summary>

| App | How |
|---|---|
| Claude Code | Plugin (above), or copy `ultrapen/` into `~/.claude/skills/` (all projects) or `<repo>/.claude/skills/` |
| Claude app (web, desktop) | Turn on code execution (Settings → Capabilities). Zip the `ultrapen/` folder, then **Customize → Skills → + → Create skill → Upload a skill** |
| Codex (CLI, IDE, app) | `$skill-installer` (above), or copy the folder into `~/.agents/skills/` or `<repo>/.agents/skills/`; invoke with `$ultrapen` or just describe the task |
| ChatGPT (Skills) | Business, Enterprise, Edu and Healthcare workspaces: **Plugins → Skills → Create → Upload from your computer**, the whole folder. On Plus/Pro, or if the scripts cannot run there, use Codex |
| WorkBuddy | Copy the folder into `~/.workbuddy/skills/` (all projects) or `<project>/.workbuddy/skills/`, restart WorkBuddy, and check that the skill is on under Skills |
| Cursor, Gemini CLI, OpenCode, Copilot, ... | `npx skills add CoryMao/UltraPen-skill`, or the app's own skills folder. Without skill support, add to `AGENTS.md`: *"For handwritten cheat sheets, homework or notes, read `/path/to/ultrapen/SKILL.md` and follow it."* |

Requirements: Python 3.9+ with `numpy`, `opencv-python-headless`, `pillow`, `pymupdf` (installed by the
command above). No GPU, no model downloads.

</details>

## Use it

Start a chat with your agent and attach your document:

```text
Turn my cheat sheet into my own handwriting. Paper: A4. Here is the .tex and its figures.
```

```text
Write my homework (hw3.tex) in my handwriting, US Letter, one column, blue ink. Here is my saved library.
```

The agent asks for anything missing (paper, the document, your saved `*_library.zip` if you have one,
colours, and whether the figures stay as they are or are drawn by hand in your pen), sends you the template, and takes it from there. Things you can say afterwards:

| You say | What happens |
|---|---|
| "Here is my filled template" (PDF or photos) | Cuts your glyphs, measures your habits, shows you one review image |
| "Make the variance formula blue" | Finds the element, changes only it, shows before and after |
| "Start Statistics on page 2" | Adds a page break, keeps the handwriting size |
| "The word 'gradient' looks off" | Redraws that word with other variants of your glyphs |
| "Draw the figures by hand" | Redraws each figure in your pen from a short description or a traced picture, labels in your handwriting |
| "Open the editor" | Sends an offline page: click elements, pick changes, paste back a short code |
| "Finalize it" | 600-dpi PNG pages, a lossless PDF and your library zip |

Every stage is also one command (`hwcs.py start / ingest / supplement / render / edit / editor / sketch`), listed
in [SKILL.md](ultrapen/SKILL.md).

## Examples

- **Cheat sheet:** 2 pages of math and statistics, A4 landscape, 4 columns, in
  [`examples/math-stats/`](ultrapen/examples/math-stats/). Rendered in the author's
  handwriting: [page 1](docs/images/example-page1.png) · [page 2](docs/images/example-page2.png) ·
  [close-up](docs/images/zoom.png).
- **Homework:** one A4 portrait page with a proof, a matrix and a probability, in
  [`examples/homework/`](ultrapen/examples/homework/). Rendered:
  [homework.png](docs/images/homework.png).

## FAQ

<details>
<summary><b>Do I have to write the whole document by hand?</b></summary>

No. You write one template made for your document (about 25 minutes the first time) and UltraPen
writes the rest. With your saved library, a new document usually needs only a few minutes of extra
boxes, or nothing at all.
</details>

<details>
<summary><b>Tablet or paper?</b></summary>

Both. On a tablet, import the template PDF into any note app and export PDF or PNG at 300 dpi or more.
On paper, print it at 100% on the paper it was made for, then scan it or photograph it flat with all
four corner squares in view.
</details>

<details>
<summary><b>Which line does each letter go to in the boxes?</b></summary>

Every character sits on the solid line. Small letters (a, c, e, m, n, o, ...) reach the dashed line.
Capitals, digits and tall letters (b, d, f, h, k, l, t) reach about the top dotted line. The tails of
g, j, p, q, y go below the solid line, toward the bottom dotted line. Each box page shows a small
example at the top. The lines are only guides: UltraPen keeps your own proportions, so write the way
you normally do.
</details>

<details>
<summary><b>Is my handwriting uploaded anywhere?</b></summary>

Not by UltraPen. The scripts run where your agent runs and send nothing anywhere. With an agent on
your own computer (Claude Code, Codex, WorkBuddy) everything stays there; in a cloud chat (Claude app,
ChatGPT) your files go to that service like any other upload. Your library zip, the editor page and
the renders contain pictures of your handwriting, so keep them private, like a signature. Image
generation for missing characters is off unless you ask for it.
</details>

<details>
<summary><b>What if I can't fill in a template?</b></summary>

A handwriting font or photos of your own notes plus a transcription also work. See
[references/by-hand.md](ultrapen/references/by-hand.md).
</details>

<details>
<summary><b>Which characters work?</b></summary>

Latin letters, digits, punctuation, Greek and math symbols, and Chinese. The template asks for whatever
characters your document uses.

Chinese text breaks between characters, keeps punctuation off the start of a line, and has its own spacing,
separate from English and formulas. A Chinese document uses hundreds of different characters, so you can
write only some of them. An open handwriting font fills in the rest, or the SDT model writes them in your
style (you download the model yourself, and its weights are for academic use only). See
[references/chinese.md](ultrapen/references/chinese.md).
</details>

<details>
<summary><b>Can I use it for exams or graded work?</b></summary>

Follow your course's and exam's rules. If something must be written by hand, write it by hand.
</details>

## For agents

- [`AGENTS.md`](AGENTS.md): how to install the skill in your harness, verify it, and start.
- [`ultrapen/SKILL.md`](ultrapen/SKILL.md): the workflow to follow.
- [`llms.txt`](llms.txt): an index of this repository for language models.

## Repository layout

```
ultrapen/                 the skill: SKILL.md, scripts/, references/, assets/, examples/
.claude-plugin/           Claude Code plugin marketplace entry
docs/                     how it works, README images
tests/                    development tests with a simulated writer
AGENTS.md, llms.txt       instructions and an index for AI agents
```

## Development

```bash
python3 -m pip install -r ultrapen/requirements.txt
python3 ultrapen/scripts/selftest.py   # ~20 s
python3 tests/test_sheet_first.py                    # ~1 min, add --paper Letter for US Letter
python3 tests/test_hwcs.py && python3 tests/test_editing.py && python3 tests/test_realism.py
python3 tests/test_align.py                         # ~30 s
python3 tests/test_pen.py                           # ~5 s
python3 tests/test_sketch.py                        # ~25 s
python3 tests/test_import.py                        # ~20 s
python3 tests/test_roots.py                         # ~2 s
python3 tests/test_dense.py                         # ~20 s: tables, frames, regions, Chinese line breaking
python3 tests/test_three_scripts.py                 # ~15 s: Chinese, English and formulas on one sheet
python3 tests/test_mixed_lines.py                   # ~30 s: practice lines that mix Chinese and English
python3 tests/test_han_fill.py                      # ~5 s: Chinese characters from SDT (a stand-in, no model)
```

The tests simulate a writer with font glyphs and planted habits, and check that the whole loop measures
the habits back. Bug reports and ideas are welcome as issues; pull requests are open to collaborators only.
Please never commit real handwriting samples or libraries.

## License

[PolyForm Noncommercial 1.0.0](LICENSE): free for personal use, study, research, hobby projects and
noncommercial organizations such as schools. Commercial use is not covered; ask the author on GitHub.
The bundled DejaVu Sans font has its own licence:
[DejaVuSans-LICENSE.txt](ultrapen/assets/DejaVuSans-LICENSE.txt).

The pictures in `docs/images/` show the author's real handwriting and are not covered by the code
licence: see [docs/images/LICENSE.md](docs/images/LICENSE.md).
