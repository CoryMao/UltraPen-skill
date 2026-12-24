"""hwcs_mixed - practice lines that mix Chinese with English and formulas.

Nobody's lines of English alone show how they set English words between Chinese characters.  When a sheet mixes the
two, plan_template.py takes a few such lines from it (pick), and calibrate.py reads them back (measure):
  the room between two Chinese characters, between Chinese and English, between Chinese and a formula, between two
  English words there; how large the characters are next to the letters; how much the English words vary.
The results go to LIB/style.json, sections "cjk" and "mixed" (the same keys as in config.json).

Reading a line: its characters, words and punctuation are known, and so is their order.  The ink is cut into its
connected pieces, left to right, and a dynamic program hands a run of neighbouring pieces to each of them so that the
sizes, heights, shapes and gaps fit best.  The engine's own rendering of the line is read in the same way, and the
gaps are compared one by one, so what a character's shape does to a gap cancels.
"""
import math, re
import numpy as np
import cv2
import hwcs_engine as E

MIN_PLACES = 10            # places on the sheet where a Chinese character stands next to an English word
LINES = 6                  # practice lines
MAX_W = 40.0               # estimated width in x-heights (the ruled line is 45 long)
WORD = re.compile(r"\s+|[A-Za-z0-9]+(?:[-'./][A-Za-z0-9]+)*%?|.")
PLAIN_TEX = {'to': '→', 'infty': '∞', 'le': '≤', 'leq': '≤', 'ge': '≥', 'geq': '≥', 'ne': '≠', 'neq': '≠', 'pm': '±'}
# value: (section, lowest, highest) - what is measured, and the range it is kept in
RANGE = {'gap': ('cjk', 0.0, 0.6), 'size': ('cjk', 0.75, 1.3), 'cjk_latin': ('mixed', 0.05, 1.3),
         'cjk_math': ('mixed', 0.05, 1.4), 'word_space': ('mixed', 0.25, 1.6), 'word_size': ('mixed', 0.01, 0.1),
         'word_dy': ('mixed', 0.01, 0.12)}
EVIDENCE = {'gap': 'han_room', 'size': 'han_size', 'cjk_latin': 'mixed_room', 'cjk_math': 'mixed_math',
            'word_space': 'mixed_words', 'word_size': 'mixed_size', 'word_dy': 'mixed_bounce'}
NEED = {'gap': 8, 'size': 8, 'cjk_latin': 5, 'cjk_math': 4, 'word_space': 4, 'word_size': 8, 'word_dy': 8}


# --------------------------------------------------------------------------- the sheet's own mixed lines
def plain_math(tex):
    """a formula that can be printed as plain text ('n', 'x = a+b', 'n → ∞'), or None"""
    s = re.sub(r'\\([A-Za-z]+)', lambda m: E.GREEK.get(m.group(1)) or PLAIN_TEX.get(m.group(1)) or '\\', tex).strip()
    return s if re.fullmatch(r'[A-Za-zα-ωΓ-Ω0-9=+\-<>()≤≥≠→∞±, ]{1,12}', s) else None


def tokens(markup):
    """[(kind, text)] - h: a Chinese character, w: an English word or a number, p: punctuation, m: a simple formula
    (its LaTeX), x: anything a practice line cannot hold"""
    out = []
    for kind, content, _, _ in E.parse_inline(markup):
        if kind == 'math':
            out.append(('m' if plain_math(content) else 'x', content))
            continue
        for t in WORD.findall(content):
            if not t.strip():
                continue
            c = t[0]
            k = 'h' if E.is_han(c) else 'w' if c.isascii() and c.isalnum() else \
                'p' if c in '，。、；：？！（）,.;:?!()' else 'x'
            out.append((k, t))
    return out


def english(t):
    return t[0] == 'w' and sum(c.isalpha() for c in t[1]) >= 2


def join(toks, plain=False):
    """the tokens as markup, or as the text printed above the ruled line"""
    out = ''
    for i, (k, t) in enumerate(toks):
        a = toks[i - 1][0] if i else ''
        if k in 'wm' and a in ('w', 'm') or plain and a and ({k, a} <= set('hwm')) and k + a != 'hh':
            out += ' '
        out += t if k != 'm' else (plain_math(t) if plain else f'${t}$')
    return out


