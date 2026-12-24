#!/usr/bin/env python3
"""Hand-drawn figures, drawn by the engine with the writer's own pen (references/figures.md).

A figure is either a short description, a `.sketch` file (axes, curves, lines, arrows, boxes, nodes and edges,
hatching, labels), or a picture traced into strokes (`[fig f.png 0.8 hand]`, or `image` in a sketch).  Every line
is drawn with the writer's pen width and slides off its course like their fraction bars and rules do; long lines
bow a little, circles do not close exactly, arrowheads are one quick V, shading is hatching, and the labels are
written with the writer's own glyphs at the size of the text.  So the figure looks drawn by the same pen on the
same page, not like a pasted picture.  An image model's picture keeps only its geometry: its smooth uniform lines,
gradients and lettering are what give it away, and they are all replaced.

  shape(block, color, scale, key)  -> a Shape (labels shaped, picture traced: no column width needed)
  build(shape, width)              -> E.Box of the figure, at most `width` x-heights wide (strokes + glyphs)
"""
import hashlib, math, os, re
import numpy as np
import cv2

import hwcs_engine as E


class SketchError(ValueError):
    pass


SKETCH_EXT = ('.sketch', '.sk')


def is_sketch(b):
    """a [fig ...] block drawn by hand: a .sketch file, or a picture with the hand option"""
    return b[0] == 'fig' and (b[1].lower().endswith(SKETCH_EXT) or bool((b[3] or {}).get('hand')))


