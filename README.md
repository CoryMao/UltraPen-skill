<div align="center">

# UltraPen

**Turn typed documents into pages in your own handwriting.**

An [Agent Skill](https://agentskills.io) for Claude Code, Codex, the Claude app, ChatGPT, WorkBuddy and any
agent that can run Python. It takes a LaTeX or PDF file such as a cheat sheet, homework or notes, and writes it
out for printing with the letters from a template you fill in.

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2.svg)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-2ea44f.svg)

English · [简体中文](README.zh-CN.md)

<img src="docs/images/hero.png" alt="The same cheat sheet typed (left) and handwritten by UltraPen (right)" width="100%">

<sub>The typed sheet is on the left. On the right is the same sheet in my handwriting, rendered by UltraPen
from one template I filled in.</sub>

</div>

## Set it up with your agent

Paste this into Claude Code, Codex, Cursor, Gemini CLI or another coding agent:

```text
Install the UltraPen skill by following https://raw.githubusercontent.com/CoryMao/UltraPen-skill/main/AGENTS.md
then use it to turn my document (a cheat sheet, homework or notes) into pages in my own handwriting.
```

The agent installs the skill, runs a 20-second self-test, and asks for your paper size (A4 or US Letter) and
your document. It explains the remaining steps as it goes.

## Features

- Letter shapes come from boxes you fill in. Your spacing, slant and wobble, and how you size scripts,
  fractions and brackets, are measured from lines you copy.
- LaTeX formulas are typeset in your handwriting, including fractions, sums with limits, roots, matrices,
  cases, accents and stretched brackets.
- It picks the largest writing size that fits your pages and columns.
- Figures and colors stay as they are in the original. You can also have the figures redrawn in your pen, with
  the labels in your handwriting.
- It flags glyphs in your library that read as another character. After each render it looks for overflow,
  touching lines and ink past the column edge, and shows you the riskiest spots.
- You can ask for changes in chat or click on them in an offline editor page. Every change can be undone, and
  the rest of the page stays as it was.

## How it works

<img src="docs/images/how-it-works.png" alt="Typed sheet, then a template made for it (boxes and lines to copy), then the handwritten sheet" width="100%">

1. **Send your typed document.** The `.tex` source is best because its formulas convert exactly, but a PDF
   works too.
2. **Fill in the template.** It is generated from your document, so it only asks for the characters you use,
   plus about ten of your sentences and a few of your formulas to copy. The first one takes about 25 minutes.
3. **Get your pages.** You get PNGs and a PDF, and can keep asking for changes. Save the library zip that comes
   with them, because the next document will only ask for characters that aren't in it. That usually takes a few
   minutes, and sometimes there is nothing to write.

[docs/how-it-works.md](docs/how-it-works.md) covers each stage in detail.

### Homework, notes and other documents

Anything you can typeset in LaTeX or export as a PDF works, including problem sets, lab write-ups and letters.
The layout comes from your original, so a one-column page at your normal writing size goes through the same steps
as a dense two-sided cheat sheet with four columns.

<img src="docs/images/homework.png" alt="A homework page with proofs, a matrix and a probability, handwritten by UltraPen" width="60%">

## Install

The prompt above does all of this for you. These are the steps if you want to install it by hand.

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

You need Python 3.9+. The `pip` command above installs `numpy`, `opencv-python-headless`, `pillow` and `pymupdf`.
UltraPen doesn't need a GPU, an API key or a model download.

</details>

## Use it

Start a chat with your agent and attach your document:

```text
Turn my cheat sheet into my own handwriting. Paper: A4. Here is the .tex and its figures.
```

```text
Write my homework (hw3.tex) in my handwriting, US Letter, one column, blue ink. Here is my saved library.
```

The agent asks for whatever is missing (paper, the document, colors, your saved `*_library.zip` if you have one,
and whether to keep the figures or redraw them by hand) and sends you the template. After that you can say things
like:

| You say | What happens |
|---|---|
| "Here is my filled template" (PDF or photos) | Cuts out your glyphs, measures your writing habits and shows you one image to review |
| "Make the variance formula blue" | Changes only that formula and shows you before and after |
| "Start Statistics on page 2" | Adds a page break and keeps the handwriting size |
| "The word 'gradient' looks off" | Redraws that word with other variants of your glyphs |
| "Draw the figures by hand" | Redraws each figure from a short description or by tracing the picture |
| "Open the editor" | Sends you a web page that works offline. You click elements, pick changes, and paste a short code back into the chat |
| "Finalize it" | Sends you 600-dpi PNG pages, a lossless PDF and your library zip |