def counts(toks):
    """neighbours by kind: Chinese-English, English-English, Chinese-formula, Chinese-Chinese"""
    c = {'hw': 0, 'ww': 0, 'hm': 0, 'hh': 0}
    for a, b in zip(toks, toks[1:]):
        k = ''.join(sorted(a[0] + b[0]))
        if k in c and all(t[0] != 'w' or english(t) for t in (a, b)):
            c[k] += 1
    return c


def places(markups):
    """how often Chinese and English touch on the sheet"""
    return sum(counts(tokens(m))['hw'] for m in markups)


def width(toks):
    """roughly, in x-heights"""
    w = {'h': lambda t: 2.15, 'p': lambda t: 0.9, 'w': lambda t: 0.5 + 0.85 * len(t),
         'm': lambda t: 0.6 + 0.95 * len(plain_math(t).replace(' ', ''))}
    return sum(w[k](t) for k, t in toks)


def pick(markups, n=LINES):
    """up to n lines (markup) from the paragraphs of a sheet: they start after punctuation, hold Chinese, English and
    if possible formulas, and together show each kind of neighbours often enough"""
    cands = []
    for bi, m in enumerate(markups):
        toks = tokens(m)
        for i in range(len(toks)):
            if toks[i][0] in 'px' or (i and toks[i - 1][0] not in 'px'):
                continue
            for j in range(i + 4, len(toks) + 1):
                t = toks[i:j]
                if any(k == 'x' for k, _ in t) or width(t) > MAX_W:
                    break
                nxt = toks[j] if j < len(toks) else ('p', '')
                marks = [x for k, x in t if k == 'p']
                if t[-1][0] == 'p' or width(t) < 14 or (t[-1][0] == 'w' and nxt[0] == 'w') or \
                        sum(x in '（(' for x in marks) != sum(x in '）)' for x in marks):
                    continue
                c = counts(t)
                if c['hw'] and sum(k == 'h' for k, _ in t) >= 4:
                    cands.append((bi, i, j, t, c, 1.0 if nxt[0] == 'p' else 0.6))
    want = {'hw': 16, 'ww': 8, 'hm': 7, 'hh': 24}
    value = {'hw': 1.0, 'ww': 2.0, 'hm': 0.7, 'hh': 0.3}
    got, out = dict.fromkeys(want, 0), []

    def gain(c):
        bi, i, j, t, n_, clause = c
        if any(b == bi and i < e and s < j for b, s, e, _ in out):
            return -1.0
        g = sum(value[k] * (min(n_[k], max(0, want[k] - got[k])) + 0.15 * n_[k]) for k in want)
        return g * clause * (0.7 if any(b == bi for b, *_ in out) else 1.0)
    while len(out) < n and cands:
        best = max(cands, key=gain)
        if gain(best) <= 0:
            break
        out.append(best[:3] + (best[3],))
        for k in got:
            got[k] += best[4][k]
    return [join(t) for _, _, _, t in out], got


# --------------------------------------------------------------------------- reading a written line
class Unit:
    """one character, word, punctuation mark or formula of a line: where its ink is (x-heights, y up from the
    baseline), None where the line could not be followed"""

    def __init__(self, kind, text, l, r, bot, top, shape=None):
        self.kind, self.text, self.l, self.r, self.bot, self.top, self.shape = kind, text, l, r, bot, top, shape


def stand_ins(text):
    """printed shapes for the Chinese characters the library has no glyph for yet: something to look for"""
    lib, new = E.LIB, False
    em = (getattr(lib, 'cjk', None) or (1.96,))[0]
    for ch in dict.fromkeys(text):
        if E.is_han(ch) and not lib.has(ch):
            r = E.printed(ch)
            if r is not None:
                a, _, bottom = r
                lib._add(E.make_var(ch, a, a.shape[0] + bottom * 200, 200 / em, 'Y', f'print-{ord(ch):x}'), 1.0)
                new = True
    if new:
        lib._finalize()