# --------------------------------------------------------------------------- parsing
TOK = re.compile(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|(\S+)')
HEX = re.compile(r'^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$')
FLAGS = {'->', '<-', '<->', '--', 'dashed', 'dotted', 'heavy', 'smooth', 'closed', 'open', 'light', 'medium',
         'dark', 'cross', 'circle', 'box', 'plain', 'round', 'notrim', 'filled', 'notext', 'ellipse', 'diamond',
         'shaded', 'mirror', 'nogrid', 'wash'}
NODE_KINDS = ('circle', 'box', 'round', 'plain', 'ellipse', 'diamond')
POS = {'c': (0, 0), 'center': (0, 0), 'centre': (0, 0), 'on': (0, 0),
       'n': (0, 1), 'above': (0, 1), 's': (0, -1), 'below': (0, -1), 'e': (1, 0), 'right': (1, 0),
       'w': (-1, 0), 'left': (-1, 0), 'ne': (1, 1), 'above-right': (1, 1), 'nw': (-1, 1), 'above-left': (-1, 1),
       'se': (1, -1), 'below-right': (1, -1), 'sw': (-1, -1), 'below-left': (-1, -1)}
FUNCS = {k: getattr(math, k) for k in ('exp', 'sqrt', 'log', 'log10', 'log2', 'sin', 'cos', 'tan', 'asin', 'acos',
                                        'atan', 'atan2', 'sinh', 'cosh', 'tanh', 'floor', 'ceil', 'erf', 'gamma',
                                        'pi', 'e', 'hypot')}
FUNCS.update({'ln': math.log, 'abs': abs, 'min': min, 'max': max, 'sign': lambda v: (v > 0) - (v < 0),
              'pdf': lambda v, m=0.0, s=1.0: math.exp(-0.5 * ((v - m) / s) ** 2) / (s * math.sqrt(2 * math.pi)),
              'cdf': lambda v, m=0.0, s=1.0: 0.5 * (1 + math.erf((v - m) / (s * math.sqrt(2)))),
              'sigmoid': lambda v: 1 / (1 + math.exp(-v)), 'relu': lambda v: max(0.0, v)})


class Tok:
    __slots__ = ('s', 'q')

    def __init__(self, s, q):
        self.s, self.q = s, q          # q: a quoted string (a label), not a number, flag or option

    def __repr__(self):
        return repr(self.s) if self.q else self.s


class Cmd:
    def __init__(self, name, toks, line, src):
        self.name, self.toks, self.line, self.src = name, toks, line, src

    def where(self):
        return f'{self.src} line {self.line}'


def tokens(line):
    out = []
    for m in TOK.finditer(line):
        if m.group(1) is not None:
            out.append(Tok(m.group(1).replace('\\"', '"'), True))
        elif m.group(2) is not None:
            out.append(Tok(m.group(2), True))
        else:
            t = m.group(3)
            if t.startswith('#') and not HEX.match(t) and not (out and out[-1].s == 'color'):
                break                                  # a comment
            out.append(Tok(t, False))
    return out


def parse(text, src='sketch'):
    cmds = []
    for n, line in enumerate(text.splitlines(), 1):
        t = tokens(line)
        if not t:
            continue
        if t[0].q:
            raise SketchError(f'{src} line {n}: a line starts with a command, not with "{t[0].s}"')
        cmds.append(Cmd(t[0].s.lower(), t[1:], n, src))
    return cmds


def num(s):
    """a number, or a small expression of numbers (2*pi, sqrt(2)/2, -3)"""
    try:
        return float(s)
    except ValueError:
        pass
    try:
        v = eval(s.replace('^', '**'), {'__builtins__': {}}, FUNCS)      # names: math functions only
        return float(v)
    except Exception:
        raise SketchError(f'"{s}" is not a number')


def isnum(s):
    try:
        num(s)
        return True
    except SketchError:
        return False


def fn(expr, var='x'):
    """y = f(x) from an expression (x^2, exp(-x^2/2)/sqrt(2*pi), pdf(x, 0, 1), ...)"""
    code = compile(expr.replace('^', '**'), expr, 'eval')
    for name in code.co_names:
        if name not in FUNCS and name != var:
            raise SketchError(f'unknown name "{name}" in "{expr}" (use {var} and math functions)')

    def f(v):
        try:
            return float(eval(code, {'__builtins__': {}}, dict(FUNCS, **{var: v})))
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            return float('nan')
    return f


class Args:
    """a command's tokens: numbers, labels, flags (->, dashed, ...), options (key=value), and the rest"""

    def __init__(self, cmd, names=0):
        """names: the first so many bare tokens are names (node and edge names), whatever they look like"""
        self.cmd = cmd
        self.nums, self.strs, self.flags, self.kv, self.words = [], [], set(), {}, []
        for t in cmd.toks:
            if not t.q and len(self.words) < names:
                self.words.append(t.s)
            elif t.q:
                self.strs.append(t.s)
            elif '=' in t.s and not t.s.startswith('='):
                k, v = t.s.split('=', 1)
                self.kv[k.lower()] = v.strip('"\'')
            elif t.s.lower() in FLAGS or t.s.lower() in POS:
                self.flags.add(t.s.lower())
            elif isnum(t.s):
                self.nums.append(num(t.s))
            else:
                self.words.append(t.s)

    def pos(self, default=(0, 0)):
        p = self.kv.get('pos')
        if p:
            if p.lower() not in POS:
                raise SketchError(f'{self.cmd.where()}: unknown position "{p}"')
            return POS[p.lower()]
        for f in self.flags:
            if f in POS:
                return POS[f]
        return default


# --------------------------------------------------------------------------- shape (no column width yet)
class Shape:
    """a figure ready to be built at any width: drawing operations in data coordinates, labels already written
    (glyph boxes), the traced picture"""

    def __init__(self):
        self.view = None          # (x0, x1, y0, y1)
        self.aspect = None
        self.ops = []
        self.seed = 0
        self.file = ''
        self.names = {}           # id(label box) -> its text, for the report


def split_lines(text):
    """a label's lines: apart at \\\\ outside $...$"""
    out, cur, inm, i = [], '', False, 0
    while i < len(text):
        if text[i] == '$' and (i == 0 or text[i - 1] != '\\'):
            inm = not inm
        if not inm and text.startswith('\\\\', i):
            out.append(cur.strip())
            cur, i = '', i + 2
            continue
        cur += text[i]
        i += 1
    return out + [cur.strip()]


def label_box(text, size, color, key):
    """a label in the writer's hand: a line of text and inline math, like a line of the sheet; lines apart at \\\\
    are stacked, each centred"""
    lines = split_lines(text)
    if len(lines) > 1:
        boxes = [label_box(t, size, color, None if key is None else tuple(key) + (k,)) for k, t in enumerate(lines)]
        W = max(b.w for b in boxes)
        out = E.Box(W, 0.0, 0.0)
        ls = 1.75 * size
        for k, b in enumerate(boxes):
            out.add(b, (W - b.w) / 2, -k * ls)
        out.h = boxes[0].h
        out.d = (len(boxes) - 1) * ls + boxes[-1].d
        return out
    chunks = E.para_chunks(text, size=size, color=color, key=key)
    b = E.Box(0.0, 0.0, 0.0)
    x = 0.0
    for k, (bx, gap) in enumerate(chunks):
        x += gap if k else 0.0
        b.add(bx, x, 0.0)
        x += bx.w
        b.h, b.d = max(b.h, bx.h), max(b.d, bx.d)
    b.w = x
    return b


def find_file(name):
    for d in E.FIG_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def missing_files(b):
    """files a [fig ...] block needs that are not in the figure folders"""
    p = find_file(b[1])
    if p is None:
        return [b[1]]
    if not b[1].lower().endswith(SKETCH_EXT):
        return []
    out = []
    try:
        cmds = parse(open(p, encoding='utf-8').read(), b[1])
    except (SketchError, OSError):
        return []
    for c in cmds:
        if c.name == 'image':
            a = Args(c)
            if a.words and find_file(a.words[0]) is None:
                out.append(a.words[0])
    return out


def shape(b, color=(0, 0, 0), scale=1.0, key=None):
    """the figure of a [fig ...] block (is_sketch(b)): parsed, labels written, pictures traced.  Errors in the
    description become E.WARN['sketch'] entries (the render check lists them as problems); the rest is drawn."""
    name, opts = b[1], dict(b[3] or {})
    S = Shape()
    S.file = name
    S.seed = int(hashlib.sha1(repr(key if key is not None else name).encode()).hexdigest()[:8], 16)
    if name.lower().endswith(SKETCH_EXT):
        p = find_file(name)
        if p is None:
            raise FileNotFoundError(f'figure {name!r} not found in {E.FIG_DIRS}')
        text = open(p, encoding='utf-8').read()
    else:                                     # [fig f.png 0.8 hand]: the picture traced, nothing else
        crop = opts.get('crop')
        text = f'image "{name}"' + (f' crop={",".join(str(int(v)) for v in crop)}' if crop else '') + \
               ('' if opts.get('trim', True) else ' trim=0') + (' notext' if opts.get('notext') else '')
    try:
        cmds = parse(text, name)
    except SketchError as e:
        E.warn('sketch', str(e))
        cmds = []
    lsize = 0.9 * scale
    ink = color
    nlab = [0]

    def lab(text, size=None, col=None):
        nlab[0] += 1
        k = None if key is None else tuple(key) + (9000 + nlab[0],)
        if k is None:
            E.keyed(S.seed, 9000 + nlab[0])
        bx = label_box(text, size if size else lsize, col if col is not None else ink, k)
        S.names[id(bx)] = text
        return bx

    for c in cmds:                            # view, aspect and label size hold for the whole figure
        try:
            a = Args(c)
            if c.name == 'view':
                if len(a.nums) != 4 or a.nums[0] == a.nums[1] or a.nums[2] == a.nums[3]:
                    raise SketchError('view takes x_from x_to y_from y_to')
                S.view = tuple(a.nums)
            elif c.name == 'aspect':
                S.aspect = min(4.0, max(0.05, a.nums[0]))
            elif c.name == 'labels':
                lsize = a.nums[0] * scale
        except (SketchError, IndexError) as e:
            E.warn('sketch', f'{c.where()}: {e if str(e) else "missing value"}')
    nodes = {}
    xaxis_y, yaxis_x = [None], [None]
    for c in cmds:
        if c.name in ('view', 'aspect', 'labels'):
            continue
        try:
            a = Args(c, {'node': 1, 'edge': 2}.get(c.name, 0))
            col = colour(a.kv['color']) if 'color' in a.kv else ink
            size = float(a.kv['size']) * scale if 'size' in a.kv else lsize
            st = {'col': col, 'flags': a.flags, 'kv': a.kv, 'where': c.where()}
            n = c.name
            if n == 'color':
                v = (a.words + a.strs + [None])[0] or (a.kv.get('color'))
                ink = color if v in (None, 'ink', 'body', 'default') else colour(v)
            elif n in ('line', 'arrow', 'curve'):
                pts = pairs(a, c, 2)
                fl = set(a.flags)
                if n == 'arrow' and not fl & {'->', '<-', '<->'}:
                    fl.add('->')
                if n == 'curve':
                    fl.add('smooth')
                S.ops.append(('path', pts, dict(st, flags=fl)))
            elif n == 'plot':
                expr, lo, hi = expr_range(c, S)
                fn(expr)
                S.ops.append(('plot', expr, lo, hi, int(float(a.kv.get('samples', 160))), st))
            elif n == 'param':
                exprs = [t.s for t in c.toks if t.q] or [t.s for t in c.toks if not t.q][:2]
                if len(exprs) < 2:
                    raise SketchError('param takes "X(t)" "Y(t)" from A to B')
                lo, hi = from_to(c)
                fn(exprs[0], 't')
                fn(exprs[1], 't')
                S.ops.append(('param', exprs[0], exprs[1], lo, hi, int(float(a.kv.get('samples', 200))), st))
            elif n == 'circle':
                x, y, r = a.nums[:3]
                S.ops.append(('circle', x, y, r, st))
            elif n == 'ellipse':
                x, y, rx, ry = a.nums[:4]
                S.ops.append(('ellipse', x, y, rx, ry, float(a.kv.get('rot', 0)), st))
            elif n == 'rect':
                x0, y0, x1, y1 = a.nums[:4]
                S.ops.append(('path', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], dict(st, flags=a.flags | {'rect'})))
            elif n in ('dot', 'dots', 'point', 'points', 'cross', 'crosses'):
                pts = pairs(a, c, 1)
                S.ops.append(('dots', pts, 'cross' if n.startswith('cross') else
                              ('open' if 'open' in a.flags else 'filled'), float(a.kv.get('size', 1.0)), st))
            elif n == 'hatch':
                S.ops.append(('hatch', hatch_region(c, a, S), st))
            elif n == 'text':
                x, y = a.nums[:2]
                if not a.strs:
                    raise SketchError('text takes x y "label"')
                S.ops.append(('text', x, y, lab(a.strs[0], size, col), a.pos(), st))
            elif n in ('xaxis', 'yaxis', 'axes'):
                axes(n, a, S, st, lab, xaxis_y, yaxis_x, size)
            elif n in ('xticks', 'yticks'):
                axis = 'x' if n == 'xticks' else 'y'
                ticks = []
                toks = [t for t in c.toks if t.q or ('=' not in t.s and t.s.lower() not in FLAGS)]
                i = 0
                while i < len(toks):
                    if toks[i].q:
                        raise SketchError(f'tick label "{toks[i].s}" has no position before it')
                    v = num(toks[i].s)
                    lb = None
                    if i + 1 < len(toks) and toks[i + 1].q:
                        lb = lab(toks[i + 1].s, size, col)
                        i += 1
                    ticks.append((v, lb))
                    i += 1
                S.ops.append(('ticks', axis, ticks, xaxis_y[0] if axis == 'x' else yaxis_x[0], st))
            elif n == 'node':
                if not a.words or len(a.nums) < 2:
                    raise SketchError('node takes NAME x y "label" [circle|box|round|ellipse|diamond|plain]')
                kind = next((f for f in NODE_KINDS if f in a.flags), 'circle')
                lb = lab(a.strs[0], size, col) if a.strs else None
                fill = a.kv.get('fill')
                opts = {'w': num(a.kv['w']) if 'w' in a.kv else 0.0, 'h': num(a.kv['h']) if 'h' in a.kv else 0.0,
                        'fill': None if fill is None else col if fill == 'ink' else colour(fill),
                        'shaded': 'shaded' in a.flags}
                nodes[a.words[0]] = (a.nums[0], a.nums[1], kind, lb, opts)
                S.ops.append(('node', a.words[0], st))
            elif n == 'edge':
                if len(a.words) < 2:
                    raise SketchError('edge takes NAME NAME [->] ["label"] [bend=20] [loop=90]')
                for w in a.words[:2]:
                    if w not in nodes:
                        raise SketchError(f'no node "{w}" before this line')
                lb = lab(a.strs[0], size, col) if a.strs else None
                S.ops.append(('edge', a.words[0], a.words[1], lb, st))
            elif n == 'grid':
                if len(a.nums) < 6:
                    raise SketchError('grid takes x0 y0 x1 y1 columns rows')
                x0_, y0_, x1_, y1_ = a.nums[:4]
                nx, ny = int(round(a.nums[4])), int(round(a.nums[5]))
                if not (1 <= nx <= 80 and 1 <= ny <= 80):
                    raise SketchError('grid: 1 to 80 columns and rows')
                S.ops.append(('grid', x0_, y0_, x1_, y1_, nx, ny, st))
            elif n == 'matrix':
                if len(a.nums) < 4 or not a.strs:
                    raise SketchError('matrix takes x0 y0 x1 y1 "row 1" "row 2" ... (entries apart by spaces or |)')
                x0_, y0_, x1_, y1_ = a.nums[:4]
                rows = [cells(r) for r in a.strs]
                nx, ny = max(len(r) for r in rows), len(rows)
                if not 'nogrid' in a.flags:
                    S.ops.append(('grid', x0_, y0_, x1_, y1_, nx, ny, st))
                dx, dy = (x1_ - x0_) / nx, (y1_ - y0_) / ny
                for i, r in enumerate(rows):
                    for j, v in enumerate(r):
                        if v not in ('', '.'):
                            S.ops.append(('text', x0_ + (j + 0.5) * dx, max(y0_, y1_) - (i + 0.5) * abs(dy),
                                          lab(v, size, col), (0, 0), st))
            elif n == 'arc':
                if len(a.nums) < 5:
                    raise SketchError('arc takes x y r from_degrees to_degrees')
                x, y, r, d0, d1 = a.nums[:5]
                S.ops.append(('arc', x, y, r, d0, d1, lab(a.strs[0], size, col) if a.strs else None, st))
            elif n == 'brace':
                if len(a.nums) < 4:
                    raise SketchError('brace takes x0 y0 x1 y1 ["label"] [mirror]')
                S.ops.append(('brace', tuple(a.nums[:2]), tuple(a.nums[2:4]),
                              lab(a.strs[0], size, col) if a.strs else None, st))
            elif n == 'image':
                if not a.words and not a.strs:
                    raise SketchError('image takes FILE [x0 y0 x1 y1]')
                f = (a.strs + a.words)[0]
                crop = tuple(int(float(v)) for v in a.kv['crop'].split(',')) if 'crop' in a.kv else None
                trim = a.kv.get('trim', '1') not in ('0', 'false', 'no') and 'notrim' not in a.flags
                tr = trace(f, crop, trim, notext='notext' in a.flags)
                rect = tuple(a.nums[:4]) if len(a.nums) >= 4 else None
                S.ops.append(('image', tr, rect, st))
                if S.aspect is None and rect is None:
                    S.aspect = tr['aspect']
            elif n == 'erase':
                x0, y0, x1, y1 = a.nums[:4]
                S.ops.append(('erase', min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
            else:
                raise SketchError(f'unknown command "{c.name}"')
        except (SketchError, IndexError, ValueError, KeyError, FileNotFoundError) as e:
            msg = str(e) if not isinstance(e, IndexError) else 'missing numbers'
            E.warn('sketch', f'{c.where()}: {msg}')
    S.nodes = nodes
    if not S.ops:
        E.warn('sketch', f'{name}: nothing to draw yet (describe the figure in it)')
    if S.view is None:
        S.view = (0.0, 1.0, 0.0, 1.0)
    if S.aspect is None:
        x0, x1, y0, y1 = S.view
        r = abs(y1 - y0) / abs(x1 - x0)
        S.aspect = r if 0.2 <= r <= 1.5 else 0.6
    return S


def cells(row):
    """the entries of one matrix row: apart by | when there is one outside $...$, else by spaces ($...$ stays one
    entry); a | inside $...$ (an absolute value) stays in its entry"""
    out, cur, inmath, bar = [], '', False, False
    i = 0
    while i < len(row):
        c = row[i]
        if c == '\\' and row[i + 1:i + 2] == '|':
            cur += row[i:i + 2]
            i += 2
            continue
        if c == '$':
            inmath = not inmath
        if c == '|' and not inmath:
            out.append(cur.strip())
            cur, bar = '', True
        else:
            cur += c
        i += 1
    if bar:
        return out + [cur.strip()]
    return re.findall(r'\$[^$]*\$|\S+', row)


HL_COLOURS = {'yellow': '#ffe45c', 'pink': '#ff9ccf', 'lightblue': '#9fd6ff', 'lightgreen': '#a8eaa0',
              'lavender': '#cdb8ff', 'peach': '#ffc48a'}      # highlighter colours, for fill= and wash


def colour(name):
    """a colour by name (the sheet's palette, red, blue, ..., the highlighter colours) or #hex"""
    n = name.strip().lower()
    if n in HL_COLOURS:
        return E.hex2rgb(HL_COLOURS[n])
    if HEX.match(n) or n in ('black', '#000', '#000000'):
        return E.color_by_name(n)
    c = E.color_by_name(n)
    if c == (0, 0, 0) or c == [0, 0, 0]:
        raise SketchError(f'unknown colour "{name}" (red, blue, green, orange, purple, gray, brown, teal, ...; '
                          f'for fills also {", ".join(HL_COLOURS)}; or #1f4fd1)')
    return c


def pairs(a, c, need):
    v = a.nums
    if len(v) % 2 or len(v) < 2 * need:
        raise SketchError(f'{c.name} takes x y pairs' + (f' (at least {need})' if need > 1 else ''))
    return [(v[i], v[i + 1]) for i in range(0, len(v), 2)]


def from_to(c):
    t = [x.s for x in c.toks if not x.q]
    lo = hi = None
    for i, s in enumerate(t[:-1]):
        if s == 'from':
            lo = num(t[i + 1])
        elif s == 'to':
            hi = num(t[i + 1])
    return lo, hi


def expr_range(c, S):
    """plot EXPR [from A to B] [flags/options]: the expression is every bare token before from/to/flags/options"""
    t = [x for x in c.toks]
    ex = []
    for x in t:
        if x.q:
            ex.append(x.s)
            break
        s = x.s
        if s in ('from', 'to') or s.lower() in FLAGS or ('=' in s and not re.search(r'[<>!=]=', s)):
            break
        ex.append(s)
    if not ex:
        raise SketchError('plot takes an expression in x, e.g. plot exp(-x^2/2) from -3 to 3')
    lo, hi = from_to(c)
    return ' '.join(ex), lo, hi


def hatch_region(c, a, S):
    """hatch EXPR [EXPR2] from A to B | hatch poly x y ... | hatch rect x0 y0 x1 y1 | hatch circle x y r |
    hatch ellipse x y rx ry; regions joined by `and` (only where both are) or `minus` (the first without the second)"""
    parts, cur = [('base', [])], None
    for t in c.toks:
        if not t.q and t.s.lower() in ('and', 'minus', 'except'):
            parts.append(('and' if t.s.lower() == 'and' else 'minus', []))
        else:
            parts[-1][1].append(t)
    if len(parts) > 1:
        out = []
        for op, toks in parts:
            sub = Cmd(c.name, toks, c.line, c.src)
            out.append((op, hatch_region(sub, Args(sub), S)))
        return ('combo', out)
    words = [x.s for x in c.toks if not x.q]
    if words and words[0] in ('poly', 'polygon'):
        return ('poly', pairs(a, c, 3))
    if words and words[0] == 'rect':
        x0, y0, x1, y1 = a.nums[:4]
        return ('poly', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    if words and words[0] == 'circle':
        return ('circle', a.nums[0], a.nums[1], a.nums[2])
    if words and words[0] == 'ellipse':
        return ('ellipse', a.nums[0], a.nums[1], a.nums[2], a.nums[3], float(a.kv.get('rot', 0)))
    ex = []
    for s in words:
        if s in ('from', 'to') or s.lower() in FLAGS or '=' in s:
            break
        ex.append(s)
    if not ex:
        raise SketchError('hatch takes EXPR [EXPR2] from A to B, or poly / rect / circle')
    lo, hi = from_to(c)
    if lo is None or hi is None:
        raise SketchError('hatch under a curve needs from A to B')
    top, bot = ex[0], (ex[1] if len(ex) > 1 else None)
    fn(top)
    if bot:
        fn(bot)
    return ('under', top, bot, lo, hi)


def axes(n, a, S, st, lab, xaxis_y, yaxis_x, size):
    x0, x1, y0, y1 = S.view if S.view else (0.0, 1.0, 0.0, 1.0)
    arrow = '->' in a.flags or '<->' in a.flags
    fl = {'->'} if arrow else set()
    if '<->' in a.flags:
        fl = {'<->'}
    strs = list(a.strs)
    if n in ('xaxis', 'axes'):
        y = a.nums[1] if n == 'axes' and len(a.nums) >= 2 else (a.nums[0] if n == 'xaxis' and a.nums else
                                                                 (0.0 if y0 <= 0 <= y1 else y0))
        xaxis_y[0] = y
        lb = lab(strs.pop(0), size, st['col']) if strs else None
        S.ops.append(('path', [(x0, y), (x1, y)], dict(st, flags=fl)))
        if lb:
            S.ops.append(('text', x1, y, lb, (-1, -1) if arrow else (1, 0), dict(st, axis_label=True)))
    if n in ('yaxis', 'axes'):
        x = a.nums[0] if a.nums else (0.0 if x0 <= 0 <= x1 else x0)
        yaxis_x[0] = x
        lb = lab(strs.pop(0), size, st['col']) if strs else None
        S.ops.append(('path', [(x, y0), (x, y1)], dict(st, flags=fl)))
        if lb:
            S.ops.append(('text', x, y1, lb, (-1, 0) if arrow else (0, 1), dict(st, axis_label=True)))


# --------------------------------------------------------------------------- hand strokes
def densify(P, step):
    P = np.asarray(P, float)
    out = [P[0]]
    for a, b in zip(P[:-1], P[1:]):
        n = max(1, int(math.ceil(np.hypot(*(b - a)) / step)))
        for k in range(1, n + 1):
            out.append(a + (b - a) * k / n)
    return np.array(out)


def corners(P, turn=35.0):
    """a polyline split at its sharp corners (consecutive pieces share the corner point)"""
    if len(P) < 3:
        return [P]
    d = np.diff(P, axis=0)
    L = np.hypot(d[:, 0], d[:, 1])
    keep = L > 1e-9
    P = np.vstack([P[:1], P[1:][keep]])
    d = d[keep]
    if len(P) < 3:
        return [P]
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    t = np.abs((np.diff(a) + 180) % 360 - 180)
    cuts = [0] + [i + 1 for i in np.flatnonzero(t > turn)] + [len(P) - 1]
    return [P[a_:b_ + 1] for a_, b_ in zip(cuts[:-1], cuts[1:]) if b_ > a_]


def turning(P):
    """how far a path turns along its length, in radians (a straight line 0, a half circle pi)"""
    d = np.diff(np.asarray(P, float), axis=0)
    d = d[np.hypot(d[:, 0], d[:, 1]) > 1e-9]
    if len(d) < 2:
        return 0.0
    a = np.arctan2(d[:, 1], d[:, 0])
    return float(np.abs((np.diff(a) + math.pi) % (2 * math.pi) - math.pi).sum())


def arclen(P):
    return np.r_[0.0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]


def normals(P):
    if len(P) < 2:
        return np.zeros_like(P)
    d = np.gradient(P, axis=0) if len(P) > 2 else np.repeat(P[1:] - P[:1], len(P), 0)
    L = np.hypot(d[:, 0], d[:, 1]) + 1e-9
    return np.c_[-d[:, 1] / L, d[:, 0] / L]


def slide_path(P, amp=1.0, bow=True, pin=False, meander=0.0):
    """a line drawn freehand along the course P (x-heights, y up): it slides off its course slowly as the hand
    pivots (E.slide, the writer's line_slide and drift_len, a little less on short lines) and a long line bows.
    pin: the far end lands where it aims too (a corner the next stroke starts from).  meander (a dashed line, whose
    pen lifts at every dash and so loses its course more): a second, shorter wander, about 3 x-heights long, of
    this many times line_slide"""
    s = arclen(P)
    L = s[-1]
    if L < 1e-6:
        return P.copy()
    sd = E.HAND['line_slide'] * amp * min(1.0, math.sqrt(L / 10.0))
    ell = min(E.HAND['drift_len'], max(2.0, L / 2.5))
    ts, d = E.slide(L, sd, ell)
    off = np.interp(s, ts, d)
    if meander:
        ts2, d2 = E.slide(L, E.HAND['line_slide'] * meander * min(1.0, math.sqrt(L / 4.0)), 3.0)
        off = off + np.interp(s, ts2, d2)
    if pin:
        off = off - off[-1] * s / L
    if bow:
        u = 2 * s / L - 1
        off = off + E.rn(min(0.12, 0.004 * L) * amp) * (1 - u * u)
    return P + normals(P) * off[:, None]


def overshoot(P, a0, a1):
    """move the ends along the line: + reaches past the end"""
    P = P.copy()
    if len(P) < 2:
        return P
    d0 = P[0] - P[min(3, len(P) - 1)]
    d1 = P[-1] - P[max(-4, -len(P))]
    P[0] += d0 / (np.hypot(*d0) + 1e-9) * a0
    P[-1] += d1 / (np.hypot(*d1) + 1e-9) * a1
    return P


def tip_dir(P, back=0.6):
    """unit direction of the path at its end, measured over the last `back` x-heights"""
    s = arclen(P)
    j = int(np.searchsorted(s, s[-1] - back))
    j = min(max(0, j), len(P) - 2)
    d = P[-1] - P[j]
    return d / (np.hypot(*d) + 1e-9)


def arrowhead(tip, u, size=1.0):
    """an arrowhead as one quick V: wing, tip, other wing"""
    L = 0.5 * size * (1 + E.rn(0.1))
    a1, a2 = math.radians(27 + E.rn(3)), math.radians(27 + E.rn(3))
    back = -u
    def rot(v, a):
        c, s = math.cos(a), math.sin(a)
        return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])
    t = tip + np.array([E.rn(0.02), E.rn(0.02)])
    w1, w2 = t + rot(back, a1) * L, t + rot(back, -a2) * L * (1 + E.rn(0.08))
    return np.vstack([densify([w1, t], 0.07), densify([t, w2], 0.07)[1:]])


def chop(P, on, off, var=0.22, gvar=0.3, closed=False, pen=0.0, drift=0.12):
    """dashes along P as a hand draws them: each dash is its own quick stroke, so no two come out alike.  Dash
    lengths spread by var and gaps by gvar (log-normal), and the rhythm wanders slowly along the line (a run of
    longer dashes, then shorter ones), the way a hand speeds up and slows down.  A dash stays within 0.7-1.7 times
    the usual and a gap within 0.5-1.8 times (at the default spreads): much shorter and a dash reads as a dot, so
    the line would look dash-dotted.  on and off are the lengths as seen: the pen's ends (pen wide, drawn lighter, so about 0.6 of it
    shows) add to a dash and take from a gap, so a short gap does not close up.  The pen starts on the line's first point and the last dash runs to its
    end, so an arrowhead or a corner meets ink; near the end a dash is cut shorter rather than leave a stub.  A
    line shorter than about two dashes and gaps takes shorter ones.
    closed (a loop): it stops a gap short of its start instead.  Returns (dashes, runs): the pieces of P, and each
    dash's drawn length with the gap after it, for checks."""
    s = arclen(P)
    L = s[-1]
    pen = 0.6 * pen
    k = min(1.0, max(0.55, L / (2.2 * (on + off))))          # a short line still gets two dashes or so
    on, off = on * k, off * k
    if L <= max(on, 2 * pen + 0.1):
        return [P], [(L, 0.0)]
    knots = np.linspace(0.0, L, max(3, int(L / 2.5) + 2))
    tempo = np.exp(np.array(E.ar1(knots, drift, 3.0)))       # slow wander of the dash rhythm

    def draw(n, sd, lo, hi, t):
        return n * min(hi, max(lo, math.exp(E.rn(sd)) * t))
    dlo, dhi, glo, ghi = math.exp(-1.6 * var), math.exp(2.4 * var), math.exp(-2.2 * gvar), math.exp(2 * gvar)
    end = L - draw(off, gvar, glo, ghi, float(tempo[-1])) - pen if closed else L
    least = max(0.03, 0.65 * on - pen)                         # the shortest dash, as drawn
    runs, x = [], 0.0
    while x < end - 0.03:
        t = float(np.interp(x, knots, tempo))
        a = x
        b = a + max(0.03, draw(on, var, dlo, dhi, t) - pen)
        gap = draw(off, gvar, glo, ghi, t) + pen
        if b >= end - 0.5 * on:                                # near the end: this dash runs to it
            b = end
        elif end - (b + gap) < least:                          # the next would be a stub: leave it room
            b = end - gap - least
            if b < a + 0.6 * least:
                b = end
        runs.append([a, b, gap])
        x = b + gap
    runs[-1][1] = end
    runs[-1][2] = L - end
    out = []
    for i, (a, b, _) in enumerate(runs):
        sel = (s > a) & (s < b)
        seg = np.vstack([np.c_[np.interp(a, s, P[:, 0]), np.interp(a, s, P[:, 1])], P[sel],
                         np.c_[np.interp(b, s, P[:, 0]), np.interp(b, s, P[:, 1])]])
        if len(seg) >= 2 and b - a > 0.05:            # a stroke of its own: lands a hair off the course, a little
            u = seg[-1] - seg[0]                          # askew, and curves like a quick flick of the pen
            n = np.array([-u[1], u[0]]) / (np.hypot(*u) + 1e-9)
            k = arclen(seg)
            k = k / max(k[-1], 1e-9) - 0.5
            bend = (0.012 + E.rn(0.02)) * (b - a)               # the same hand, the same way round mostly
            chord = seg[0] + np.outer(k + 0.5, seg[-1] - seg[0])
            seg = chord + (seg - chord) * 0.45           # a quick flick: straighter than the curve it follows
            off = E.rn(0.02) + k * E.rn(0.05) * (b - a) + bend * (1 - 4 * k * k)
            if i == 0:                                    # the line's own ends stay put (an arrowhead is there)
                off = off - off[0] * (0.5 - k)
            if i == len(runs) - 1 and not closed:
                off = off - off[-1] * (k + 0.5)
            seg = seg + n * off[:, None]
        out.append(seg)
    return out, [(b - a, g) for a, b, g in runs]


DASH = (0.9, 0.45)    # a dash and the gap after it, as seen, in x-heights: about a letter long, half that apart
DOTS = 0.4            # the clear gap between dots
DOT = 1 / 0.68        # E.Canvas.stroke draws a stroke's ends lighter: a dot comes out at 0.68 of its width


class Builder:
    """strokes and labels of one figure in x-heights (y up), with their bounds"""

    def __init__(self, pen):
        self.box = E.Box()
        self.pen = pen
        self.lo = [math.inf, math.inf]
        self.hi = [-math.inf, -math.inf]
        self.pending = []         # labels: placed last, clear of the lines (place_labels)
        self.touch = []           # labels that could not be placed clear of a line

    def grow(self, x0, y0, x1, y1):
        self.lo = [min(self.lo[0], x0), min(self.lo[1], y0)]
        self.hi = [max(self.hi[0], x1), max(self.hi[1], y1)]

    def stroke(self, P, col, width=None, soft=False):
        """soft: shading, which labels may sit on"""
        P = np.asarray(P, float)
        if len(P) == 0:
            return
        w = self.pen if width is None else width
        it = E.stroke_item([(float(x), float(y)) for x, y in P], thick=w, thin=w, color=col)
        if soft:
            it['soft'] = True
        self.box.items.append(it)
        self.grow(P[:, 0].min() - w / 2, P[:, 1].min() - w / 2, P[:, 0].max() + w / 2, P[:, 1].max() + w / 2)

    def line(self, P, st, closed=False, bow=True, amp=1.0, ends=True):
        """a freehand line along P with the command's flags (arrows, dashes, heavy).  A polyline is drawn one
        straight run at a time: each run slides and bows between its corners, which stay where they are"""
        pieces = corners(np.asarray(P, float))
        fl = st['flags']
        loose = 'dashed' in fl or 'dotted' in fl         # the pen lifts at every dash: the line wanders and bows more
        out = []
        for k, piece in enumerate(pieces):
            D = densify(piece, 0.25)
            if len(D) < 2:
                continue
            H = slide_path(D, amp * (2.2 if loose else 1.0), bow and not closed, pin=(k < len(pieces) - 1) or closed,
                           meander=(2.0 if turning(D) > 1.5 else 0.55) if loose else 0.0)
            out.append(H)
        if not out:
            return
        if ends and not closed:
            out[0] = overshoot(out[0], E.rn(0.035), 0.0)
            out[-1] = overshoot(out[-1], 0.0, E.rn(0.04))
        H = np.vstack([out[0]] + [h[1:] for h in out[1:]])
        if len(H) < 2:
            return
        if loose and len(out) > 1:
            # dashes round a corner: each side is its own dashed line, the two meeting at the corner (a little
            # short of it or a little past), not one dash bent round it
            for k, h in enumerate(out):
                a0 = E.rn(0.05) if k > 0 or closed else 0.0
                a1 = E.rn(0.05) if k < len(out) - 1 or closed else 0.0
                self.draw(overshoot(h, a0, a1), st, fl)
        else:
            self.draw(H, st, fl, closed)
        if '->' in fl or '<->' in fl:
            self.stroke(arrowhead(H[-1], tip_dir(H)), st['col'])
        if '<-' in fl or '<->' in fl:
            self.stroke(arrowhead(H[0], tip_dir(H[::-1])), st['col'])

    def draw(self, H, st, fl, closed=False):
        col = st['col']
        if 'dashed' in fl:
            for seg in chop(H, DASH[0], DASH[1], closed=closed, pen=self.pen)[0]:
                self.stroke(seg, col)
        elif 'dotted' in fl:                    # a dot: the pen touched down, sometimes with a tiny tick
            w = DOT * self.pen * 1.1
            for seg in chop(H, 0.0, DOTS, 0.2, 0.18, closed, w, 0.05)[0]:
                u = seg[-1] - seg[0]
                u = u / (np.hypot(*u) + 1e-9) * max(0.01, 0.03 + E.rn(0.025))
                self.stroke([seg[0], seg[0] + u], col, w * (1 + E.rn(0.07)))
        else:
            self.stroke(H, col)
            if 'heavy' in fl:                   # gone over twice
                s = arclen(H)
                off = np.interp(s, *E.slide(max(s[-1], 1e-3), 0.03, 2.0)) + 0.35 * self.pen
                self.stroke(H + normals(H) * off[:, None], col)

    def label(self, b, x, y, pos, gap=0.4, framed=False):
        """a written label beside (x, y): pos (dx, dy) in -1, 0, 1 like TikZ's anchors (above = (0, 1)).  Written
        at the end (place_labels), where it may step a little further out to stay clear of the lines"""
        dx, dy = pos
        h, d = max(b.h, 0.9), max(b.d, 0.0)
        gx = gap * (0.8 if dy == 0 else 0.5)
        X = x - b.w / 2 if dx == 0 else (x + gx if dx > 0 else x - gx - b.w)
        Y = y - (h - d) / 2 if dy == 0 else (y + gap + d if dy > 0 else y - gap - h)
        self.pending.append((b, X, Y, (dx, dy), framed))
        return X, Y

    def place_labels(self, names=None):
        """every label, beside its point as asked or, when that touches a line (or a label written before it),
        moved out along its direction by up to 0.8 x-heights or slid a little along the line.  A centred label
        (on a node, in a cell) never moves.  Labels still touching are listed in self.touch"""
        segs = [densify(it['pts'], 0.1) for it in self.box.items if it['k'] == 's' and not it.get('soft')]
        pts = np.vstack(segs) if segs else np.zeros((0, 2))
        rects = []
        pad = self.pen / 2 + 0.05

        def hits(x0, y0, x1, y1):
            n = 0
            if len(pts):
                n += int(((pts[:, 0] > x0 - pad) & (pts[:, 0] < x1 + pad) &
                          (pts[:, 1] > y0 - pad) & (pts[:, 1] < y1 + pad)).sum())
            for a0, b0, a1, b1 in rects:
                if x0 < a1 + 0.08 and a0 < x1 + 0.08 and y0 < b1 + 0.08 and b0 < y1 + 0.08:
                    n += 20
            return n
        for b, X, Y, (dx, dy), framed in self.pending:
            ink = (0.05, -max(b.d, 0.0) * 0.9, b.w - 0.05, max(b.h, 0.9) * 0.92)

            def at(ox, oy):
                return hits(X + ox + ink[0], Y + oy + ink[1], X + ox + ink[2], Y + oy + ink[3])
            best, n0 = (0.0, 0.0), (0 if framed else at(0.0, 0.0))     # a node's label: its frame is drawn round it
            if n0 and (dx or dy):
                L = math.hypot(dx, dy)
                ux, uy = dx / L, dy / L
                cands = []
                for k, sft in enumerate((0.15, 0.3, 0.45, 0.6, 0.8)):
                    cands.append((ux * sft, uy * sft))
                    for side in (0.25, -0.25, 0.5, -0.5):
                        cands.append((ux * sft - uy * side, uy * sft + ux * side))
                scored = [(at(*c), math.hypot(*c), c) for c in cands]
                n1, _, c1 = min(scored, key=lambda t: (t[0], t[1]))
                if n1 < n0:
                    best, n0 = c1, n1
            X, Y = X + best[0], Y + best[1]
            n_before = len(self.box.items)
            self.box.add(b, X, Y)
            for it in self.box.items[n_before:]:
                if it.get('hl'):
                    it['hl_y'] = Y                 # its highlighter stroke goes along this baseline
            self.grow(X, Y - max(b.d, 0.0), X + b.w, Y + max(b.h, 0.9))
            rects.append((X + ink[0], Y + ink[1], X + ink[2], Y + ink[3]))
            if n0:
                self.touch.append(names.get(id(b), '?') if names else '?')
        self.pending = []


def circle_pts(cx, cy, rx, ry, rot=0.0):
    """a closed loop drawn by hand: it starts anywhere, runs a little past its start (or stops short), is a little
    out of round and spirals slightly, so the ends do not meet exactly"""
    r = max(rx, ry)
    a0 = float(E.RNG.uniform(0, 2 * math.pi))
    over = (0.35 + abs(E.rn(0.25))) / max(r, 0.3)        # runs about half an x-height past its start
    sweep = 2 * math.pi + min(0.6, over)
    n = max(28, int(sweep * r / 0.12))
    th = np.linspace(0, sweep, n)
    ecc = E.rn(0.02)
    phi = float(E.RNG.uniform(0, math.pi))
    gap = (0.07 + abs(E.rn(0.04))) * np.sign(E.rn(1.0)) * min(1.0, r)    # where it comes round: beside its start
    k = 1 + ecc * np.cos(2 * (th + a0 - phi))
    wob = np.array(E.ar1(list(th * r), 0.01 * r + 0.004 * min(1.0, r), max(1.0, r)))
    dr = wob + gap * th / sweep
    x = (rx * k + dr * rx / r) * np.cos(th + a0)
    y = (ry * k + dr * ry / r) * np.sin(th + a0)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return np.c_[cx + c * x - s * y, cy + s * x + c * y]


def build(S, width):
    """the figure as an E.Box, its drawing area `width` x-heights wide (labels may reach out of it); the Box has
    its origin at the bottom left of the ink (d = 0).  Also returns where the drawing area went (for a grid)."""
    saved = E.RNG
    E.RNG = np.random.default_rng([S.seed % (1 << 32), int(round(width * 1000)) % (1 << 32)])
    try:
        return _build(S, width)
    finally:
        E.RNG = saved


def build_fit(S, width):
    """built so that everything, labels included, fits in `width` x-heights"""
    W = width
    box, info = build(S, W)
    for _ in range(4):                    # labels reaching out of the drawing area: a narrower area
        if box.w <= width + 1e-6:
            break
        W = max(width * 0.3, W - (box.w - width) - 0.01)
        box, info = build(S, W)
    return box, info


def _build(S, W):
    x0, x1, y0, y1 = S.view
    Hh = W * S.aspect
    sx, sy = W / (x1 - x0), Hh / (y1 - y0)

    def P(x, y):
        return ((x - x0) * sx, (y - y0) * sy)
    B = Builder(E.pen())
    erases = [op[1:] for op in S.ops if op[0] == 'erase']
    frames = {nm: (kind, node_frame(b, kind, o['w'] * sx, o['h'] * sy))
              for nm, (_, _, kind, b, o) in S.nodes.items()}
    for op in S.ops:
        k = op[0]
        if k == 'path':
            pts, st = op[1], op[2]
            fl = st['flags']
            Q = [P(*p) for p in pts]
            if 'rect' in fl:
                for i in range(4):
                    a, b = np.array(Q[i]), np.array(Q[(i + 1) % 4])
                    seg = np.vstack([a, b])
                    B.line(overshoot(seg, 0.03 + E.rn(0.04), 0.03 + E.rn(0.04)), dict(st, flags=fl - {'->', '<-',
                                                                                                    '<->'}),
                           amp=0.6, ends=False)
                continue
            if 'smooth' in fl and len(Q) >= 3:
                from hwcs_synth import catmull
                Q = catmull(np.array(Q, float), 12)
            if 'closed' in fl:
                Q = list(Q) + [Q[0]]
            B.line(Q, st, closed='closed' in fl)
        elif k == 'plot':
            expr, lo, hi, n, st = op[1:]
            f = fn(expr)
            lo = x0 if lo is None else lo
            hi = x1 if hi is None else hi
            xs = np.linspace(lo, hi, max(8, n))
            ys = np.array([f(v) for v in xs])
            curves(B, xs, ys, P, S.view, st)
        elif k == 'param':
            ex, ey, lo, hi, n, st = op[1:]
            fx, fy = fn(ex, 't'), fn(ey, 't')
            ts = np.linspace(lo if lo is not None else 0.0, hi if hi is not None else 1.0, max(8, n))
            curves(B, np.array([fx(t) for t in ts]), np.array([fy(t) for t in ts]), P, None, st)
        elif k == 'circle':
            cx, cy, r, st = op[1:]
            c = P(cx, cy)
            draw_loop(B, circle_pts(c[0], c[1], r * sx, r * sx), st)
        elif k == 'ellipse':
            cx, cy, rx, ry, rot, st = op[1:]
            c = P(cx, cy)
            draw_loop(B, circle_pts(c[0], c[1], rx * sx, ry * sy, rot), st)
        elif k == 'dots':
            pts, kind, size, st = op[1:]
            for p in pts:
                X, Y = P(*p)
                X, Y = X + E.rn(0.02), Y + E.rn(0.02)
                if kind == 'filled':
                    B.stroke([(X, Y), (X + 0.01, Y)], st['col'], DOT * max(3.2 * B.pen, 0.28) * size)
                elif kind == 'open':
                    draw_loop(B, circle_pts(X, Y, 0.2 * size, 0.2 * size), st)
                else:
                    r = 0.22 * size
                    B.stroke(densify([(X - r, Y - r), (X + r, Y + r)], 0.05), st['col'])
                    B.stroke(densify([(X - r, Y + r), (X + r, Y - r)], 0.05), st['col'])
        elif k == 'hatch':
            region, st = op[1], op[2]
            if 'wash' in st['flags']:
                wash(B, region_polys(region, P, sx, sy), st['col'])
            else:
                hatch(B, region_polys(region, P, sx, sy), st)
        elif k == 'grid':
            gx0, gy0, gx1, gy1, nx, ny, st = op[1:]
            for i in range(ny + 1):
                yy = gy0 + (gy1 - gy0) * i / ny
                B.line([P(gx0, yy), P(gx1, yy)], st, amp=0.6)
            for j in range(nx + 1):
                xx = gx0 + (gx1 - gx0) * j / nx
                B.line([P(xx, gy0), P(xx, gy1)], st, amp=0.6)
        elif k == 'arc':
            cx, cy, r, d0, d1, lb, st = op[1:]
            c = np.array(P(cx, cy))
            R = r * sx
            th = np.radians(np.linspace(d0, d1, max(6, int(abs(d1 - d0) / 360 * 2 * math.pi * R / 0.12))))
            B.line(c + R * np.c_[np.cos(th), np.sin(th)], st, bow=False, amp=0.5)
            if lb:
                um = math.radians((d0 + d1) / 2)
                u = (math.cos(um), math.sin(um))
                m = c + (R + 0.05) * np.array(u)
                B.label(lb, m[0], m[1], (int(np.sign(u[0])) if abs(u[0]) > 0.38 else 0,
                                         int(np.sign(u[1])) if abs(u[1]) > 0.38 else 0), 0.15)
        elif k == 'brace':
            p0, p1, lb, st = op[1:]
            brace(B, np.array(P(*p0)), np.array(P(*p1)), lb, st)
        elif k == 'text':
            x, y, b, pos, st = op[1:]
            X, Y = P(x, y)
            if st.get('axis_label') and pos == (-1, -1):
                B.label(b, X + 0.1, Y - 0.15, (-1, -1))
            else:
                B.label(b, X, Y, pos)
        elif k == 'ticks':
            axis, ticks, at, st = op[1:]
            for v, b in ticks:
                if axis == 'x':
                    X, Y = P(v, at if at is not None else y0)
                    B.line([(X, Y - 0.2), (X, Y + 0.2)], dict(st, flags=set()), bow=False, amp=0.3)
                    if b:
                        B.label(b, X, Y - 0.2, (0, -1), 0.22)
                else:
                    X, Y = P(at if at is not None else x0, v)
                    B.line([(X - 0.2, Y), (X + 0.2, Y)], dict(st, flags=set()), bow=False, amp=0.3)
                    if b:
                        B.label(b, X - 0.2, Y, (-1, 0), 0.22)
        elif k == 'node':
            name, st = op[1], op[2]
            nx, ny, kind, b, o = S.nodes[name]
            X, Y = P(nx, ny)
            if b:
                B.label(b, X, Y, (0, 0), framed=True)
            fr = frames[name][1]
            if o['fill'] is not None:
                wash(B, [('base', frame_poly(X, Y, kind, fr, 0.97))], o['fill'])
            if o['shaded']:
                hatch(B, [('base', frame_poly(X, Y, kind, fr, 0.9))], dict(st, flags=(
                    st['flags'] & {'light', 'medium', 'dark'}) or {'light'}))
            if kind == 'circle':
                draw_loop(B, circle_pts(X, Y, fr[0], fr[0]), dict(st, flags=set()))
            elif kind == 'ellipse':
                draw_loop(B, circle_pts(X, Y, fr[0], fr[1]), dict(st, flags=set()))
            elif kind == 'diamond':
                hw, hh = fr
                Q = np.array([(X + hw, Y), (X, Y + hh), (X - hw, Y), (X, Y - hh)])
                for i in range(4):
                    seg = np.vstack([Q[i], Q[(i + 1) % 4]])
                    B.line(overshoot(seg, 0.03 + E.rn(0.03), 0.03 + E.rn(0.03)), dict(st, flags=set()),
                           amp=0.5, ends=False)
            elif kind in ('box', 'round'):
                hw, hh = fr
                Q = np.array([(X - hw, Y - hh), (X + hw, Y - hh), (X + hw, Y + hh), (X - hw, Y + hh)])
                if kind == 'round':
                    draw_loop(B, round_rect(X, Y, hw, hh), dict(st, flags=set()))
                else:
                    for i in range(4):
                        seg = np.vstack([Q[i], Q[(i + 1) % 4]])
                        B.line(overshoot(seg, 0.03 + E.rn(0.03), 0.03 + E.rn(0.03)), dict(st, flags=set()),
                               amp=0.5, ends=False)
        elif k == 'edge':
            edge(B, S, op[1], op[2], op[3], op[4], P, frames)
        elif k == 'image':
            tr, rect, st = op[1:]
            draw_traced(B, tr, rect or (x0, y0, x1, y1), P, sx, sy, st, erases)
    B.place_labels(S.names)
    if not B.box.items:
        B.grow(0, 0, W, Hh)
    lo, hi = B.lo, B.hi
    out = E.Box(hi[0] - lo[0], hi[1] - lo[1], 0.0)
    out.add(B.box, -lo[0], -lo[1])
    return out, {'W': W, 'H': Hh, 'ox': -lo[0], 'oy': -lo[1], 'view': S.view, 'touch': B.touch}


def curves(B, xs, ys, P, view, st):
    """a curve through the samples, split where it is undefined or leaves the view"""
    ok = np.isfinite(xs) & np.isfinite(ys)
    if view is not None:
        y0, y1 = sorted(view[2:])
        m = 0.03 * (y1 - y0)
        ok &= (ys >= y0 - m) & (ys <= y1 + m)
    run = []
    for i in range(len(xs) + 1):
        if i < len(xs) and ok[i]:
            run.append(P(xs[i], ys[i]))
        elif len(run) >= 2:
            B.line(run, st)
            run = []
        else:
            run = []


def draw_loop(B, Q, st):
    fl = st['flags']
    if 'dashed' in fl or 'dotted' in fl:            # dashes go once round, not past the start, and stop a gap short
        Q = np.asarray(Q, float)
        i0 = int(len(Q) * 0.7)
        Q = Q[:i0 + int(np.argmin(np.hypot(*(Q[i0:] - Q[0]).T))) + 1]
        # with the pen lifting at every dash the loop comes out less round and lumpier than a solid one
        c = Q.mean(axis=0)
        th = float(E.RNG.uniform(0, math.pi))
        u = np.array([math.cos(th), math.sin(th)])
        Q = Q + np.outer((Q - c) @ u, u) * E.rn(0.05)
        Q = slide_path(Q, 1.2, bow=False, pin=True, meander=1.3)
        B.draw(Q, st, fl, closed=True)
        return
    B.draw(Q, st, fl)


def round_rect(X, Y, hw, hh):
    r = min(hw, hh) * 0.6
    pts = []
    for cx, cy, a in ((X + hw - r, Y + hh - r, 0), (X - hw + r, Y + hh - r, 90), (X - hw + r, Y - hh + r, 180),
                      (X + hw - r, Y - hh + r, 270)):
        for t in np.linspace(a, a + 90, 7):
            pts.append((cx + r * math.cos(math.radians(t)), cy + r * math.sin(math.radians(t))))
    pts.append(pts[0])
    pts.append(pts[1])
    Q = densify(pts, 0.15)
    return slide_path(Q, 0.4, False)


def ink_width(b):
    """a label's width as written: twice the farthest its ink reaches from the middle of its box (a slanted y or
    f reaches out of the box)"""
    xs = []
    for it in b.items:
        if it['k'] == 'g':
            xs += [E.ink_left(it), E.ink_right(it)]
        elif it.get('pts'):
            xs += [p[0] for p in it['pts']]
    if not xs:
        return b.w
    c = b.w / 2
    return max(b.w, 2 * max(c - min(xs), max(xs) - c))


def node_frame(b, kind, minw=0.0, minh=0.0):
    """a node's frame around its label, in x-heights: (radius, 0) for a circle, else half sizes; minw/minh: the
    frame's least width and height (w= h= in the description)"""
    w = ink_width(b) if b else 0.6
    h = (max(b.h, 1.0) + max(b.d, 0.0)) if b else 0.6
    if kind == 'circle':
        return (max(w / 2 + 0.55, math.hypot(w / 2, h / 2) + 0.2, h / 2 + 0.45, minw / 2, minh / 2), 0)
    if kind == 'ellipse':                      # the label's corners inside
        return (max(0.7071 * w + 0.35, minw / 2), max(0.7071 * h + 0.3, minh / 2))
    if kind == 'diamond':
        return (max(w + 0.5, minw / 2), max(h + 0.4, minh / 2))
    if kind in ('box', 'round'):
        return (max(w / 2 + (0.6 if kind == 'round' else 0.5), minw / 2), max(h / 2 + 0.35, minh / 2))
    return (max(w / 2 + 0.1, minw / 2), max(h / 2 + 0.05, minh / 2))


def frame_dist(fr, kind, u):
    """distance from a node's centre to its frame in direction u"""
    if kind == 'circle':
        return fr[0]
    hw, hh = fr
    if kind == 'ellipse':
        return 1.0 / math.sqrt((u[0] / hw) ** 2 + (u[1] / hh) ** 2 + 1e-12)
    if kind == 'diamond':
        return 1.0 / (abs(u[0]) / hw + abs(u[1]) / hh + 1e-12)
    return min(hw / (abs(u[0]) + 1e-9), hh / (abs(u[1]) + 1e-9))


def frame_poly(X, Y, kind, fr, k=1.0):
    """a node's frame as a polygon (for shading inside it), scaled by k about the centre"""
    t = np.linspace(0, 2 * math.pi, 48, endpoint=False)
    if kind == 'circle':
        return np.c_[X + k * fr[0] * np.cos(t), Y + k * fr[0] * np.sin(t)]
    hw, hh = k * fr[0], k * fr[1]
    if kind == 'ellipse':
        return np.c_[X + hw * np.cos(t), Y + hh * np.sin(t)]
    if kind == 'diamond':
        return np.array([(X + hw, Y), (X, Y + hh), (X - hw, Y), (X, Y - hh)], float)
    return np.array([(X - hw, Y - hh), (X + hw, Y - hh), (X + hw, Y + hh), (X - hw, Y + hh)], float)


def brace(B, p0, p1, lb, st):
    """a curly brace from p0 to p1 in one stroke, its tip to the left of the way from p0 to p1 (`mirror`: right),
    the label beyond the tip"""
    d = p1 - p0
    L = float(np.hypot(*d))
    if L < 0.3:
        return
    u = d / L
    n = np.array([-u[1], u[0]]) * (-1 if 'mirror' in st['flags'] else 1)
    a = min(0.32, L / 7)
    q = min(2.2 * a, L / 4)
    s = np.linspace(0, L, max(24, int(L / 0.08)))
    m = np.minimum(s, L - s)                 # distance from the nearer end
    hgt = np.where(m < q, a * np.sin(np.pi / 2 * np.clip(m / q, 0, 1)), a)
    near = m > L / 2 - q
    tt = np.clip((m - (L / 2 - q)) / q, 0, 1)
    hgt = np.where(near, a + a * (1 - np.cos(np.pi / 2 * tt)), hgt)
    Q = p0 + s[:, None] * u + hgt[:, None] * n
    B.line(Q, dict(st, flags=st['flags'] - {'->', '<-', '<->'}), bow=False, amp=0.35)
    if lb:
        tip = p0 + u * L / 2 + n * 2 * a
        B.label(lb, tip[0], tip[1], (int(np.sign(n[0])) if abs(n[0]) > 0.38 else 0,
                                     int(np.sign(n[1])) if abs(n[1]) > 0.38 else 0), 0.15)


def edge(B, S, a, b, lb, st, P, frames):
    """a line from node a to node b (no arrowhead unless -> <- <->), stopping at their frames"""
    ax, ay = S.nodes[a][:2]
    bx, by = S.nodes[b][:2]
    A, Bp = np.array(P(ax, ay)), np.array(P(bx, by))
    (ak, fa), (bk, fb) = frames[a], frames[b]
    fl = set(st['flags'])
    fl.discard('--')
    kv = st['kv']
    if a == b:                                       # a loop on the node
        ang = math.radians(float(kv.get('loop', 90)))
        r = frame_dist(fa, ak, (math.cos(ang), math.sin(ang)))
        u1 = np.array([math.cos(ang - 0.55), math.sin(ang - 0.55)])
        u2 = np.array([math.cos(ang + 0.55), math.sin(ang + 0.55)])
        p0 = A + u2 * (frame_dist(fa, ak, u2) + 0.1)
        p3 = A + u1 * (frame_dist(fa, ak, u1) + 0.1)
        L = max(1.6, 1.6 * r)
        p1 = p0 + np.array([math.cos(ang + 0.45), math.sin(ang + 0.45)]) * L
        p2 = p3 + np.array([math.cos(ang - 0.45), math.sin(ang - 0.45)]) * L
        t = np.linspace(0, 1, 30)[:, None]
        Q = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3
        B.line(Q, dict(st, flags=fl), bow=False)
        if lb:
            top = A + np.array([math.cos(ang), math.sin(ang)]) * (r + 0.75 * L)
            B.label(lb, top[0], top[1], (int(round(math.cos(ang))), int(round(math.sin(ang)))) or (0, 1))
        return
    d = Bp - A
    L = float(np.hypot(*d))
    if L < 1e-6:
        return
    u = d / L
    n = np.array([-u[1], u[0]])
    bend = math.radians(float(kv.get('bend', 0)))
    ctrl = (A + Bp) / 2 + n * (L / 2) * math.tan(bend)
    ua = (ctrl - A) / (np.hypot(*(ctrl - A)) + 1e-9)
    ub = (ctrl - Bp) / (np.hypot(*(ctrl - Bp)) + 1e-9)
    s = A + ua * (frame_dist(fa, ak, ua) + 0.12)
    e = Bp + ub * (frame_dist(fb, bk, ub) + 0.12)
    if abs(bend) > 1e-6:
        c2 = (s + e) / 2 + n * (float(np.hypot(*(e - s))) / 2) * math.tan(bend)
        t = np.linspace(0, 1, 24)[:, None]
        Q = (1 - t) ** 2 * s + 2 * (1 - t) * t * c2 + t ** 2 * e
    else:
        Q = np.vstack([s, e])
    B.line(Q, dict(st, flags=fl), bow=abs(bend) < 1e-6, amp=0.7)
    if lb:
        mid = Q[len(Q) // 2] if len(Q) > 2 else (s + e) / 2
        side = n if bend >= 0 else -n
        pos = st['kv'].get('pos')
        p = POS[pos.lower()] if pos and pos.lower() in POS else \
            (int(np.sign(side[0])) if abs(side[0]) > 0.38 else 0, int(np.sign(side[1])) if abs(side[1]) > 0.38 else 0)
        B.label(lb, mid[0], mid[1], p, 0.3)


# --------------------------------------------------------------------------- hatching
def region_polys(region, P, sx, sy):
    """a hatch region as [(op, polygon in x-heights)]: op 'base', then 'and' / 'minus'"""
    if region[0] == 'combo':
        return [(op, region_poly(r, P, sx, sy)) for op, r in region[1]]
    return [('base', region_poly(region, P, sx, sy))]


def region_poly(region, P, sx, sy=None):
    k = region[0]
    if k == 'poly':
        return np.array([P(*p) for p in region[1]], float)
    if k == 'circle':
        cx, cy = P(region[1], region[2])
        r = region[3] * sx
        t = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        return np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]
    if k == 'ellipse':
        cx, cy = P(region[1], region[2])
        rx, ry = region[3] * sx, region[4] * (sy if sy else sx)
        t = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        c_, s_ = math.cos(math.radians(region[5])), math.sin(math.radians(region[5]))
        x, y = rx * np.cos(t), ry * np.sin(t)
        return np.c_[cx + c_ * x - s_ * y, cy + s_ * x + c_ * y]
    _, top, bot, lo, hi = region
    ft = fn(top)
    fb = fn(bot) if bot else None
    xs = np.linspace(lo, hi, 80)
    up = [P(x, ft(x)) for x in xs]
    if fb:
        dn = [P(x, fb(x)) for x in xs[::-1]]
    else:
        dn = [P(hi, 0.0), P(lo, 0.0)]
    pts = np.array(up + dn, float)
    return pts[np.isfinite(pts).all(1)]


def poly_cuts(poly, c, ang):
    """where the line {p . n = c} (n the normal of direction ang) crosses the polygon: sorted positions along it"""
    u = np.array([math.cos(ang), math.sin(ang)])
    nrm = np.array([-u[1], u[0]])
    a, b = poly, np.roll(poly, -1, axis=0)
    da, db = a @ nrm - c, b @ nrm - c
    m = (da > 0) != (db > 0)
    t = da[m] / (da[m] - db[m])
    pts = a[m] + (b[m] - a[m]) * t[:, None]
    return np.sort(pts @ u), u, nrm


HATCH = {'light': (1.6, False), 'medium': (1.0, False), 'dark': (1.0, True)}     # spacing (x-heights), crossed
HATCH_PEN = 0.8      # shading is drawn with a lighter hand


def spans(polys, c, ang):
    """where the hatch line {p . n = c} runs inside the region: [(from, to)] along it, polys [(op, polygon)]
    with op 'base', 'and' (inside this one too) or 'minus' (not inside this one)"""
    cur, u, n = None, None, None
    for op, poly in polys:
        ts, u, n = poly_cuts(poly, c, ang)
        iv = list(zip(ts[0::2], ts[1::2]))
        if op == 'base' or cur is None:
            cur = iv
        elif op == 'and':
            cur = [(max(a, b), min(a2, b2)) for a, a2 in cur for b, b2 in iv if max(a, b) < min(a2, b2)]
        else:
            out = []
            for a, a2 in cur:
                pieces = [(a, a2)]
                for b, b2 in iv:
                    nxt = []
                    for x, y in pieces:
                        if b2 <= x or b >= y:
                            nxt.append((x, y))
                            continue
                        if b > x:
                            nxt.append((x, b))
                        if b2 < y:
                            nxt.append((b2, y))
                    pieces = nxt
                out += pieces
            cur = out
    return cur or [], u, n


def hatch(B, polys, st, mask=None):
    """shading as quick parallel strokes (crossed when dark), each one stopping a little short of the edge or
    running a little past it.  polys: [(op, polygon)] (region_polys) or one polygon; a small region gets closer
    strokes"""
    if isinstance(polys, np.ndarray):
        polys = [('base', polys)]
    polys = [(op, p) for op, p in polys if len(p) >= 3]
    if not polys or polys[0][0] != 'base':
        return
    fl = st['flags']
    level = 'dark' if 'dark' in fl or 'cross' in fl else 'light' if 'light' in fl else 'medium'
    sp, cross = HATCH[level]
    if 'spacing' in st['kv']:
        sp = float(st['kv']['spacing'])
    else:
        allp = np.vstack([p for op, p in polys if op != 'minus'])
        ext = max(np.ptp(allp[:, 0]), np.ptp(allp[:, 1]))
        sp *= min(1.0, max(0.3, ext / 5.0))            # a small shape: closer strokes, the levels kept apart
    base = math.radians(float(st['kv'].get('angle', 45)))
    poly = polys[0][1]
    for ang0 in ([base, base - math.pi / 2] if cross else [base]):
        ang = ang0 + math.radians(E.rn(1.5))
        nrm = np.array([-math.sin(ang), math.cos(ang)])
        pr = poly @ nrm
        c = pr.min() + sp * (0.5 + 0.3 * float(E.RNG.uniform(-1, 1)))
        while c < pr.max():
            iv, u, n = spans(polys, c + E.rn(0.05 * sp), ang + math.radians(E.rn(1.2)))
            for a, b in iv:
                a2, b2 = a + abs(E.rn(0.08)) + 0.1, b - abs(E.rn(0.08)) - 0.1
                if b2 - a2 < 0.15:
                    continue
                cc = c * n
                seg = densify([cc + u * a2, cc + u * b2], 0.3)
                B.stroke(slide_path(seg, 0.25, True), st['col'], HATCH_PEN * B.pen, soft=True)
            c += sp * (1 + E.rn(0.08))


WASH_W = 0.9        # a highlighter's width, in x-heights


def wash(B, polys, col):
    """colouring in with a highlighter (fill=COLOR on a node, `hatch ... wash`): strokes back and forth across the
    shape a highlighter's width apart, stopping a little inside its edge; the colour lightened like a highlighter's"""
    polys = [(op, p) for op, p in polys if len(p) >= 3]
    if not polys or polys[0][0] != 'base':
        return
    c3 = np.array(col if col is not None else (0, 0, 0), float)
    lum = float(c3 @ [0.299, 0.587, 0.114])
    light = tuple(int(v) for v in np.round(c3 + (255 - c3) * (0.4 if lum < 170 else 0.0)))
    allp = np.vstack([p for op, p in polys if op != 'minus'])
    w = min(WASH_W, max(0.35, 0.45 * min(np.ptp(allp[:, 0]), np.ptp(allp[:, 1]))))
    ang = math.radians(10 + E.rn(4))
    nrm = np.array([-math.sin(ang), math.cos(ang)])
    pr = polys[0][1] @ nrm
    c = pr.min() + 0.42 * w
    runs, cur, k = [], [], 0
    while c <= pr.max() - 0.3 * w:
        iv, u, n = spans(polys, c + E.rn(0.04 * w), ang)
        iv = [(a + 0.32 * w, b - 0.32 * w) for a, b in iv if b - a > 0.7 * w]
        if len(iv) == 1:
            a, b = iv[0]
            seg = [c * n + u * a, c * n + u * b]
            cur += seg if k % 2 == 0 else seg[::-1]
            k += 1
        else:
            if cur:
                runs.append(cur)
            cur, k = [], 0
            for a, b in iv:
                runs.append([c * n + u * a, c * n + u * b])
        c += 0.78 * w * (1 + E.rn(0.05))
    if cur:
        runs.append(cur)
    if not runs and len(allp):
        m = allp.mean(0)
        runs = [[m - [0.01, 0], m + [0.01, 0]]]
    for r in runs:
        P = np.array(r, float)
        it = E.stroke_item([(float(x), float(y)) for x, y in P], thick=w, thin=w, color=light)
        it['wash'] = True
        it['soft'] = True
        B.box.items.append(it)
        B.grow(P[:, 0].min() - w / 2, P[:, 1].min() - w / 2, P[:, 0].max() + w / 2, P[:, 1].max() + w / 2)


# --------------------------------------------------------------------------- tracing a picture
TRACES = {}


def thin(m):
    """Zhang-Suen thinning of a boolean mask (one pixel wide skeleton)"""
    m = np.pad(m.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = m[:-2, 1:-1], m[:-2, 2:], m[1:-1, 2:]
            p5, p6, p7 = m[2:, 2:], m[2:, 1:-1], m[2:, :-2]
            p8, p9 = m[1:-1, :-2], m[:-2, :-2]
            c = m[1:-1, 1:-1]
            nb = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8) for i in range(8))
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            rm = (c == 1) & (nb >= 2) & (nb <= 6) & (A == 1) & cond
            if rm.any():
                c[rm] = 0
                changed = True
        if not changed:
            break
    return m[1:-1, 1:-1].astype(bool)


