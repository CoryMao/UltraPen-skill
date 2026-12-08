# Editing a rendered sheet

Two ways to edit, one record. A sentence from the user ("make Bayes' rule blue") and a
click in the graphical editor both become the same JSON operations. Presentation edits live in
`hwcs/edits.json`; text edits rewrite `hwcs/content.md`. Every render is *content.md + config.json +
edits.json*, so edits survive a re-render, and each change can be undone.

## Element numbers

Every content block (heading, paragraph, bullet, numbered item, formula, figure) has a fixed number.
`hwcs/ids.json` keeps them: editing `content.md` by hand, or with the text ops below, keeps the
numbers of the other blocks; new blocks get new numbers, and numbers of deleted blocks are never
reused. An edit whose element no longer exists is reported (render and render check), never
applied to another block.

```bash
$H elements                              # every element: number, kind, page/column, position, text
$H elements --page 1 --col 3             # what is in that column
$H elements --find "Bayes"               # find the element the user means
$H elements --kind display --json        # formulas, as JSON
```

## Applying edits

```bash
$H edit '{"op": "color", "id": 12, "color": "#1f3b8f"}' '{"op": "size", "id": 12, "scale": 1.15}'
$H edit --list                           # the edits so far (numbered)
$H edit --drop 3                         # remove edit 3 of the list
$H edit --undo                           # undo the last `edit` call (content.md and edits.json)
$H edit --unlock                         # fit the handwriting size to the pages again
$H edit --lock                           # lock it at the last render's size
$H render --preview                      # then send hwcs/out/qa/compare.png
```

One `edit` call is one undo step, so give all the ops of one request in one call. Every op is
checked against the current sheet before anything changes; if one is wrong, nothing is applied.

**Size lock.** The first edit locks the handwriting size (`xh_mm` in `edits.json`) at the last
render's, so changing one place does not resize the whole sheet. If an edit then makes the content
overflow, the render check says so: undo it, shorten something, or `--unlock`.

**Randomness per element.** Every element, every word of a paragraph and every formula line draws
its own random variants and jitter, keyed by its number. Changing one place leaves every other
glyph as it was; elements after a block that grew or shrank move, but keep their look.

## Presentation ops (`edits.json`)

| op | fields | effect |
|---|---|---|
| `color` | `id` or `kind`, `color` | ink colour of one element, or of every element of a kind (`section`, `subsec`, `bhead`, `para`, `bullet`, `num`, `display`). `#rrggbb` or black, red, blue, green, purple, orange, gray, brown, magenta, teal, violet, darkblue, darkred. Inline `[[colour|text]]` keeps its colour |
| `size` | `id`, `scale` | handwriting size of the element relative to the sheet (0.3-3); its line height scales with it |
| `space` | `id`, `before`, `after` | extra space before / after, in x-heights (negative tightens) |
| `break` | `id`, `before`: `column` / `page` / `none` | start a new column or page before the element (`none` removes the break) |
| `figure` | `id`, `width` | figure width as a fraction of the column (0.05-1) |
| `reroll` | `id` [, `word` [, `nth`]] or `id`, `line` | draw the element anew; or only one word (`nth`: which occurrence, 1-based; default every occurrence); or one line of a formula (`line`, 1-based). Repeat to draw again |
| `variant` | `char`, `glyph` [, `id`] | use this library variant (its glyph id, see `libtool.py contact`) for a character, in one element or everywhere |
| `hand` | `set`: `{habit: value}` | global writing habits, same keys as `config.json` `"hand"` (e.g. `word_space`, `letter_space`, `slant`, `line_tilt`; all of them, with what they do: [habits.md](habits.md)) |

A new op of the same kind on the same target replaces the old one (`reroll` accumulates). `space`
and `hand` merge: `{"before": 2}` then `{"after": 1}` on one element keep both, and all `hand` ops
fold into one (later values win). A batch is checked op by op against the sheet as the ops before
it leave it (a `text` op can bring the word a later `reroll` names; nothing refers to a deleted
element); if any op fails, nothing is changed. `word` is a word as the sheet writes it: markup and
backslash escapes resolved (`a\*b` is the word `a*b`), an inline formula is one word.

## Content ops (rewrite `content.md`)