def line_items(text):
    """the glyphs of a line as the engine sets it: [(x offset, item)]"""
    x, out = 0.0, []
    for k, (b, gap) in enumerate(E.para_chunks(text, color=(0, 0, 0))):
        x += gap if k else 0.0
        out += [(x, it) for it in b.items]
        x += b.w
    return out


def expected(text, desc):
    """the units of a line with the size and place the engine gives them, or None (a glyph is missing)"""
    E.RNG = np.random.default_rng(3)
    E.LIB.last = {}
    toks, items = tokens(text), line_items(text)
    n = [len(plain_math(t).replace(' ', '')) if k == 'm' else len(t) for k, t in toks]
    if sum(n) != len(items) or any(it['k'] != 'g' for _, it in items) or any(k == 'x' for k, _ in toks):
        return None
    out, i = [], 0
    for (k, t), m in zip(toks, n):
        boxes = []
        for x, it in items[i:i + m]:
            v, s = it['v'], it['s']
            l, r, b, tp = E.cjk_ink(v)
            sh = it['sh']
            lean = (min(b * s * sh, tp * s * sh), max(b * s * sh, tp * s * sh))
            boxes.append((x + it['x'] + l * s * it['sx'] + min(0, lean[0]), x + it['x'] + r * s * it['sx'] + lean[1],
                          it['y'] + b * s, it['y'] + tp * s, v))
        l, r = min(b[0] for b in boxes), max(b[1] for b in boxes)
        bot, top = min(b[2] for b in boxes), max(b[3] for b in boxes)
        S = 24.0                                     # the unit's picture, for the comparison of shapes
        W, H = max(2, int((r - l) * S) + 1), max(2, int((top - bot) * S) + 1)
        pic = np.zeros((H, W), np.float32)
        for b in boxes:
            a = b[4].A > 0.25
            ys, xs = np.where(a.any(1))[0], np.where(a.any(0))[0]
            if len(ys) == 0:
                continue
            a = a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1].astype(np.float32)
            w, h = max(1, int((b[1] - b[0]) * S)), max(1, int((b[3] - b[2]) * S))
            x0, y0 = int((b[0] - l) * S), int((top - b[3]) * S)
            a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)[:H - y0, :W - x0]
            pic[y0:y0 + a.shape[0], x0:x0 + a.shape[1]] = np.maximum(pic[y0:y0 + a.shape[0], x0:x0 + a.shape[1]], a)
        out.append(Unit(k, t, l, r, bot, top, desc(pic > 0.3)))
        i += m
    return out


def pieces(n, xh, thr=0.5):
    """connected pieces of ink, left to right by their middle: [x0, x1, y0, y1, mask]"""
    cnt, lab, st, _ = cv2.connectedComponentsWithStats((n < thr).astype(np.uint8), connectivity=8)
    out = []
    for i in range(1, cnt):
        x, y, w, h, a = st[i]
        if a >= max(4, (0.05 * xh) ** 2):
            out.append((x, x + w, y, y + h, lab[y:y + h, x:x + w] == i))
    return sorted(out, key=lambda p: p[0] + p[1])