NB8 = [(-1, 0), (0, 1), (1, 0), (0, -1), (-1, 1), (1, 1), (1, -1), (-1, -1)]   # 4-neighbours first


def walk_paths(sk):
    """the skeleton as polylines (pixel (row, col) lists) between ends and junctions, with junction clusters:
    returns paths [(pts, end0_cluster, end1_cluster, closed)], cluster centres"""
    H, W = sk.shape
    k = np.ones((3, 3), np.float32)
    k[1, 1] = 0
    nb = cv2.filter2D(sk.astype(np.float32), -1, k, borderType=cv2.BORDER_CONSTANT)
    junc = sk & (nb >= 3)
    nj, jl = cv2.connectedComponents(junc.astype(np.uint8), connectivity=8)
    centres = [None] * nj
    for j in range(1, nj):
        ys, xs = np.nonzero(jl == j)
        centres[j] = (float(ys.mean()), float(xs.mean()))
    seg = sk & ~junc
    on = set(zip(*np.nonzero(seg)))
    seen = set()

    def nbrs(p):
        return [(p[0] + dy, p[1] + dx) for dy, dx in NB8 if (p[0] + dy, p[1] + dx) in on]

    def cluster_at(p):
        for dy, dx in NB8:
            y, x = p[0] + dy, p[1] + dx
            if 0 <= y < H and 0 <= x < W and jl[y, x]:
                return int(jl[y, x])
        return 0
    paths = []
    ends = [p for p in on if len(nbrs(p)) <= 1]
    ends.sort()

    def walk(start):
        path = [start]
        seen.add(start)
        cur = start
        while True:
            nx = [q for q in nbrs(cur) if q not in seen]
            if not nx:
                break
            cur = nx[0]
            seen.add(cur)
            path.append(cur)
        return path
    for p in ends:
        if p in seen:
            continue
        path = walk(p)
        paths.append((path, cluster_at(path[0]), cluster_at(path[-1]), False))
    for p in sorted(on):
        if p in seen:
            continue
        path = walk(p)                           # a loop with no end
        closed = len(path) > 4 and max(abs(path[-1][0] - path[0][0]), abs(path[-1][1] - path[0][1])) <= 1
        paths.append((path, cluster_at(path[0]) if not closed else 0, cluster_at(path[-1]) if not closed else 0,
                      closed))
    # junction pixels with no path around them (two clusters touching) are left out: they are a pixel or two
    return paths, centres


