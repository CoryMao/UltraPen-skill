# AGENTS.md

Instructions for AI agents. UltraPen is one Agent Skill, `ultrapen/`, that turns a typed
document (LaTeX or PDF: a cheat sheet, homework, notes) into pages in the user's own handwriting. Repository:
https://github.com/CoryMao/UltraPen-skill

Pick the section that matches your task:

- The user asked you to **install** UltraPen: [Install](#install), then [Use](#use).
- The user asked you to **make handwritten pages** (cheat sheet, homework, notes) and the skill is installed: [Use](#use).
- You are **changing this repository**: [Contribute](#contribute).

## Install

Goal: the folder `ultrapen/` (with `SKILL.md`, `scripts/`, `references/`, `assets/`) is in
your harness's skills folder, its Python requirements are installed, and the self-test prints `PASS`.

1. **Get the files** (skip if you are inside a clone of this repository):

   ```bash
   git clone --depth 1 https://github.com/CoryMao/UltraPen-skill.git /tmp/ultrapen
   ```

   No git? Download https://github.com/CoryMao/UltraPen-skill/archive/refs/heads/main.zip and unzip it to `/tmp/ultrapen` (the zip holds one folder, `UltraPen-skill-main/`; use its contents).

2. **Put the skill where your harness finds it.** Use the row for the harness you are running in. If
   the user named a project-only install, use the project folder instead of the home folder.

   | You are | Install |
   |---|---|
   | Claude Code | Preferred: ask the user to run `/plugin marketplace add CoryMao/UltraPen-skill` and `/plugin install ultrapen@ultrapen`, or run `claude plugin marketplace add CoryMao/UltraPen-skill && claude plugin install ultrapen@ultrapen` in the shell. Otherwise copy: `mkdir -p ~/.claude/skills && cp -r /tmp/ultrapen/ultrapen ~/.claude/skills/` |
   | Codex | `mkdir -p ~/.agents/skills && cp -r /tmp/ultrapen/ultrapen ~/.agents/skills/` (or use `$skill-installer` with `https://github.com/CoryMao/UltraPen-skill/tree/main/ultrapen`) |
   | WorkBuddy | `mkdir -p ~/.workbuddy/skills && cp -r /tmp/ultrapen/ultrapen ~/.workbuddy/skills/`; the user restarts WorkBuddy and checks that the skill is on under Skills |
   | Cursor, Gemini CLI, OpenCode, Copilot, other harnesses with Agent Skills | `npx skills add CoryMao/UltraPen-skill` (asks which agents), or copy the folder into that harness's skills folder |
   | Claude app or ChatGPT (cloud chat) | You cannot install it yourself. Zip `ultrapen/` and give it to the user with these steps. Claude app: turn on code execution in Settings → Capabilities, then Customize → Skills → + → Create skill → Upload a skill. ChatGPT (Business, Enterprise, Edu, Healthcare): Plugins → Skills → Create → Upload from your computer |
   | A harness without skills | Keep the folder anywhere and add one line to the project's `AGENTS.md`: `For handwritten cheat sheets, homework or notes, read /path/to/ultrapen/SKILL.md and follow it.` |

3. **Install the requirements and run the self-test** from the installed folder (`$SKILL` below):

   ```bash
   python3 -m pip install -r "$SKILL/requirements.txt"   # numpy, opencv-python-headless, pillow, pymupdf
   python3 "$SKILL/scripts/selftest.py"                   # about 20 s, must print PASS
   ```

   Python 3.9 or later. If `pip` refuses (externally managed environment), use a virtual environment:
   `python3 -m venv ~/.venvs/ultrapen && ~/.venvs/ultrapen/bin/pip install -r "$SKILL/requirements.txt"`,
   then run the scripts with `~/.venvs/ultrapen/bin/python`.

4. **Done when** the self-test prints `PASS`. Tell the user in one or two sentences that UltraPen is
   installed. A newly installed skill may only be listed in a new session; you can still continue now by
   reading `$SKILL/SKILL.md` and following it.

## Use

Read `ultrapen/SKILL.md` and follow it from step 0. In short:

- **Ask first, in one message, in the user's language:** paper (A4 or US Letter), the document (the
  `.tex` source with figures is best; a PDF works; SKILL.md calls it "the sheet" whatever it is), their saved `*_library.zip` if they have one,
  colours, and (when there are figures) whether they stay original or are drawn by hand. Wait for the answers.
- Every stage is one command: `python3 "$SKILL/scripts/hwcs.py" start | plan | ingest | supplement |
  render | elements | edit | editor | sketch | status`. Each prints a `NEXT:` line.
- Figures: pass the user's answer to `start` as `--figures original|hand`; for hand-drawn follow
  `ultrapen/references/figures.md`. Never paste an image model's picture as it is: it reads as AI.
- The user's handwriting (library zip, `editor.html`, renders) is personal data. Keep it local; do not
  upload it or send it to other services. Image generation for missing glyphs only when the user asks.

## Contribute

- Layout: the skill in `ultrapen/` (`scripts/hwcs_engine.py` is the typesetter,
  `scripts/hwcs.py` the command line), tests in `tests/`, design overview in `docs/how-it-works.md`.
- Before you finish, run:

  ```bash
  python3 ultrapen/scripts/selftest.py
  python3 tests/test_hwcs.py && python3 tests/test_editing.py && python3 tests/test_realism.py
  python3 tests/test_align.py && python3 tests/test_pen.py && python3 tests/test_sketch.py
  python3 tests/test_sheet_first.py          # about 1 minute
  python3 tests/test_import.py               # about 20 seconds
  python3 tests/test_roots.py                # about 2 seconds
  python3 tests/test_dense.py && python3 tests/test_three_scripts.py       # tables, regions, Chinese
  python3 tests/test_mixed_lines.py && python3 tests/test_han_fill.py      # about 35 seconds
  ```

- Never commit a user's handwriting: glyph libraries, filled templates, renders or `editor.html` made from
  a real person's writing. Tests use font glyphs only. The README pictures in `docs/images/` are the one
  exception: rendered in the author's handwriting with the author's consent (see `docs/images/LICENSE.md`); the author's glyph
  library is not in the repository and must never be added.
- Never commit SDT's weights or characters written with them (`ultrapen/references/chinese.md`).
- Keep `SKILL.md` the single source of the workflow; keep the README install table and this file in step
  with it.