def follow(ps, exp, xh, base, han, desc):
    """hand the pieces to the units: (cost, [(first piece, last piece + 1, unit cost) or None per unit])"""
    N, K = len(ps), len(exp)
    x0, x1 = np.array([p[0] for p in ps]) / xh, np.array([p[1] for p in ps]) / xh
    up = lambda p, y: (base((p[0] + p[1]) / 2) - y) / xh
    lo, hi = np.array([up(p, p[3]) for p in ps]), np.array([up(p, p[2]) for p in ps])
    right = np.concatenate([[-9.0], np.maximum.accumulate(x1)])
    big = np.array([float(p[4].sum()) for p in ps]) / xh ** 2
    seen = {}

    def picture(i, j):
        if (i, j) not in seen:
            X0, X1 = min(p[0] for p in ps[i:j]), max(p[1] for p in ps[i:j])
            Y0, Y1 = min(p[2] for p in ps[i:j]), max(p[3] for p in ps[i:j])
            m = np.zeros((Y1 - Y0, X1 - X0), bool)
            for p in ps[i:j]:
                m[p[2] - Y0:p[3] - Y0, p[0] - X0:p[1] - X0] |= p[4]
            seen[i, j] = desc(m)
        return seen[i, j]
    INF = 1e9
    D = np.full((K + 1, N + 1), INF)
    B = {}
    D[0, :] = [0.0] + list(np.cumsum(np.minimum(6.0, 1.5 + 12 * big)))        # ink before the line starts
    for k in range(K):
        u = exp[k]
        f = han if u.kind == 'h' else 1.0
        W, H, bot = (u.r - u.l) * f, (u.top - u.bot) * f, u.bot * (f if u.kind == 'h' else 1.0)
        G = u.l - exp[k - 1].r if k else 0.0
        most = {'h': 18, 'w': 2 * len(u.text) + 2, 'm': 2 * len(u.text) + 4, 'p': 3}[u.kind]
        for i in range(N + 1):
            c0 = D[k, i]
            if c0 >= INF:
                continue
            if c0 + 9.0 < D[k + 1, i]:                                        # left out by the writer
                D[k + 1, i], B[k + 1, i] = c0 + 9.0, (k, i, None)
            if i < N and k and c0 + min(6.0, 1.0 + 12 * big[i]) < D[k, i + 1]:       # a stray mark
                D[k, i + 1], B[k, i + 1] = c0 + min(6.0, 1.0 + 12 * big[i]), (k, i, -1)
            L = R = b = t = None
            hole = 0.0
            for j in range(i + 1, min(N, i + most) + 1):
                p = j - 1
                if L is None:
                    L, R, b, t = x0[p], x1[p], lo[p], hi[p]
                else:
                    hole = max(hole, x0[p] - R)
                    L, R, b, t = min(L, x0[p]), max(R, x1[p]), min(b, lo[p]), max(t, hi[p])
                if R - L > 1.8 * W + 0.8:
                    break
                c = ((R - L - W) / (0.2 + 0.2 * W)) ** 2 + ((t - b - H) / (0.25 + 0.2 * H)) ** 2 + \
                    ((b - bot) / 0.4) ** 2 + (max(0.0, hole - 0.4) / 0.2) ** 2
                if i and k:
                    c += min(2.5, 0.5 * ((L - right[i] - G) / (0.35 + 0.5 * G)) ** 2) + \
                        (max(0.0, right[i] - L - 0.25) / 0.2) ** 2
                if c0 + c >= D[k + 1, j] or c > 30:
                    continue
                c += 5.0 * (1.0 - float(picture(i, j) @ u.shape))
                if c0 + c < D[k + 1, j]:
                    D[k + 1, j], B[k + 1, j] = c0 + c, (k, i, c)
    ends = D[K] + np.concatenate([np.cumsum(np.minimum(6.0, 1.0 + 12 * big)[::-1])[::-1], [0.0]])
    j, k, got = int(np.argmin(ends)), K, [None] * K
    cost = float(ends[j])
    while k > 0:
        k1, i, c = B[k, j]
        if c is not None and c != -1:
            got[k1] = (i, j, c)
        k, j = k1, i
    return cost, got


