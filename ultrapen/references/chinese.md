# Chinese characters written by SDT

A Chinese sheet uses 500-800 different characters, too many to ask for. The writer writes the most
frequent ones and those the model does not know; SDT (CVPR 2023, github.com/dailenson/SDT) writes the
other simplified ones in their style, from 15 of their own characters.

SDT is optional and not part of UltraPen: the user downloads it from its authors. **Their weights are for
academic use only** (trained on CASIA-OLHWDB); tell the user so before setting it up. Do not put the weights,
or characters written with them, into anything published or sold, and do not commit them.
Without SDT, use an open handwriting font as stand-in (SKILL.md step 3).

## Setup

A folder with `sdt/` (the authors' repository), `weights/*.pth` (their checkpoint, 273 MB) and
`data/Chinese_content.pkl` (from their data zip); the links are in that repository's README. Python with `torch` and `torchvision`: `.venv/` in that
folder if there is one, else the Python running the skill. No GPU needed: about 0.1 s a character on an
Apple M1 (`--device mps`), 0.2 s on its CPU, about 2 GB of memory.

## Use

`hwcs.py --sdt DIR start ...` (or `--sdt DIR` before any later command; it is remembered). Then:

1. `plan` asks for the 60 most frequent Chinese characters of the sheet (`--effort quick` 20, `thorough`
   120; at least 15 are needed) and for every character outside SDT's table.
2. `ingest` adds them and lets SDT write what is still missing (`hwcs.py han [--device mps]` does this
   step alone). Characters used more than once get two versions.
3. **View `hwcs/han/review*.png`, every page.** Printed character in grey, SDT's below it. Look for a wrong
   part or a missing stroke, not for beauty: SDT's mistakes look like other real characters, and no
   automatic check finds them. The rare characters come first, in orange.
   `libtool.py disable hwcs/lib ID ...` for each wrong one.
4. `hwcs.py han` again lists `BY HAND`: the disabled ones and those outside the table.
   `hwcs.py supplement --chars "..."` makes their boxes.

Characters written one to a box come out larger or smaller, higher or lower than anybody writes them in a
line, so the layout brings each one to the size and height it has in print, at the writer's own scale
(`"cjk"` in `config.json`, [markup.md](markup.md): `even`, `gap`, `grid`). English words and formulas between
them have their own layout, calmer than on an English sheet (`"mixed"`, same page): measured, once the writer
has copied the template's lines that mix Chinese and English; until then set by default limits. If a line looks ragged, do
not rewrite characters; look there first. If a character lacks a part, compare it with the scan: a stroke may
have been lost on the way in.

**A dense sheet:** `"leading": 2.45`, narrow margins and gutter, no header. Chinese characters have no
ascenders and descenders, so their lines can stand closer than English ones, and the room saved makes the
writing about 7% larger. Leave `cjk.gap` alone: closer than that, neighbours touch. One A4 side holds about
10,000 characters of text and formulas at 1.9 mm character height, 20,000 at 1.3 mm.

What the writer writes always wins: once their own copy of a Chinese character is in the library, SDT's
is no longer drawn. `qa.py check` lists the characters on the sheet that SDT wrote.

## What it can and cannot write

Counted by eye, one writer, 15 references:

| Characters | Wrong |
|---|---|
| Simplified, common (GB 2312 level 1) | 0 of 40 |
| Simplified, rare (level 2) | 4 of 40 |
| Traditional | 18 of 38 |
| Rare ones outside GB 2312 | 6 of 12 |
| Digits, letters, Greek, symbols | 44 of 49 |

So the script never asks SDT for anything outside the 6,763 characters of GB 2312. It also does not learn
the writer's own abbreviations of a character: write those by hand.