def merge_paths(paths, centres, spur):
    """attach path ends to their junction centres, drop short spurs, and join the two ends at a junction that
    continue each other best (a curve crossing an axis stays one stroke)"""
    P = []
    for pts, c0, c1, closed in paths:
        a = np.array(pts, float)[:, ::-1]                       # (x, y) pixels
        if c0:
            a = np.vstack([np.array(centres[c0])[::-1], a])
        if c1:
            a = np.vstack([a, np.array(centres[c1])[::-1]])
        L = arclen(a)[-1] if len(a) > 1 else 0.0
        if not closed and ((c0 == 0) != (c1 == 0)) and L < spur:
            continue                                            # a spur of the thinning
        P.append([a, c0, c1, closed])
    # pair ends at each junction
    at = {}
    for i, (a, c0, c1, closed) in enumerate(P):
        if closed:
            continue
        if c0:
            at.setdefault(c0, []).append((i, 0))
        if c1:
            at.setdefault(c1, []).append((i, 1))

    def outdir(i, e):
        a = P[i][0]
        if e == 0:
            q = a[min(len(a) - 1, 8)] - a[0]
        else:
            q = a[max(0, len(a) - 9)] - a[-1]
        return q / (np.hypot(*q) + 1e-9)
    link = {}
    for c, es in at.items():
        cand = []
        for x in range(len(es)):
            for y in range(x + 1, len(es)):
                if es[x][0] == es[y][0]:
                    continue
                d = float(outdir(*es[x]) @ outdir(*es[y]))   # -1: straight through
                if d < -0.8:
                    cand.append((d, es[x], es[y]))
        used = set()
        for d, ex, ey in sorted(cand):
            if ex in used or ey in used:
                continue
            used.add(ex)
            used.add(ey)
            link[ex] = ey
            link[ey] = ex
    out, done = [], set()

    def oriented(i, e_in):
        a = P[i][0]
        return a if e_in == 0 else a[::-1]
    for i in range(len(P)):
        if i in done:
            continue
        if P[i][3]:
            done.add(i)
            out.append((P[i][0], True))
            continue
        # walk back to a free end
        start, e = i, 0
        seen_back = {i}
        while (start, e) in link:
            j, ej = link[(start, e)]
            if j in seen_back:
                break
            seen_back.add(j)
            start, e = j, 1 - ej
        # now walk forward from (start, e)
        chain, cur, ein = [], start, e
        closed = False
        while True:
            done.add(cur)
            seg = oriented(cur, ein)
            chain.append(seg if not chain else seg[1:])
            nxt = link.get((cur, 1 - ein))
            if nxt is None:
                break
            if nxt[0] in done:
                closed = nxt[0] == start
                break
            cur, ein = nxt
        out.append((np.vstack(chain), closed))
    return out