Each stage is also a single command (`hwcs.py start / ingest / supplement / render / edit / editor / sketch`),
documented in [SKILL.md](ultrapen/SKILL.md).

## Examples

- [`examples/math-stats/`](ultrapen/examples/math-stats/) is a two-page math and statistics cheat sheet, A4
  landscape with 4 columns. In my handwriting: [page 1](docs/images/example-page1.png) ·
  [page 2](docs/images/example-page2.png) · [close-up](docs/images/zoom.png).
- [`examples/homework/`](ultrapen/examples/homework/) is the A4 portrait homework page shown above, with a proof,
  a matrix and a probability problem.

## FAQ

<details>
<summary><b>Should I fill in the template on a tablet or on paper?</b></summary>

Either works. On a tablet, import the template PDF into a note app such as GoodNotes or Notability, and export it
as PDF or PNG at 300 dpi or more. On paper, print it at 100% on the paper size it was made for, then scan it or
photograph it flat with all four corner squares in view.
</details>

<details>
<summary><b>Which line does each letter go to in the boxes?</b></summary>

Every character sits on the solid line. Small letters (a, c, e, m, n, o, ...) reach the dashed line, while
capitals, digits and tall letters (b, d, f, h, k, l, t) reach about the top dotted line. The tails of g, j, p, q
and y go below the solid line, toward the bottom dotted line. Each box page has a small example at the top.
UltraPen keeps your own proportions, so use the lines as a guide and write the way you normally do.
</details>

<details>
<summary><b>Is my handwriting uploaded anywhere?</b></summary>

UltraPen's scripts don't send anything over the network, unless you ask for image generation to fill in missing
characters. If your agent runs on your own computer (Claude Code, Codex, WorkBuddy), your files stay there. In a
cloud chat (Claude app, ChatGPT), they go to that service like any other upload. The library zip, the editor page
and the renders all contain pictures of your handwriting.
</details>

<details>
<summary><b>What if I can't fill in a template?</b></summary>

You can use a handwriting font, or photos of your own notes with a transcription. See
[references/by-hand.md](ultrapen/references/by-hand.md).
</details>

<details>
<summary><b>Which characters work?</b></summary>

Latin letters, digits, punctuation, Greek, math symbols and Chinese.

Chinese text breaks between characters, keeps punctuation off the start of a line, and is spaced separately from
English and formulas. A Chinese document uses hundreds of different characters, so you can write only some of them
and let an open handwriting font fill in the rest. The SDT model can also write them in your style, but you have to
download it yourself and its weights are for academic use only. See
[references/chinese.md](ultrapen/references/chinese.md).
</details>

## For agents

- [`AGENTS.md`](AGENTS.md): how to install the skill, check it and start.
- [`ultrapen/SKILL.md`](ultrapen/SKILL.md): the workflow to follow.
- [`llms.txt`](llms.txt): an index of this repository for language models.

## Repository layout

```
ultrapen/                 the skill: SKILL.md, scripts/, references/, assets/, examples/
.claude-plugin/           Claude Code plugin marketplace entry
docs/                     how it works, README images
tests/                    development tests
```

## Development

```bash
python3 -m pip install -r ultrapen/requirements.txt
python3 ultrapen/scripts/selftest.py
for t in tests/test_*.py; do python3 "$t" || break; done   # about 4 minutes
```

The tests use font glyphs to simulate a writer with known habits, and check that UltraPen measures those habits
back. Please open an issue for bugs and ideas, since only collaborators can open pull requests. Don't commit real
handwriting samples or libraries.

## License

UltraPen is under [PolyForm Noncommercial 1.0.0](LICENSE). It is free for personal use, study, research, hobby
projects and noncommercial organizations such as schools. Commercial use isn't covered, so ask me on GitHub.

The bundled DejaVu Sans font has [its own license](ultrapen/assets/DejaVuSans-LICENSE.txt). The pictures in
`docs/images/` show my real handwriting and have [separate terms](docs/images/LICENSE.md).
