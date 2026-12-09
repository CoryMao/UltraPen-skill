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
Edit, run again, then put `[fig NAME.sketch 0.8]` in `content.md` and render. A label that touches a line steps a
little further out by itself; one that still touches is listed as a PROBLEM: move it, give it room or pick its
side. The render check lists a sketch's problems (unknown command or colour, missing file, nothing to draw) as
PROBLEM lines. The characters of the labels are
part of the sheet: the template asks for them like any other.

`start` turns every `tikzpicture` of a `.tex` into `[fig tikzN.sketch 0.8]` with its TikZ source in the file as
comments: translate it into sketch lines (TikZ `(x,y)` coordinates map one to one onto `view`).

**Room for labels.** Labels are written at the text's size (`labels 0.9`), whatever the figure's width: a cheat
sheet column is only about 50 x-heights wide, so a figure with many labels needs `labels 0.7`, fewer words (two
lines with `\\`), or a wider `[fig ...]`. Leave `aspect` out for geometry (angles, right angles, circles through
points): then x and y have the same unit and nothing is squeezed.

**A photo of a drawing** (a whiteboard, a page of notes, a sketch on squared paper): describe it (route 1). Look at
the photo and write its boxes, arrows and labels as nodes, edges and text; that is quicker and cleaner than
tracing, and every label comes out in the writer's hand. Trace (route 2) only a clean scan or a flat photo of
plain line work; the tracer keeps to the page in a photo (not the desk, the spiral or the page's own edge), but
heavy shadows, glare or squared paper photographed at an angle still break lines up or add stray ones.

## The sketch language

One command per line; `#` starts a comment. Numbers may be small expressions (`2*pi`, `sqrt(2)/2`). Labels are
in double quotes and use the sheet's inline markup: words and `$math$`, e.g. `"$\mu+3\sigma$"`, `"95%"`.

| Command | Draws |
|---|---|
| `view X0 X1 Y0 Y1` | the data range of the drawing area (default `0 1 0 1`) |
| `aspect A` | height / width of the drawing area (default: the view's own ratio when between 0.2 and 1.5, else 0.6; a picture's own) |
| `labels S` | label size, in units of the text size (default 0.9) |
| `color C` | colour of what follows (`red`, `blue`, `green`, `orange`, `purple`, `gray`, `brown`, `teal`, `#1f4fd1`, a palette name; `ink` = back to the text colour); fills also take the highlighter colours `yellow`, `pink`, `lightblue`, `lightgreen`, `lavender`, `peach` |
| `line x y x y ...` | a polyline; corners stay where they are, each straight run is drawn freehand |
| `arrow x y x y ...` | the same with an arrowhead at the end (`<->` both ends, `<-` the start) |
| `curve x y x y ...` | a smooth curve through the points |
| `plot EXPR [from A to B]` | y = f(x), e.g. `plot exp(-x^2/2)`; functions: `exp sqrt log ln sin cos tan abs min max erf`, `pdf(x, mu, s)` (normal density), `cdf(x, mu, s)`, `sigmoid relu`; split where undefined or out of the view |
| `param "X(t)" "Y(t)" from A to B` | a parametric curve in t |
| `circle x y r` | a circle (r in x units, round on paper) |
| `ellipse x y rx ry [rot=DEG]` | an ellipse in data units |
| `rect x0 y0 x1 y1` | a box, four strokes with crossing corners |
| `arc x y r FROM TO ["label"]` | an arc of a circle (r in x units) from angle FROM to TO in degrees, counter-clockwise; the label outside its middle (an angle's θ) |
| `brace x0 y0 x1 y1 ["label"] [mirror]` | a curly brace from the first point to the second, its tip to the left of that way (`mirror`: to the right), the label beyond the tip |
| `grid x0 y0 x1 y1 NX NY` | a grid of NX columns and NY rows (cells, a table, squared axes) |
| `matrix x0 y0 x1 y1 "row" "row" ...` | a grid with an entry in each cell, rows from the top; entries apart by spaces (`"0 1 $x_2$"`) or by `\|` when they have spaces; `.` leaves a cell empty; `nogrid`: entries only |
| `dot x y [x y ...] [open] [size=S]` | dots (filled, or `open` circles); `cross x y ...` small crosses |
| `hatch EXPR [EXPR2] from A to B` | hatching under a curve down to y = 0 (or between two curves); `hatch poly x y ...`, `hatch rect x0 y0 x1 y1`, `hatch circle x y r`, `hatch ellipse x y rx ry`; two regions joined by `and` (where both are: `hatch circle 0 0 1 and circle 1 0 1`) or `minus`; `light`, `medium` (default), `dark` (crossed), `angle=D`, `spacing=S`; `wash`: coloured in with a highlighter instead (`hatch rect 0 0 1 1 wash color=yellow`) |
| `xaxis [Y] [->] ["label"]`, `yaxis [X] [->] ["label"]`, `axes [X Y] [->] ["x" "y"]` | axes across the view (at 0 when inside it), the label at the arrow end |
| `xticks x "label" x "label" ...`, `yticks ...` | ticks on the last axis, with labels (a tick without a label: just its number) |
| `text x y "label" [pos]` | a label; `pos`: `above below left right above-left ...` or `n s e w ne nw se sw`, default centred on the point; `\\` breaks it into centred lines (`"Print order\\out"`) |
| `node NAME x y "label" [circle\|box\|round\|ellipse\|diamond\|plain] [w=W] [h=H] [fill=C] [shaded]` | a label with a frame around it (default circle), at least W wide and H high in data units (boxes of one size, stacked); `fill=yellow` colours it in with a highlighter, `shaded` hatches it |
| `edge A B [->\|<-\|<->] ["label"] [bend=DEG] [loop=DEG] [pos=..]` | a line between two nodes, stopping at their frames, an arrowhead only when asked; `bend` curves it, `edge A A -> loop=90` is a loop above A; the label beside its middle (`pos` to choose the side) |
| `image "f.png" [x0 y0 x1 y1] [notext] [crop=..] [trim=0]` | a picture traced in the writer's pen, in that rectangle (default: the view, which then takes the picture's aspect) |
| `erase x0 y0 x1 y1` | leave out the traced lines inside this rectangle (a letter the tracer kept) |

Options on any drawing line: `dashed`, `dotted`, `heavy` (gone over twice, for the main curve), `color=C`; on labels
`size=S`. Dashes come out as a hand makes them: each one its own stroke, about a letter long with half that between,
no two alike and the rhythm drifting along the line. A dashed line also wanders and bows more than a solid one (the
pen lifts at every dash and loses its course a little), and each dash is a quick, nearly straight flick, so a dashed
curve or circle comes out lumpier and less round than a solid one. Round a corner each side gets its own dashes, the
two meeting at the corner, as a hand draws them. The first starts on the line's start and the last ends on its end
(an arrowhead meets ink), and a dashed circle stops a gap short of where it began. A traced picture's dashed lines
get the same unevenness.

A line out of order is reported with its line number and skipped; the rest is drawn.

**Examples**: `examples/math-stats/figures/normal_68_95.sketch` (a density with shaded bands, arrows, ticks) and
`gradient_descent.sketch` (contours, a path with dots, labels). A small tree, a flow chart and a convolution:

```
view 0 4 0 2.4
node r 2 2 "$x_1 < 3$" box
node a 1 0.6 "yes" round
node b 3 0.6 "no" round
edge r a "T"
edge r b "F"
```

```
view 0 8 0 5
node s 2.5 4.6 "start" round
node d 2.5 3.1 "$x>0$?" diamond
node b 2.5 1.4 "$y=\log x$" box
node c 6 3.1 "$x\gets -x$" box
edge s d ->
edge d b -> "yes" pos=right
edge d c -> "no" pos=above
edge c s -> bend=-35
```

```
view 0 11.6 -1 4
hatch rect 0 2 2 4 light color=red
matrix 0 0 4 4 "0 1 1 0" "0 0 1 1" "1 0 0 1" "1 1 0 0"
rect 0 2 2 4 heavy color=red
text 4.8 2 "$*$"
matrix 5.6 1 7.6 3 "1 0" "0 1"
text 8.4 2 "$=$"
matrix 9.1 0.5 11.6 3.5 "0 2 1" "1 0 2" "1 1 0"
brace 0 -0.1 4 -0.1 "$I$" mirror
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
- No loops or variables: a figure with many repeated parts (a large network, a vector field) is written out line by
  line; generate those lines with a few lines of Python if there are many.
