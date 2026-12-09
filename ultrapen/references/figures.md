# Figures: pasted, or drawn by hand

Whether figures stay original or are drawn by hand is the user's choice: ask at intake (SKILL.md step 0, item 5),
before the template, because hand-drawn labels add characters to it. Original (the default) pastes a figure
unchanged (`[fig f.png 0.8]`): the user's own plots and diagrams. When the user wants the figures in their own
hand, or there is no figure file (a TikZ picture, a figure only described in the sheet, a picture an image model
made), draw it by hand: the engine redraws it with the writer's pen. Every line gets their stroke width and the
same slow slide as their fraction bars and rules, long lines bow a little, circles do not close exactly,
arrowheads are one quick V, shading becomes hatching, and every label is written with their own glyphs at the size
of the text.

**Never paste an image model's picture as it is.** Smooth, perfectly even lines, gradients, soft shading and its
own lettering (a font, or a generic "handwriting") are what make a figure read as AI. Asking the model for a
"hand-drawn", "sketch" or "pencil" style does not help: it then imitates a generic sketch look that is still not
the writer's pen. Use the picture only for its geometry (route 2 or 3 below).

## Three ways, best first

1. **Describe it: a `.sketch` file** (`figures/NAME.sketch`, then `[fig NAME.sketch 0.8]` in `content.md`).
   For plots, axes, curves, distributions, shaded areas, arrows, boxes and flow charts, trees and graphs (nodes
   and edges), simple geometry: most cheat-sheet figures. Read the original figure (or its TikZ source) and write
   the lines below. The best result: nothing in it was drawn by a machine.
2. **Trace a picture: `[fig f.png 0.8 hand]`**, for a picture too detailed to describe (a circuit, an apparatus,
   an anatomy or map drawing). Its lines are redrawn in the writer's pen with a freehand bend; grey and colour
   fills become hatching; gradients, paper tone and photo shading are dropped. Its lettering would be traced as
   printed letters in their pen: leave it out (`notext`) and write the labels again. `hwcs.py sketch f.png` does
   both: it writes `figures/f.sketch` with `image "f.png" notext` and where each label was.
3. **An image model** (nano banana / Gemini image, gpt-image, ...) only when there is no figure to start from and
   it is too complex to describe. Ask for plain line art with no lettering (prompt below), then route 2.

## Commands

```bash
$H sketch figures/NAME.sketch      # draw it alone at the sheet's size: out/sketch/NAME.png and NAME_grid.png
$H sketch picture.png              # start figures/picture.sketch from a picture (traced, lettering left out)
```