def smooth_path(a, closed, sigma=1.2):
    if len(a) < 5:
        return a
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    if closed:
        ext = np.vstack([a[-r:], a, a[:r]])
        return np.c_[np.convolve(ext[:, 0], k, 'valid'), np.convolve(ext[:, 1], k, 'valid')]
    ext = np.vstack([np.repeat(a[:1], r, 0), a, np.repeat(a[-1:], r, 0)])
    s = np.c_[np.convolve(ext[:, 0], k, 'valid'), np.convolve(ext[:, 1], k, 'valid')]
    s[0], s[-1] = a[0], a[-1]
    return s


def paper_tone(lum):
    """the paper's brightness everywhere: a smooth surface (quadratic) fitted to the bright pixels, so a photo's
    vignette or an image model's paper tone is not taken for shading"""
    h, w = lum.shape
    f = 96.0 / max(h, w)
    sm = cv2.resize(lum, (max(8, int(w * f)), max(8, int(h * f))), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:sm.shape[0], 0:sm.shape[1]]
    X, Y = xx.ravel() / sm.shape[1] * 2 - 1, yy.ravel() / sm.shape[0] * 2 - 1
    A = np.c_[np.ones_like(X), X, Y, X * X, X * Y, Y * Y]
    v = sm.ravel().astype(np.float64)
    m = v >= np.percentile(v, 40)
    c = None
    for _ in range(5):
        if m.sum() < 12:
            break
        c, *_ = np.linalg.lstsq(A[m], v[m], rcond=None)
        r = v - A @ c
        m = r > -6
    if c is None:
        return np.full_like(lum, float(np.percentile(lum, 98)))
    yy, xx = np.mgrid[0:h, 0:w]
    X, Y = xx / w * 2 - 1, yy / h * 2 - 1
    surf = c[0] + c[1] * X + c[2] * Y + c[3] * X * X + c[4] * X * Y + c[5] * Y * Y
    return np.minimum(surf, 255.0).astype(np.float32)