def read_line(n, text, xh, desc, base_y=None, known=False):
    """a written line (ink dark on white, 0..1) -> its units with their ink, or None if it could not be followed.
    xh: the x-height in px, a first guess unless known; base_y: the ruled line"""
    exp = expected(text, desc)
    ps = pieces(n, xh)
    if not exp or len(ps) < len(exp) // 2:
        return None
    span = (max(p[1] for p in ps) - min(p[0] for p in ps)) / (exp[-1].r - exp[0].l)
    tall = [p for p in ps if p[3] - p[2] > 0.6 * xh]
    y0 = base_y if base_y is not None else float(np.median([p[3] for p in tall or ps]))
    best = None
    for start in (xh,) if known else (xh, math.sqrt(xh * span), span):
        size, han, base = start, 1.0, lambda x: y0
        for _ in range(3):
            cost, got = follow(ps, exp, size, base, han, desc)
            units = []
            for u, g in zip(exp, got):
                if g is None or g[2] > 9.0:
                    units.append(None)
                    continue
                q = ps[g[0]:g[1]]
                units.append(Unit(u.kind, u.text, min(p[0] for p in q), max(p[1] for p in q), max(p[3] for p in q),
                                  min(p[2] for p in q)))
            pairs = [(u, e) for u, e in zip(units, exp) if u is not None]
            words = [(u.bot - u.top) / (e.top - e.bot) for u, e in pairs if e.kind == 'w']
            chars = [math.sqrt((u.bot - u.top) * (u.r - u.l) / ((e.top - e.bot) * (e.r - e.l))) for u, e in pairs
                     if e.kind == 'h' and min(e.top - e.bot, e.r - e.l) > 0.6]
            if len(pairs) < 3 or not words:
                break
            size = float(np.median(words))
            han = min(1.6, max(0.6, float(np.median(chars)) / size)) if len(chars) >= 3 else 1.0
            on = [(0.5 * (u.l + u.r), u.bot + e.bot * size * (han if e.kind == 'h' else 1.0)) for u, e in pairs
                  if e.kind in 'hw']
            m = float(np.median([y for _, y in on]))
            on = [p for p in on if abs(p[1] - m) < 0.6 * size]
            a, b = np.polyfit([p[0] for p in on], [p[1] for p in on], 1) if len(on) >= 6 else (0.0, m)
            a = float(np.clip(a, -0.05, 0.05))
            b = float(np.median([y - a * x for x, y in on])) if on else m
            base = lambda x, a=a, b=b: a * x + b
        ok = sum(u is not None for u in units) / len(units)
        if best is None or cost < best[0]:
            best = (cost, ok, units, size, han, base)
    cost, ok, units, size, han, base = best
    if ok < 0.7 or not any(u and u.kind == 'w' for u in units):
        return None
    out = [u and Unit(u.kind, u.text, u.l / size, u.r / size, (base(0.5 * (u.l + u.r)) - u.bot) / size,
                      (base(0.5 * (u.l + u.r)) - u.top) / size) for u in units]
    return {'units': out, 'xh': size, 'han': han * E.STYLE['cjk']['size'], 'followed': ok, 'cost': cost / len(exp)}


# --------------------------------------------------------------------------- measuring
KINDS = {'hh': 'gap', 'hw': 'cjk_latin', 'hm': 'cjk_math', 'ww': 'word_space'}


def rooms(line):
    """{(place, value it tells about): ink gap in x-heights}"""
    out = {}
    for i, (a, b) in enumerate(zip(line['units'], line['units'][1:])):
        if a is None or b is None or any(u.kind == 'w' and not english((u.kind, u.text)) for u in (a, b)):
            continue
        k = KINDS.get(''.join(sorted(a.kind + b.kind)))
        if k:
            out[i, k] = b.l - a.r
    return out


def words_of(line, stat):
    """[(log size, height above the baseline)] of the English words against the writer's usual letters"""
    out = []
    for u in line['units']:
        if u is None or not english((u.kind, u.text)) or not all(c in stat for c in u.text):
            continue
        bot, top = min(stat[c][0] for c in u.text), max(stat[c][1] for c in u.text)
        out.append((math.log((u.top - u.bot) / (top - bot)), u.bot - bot))
    return out