| op | fields | effect |
|---|---|---|
| `text` | `id`, `find`, `replace` [, `all`: true] | replace text inside the element's markup (first occurrence unless `all`) |
| `text` | `id`, `set` | the element's whole new text, without its marker (`== `, `* `...); formula lines start with `$$` |
| `insert` | `after`, `markup` | insert markup (one or more blocks, see markup.md) after element `after` (0 = at the top); the new elements get new numbers |
| `delete` | `id` | remove the element |
| `move` | `id`, `after` | move the element after element `after` (0 = to the top); it keeps its number |

## From a sentence to ops

1. Find the element(s): `$H elements --find ...`, `--page/--col`, or the number the user read off
   the editor. If the request could mean more than one element, or more than one op, **ask** with
   the candidates (number + first words) instead of guessing.
2. Say which ops and numbers you understood, in one line, then apply them in one `edit` call.
3. `$H render --preview`, look at `hwcs/out/qa/compare.png` (before | after of up to 4 changed
   elements), and send it with that line. Mention anything the render check reports.

| The user says | Ops |
|---|---|
| "Make Bayes' rule blue" | `elements --find Bayes` -> `{"op": "color", "id": 41, "color": "blue"}` |
| "All subsection titles in dark red" | `{"op": "color", "kind": "subsec", "color": "darkred"}` |
| "The Statistics section should start on page 2" | `{"op": "break", "id": 57, "before": "page"}` |
| "Shrink the normal curve picture a bit" | `{"op": "figure", "id": 33, "width": 0.6}` (it was 0.8: see `[fig ...]` in `elements`) |
| "The word 'variance' in #18 looks wrong" | `{"op": "reroll", "id": 18, "word": "variance"}` |
| "Use my other 'g' everywhere" | `libtool.py contact LIB --chars g` -> `{"op": "variant", "char": "g", "glyph": "c0412"}` |
| "A bit more space before #25" | `{"op": "space", "id": 25, "before": 0.8}` |
| "Typo in #12: 'recieve'" | `{"op": "text", "id": 12, "find": "recieve", "replace": "receive"}` |
| "Put the MRV paragraph after the backtracking one" | `{"op": "move", "id": 40, "after": 38}` |
| "Write a bit tighter overall" | `{"op": "hand", "set": {"word_space": 0.5}}`, and `--unlock` if they want the size refitted |
| "Make it bigger" (which part?) | ask: the whole sheet (unlock and fit fewer pages) or one element? |

## The graphical editor

`$H editor` writes `hwcs/out/editor.html`, one self-contained page (page images, element numbers,
the existing edits, the current habits and small pictures of the glyph variants; nothing is loaded
from the network). In it the user hovers to see numbers, clicks an element (Shift-click for several)
and chooses changes; colours are previewed approximately on the page. The changes become a code:

```
HWCS1:<base64url of the deflated JSON {"v": 1, "base": ..., "ops": [...], "remove": [...], "size": "lock"|"unlock"}>
```

`$H edit --import CODE_OR_FILE` applies it as one undo step (`remove` drops existing edits; `size`
locks or unlocks the handwriting size). It also reads `HWCS0:` (not compressed), plain JSON and a
file holding either. The text box of an element sends `{"op": "text", "id": N, "set": "..."}`: the
whole new text of the element, without its marker (formula lines keep their `$$`).

`$H editor --serve [--port 8765] [--open]` is the live mode, for an agent on the user's own
computer: a server on 127.0.0.1 only that applies the page's changes like `edit --import` (same
checks, same undo history) and keeps the sheet in memory, so a change to one element shows in
about half a second and a habit change in one or two; the habit sliders preview one element while
dragging. `out/` (pages, `sheet.pdf`, `report.json`) is updated after each change, at 200 dpi: run
`$H render` for the final pages when the user is done (the server says so when it stops). No
`compare.png` (the user sees the page). A change the sheet cannot be drawn with is taken back (undo)
and the page says why. Requests must carry the page's token.

## Files

- `hwcs/edits.json`: `{"xh_mm": 1.076, "lock": true, "edits": [...]}`
- `hwcs/ids.json`: `{"next": N, "blocks": [[id, kind, text], ...]}` (managed by the scripts)
- `hwcs/history/N/`: copies of `content.md`, `edits.json` and `ids.json` from before each change
- `hwcs/out/prev/`: the previous render; `hwcs/out/qa/compare.png`: before | after after an edit
- `hwcs/out/editor.html`: the graphical editor page
- `report.json` -> `elements`: number, kind, text and places (page, column, mm box) of every element