def paper_mask(lum):
    """in a photo of a page (a notebook on a desk, a whiteboard in a room): the page, a little inside its edges, so
    the desk, the spiral, shadows and the page's own edge are not taken for lines.  None for a scan or a picture
    that is all page"""
    h, w = lum.shape
    f = 200.0 / max(h, w)
    sm = cv2.resize(lum, (max(8, int(w * f)), max(8, int(h * f))), interpolation=cv2.INTER_AREA)
    sm = cv2.morphologyEx(sm, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))  # no lines
    u8 = np.clip(sm, 0, 255).astype(np.uint8)
    t, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = u8 > t
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=4)
    if n < 2:
        return None
    j = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    pm = lab == j
    frac = float(pm.mean())
    if frac > 0.99 or frac < 0.2 or float(np.median(u8[pm])) - float(np.median(u8[~pm])) < 45:
        return None
    reach = np.zeros((pm.shape[0] + 2, pm.shape[1] + 2), np.uint8)       # holes in the page (big drawings) are page
    out = (~pm).astype(np.uint8)
    for y, x in ((0, 0), (0, pm.shape[1] - 1), (pm.shape[0] - 1, 0), (pm.shape[0] - 1, pm.shape[1] - 1)):
        if out[y, x]:
            cv2.floodFill(out, reach, (x, y), 2)
    pm = pm | (out == 1)
    k = max(3, int(round(0.025 * max(pm.shape)))) | 1
    pm = cv2.erode(pm.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(bool)
    return cv2.resize(pm.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(bool)


def _rows(cand, vertical):
    """letter-sized pieces grouped into rows (columns for vertical lettering): side by side, overlapping across"""
    def k(r):          # (along0, across0, along1, across1)
        return (r[2], r[1], r[4], r[3]) if vertical else (r[1], r[2], r[3], r[4])
    rows, used = [], set()
    for a in cand:
        if a[0] in used:
            continue
        row = [a]
        used.add(a[0])
        grew = True
        while grew:
            grew = False
            ks = [k(r) for r in row]
            p0, q0, p1, q1 = min(x[0] for x in ks), min(x[1] for x in ks), max(x[2] for x in ks), max(x[3] for x in ks)
            hmax = max(x[3] - x[1] for x in ks)
            for b in cand:
                if b[0] in used:
                    continue
                kb = k(b)
                ov = min(q1, kb[3]) - max(q0, kb[1])
                gap = max(kb[0] - p1, p0 - kb[2])
                if ov > 0.35 * min(kb[3] - kb[1], q1 - q0) and gap < 0.9 * max(hmax, kb[3] - kb[1]):
                    row.append(b)
                    used.add(b[0])
                    grew = True
        if len(row) >= (3 if vertical else 2):
            rows.append(row)
    return rows


def text_groups(line, h, w):
    """components that look like lettering: letter-sized pieces standing in rows (two or more close together, or
    three or more stacked for lettering turned on its side), words of one label joined, with the small or thin pieces
    inside a row's box (i, l, dots, accents, scripts, a minus sign).  Returns (boxes [x0, y0, x1, y1] in pixels, then
    lone letter-sized pieces as [x0, y0, x1, y1, '?'] - a letter or a marker, left in; label image; ids of the
    lettering's components)"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(line.astype(np.uint8), connectivity=8)
    S = max(h, w)
    cand = []
    for j in range(1, n):
        x, y, ww, hh, area = st[j]
        lo, hi = min(ww, hh), max(ww, hh)
        if not (0.006 * S <= hi <= 0.06 * S and lo >= 0.3 * hi):
            continue
        dens = area / float(ww * hh)
        if 0.08 <= dens <= 0.85:
            cand.append([j, x, y, x + ww, y + hh])
    rows = _rows(cand, False)
    taken = {r[0] for row in rows for r in row}
    rows += _rows([c for c in cand if c[0] not in taken], True)
    singles = []
    if rows:                                  # lone pieces as tall as the lettering: a letter, or a marker?
        hr = float(np.median([min(max(r[3] for r in row) - min(r[1] for r in row),
                                  max(r[4] for r in row) - min(r[2] for r in row)) for row in rows]))
        taken = {r[0] for row in rows for r in row}
        singles = [c[1:] for c in cand if c[0] not in taken and 0.6 * hr <= max(c[3] - c[1], c[4] - c[2]) <= 1.5 * hr]
    boxes = []
    for row in rows:
        boxes.append([min(r[1] for r in row), min(r[2] for r in row), max(r[3] for r in row),
                      max(r[4] for r in row), [r[0] for r in row]])
    merged = True                             # words of one label: same line, a word space apart
    while merged:
        merged = False
        for a in boxes:
            for b in boxes:
                if a is b:
                    continue
                ha, hb = a[3] - a[1], b[3] - b[1]
                ov = min(a[3], b[3]) - max(a[1], b[1])
                gap = max(b[0] - a[2], a[0] - b[2])
                if ov > 0.5 * min(ha, hb) and gap < 1.5 * max(ha, hb) and a[2] - a[0] >= 0.5 * ha \
                        and b[2] - b[0] >= 0.5 * hb:
                    a[:4] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    a[4] += b[4]
                    boxes.remove(b)
                    merged = True
                    break
            if merged:
                break
    ids = [j for b in boxes for j in b[4]]
    out = []
    for x0, y0, x1, y1, _ in boxes:
        hm = min(x1 - x0, y1 - y0)
        grew = True
        while grew:                           # thin and small pieces inside it: i, l, minus signs, dots, scripts
            grew = False
            for j in range(1, n):
                x, y, ww, hh, area = st[j]
                if j in ids or max(ww, hh) > 1.5 * hm + 2:
                    continue
                cx, cy = x + ww / 2, y + hh / 2
                mx = 0.8 * hm if hh <= 0.35 * ww else 0.4 * hm            # a minus sign before a word
                my = 0.55 * hm if cx > x1 - 0.3 * (x1 - x0) and max(ww, hh) <= 0.7 * hm else 0.25 * hm   # scripts
                if x0 - mx <= cx <= x1 + mx and y0 - my <= cy <= y1 + my:
                    ids.append(j)
                    x0, x1, y0, y1 = min(x0, x), max(x1, x + ww), min(y0, y), max(y1, y + hh)
                    grew = True
        out.append([x0, y0, x1, y1])
    boxes = out + [list(c) + ['?'] for c in singles]
    return boxes, lab, ids


def trace(name, crop=None, trim=True, max_side=1400, notext=False):
    """a picture as line art: strokes (polylines in units of the picture's width, y up), solid blobs (small filled
    shapes: dots, stars, arrowheads), shaded areas with how dark they are, and where its lettering is.  Gradients,
    paper tone and texture and colour fills are not lines; a shaded area becomes hatching when it is drawn.
    notext: the lettering is left out (the labels are written again in the hand: `text` lines)"""
    path = find_file(name)
    if path is None:
        raise FileNotFoundError(f'figure {name!r} not found in {E.FIG_DIRS}')
    key = (os.path.abspath(path), os.path.getmtime(path), crop, trim, max_side, notext)
    if key in TRACES:
        return TRACES[key]
    im = E.fig_image(name, {'crop': crop, 'trim': trim})
    a = np.asarray(im.convert('RGB')).astype(np.float32)
    h, w = a.shape[:2]
    f = min(1.0, max_side / max(h, w))
    if f < 1:
        a = cv2.resize(a, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
        h, w = a.shape[:2]
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    sat = a.max(2) - a.min(2)
    page = paper_mask(lum)                    # a photo: only what is on the page
    if page is not None:
        lum = np.where(page, lum, float(np.percentile(lum[page], 90))).astype(np.float32)
        sat = np.where(page, sat, 0).astype(np.float32)
    paper = paper_tone(lum)
    ks = int(max(15, round(0.025 * max(h, w)))) | 1
    bg = cv2.morphologyEx(lum, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ks, ks)))
    dark = np.clip(bg - lum, 0, 255)
    line = dark > float(np.clip(0.55 * np.percentile(dark, 99.5), 45, 70))    # faint pencil in a dim photo too
    n, lab, stats, _ = cv2.connectedComponentsWithStats(line.astype(np.uint8), connectivity=8)
    small = np.zeros(n, bool)
    small[1:] = stats[1:, cv2.CC_STAT_AREA] < 5
    line &= ~small[lab]
    tboxes, tlab, tids = text_groups(line, h, w)
    if notext and tids:
        isx = np.zeros(tlab.max() + 1, bool)
        isx[tids] = True
        line &= ~isx[tlab]
    texts = [(x0 / w, (h - y1) / w, x1 / w, (h - y0) / w, bool(t)) for x0, y0, x1, y1, *t in tboxes]   # (..., a lone mark)
    # solid blobs: much thicker than the lines
    dt = cv2.distanceTransform(line.astype(np.uint8), cv2.DIST_L2, 3)
    sk0 = thin(line)
    hw = float(np.median(dt[sk0])) if sk0.any() else 1.0
    core = dt > max(3.0, 2.6 * hw)
    blobs = []
    if core.any():
        nb_, bl, bst, _ = cv2.connectedComponentsWithStats(core.astype(np.uint8), connectivity=8)
        grown = np.zeros_like(line)
        for j in range(1, nb_):
            r = int(math.ceil(dt[bl == j].max())) + 1
            x, y, ww, hh = bst[j, :4]
            y0_, y1_, x0_, x1_ = max(0, y - r), min(h, y + hh + r), max(0, x - r), min(w, x + ww + r)
            sub = cv2.dilate((bl[y0_:y1_, x0_:x1_] == j).astype(np.uint8),
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(bool)
            sub &= line[y0_:y1_, x0_:x1_]
            grown[y0_:y1_, x0_:x1_] |= sub
        nb2, bl2, bst2, _ = cv2.connectedComponentsWithStats(grown.astype(np.uint8), connectivity=8)
        for j in range(1, nb2):
            m = bl2 == j
            if m.sum() > 0.02 * h * w:                 # a big solid area: shading, not a blob
                continue
            cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            blobs.append({'mask': m[bst2[j, 1]:bst2[j, 1] + bst2[j, 3], bst2[j, 0]:bst2[j, 0] + bst2[j, 2]],
                          'x': int(bst2[j, 0]), 'y': int(bst2[j, 1])})
            line &= ~m
    # shaded areas (grey or coloured fills, not lines)
    near_line = cv2.dilate(line.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    fillm = (((paper - lum) > 14) | (sat > 40)) & ~near_line
    fillm = cv2.morphologyEx(fillm.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)).astype(bool)
    fills = []
    nf, fl, fst, _ = cv2.connectedComponentsWithStats(fillm.astype(np.uint8), connectivity=4)
    tone_all = cv2.GaussianBlur(paper - lum, (0, 0), 1.0)
    grad = np.hypot(cv2.Sobel(tone_all, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(tone_all, cv2.CV_32F, 0, 1, ksize=3)) / 4
    for j in range(1, nf):
        if fst[j, cv2.CC_STAT_AREA] < 0.003 * h * w:
            continue
        m = fl == j
        x_, y_, w_, h_ = fst[j, :4]
        sub = np.pad(m[y_:y_ + h_, x_:x_ + w_], 1).astype(np.uint8)
        if cv2.distanceTransform(sub, cv2.DIST_L2, 3).max() < max(4.0, 0.006 * max(h, w)):
            continue                      # thin: a faint line, not a shaded area
        edge = m & ~cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        free = edge & ~cv2.dilate(near_line.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        tone = float(np.median(paper[m] - lum[m]))
        if page is not None and (m & ~cv2.erode(page.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)).any():
            continue                      # in a photo, from the page's edge: a shadow on the page
        if free.sum() > 0.3 * edge.sum() and float(np.median(grad[free])) < max(1.5, 0.08 * tone):
            continue                      # no edge of its own: a soft gradient or glow, not a shaded shape
        if np.median(sat[m]) > 40:
            tone = max(tone, 60.0)
        level = 'light' if tone < 35 else 'medium' if tone < 80 else 'dark'
        fills.append({'mask': cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)), 'level': level})
    # strokes
    sk = thin(line)
    paths, centres = walk_paths(sk)
    merged = merge_paths(paths, centres, spur=1.5 * hw + 2)
    strokes = []
    for pts, closed in merged:
        if len(pts) < 2:
            pts = np.vstack([pts, pts])
        ys, xs = np.clip(pts[:, 1].astype(int), 0, h - 1), np.clip(pts[:, 0].astype(int), 0, w - 1)
        width = 2 * float(np.median(dt[ys, xs])) if len(pts) else 2 * hw
        sm = smooth_path(pts, closed)
        if len(sm) > 3:
            ap = cv2.approxPolyDP(sm.astype(np.float32).reshape(-1, 1, 2), 0.6, closed).reshape(-1, 2)
            if closed:
                ap = np.vstack([ap, ap[:1]])
        else:
            ap = sm
        q = np.c_[ap[:, 0] / w, (h - ap[:, 1]) / w]
        strokes.append({'pts': q, 'closed': closed, 'heavy': width > 1.7 * 2 * hw, 'len': arclen(ap)[-1] / w})
    tr = {'strokes': strokes, 'blobs': blobs, 'fills': fills, 'w': w, 'h': h, 'aspect': h / w, 'pen_px': 2 * hw,
          'texts': texts}
    TRACES[key] = tr
    return tr


def field(rng_amp, scales):
    """a smooth random displacement (x-heights) of the plane: a few slow waves; nearby points move together, so
    the traced lines bend freehand while their junctions stay joined"""
    waves = []
    for lam, amp in scales:
        for _ in range(3):
            ang = float(E.RNG.uniform(0, math.pi))
            k = 2 * math.pi / (lam * (0.8 + 0.4 * float(E.RNG.uniform())))
            waves.append((k * math.cos(ang), k * math.sin(ang), float(E.RNG.uniform(0, 2 * math.pi)),
                          float(E.RNG.uniform(0, 2 * math.pi)), amp * rng_amp / math.sqrt(3)))

    def f(Q):
        dx = np.zeros(len(Q))
        dy = np.zeros(len(Q))
        for kx, ky, p1, p2, amp in waves:
            ph = Q[:, 0] * kx + Q[:, 1] * ky
            dx += amp * np.sin(ph + p1)
            dy += amp * np.sin(ph + p2)
        return Q + np.c_[dx, dy]
    return f


def inside(Q, rects):
    m = np.zeros(len(Q), bool)
    for x0, y0, x1, y1 in rects:
        m |= (Q[:, 0] >= x0) & (Q[:, 0] <= x1) & (Q[:, 1] >= y0) & (Q[:, 1] <= y1)
    return m


def runs(Q, keep):
    out, cur = [], []
    for q, k in zip(Q, keep):
        if k:
            cur.append(q)
        elif cur:
            out.append(np.array(cur))
            cur = []
    if cur:
        out.append(np.array(cur))
    return [r for r in out if len(r) >= 2]


def dashes(Qs, open_):
    """which strokes of a traced picture are dashes of a dashed line: short, straight, and with another such stroke
    just beyond an end, along the same course"""
    info = []
    for Q, o in zip(Qs, open_):
        L = arclen(Q)[-1] if len(Q) > 1 else 0.0
        ok = o and 0.15 < L < 3.0 and np.hypot(*(Q[-1] - Q[0])) > 0.93 * L
        u = (Q[-1] - Q[0]) / max(L, 1e-9) if ok else None
        info.append((ok, L, u))
    out = [False] * len(Qs)
    for i, (ok, L, u) in enumerate(info):
        if not ok:
            continue
        for j, (ok2, L2, u2) in enumerate(info):
            if j == i or not ok2 or abs(float(u @ u2)) < 0.95:
                continue
            gap = min(np.hypot(*(Qs[i][e] - Qs[j][f])) for e in (0, -1) for f in (0, -1))
            v = Qs[j][len(Qs[j]) // 2] - Qs[i][len(Qs[i]) // 2]
            if gap < 1.2 * max(L, L2) and abs(v[0] * u[1] - v[1] * u[0]) < 0.25:
                out[i] = True
                break
    return out


def redash(Q):
    """a dash of a traced dashed line (a drawing program makes them all alike) gets ends a little longer or
    shorter, as each dash of a hand-drawn line comes out"""
    L = arclen(Q)[-1]
    m = min(0.3, 0.3 * L)
    return overshoot(Q, max(-m, min(m, E.rn(0.15) * L)), max(-m, min(m, E.rn(0.15) * L)))


def draw_traced(B, tr, rect, P, sx, sy, st, erases):
    """the traced picture redrawn in the writer's pen inside rect (data coordinates)"""
    X0, Y0, X1, Y1 = rect
    w, h = tr['w'], tr['h']
    # picture units (x in 0..1, y in 0..h/w) -> data -> paper
    ux, uy = (X1 - X0), (Y1 - Y0) / (h / w)

    def to_data(q):
        return np.c_[X0 + q[:, 0] * ux, Y0 + q[:, 1] * uy]

    px_xh = abs(P(X1, 0)[0] - P(X0, 0)[0]) / w            # x-heights per picture pixel
    f = field(1.0, [(14.0, E.HAND['line_slide'] * 0.9), (3.0, 0.035)])
    col = st['col']
    todo = []
    for s in tr['strokes']:
        d = to_data(s['pts'])
        segs = runs(d, ~inside(d, erases)) if erases else [d]
        for dseg in segs:
            Q = np.array([P(x, y) for x, y in dseg], float)
            Q = densify(Q, 0.25)
            if s['closed'] and len(segs) == 1 and arclen(Q)[-1] > 2.0:
                Q = reloop(Q)
            todo.append((Q, s))
    dash = dashes([Q for Q, s in todo], [not s['closed'] for Q, s in todo])
    for (Q, s), dq in zip(todo, dash):
        if dq:
            Q = redash(Q)
        Q = f(Q)
        B.stroke(Q, col)
        if s['heavy']:
            sl = arclen(Q)
            off = np.interp(sl, *E.slide(max(sl[-1], 1e-3), 0.03, 2.0)) + 0.35 * B.pen
            B.stroke(Q + normals(Q) * off[:, None], col)
    pen_px = max(1.0, B.pen / px_xh)
    for bl in tr['blobs']:
        m = bl['mask'].astype(np.uint8)
        step = max(1, int(round(0.8 * pen_px)))
        k = 0
        while m.any() and k < 12:
            cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
            for c in cs:
                c = c.reshape(-1, 2).astype(float)
                q = np.c_[(c[:, 0] + bl['x'] + 0.5) / w, (h - (c[:, 1] + bl['y'] + 0.5)) / w]
                d = to_data(q)
                if erases and inside(d, erases).all():
                    continue
                Q = np.array([P(x, y) for x, y in d], float)
                if len(Q) == 1:
                    Q = np.vstack([Q, Q + 0.01])
                else:
                    Q = np.vstack([Q, Q[:1]])
                B.stroke(f(Q), col)
            m = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * step + 1, 2 * step + 1)))
            k += 1
    for fi in tr['fills']:
        hatch_mask(B, fi, tr, to_data, P, px_xh, dict(st, flags={fi['level']}), erases, f)