View both images and compare with the original: every curve, arrow and label there, labels clear of the lines,
nothing past the column (the `_grid` image shows the column in orange and the sketch's coordinates in blue).
Edit, run again, then put `[fig NAME.sketch 0.8]` in `content.md` and render. The render check lists a sketch's
problems (unknown command, missing file, nothing to draw) as PROBLEM lines. The characters of the labels are
part of the sheet: the template asks for them like any other.

`start` turns every `tikzpicture` of a `.tex` into `[fig tikzN.sketch 0.8]` with its TikZ source in the file as
comments: translate it into sketch lines (TikZ `(x,y)` coordinates map one to one onto `view`).

## The sketch language

One command per line; `#` starts a comment. Numbers may be small expressions (`2*pi`, `sqrt(2)/2`). Labels are
in double quotes and use the sheet's inline markup: words and `$math$`, e.g. `"$\mu+3\sigma$"`, `"95%"`.

| Command | Draws |
|---|---|
| `view X0 X1 Y0 Y1` | the data range of the drawing area (default `0 1 0 1`) |
| `aspect A` | height / width of the drawing area (default: the view's own ratio when between 0.2 and 1.5, else 0.6; a picture's own) |
| `labels S` | label size, in units of the text size (default 0.9) |
| `color C` | colour of what follows (`red`, `#1f4fd1`, a palette name; `ink` = back to the text colour) |
| `line x y x y ...` | a polyline; corners stay where they are, each straight run is drawn freehand |
| `arrow x y x y ...` | the same with an arrowhead at the end (`<->` both ends, `<-` the start) |
| `curve x y x y ...` | a smooth curve through the points |
| `plot EXPR [from A to B]` | y = f(x), e.g. `plot exp(-x^2/2)`; functions: `exp sqrt log ln sin cos tan abs min max erf`, `pdf(x, mu, s)` (normal density), `cdf(x, mu, s)`, `sigmoid relu`; split where undefined or out of the view |
| `param "X(t)" "Y(t)" from A to B` | a parametric curve in t |
| `circle x y r` | a circle (r in x units, round on paper) |
| `ellipse x y rx ry [rot=DEG]` | an ellipse in data units |
| `rect x0 y0 x1 y1` | a box, four strokes with crossing corners |
| `dot x y [x y ...] [open] [size=S]` | dots (filled, or `open` circles); `cross x y ...` small crosses |
| `hatch EXPR [EXPR2] from A to B` | hatching under a curve down to y = 0 (or between two curves); `hatch poly x y ...`, `hatch rect x0 y0 x1 y1`, `hatch circle x y r`; `light`, `medium` (default), `dark` (crossed), `angle=D`, `spacing=S` |
| `xaxis [Y] [->] ["label"]`, `yaxis [X] [->] ["label"]`, `axes [X Y] [->] ["x" "y"]` | axes across the view (at 0 when inside it), the label at the arrow end |
| `xticks x "label" x "label" ...`, `yticks ...` | ticks on the last axis, with labels (a tick without a label: just its number) |
| `text x y "label" [pos]` | a label; `pos`: `above below left right above-left ...` or `n s e w ne nw se sw`, default centred on the point |
| `node NAME x y "label" [circle\|box\|round\|plain]` | a label with a frame around it (default circle) |
| `edge A B [->\|<-\|<->\|--] ["label"] [bend=DEG] [loop=DEG]` | a line between two nodes, stopping at their frames; `bend` curves it, `edge A A loop=90` is a loop above A |
| `image "f.png" [x0 y0 x1 y1] [notext] [crop=..] [trim=0]` | a picture traced in the writer's pen, in that rectangle (default: the view, which then takes the picture's aspect) |
| `erase x0 y0 x1 y1` | leave out the traced lines inside this rectangle (a letter the tracer kept) |

Options on any drawing line: `dashed`, `dotted`, `heavy` (gone over twice, for the main curve), `color=C`;
on labels `size=S`. A line out of order is reported with its line number and skipped; the rest is drawn.

**Examples**: `examples/math-stats/figures/normal_68_95.sketch` (a density with shaded bands, arrows, ticks) and
`gradient_descent.sketch` (contours, a path with dots, labels). A small tree:

```
view 0 4 0 2.4
node r 2 2 "$x_1 < 3$" box
node a 1 0.6 "yes" round
node b 3 0.6 "no" round
edge r a "T"
edge r b "F"
```

## Prompt for an image model (route 3)

Give it the original figure as the reference image if there is one, and ask for line art without lettering:

> Redraw this figure as plain line art: thin black lines of one even width on a pure white background. No text,
> no letters, no numbers, no labels, no title, no legend. No shading, no gradients, no colour, no fills, no
> shadows, no 3D, no texture, no paper, no border or frame. Keep every curve, line, arrow and shape in the same
> place and proportions as the original. Simple and clean, like a careful copy with a pen.

Without an original: "A simple line diagram of ..., thin black lines on pure white, no text or labels, no
shading or colour, no border". Check the picture (no lettering, nothing missing, nothing invented), save it in
`hwcs/figures/`, then `$H sketch picture.png` and write the labels in the `.sketch` it makes. Regenerate when it
has lettering, a frame, shading or a coloured background, or when a shape is wrong.

## Limits

- The tracer reads dark lines on a light background. Light coloured lines (yellow, pale grey) are dropped;
  touching or overlapping thick lines may merge into a filled shape.
- `notext` finds lettering standing in rows of two or more letters. A lone letter may be a marker, so it is kept
  and listed in the starter as an `erase` line to uncomment; a letter that touches a line stays part of it (erase
  it with a rectangle, or redraw that part with `line`/`curve`).
- Labels are written horizontally (a rotated axis label is written level).