def measure(bands, hand, style, stat, render, desc, xh=None, log=print, seeds=(1, 2, 3)):
    """the writer's mixed lines -> ({'cjk': {...}, 'mixed': {...}}, evidence).  hand: their habits as measured on
    English and formulas; style: values known before; stat: medians of their letters (hwcs_lib.char_stats);
    render(text, xh, seed) draws a line; xh: the x-height of their other lines in px"""
    val = {k: style.get(s, {}).get(k, E.DEFAULT_STYLE[s][k]) for k, (s, _, _) in RANGE.items()}
    ev, you = {}, []

    def engine():
        E.set_hand(hand)
        E.HAND['math_play'] = 0.0
        E.set_style({s: {k: v for k, v in val.items() if RANGE[k][0] == s} for s in ('cjk', 'mixed')})
        E.STYLE['mixed']['own'] = [k for k in val if RANGE[k][0] == 'mixed']
        E.limit_mixed()
    engine()
    for b in bands:
        stand_ins(b['text'])
        u = read_line(b['n'], b['text'], (None if b.get('free') else xh) or b.get('xh_hint') or 40.0, desc, b.get('base_px'))
        if u is None:
            log(f"   {b['name']}: skipped (could not follow the line)")
            continue
        b['_xh'] = u['xh']
        you.append((b, u))
        log(f"   {b['name']}: {sum(x is not None for x in u['units'])}/{len(u['units'])} characters and words followed")
    if not you:
        E.set_style({})
        return {}, {}
    for _ in range(2):
        engine()
        d, size, noise = {k: [] for k in KINDS.values()}, [], []
        for b, u in you:
            rs = [read_line(render(b['text'], u['xh'], s), b['text'], u['xh'], desc, known=True) for s in seeds]
            rs = [r for r in rs if r]
            mine, theirs = rooms(u), [rooms(r) for r in rs]
            for key, g in mine.items():
                o = [r[key] for r in theirs if key in r]
                if o:
                    d[key[1]].append(g - float(np.median(o)))
            if rs and sum(x is not None and x.kind == 'h' for x in u['units']) >= 3:
                size.append((u['han'] / float(np.median([r['han'] for r in rs])),
                             sum(x is not None and x.kind == 'h' for x in u['units'])))
            noise += [words_of(r, stat) for r in rs]
        for k, L in d.items():
            if len(L) >= NEED[k]:
                s, lo, hi = RANGE[k]
                val[k] = min(hi, max(lo, val[k] + float(np.median(L))))
                ev[EVIDENCE[k]] = {'places': len(L)}
        n = sum(c for _, c in size)
        if n >= NEED['size']:
            f = E.STYLE['cjk']['size'] * float(np.median([f for f, _ in size]))
            val['size'] = min(RANGE['size'][2], max(RANGE['size'][1], f))
            ev['han_size'] = {'places': n}
        w = [words_of(u, stat) for _, u in you]
        m = sum(map(len, w))
        if m >= NEED['word_size'] and sum(map(len, noise)) >= 3 * m // 2:
            for i, k in enumerate(('word_size', 'word_dy')):       # the spread that the engine's lines do not explain
                sd = lambda L: math.sqrt(sum(sum((x[i] - np.mean([y[i] for y in g])) ** 2 for x in g) for g in L if len(g) > 1) /
                                         max(1, sum(len(g) - 1 for g in L if len(g) > 1)))
                v = sd(w) ** 2 - sd(noise) ** 2 + E.HAND[k] ** 2
                v = (m * v + 8 * style.get('mixed', {}).get(k, E.DEFAULT_STYLE['mixed'][k]) ** 2) / (m + 8)
                val[k] = min(RANGE[k][2], max(RANGE[k][1], math.sqrt(max(0.0, v))))
                ev[EVIDENCE[k]] = {'places': m}
    E.set_style({})
    out = {}
    for k, v in val.items():
        if EVIDENCE[k] in ev:
            out.setdefault(RANGE[k][0], {})[k] = round(float(v), 3)
    return out, ev


def merge(old, old_ev, new, new_ev):
    """values measured before and now: the average, weighted by the number of places each rests on"""
    out = {s: dict(old.get(s, {})) for s in ('cjk', 'mixed')}
    ev = {}
    for k, (s, _, _) in RANGE.items():
        if k not in new.get(s, {}):
            continue
        n0 = old_ev.get(EVIDENCE[k], {}).get('places', 0) if k in out[s] else 0
        n1 = new_ev[EVIDENCE[k]]['places']
        out[s][k] = round((n0 * out[s].get(k, 0.0) + n1 * new[s][k]) / (n0 + n1), 3)
        ev[EVIDENCE[k]] = {'places': n0 + n1}
    return {s: d for s, d in out.items() if d}, ev