def reloop(Q):
    """a traced closed line drawn like a hand closes a loop: from a random point, a little past the start"""
    n = len(Q) - 1
    i = int(E.RNG.integers(0, max(1, n)))
    R = np.vstack([Q[i:-1], Q[:i + 1]])
    s = arclen(R)
    extra = 0.18 + abs(E.rn(0.12))
    j = int(np.searchsorted(s, extra))
    tail = R[1:j + 1].copy()
    if len(tail):
        tail += normals(R[1:j + 1]) * (np.linspace(0, 1, len(tail)) * (0.05 + abs(E.rn(0.04))))[:, None]
    return np.vstack([R, tail]) if len(tail) else R


def hatch_mask(B, fi, tr, to_data, P, px_xh, st, erases, f):
    """hatching inside a traced shaded area: lines across the paper, kept where they run inside the area"""
    m = fi['mask'].astype(bool)
    w, h = tr['w'], tr['h']
    sp, cross = HATCH[fi['level']]
    ys, xs = np.nonzero(m)
    if not len(xs):
        return
    for ang0 in ([math.pi / 4, -math.pi / 4] if cross else [math.pi / 4]):
        ang = ang0 + math.radians(E.rn(1.5))
        u = np.array([math.cos(ang), -math.sin(ang)])          # in pixel coordinates (y down)
        nrm = np.array([-u[1], u[0]])
        pr = xs * nrm[0] + ys * nrm[1]
        spx = sp / px_xh
        c = pr.min() + spx * 0.5
        along = xs * u[0] + ys * u[1]
        a0, a1 = along.min() - 2, along.max() + 2
        while c < pr.max():
            t = np.arange(a0, a1, 0.7)
            px = c * nrm[0] + t * u[0]
            py = c * nrm[1] + t * u[1]
            ok = (px >= 0) & (px < w - 0.5) & (py >= 0) & (py < h - 0.5)
            inside_ = np.zeros(len(t), bool)
            inside_[ok] = m[py[ok].round().astype(int), px[ok].round().astype(int)]
            edges = np.flatnonzero(np.diff(np.r_[0, inside_.astype(np.int8), 0]))
            for s0, s1 in zip(edges[0::2], edges[1::2]):
                if (s1 - s0) * 0.7 * px_xh < 0.25:
                    continue
                q = np.c_[px[s0:s1] / w, (h - py[s0:s1]) / w]
                q = q[[0, -1]]
                d = to_data(q)
                Q = np.array([P(x, y) for x, y in d], float)
                v = Q[1] - Q[0]
                Lq = float(np.hypot(*v))
                if Lq < 0.25:
                    continue
                v /= Lq
                Q = np.vstack([Q[0] + v * (abs(E.rn(0.08)) + 0.08), Q[1] - v * (abs(E.rn(0.08)) + 0.08)])
                if erases and inside(np.array([[x, y] for x, y in d]), erases).any():
                    continue
                B.stroke(f(slide_path(densify(Q, 0.3), 0.25, True)), st['col'], HATCH_PEN * B.pen, soft=True)
            c += spx * (1 + E.rn(0.08))


# --------------------------------------------------------------------------- preview with a grid
def grid_overlay(img, info, XH, X, Y, n=10):
    """light grid lines and their data values over a drawn figure (to place labels and erase boxes)"""
    from PIL import ImageDraw
    x0, x1, y0, y1 = info['view']
    d = ImageDraw.Draw(img)
    W, H = info['W'] * XH, info['H'] * XH
    ox, oy = X + info['ox'] * XH, Y - info['oy'] * XH          # bottom-left of the drawing area (page px)
    for i in range(n + 1):
        gx = ox + W * i / n
        gy = oy - H * i / n
        d.line([(gx, oy), (gx, oy - H)], fill=(120, 170, 255), width=1)
        d.line([(ox, gy), (ox + W, gy)], fill=(120, 170, 255), width=1)
        d.text((gx + 2, oy + 2), f'{x0 + (x1 - x0) * i / n:.3g}', fill=(40, 90, 220))
        d.text((ox - 30, gy - 6), f'{y0 + (y1 - y0) * i / n:.3g}', fill=(40, 90, 220))
    return img


def preview(b, xh_mm, colw, out, dpi=300):
    """draw the figure of block b alone, at the sheet's handwriting size (x-height xh_mm) and its width in a column
    colw x-heights wide: out (the figure) and out_grid.png (the same with the column's width and a grid of the
    sketch's own coordinates, to place labels and erase boxes).  Returns the problems found (E.WARN['sketch'],
    missing glyphs)."""
    from PIL import Image, ImageDraw
    E.reset_warnings()
    S = shape(b, E.C('body'), 1.0, None)
    box, info = build_fit(S, colw * b[2])
    XH = xh_mm * dpi / 25.4
    pad = 1.2 * XH
    W = int(max(colw, box.w) * XH + 2 * pad + 60)
    H = int(box.h * XH + 2 * pad + 40)
    X, Y = 60 + pad + (colw - box.w) / 2 * XH, pad + box.h * XH
    cv = E.Canvas(W, H, XH)
    cv.draw_box(box, X, Y)
    img = Image.fromarray(cv.compose())
    img.save(out, dpi=(dpi, dpi))
    g = img.copy()
    d = ImageDraw.Draw(g)
    d.rectangle([60 + pad, 2, 60 + pad + colw * XH, H - 3], outline=(250, 170, 60))          # the column
    grid_overlay(g, info, XH, X, Y)
    g.save(out.rsplit('.', 1)[0] + '_grid.png', dpi=(dpi, dpi))
    probs = sorted(E.WARN['sketch'])
    if E.WARN['missing']:
        probs.append('no glyph for ' + ''.join(sorted(E.WARN['missing'])) + ' (labels: add them to the template)')
    for t in sorted(set(info.get('touch', []))):
        probs.append(f'label "{t}" touches a line or another label: move it (text x y), give it room (a bigger '
                     f'cell or node w=), or set its side (above, below-left, ...)')
    return probs


def starter(name):
    """a .sketch to start a hand-drawn version of the picture `name`: the picture traced without its lettering,
    and where the lettering was, as `text` lines to fill in with the words read from the picture"""
    tr = trace(name, notext=True)
    asp = tr['aspect']
    L = [f'# hand-drawn from {name} (references/figures.md).  The picture is traced in the writer\'s pen, without its',
         '# lettering. Write every label again: read it in the picture, put the words in a text line below and remove',
         '# the "#". Coordinates: x from 0 (left) to 1 (right), y from 0 (bottom) up; the _grid.png preview shows them.',
         f'view 0 1 0 {asp:.3f}', f'image "{name}" notext', '']
    words = [t for t in tr['texts'] if not t[4]]
    lone = [t for t in tr['texts'] if t[4]]
    if words:
        L.append('# lettering found (left out of the drawing):')
        for x0, y0, x1, y1, _ in sorted(words, key=lambda t: (-t[3], t[0])):
            L.append(f'# text {(x0 + x1) / 2:.3f} {(y0 + y1) / 2:.3f} "..."      # was at x {x0:.3f}-{x1:.3f}, '
                     f'y {y0:.3f}-{y1:.3f}')
    if lone:
        L.append('# single marks the size of a letter (still drawn). If one is a letter, erase it and write it:')
        for x0, y0, x1, y1, _ in sorted(lone, key=lambda t: (-t[3], t[0])):
            m = 0.004
            L.append(f'# erase {x0 - m:.3f} {y0 - m:.3f} {x1 + m:.3f} {y1 + m:.3f}')
            L.append(f'# text {(x0 + x1) / 2:.3f} {(y0 + y1) / 2:.3f} "..."')
    return '\n'.join(L) + '\n', len(words), len(lone)
