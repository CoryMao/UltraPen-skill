#!/usr/bin/env python3
"""Generate the printable / iPad-fillable handwriting template (PDF) and its layout JSON.

  python3 make_template.py --out assets/handwriting_template.pdf   # full set: 3 pages of boxes + 2 natural pages
  python3 make_template.py --out extra.pdf --chars "ψξℵ" --copies 2 --id extra1   # supplement page(s) of boxes
  --paper Letter: US Letter pages (default A4); print the template on the paper it was made for.
A template made FOR a cheat sheet (only the glyphs it uses, natural lines taken from it) comes from
plan_template.py, which calls build() below.

Pages 1-3: one box per character (every glyph's SHAPE).  Page 4: sentences, page 5: formulas, written
naturally on ruled lines - they show the writer's HABITS between glyphs (spacing, slant, script sizes,
fractions, brackets...), measured by calibrate.py.  Every page has 4 corner squares (perspective
correction of photos) and a page code, so the extractor finds everything automatically; the layout JSON
holds the page geometry, so A4 and Letter pages are read alike.  Generated
templates also carry template-id bits, so a page from another template is never read with the wrong layout.
Also writes <out>_natural.pdf (pages 4-5 only) for writers who already have a glyph library.
"""
import argparse, io, json, os, re, sys
import pymupdf as fitz

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS

MM = 72 / 25.4
PAGE_W, PAGE_H = 210.0, 297.0
MARK = 7.0                                   # corner marker side (mm)
MARK_C = [(12.0, 12.0), (198.0, 12.0), (12.0, 285.0), (198.0, 285.0)]   # centres TL TR BL BR
CODE_X = [74.0, 84.0, 94.0, 104.0, 114.0, 124.0, 134.0]                   # start bit, 5 data bits, parity
CODE_Y, CODE_S = 12.0, 4.0
TID_X = [140.0 + 5.0 * k for k in range(10)]                               # template id: start bit + 9 bits
GRID_X0, GRID_Y0 = 17.0, 31.0
PITCH_X, PITCH_Y = 16.0, 22.5
NCOL, NROW = 11, 11
LABEL_H = 4.0
AREA_W, AREA_H = 15.0, 17.0
XH_MM = 5.0
G_ASC, G_XH, G_BASE, G_DESC = 1.5, 5.5, 10.5, 15.0     # guide lines, mm below the writing-area top

# ---- natural-writing pages (known content; calibrate.py measures them)
NAT_XH = 4.0                                 # dashed x-height guide on the ruled lines (mm), as in the boxes
NAT_X0, NAT_X1 = 15.0, 195.0
SENTENCES = ['The quick brown fox jumps over', 'the lazy dog. Pack my box with', 'five dozen liquor jugs!',
             'Energy is conserved, never lost.', 'A prime has exactly two factors.', 'Means of large samples look',
             'normal, so we can analyze them.', 'Gradient descent converges when', 'the step size is small enough;',
             "Bayes' rule, PCA and CNNs (MRI)", 'Data: 0.5, 13, 24, 68, 79 (n=5)', 'This machine learns, on average,']
# (engine LaTeX used for calibration, matplotlib-mathtext version printed as the prompt).  Together they give
# calibrate.py every construct it measures: scripts (digits too), fractions, sums with limits, max/min/lim with
# limits, ( ), [ ], norm bars, and the spacing around = and +
FORMULAS = [(r'a^2 + b^2 = c^2', r'a^2 + b^2 = c^2'),
            (r'a_n = a_{n-1} + a_{n-2}', r'a_n = a_{n-1} + a_{n-2}'),
            (r'e^{i\pi} + 1 = 0', r'e^{i\pi} + 1 = 0'),
            (r'\theta_{t+1} = \theta_t - \alpha \nabla_\theta J(\theta_t)',
             r'\theta_{t+1} = \theta_t - \alpha\, \nabla_\theta\, J(\theta_t)'),
            (r'P(A|B) = \frac{P(B|A)\,P(A)}{P(B)}', r'P(A|B) = \dfrac{P(B|A)\,P(A)}{P(B)}'),
            (r'\sum_{i=1}^{n} i = \frac{n(n+1)}{2}, \quad \sum_{k=0}^{\infty} r^k = \frac{1}{1-r}',
             r'\sum_{i=1}^{n} i = \dfrac{n(n+1)}{2},\quad \sum_{k=0}^{\infty} r^k = \dfrac{1}{1-r}'),
            (r'\min_w [\|Xw - y\|^2 + \lambda \|w\|^2]',
             r'\min_w\, [\Vert Xw - y\Vert^2 + \lambda\, \Vert w\Vert^2]'),
            (r'v(t) = \lim_{\Delta t \to 0} \frac{x(t + \Delta t) - x(t)}{\Delta t}',
             r'v(t) = \lim_{\Delta t \to 0}\, \dfrac{x(t + \Delta t) - x(t)}{\Delta t}')]
NAT_TEXT = {'pitch': 20.0, 'prompt': 4.3, 'above': 9.6}       # mm: line pitch, prompt band, room above baseline
NAT_MATH = {'pitch': 30.6, 'prompt': 10.0, 'above': 11.2}
NAT_PER_PAGE = {'text': 12, 'math': 8}

# Paper sizes.  Letter is 6 mm wider and 18 mm shorter than A4: the marks sit 12 mm from the corners as on
# A4, the boxes and ruled lines are centred, a page of boxes has one column more and one row less (120
# boxes, A4 121), and the ruled lines are a little closer, so a page still takes 12 sentences or 8 formulas.
PAPERS = {'A4': {'page': (210.0, 297.0), 'cols': 11, 'rows': 11, 'text_pitch': 20.0, 'math_pitch': 30.6},
          'Letter': {'page': (215.9, 279.4), 'cols': 12, 'rows': 10, 'text_pitch': 19.0, 'math_pitch': 28.5}}
PAPER = 'A4'


def template_paper(name):
    """paper of the template for a sheet on this paper: Letter for the North-American sizes, else A4"""
    n = str(name or 'A4').strip().lower().replace(' ', '').replace('-', '')
    return 'Letter' if n in ('letter', 'usletter', 'legal', 'uslegal', 'tabloid', 'ledger') else 'A4'


def set_paper(name):
    """lay every page that build() writes from now on out for this paper (A4 or Letter; see template_paper)"""
    global PAPER, PAGE_W, PAGE_H, MARK_C, GRID_X0, NCOL, NROW, NAT_X0, NAT_X1
    PAPER = template_paper(name)
    P = PAPERS[PAPER]
    PAGE_W, PAGE_H = P['page']
    MARK_C = [(12.0, 12.0), (round(PAGE_W - 12.0, 3), 12.0), (12.0, round(PAGE_H - 12.0, 3)),
              (round(PAGE_W - 12.0, 3), round(PAGE_H - 12.0, 3))]
    NCOL, NROW = P['cols'], P['rows']
    GRID_X0 = round(PAGE_W / 2 - 0.5 - ((NCOL - 1) * PITCH_X + AREA_W) / 2, 3)     # boxes centred (A4: 17)
    NAT_X0, NAT_X1 = round(PAGE_W / 2 - 90.0, 3), round(PAGE_W / 2 + 90.0, 3)      # 180 mm lines (A4: 15-195)
    NAT_TEXT['pitch'], NAT_MATH['pitch'] = P['text_pitch'], P['math_pitch']
    return PAPER


def code_bits(page_no):
    data = [(page_no >> k) & 1 for k in (4, 3, 2, 1, 0)]
    return [1] + data + [sum(data) % 2]


def tid_bits(template_id):
    """start bit + 9 bits of a hash of the template id (a page/layout mix-up check, not a security feature)"""
    import zlib
    h = zlib.crc32(template_id.encode('utf-8')) & 0x1FF
    return [1] + [(h >> k) & 1 for k in range(8, -1, -1)]


def default_font():
    for p in (os.path.join(HERE, '..', 'assets', 'DejaVuSans.ttf'), '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
              '/Library/Fonts/Arial Unicode.ttf', 'C:/Windows/Fonts/seguisym.ttf'):
        if os.path.exists(p):
            return os.path.abspath(p)
    return None


def R(x, y, w, h):
    return fitz.Rect(x * MM, y * MM, (x + w) * MM, (y + h) * MM)


def put_text(pg, fn, fontfile, x, y, text, size, color):
    """print a line; Chinese characters in the built-in Chinese font, the rest in fn"""
    han = r'\u3000-\u303f\u3400-\u9fff\uff00-\uffef'
    face = fitz.Font(fontfile=fontfile) if fontfile else fitz.Font(fn)
    for run in re.findall(f'[{han}]+|[^{han}]+', text):
        cjk = run[0] >= '\u3000'
        pg.insert_text(fitz.Point(x, y), run, fontname='china-s' if cjk else fn, fontsize=size, color=color)
        x += size * len(run) if cjk else face.text_length(run, size)


def page_frame(doc, fontfile, page_no, npages, title, template_id, lines, title_y=23.2, line_y=27.6, tid=None):
    pg = doc.new_page(width=PAGE_W * MM, height=PAGE_H * MM)
    if fontfile:
        pg.insert_font(fontname='dj', fontfile=fontfile)
    fn = 'dj' if fontfile else 'helv'
    for (cx, cy) in MARK_C:
        pg.draw_rect(R(cx - MARK / 2, cy - MARK / 2, MARK, MARK), color=(0, 0, 0), fill=(0, 0, 0), width=0)
    for x, bit in zip(CODE_X, code_bits(page_no)):
        r = R(x - CODE_S / 2, CODE_Y - CODE_S / 2, CODE_S, CODE_S)
        if bit:
            pg.draw_rect(r, color=(0, 0, 0), fill=(0, 0, 0), width=0)
        else:
            pg.draw_rect(r, color=(0.55, 0.55, 0.55), width=0.4)
    for x, bit in zip(TID_X, tid or []):
        r = R(x - CODE_S / 2, CODE_Y - CODE_S / 2, CODE_S, CODE_S)
        if bit:
            pg.draw_rect(r, color=(0, 0, 0), fill=(0, 0, 0), width=0)
        else:
            pg.draw_rect(r, color=(0.55, 0.55, 0.55), width=0.4)
    put_text(pg, fn, fontfile, 20 * MM, title_y * MM, f'{title}  -  page {page_no}/{npages}  -  {template_id}', 9,
             (0.2, 0.2, 0.2))
    for k, ln in enumerate(lines):
        pg.insert_text(fitz.Point(20 * MM, (line_y + 2.6 * k) * MM), ln, fontname=fn, fontsize=5.6,
                       color=(0.35, 0.35, 0.35))
    return pg, fn


BOX_GUIDES = ((G_ASC, 0.86, 0.3, '[0.6 1.2] 0'), (G_XH, 0.8, 0.3, '[1.6 1.2] 0'),     # top dotted, dashed,
              (G_BASE, 0.66, 0.45, None), (G_DESC, 0.86, 0.3, '[0.6 1.2] 0'))         # solid, bottom dotted
BOX_HELP = ['One character per box, in the same pen and size as you want on the sheet.',
            'Write each one on the guide lines like the example on the right.',
            'The lines are a guide: keep your usual proportions. Stay inside the box; skip nothing.']
# what each guide line is for, printed next to the example (the engine itself measures the writer's x-height from
# their small letters and keeps every glyph's height and depth relative to it; only the solid line is a reference)
EXAMPLE_LABELS = ['capitals, digits, b d f h k l t: up to about here', 'small letters (a c e m n o ...): up to here',
                  'every character sits on the solid line', 'tails of g j p q y: below, to about here']
EXAMPLE_S = 0.52                             # the example boxes, at this scale of a real box
EXAMPLE_INK = (0.16, 0.33, 0.72)


def example_strokes():
    """'A h a p' written into boxes, in real-box mm (x across the 15 mm area, y down from its top): a capital up to
    about the top dotted line, a tall letter, a small letter up to the dashed line, a tail below the solid line"""
    a, x, b, d = G_ASC + 0.5, G_XH, G_BASE, G_DESC - 0.5
    mid = (x + b) / 2
    return [
        [('l', [(4.4, b), (7.5, a), (10.6, b)]), ('l', [(5.6, mid + 0.6), (9.4, mid + 0.6)])],              # A
        [('l', [(5.4, a), (5.4, b)]), ('c', [(5.4, x + 2.2), (6.0, x - 0.1), (9.6, x - 0.5), (9.6, x + 2.2)]),
         ('l', [(9.6, x + 2.2), (9.6, b)])],                                                                    # h
        [('o', (5.0, x, 9.4, b)), ('l', [(9.4, x), (9.4, b)])],                                                 # a
        [('l', [(5.4, x), (5.4, d)]), ('o', (5.4, x, 9.8, b))],                                                 # p
    ]


def draw_example(pg, fn, fontfile, x_right, y_top):
    """four small boxes with the guide lines and 'A h a p' written in them, each line named on the right"""
    s = EXAMPLE_S
    aw, gap = AREA_W * s, 0.8
    font = fitz.Font(fontfile=fontfile) if fontfile else fitz.Font('helv')
    lab_w = max(font.text_length(t, fontsize=4.3) for t in EXAMPLE_LABELS) / MM
    stub = 2.0
    x0 = x_right - lab_w - 1.0 - stub - 4 * aw - 3 * gap
    P = lambda bx, u, v: fitz.Point((bx + u * s) * MM, (y_top + v * s) * MM)
    for k, strokes in enumerate(example_strokes()):
        bx = x0 + k * (aw + gap)
        pg.draw_rect(R(bx, y_top, aw, AREA_H * s), color=(0.74, 0.74, 0.74), width=0.3)
        for gy, col, w, dash in BOX_GUIDES:
            pg.draw_line(P(bx, 0, gy), P(bx, AREA_W, gy), color=(col, col, col), width=w, dashes=dash)
        sh = pg.new_shape()
        for kind, pts in strokes:
            if kind == 'l':
                sh.draw_polyline([P(bx, u, v) for u, v in pts])
            elif kind == 'c':
                sh.draw_bezier(*[P(bx, u, v) for u, v in pts])
            else:
                u0, v0, u1, v1 = pts
                sh.draw_oval(fitz.Rect(P(bx, u0, v0), P(bx, u1, v1)))
        sh.finish(color=EXAMPLE_INK, width=0.7, lineCap=1, lineJoin=1, closePath=False)
        sh.commit()
    xe = x0 + 4 * aw + 3 * gap
    for (gy, col, w, dash), text in zip(BOX_GUIDES, EXAMPLE_LABELS):
        y = y_top + gy * s
        pg.draw_line(fitz.Point(xe * MM, y * MM), fitz.Point((xe + stub) * MM, y * MM), color=(col, col, col),
                     width=w, dashes=dash)
        pg.insert_text(fitz.Point((xe + stub + 1.0) * MM, (y + 0.55) * MM), text, fontname=fn, fontsize=4.3,
                       color=(0.4, 0.4, 0.4))


def build_cells(doc, fontfile, pchars, page_no, npages, template_id, title, tid=None):
    pg, fn = page_frame(doc, fontfile, page_no, npages, title, template_id, BOX_HELP, title_y=20.6, line_y=24.4,
                        tid=tid)
    draw_example(pg, fn, fontfile, GRID_X0 + (NCOL - 1) * PITCH_X + 0.5 + AREA_W, 21.8)
    cells = []
    for k, ch in enumerate(pchars):
        r, c = divmod(k, NCOL)
        x0 = GRID_X0 + c * PITCH_X
        y0 = GRID_Y0 + r * PITCH_Y
        ax, ay = round(x0 + 0.5, 3), y0 + LABEL_H
        cjk = len(ch) == 1 and 0x2E80 <= ord(ch) <= 0xFFEF      # a Han label: PyMuPDF's own CJK font
        pg.insert_text(fitz.Point((ax + 1.0) * MM, (y0 + 3.2) * MM), ch, fontname='china-s' if cjk else fn,
                       fontsize=8.5, color=(0.35, 0.35, 0.35))
        hint = CS.HINTS.get(ch)
        if hint:
            pg.insert_text(fitz.Point((ax + 5.0) * MM, (y0 + 3.0) * MM), hint, fontname=fn, fontsize=4.3,
                           color=(0.55, 0.55, 0.55))
        pg.draw_rect(R(ax, ay, AREA_W, AREA_H), color=(0.74, 0.74, 0.74), width=0.35)
        for gy, col, w, dash in BOX_GUIDES:
            pg.draw_line(fitz.Point(ax * MM, (ay + gy) * MM), fitz.Point((ax + AREA_W) * MM, (ay + gy) * MM),
                         color=(col, col, col), width=w, dashes=dash)
        cells.append({'ch': ch, 'row': r, 'col': c, 'area_mm': [ax, ay, AREA_W, AREA_H]})
    return {'page': page_no, 'kind': 'cells', 'cells': cells}


def mathtext_png(tex):
    """formula prompt rendered by matplotlib mathtext (only needed when (re)building the template)"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    matplotlib.rcParams['mathtext.fontset'] = 'cm'
    fig = plt.figure(figsize=(8, 1.2))
    fig.text(0.01, 0.35, f'${tex}$', fontsize=22, color=(0.3, 0.3, 0.3))
    buf = io.BytesIO()
    fig.savefig(buf, dpi=300, bbox_inches='tight', pad_inches=0.02, transparent=False, facecolor='white')
    plt.close(fig)
    return buf.getvalue()


def ruled_line(pg, y_base):
    pg.draw_line(fitz.Point(NAT_X0 * MM, y_base * MM), fitz.Point(NAT_X1 * MM, y_base * MM),
                 color=(0.72, 0.72, 0.72), width=0.4)
    yx = y_base - NAT_XH
    pg.draw_line(fitz.Point(NAT_X0 * MM, yx * MM), fitz.Point(NAT_X1 * MM, yx * MM),
                 color=(0.84, 0.84, 0.84), width=0.3, dashes='[1.6 1.2] 0')


def build_natural(doc, fontfile, page_no, npages, template_id, title, kind, items=None, tid=None, part=None,
                  custom=False):
    """one page of natural writing.  items: sentences (text), lines that mix Chinese and English
    ({'mixed': markup, 'prompt': what is printed}) or formula dicts {'latex', 'mathtext'|'png'}"""
    if kind == 'text':
        if any(isinstance(it, dict) for it in items or []):
            intro = [f'NATURAL WRITING{part or ""} - lines from YOUR cheat sheet.  Copy each one on the ruled line under it',
                     'exactly the way you would write it on the sheet: Chinese and English with the room and the sizes you always give',
                     'them (the printed spaces mean nothing), small letters about as tall as the dashed line.  One line each.  '
                     'Same pen as the boxes.  A skipped line is ignored.']
        elif custom:
            intro = [f'NATURAL WRITING{part or ""} - lines from YOUR cheat sheet.  Copy each one on the ruled line under it',
                     'exactly the way you would write it on the sheet: your usual spacing and slant, small letters about as',
                     'tall as the dashed line, tails below the solid line.  Do not imitate the printed letters.  Same pen as the boxes.  '
                     'A skipped line is ignored.']
        else:
            intro = ['NATURAL WRITING 1/2 - copy each sentence on the ruled line under it in your normal handwriting, the way',
                     'you would write your cheat sheet: your usual spacing and slant, small letters about as tall as the dashed',
                     'line, tails below the solid line. Do not imitate the printed letters. Same pen as the boxes. A skipped line is ignored.']
        G = NAT_TEXT
        items = SENTENCES if items is None else items
    else:
        if custom:
            intro = [f'FORMULAS{part or ""} - formulas from YOUR cheat sheet.  Write each one on the line under it the way YOU',
                     'write math: your own sub- and superscript sizes, fractions, brackets, norms and limits.  Keep every',
                     'symbol, in the same order.  Same pen and size as the sentences.  A skipped formula is ignored.']
        else:
            intro = ['NATURAL WRITING 2/2 - write each formula on the line under it the way YOU write math: your own sub- and',
                     'superscript sizes, fractions, brackets, norms and limits. Keep every symbol, in the same order. Same pen',
                     'and size as the sentences. A formula you skip is simply ignored.']
        G = NAT_MATH
        items = [{'latex': a, 'mathtext': b} for a, b in FORMULAS] if items is None else items
    pg, fn = page_frame(doc, fontfile, page_no, npages, title, template_id, intro, title_y=20.6, line_y=24.4,
                        tid=tid)
    lines = []
    y = 34.0
    pngs, mm_px = [], None
    if kind == 'math':
        if all(it.get('png') for it in items):      # prompts typeset by the engine (plan_template.py)
            pngs = [fitz.Pixmap(it['png']) for it in items]
            mm_px = None
        else:
            try:                                     # one common scale, so every prompt has the same type size
                pngs = [fitz.Pixmap(mathtext_png(it['mathtext'] or it['latex'])) for it in items]
                mm_px = 5.0 / pngs[0].height
            except Exception:                        # no matplotlib: the LaTeX source is printed instead
                pngs = []
    for k, it in enumerate(items):
        if isinstance(it, dict) and 'mixed' in it:
            put_text(pg, fn, fontfile, (NAT_X0 + 1) * MM, (y + 3.3) * MM, f"{k + 1}.  {it['prompt']}", 9.5,
                     (0.45, 0.45, 0.45))
        elif kind == 'text':
            pg.insert_text(fitz.Point((NAT_X0 + 1) * MM, (y + 3.3) * MM), f'{k + 1}.  {it}', fontname=fn, fontsize=9.5,
                           color=(0.45, 0.45, 0.45))
        else:
            pg.insert_text(fitz.Point((NAT_X0 + 1) * MM, (y + 4.6) * MM), f'{k + 1}.', fontname=fn, fontsize=9.5,
                           color=(0.45, 0.45, 0.45))
            if pngs:
                pix = pngs[k]
                scale = it['mm_per_px'] if mm_px is None else mm_px
                hmm, wmm = pix.height * scale, pix.width * scale
                f = min(1.0, (G['prompt'] - 0.8) / hmm, 160 / wmm)
                pg.insert_image(R(NAT_X0 + 8, y + 0.3, wmm * f, hmm * f), pixmap=pix)
            else:
                pg.insert_text(fitz.Point((NAT_X0 + 8) * MM, (y + 4.6) * MM), it['latex'], fontname=fn, fontsize=9,
                               color=(0.45, 0.45, 0.45))
        top = y + G['prompt']
        base = top + G['above']
        ruled_line(pg, base)
        crop = [NAT_X0, top, round(NAT_X1 - NAT_X0, 3), y + G['pitch'] - top]
        ln = {'kind': kind, 'crop_mm': crop, 'base_mm': base, 'guides_mm': [base, base - NAT_XH], 'xh_mm': NAT_XH}
        if isinstance(it, dict) and 'mixed' in it:
            ln.update(kind='mixed', text=it['mixed'])
        else:
            ln['text' if kind == 'text' else 'latex'] = it if kind == 'text' else it['latex']
        lines.append(ln)
        y += G['pitch']
    return {'page': page_no, 'kind': 'lines', 'lines': lines}


def build(chars, out_pdf, template_id, title, natural=True, sentences=None, formulas=None, tid=False,
          natural_pdf=None, paper=None):
    """chars: box characters in page order (repeats allowed).
    natural: add natural-writing pages; sentences / formulas: the lines to write (None = the built-in sets,
    [] = no page of that kind; sentences may hold {'mixed': markup, 'prompt': text}: lines of Chinese and English).  formulas: dicts {'latex': engine LaTeX, 'mathtext': matplotlib prompt} or
    {'latex', 'png': prompt image bytes, 'mm_per_px': its scale}.  tid: print template-id bits (generated
    templates).  natural_pdf: also write <out>_natural.pdf with the natural pages alone (default: built-in set).
    paper: 'A4' or 'Letter' (see set_paper; default: the paper set last, A4 at first)."""
    if paper:
        set_paper(paper)
    fontfile = default_font()
    doc = fitz.open()
    per_page = NCOL * NROW
    pages = [chars[i:i + per_page] for i in range(0, len(chars), per_page)]
    custom = sentences is not None or formulas is not None
    nat = []                                     # (kind, items) per natural page
    if natural:
        for kind, items in (('text', sentences), ('math', formulas)):
            if items is None:
                nat.append((kind, None))
                continue
            per = NAT_PER_PAGE[kind]
            chunks = [items[i:i + per] for i in range(0, len(items), per)]
            for k, ch in enumerate(chunks):
                nat.append((kind, ch, f' {k + 1}/{len(chunks)}' if len(chunks) > 1 else ''))
    npages = len(pages) + len(nat)
    if npages > 31:
        raise SystemExit(f'{npages} pages: more than the page code can number (31) - split the template')
    bits = tid_bits(template_id) if tid else None
    layout = {'template_id': template_id, 'page_mm': [PAGE_W, PAGE_H], 'markers_mm': MARK_C, 'marker_mm': MARK,
              'code': {'x_mm': CODE_X, 'y_mm': CODE_Y, 'size_mm': CODE_S}, 'xh_mm': XH_MM,
              'area_mm': [AREA_W, AREA_H], 'guides_mm': {'asc': G_ASC, 'xh': G_XH, 'base': G_BASE, 'desc': G_DESC},
              'pages': []}
    if PAPER != 'A4':                            # (A4 layouts are left as they always were)
        layout['paper'] = PAPER
    if bits:
        layout['tid'] = {'x_mm': TID_X, 'y_mm': CODE_Y, 'size_mm': CODE_S, 'bits': bits}
    for pi, pchars in enumerate(pages):
        layout['pages'].append(build_cells(doc, fontfile, pchars, pi + 1, npages, template_id, title, tid=bits))
    for k, entry in enumerate(nat):
        kind, items = entry[0], entry[1]
        part = entry[2] if len(entry) > 2 else None
        layout['pages'].append(build_natural(doc, fontfile, len(pages) + k + 1, npages, template_id, title, kind,
                                             items, tid=bits, part=part, custom=custom))
    try:
        doc.subset_fonts()
    except Exception:
        pass
    os.makedirs(os.path.dirname(os.path.abspath(out_pdf)), exist_ok=True)
    doc.save(out_pdf, garbage=3, deflate=True)
    lay_path = os.path.splitext(out_pdf)[0] + '_layout.json'
    json.dump(layout, open(lay_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if natural_pdf is None:
        natural_pdf = natural and not custom
    if natural_pdf and nat:                      # the natural-writing pages alone (same page codes)
        nd = fitz.open()
        nd.insert_pdf(fitz.open(out_pdf), from_page=len(pages), to_page=len(pages) + len(nat) - 1)
        nd.save(os.path.splitext(out_pdf)[0] + '_natural.pdf', garbage=3, deflate=True)
    return lay_path, npages


ANCHORS = 'aenoxu'


def anchor_letters(chars, need=6):
    """the extractor measures the writer's x-height from plain x-height letters (a, e, n, o, ...) on the
    same pages; a page of digits and symbols alone would have to guess it, so add a few"""
    have = sum(1 for c in chars if c in CS.XH_LATIN)
    return [c for c in ANCHORS][:max(0, need - have)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True, help='output PDF path (layout JSON is written next to it)')
    ap.add_argument('--chars', help='only these characters (supplement sheet of boxes); default = full set')
    ap.add_argument('--copies', type=int, default=2, help='copies of each --chars character (default 2)')
    ap.add_argument('--id', default=None, help='template id printed on the page')
    ap.add_argument('--title', default='Handwriting sample sheet')
    ap.add_argument('--paper', default='A4', help='A4 (default) or Letter: the paper the template is printed on')
    a = ap.parse_args()
    paper = set_paper(a.paper)
    if a.chars:
        uniq = []
        for ch in a.chars:
            if ch.strip() and ch not in uniq:
                uniq.append(ch)
        chars = uniq * a.copies + anchor_letters(uniq * a.copies)
        import zlib
        tid = a.id or (f'supplement-{zlib.crc32(a.chars.encode("utf-8")) & 0xFFFF:04x}' +
                       ('' if paper == 'A4' else f'-{paper.lower()}'))
        natural = False
    else:
        chars = CS.template_sequence()
        tid = a.id or ('hwcs-full-v3' if paper == 'A4' else f'hwcs-full-v3-{paper.lower()}')
        natural = True
    # id bits on every page except the original A4 generic template (printed copies of it exist)
    lay, n = build(chars, a.out, tid, a.title, natural=natural, tid=bool(a.chars) or paper != 'A4')
    print(f'wrote {a.out} ({n} {paper} page{"s" if n > 1 else ""}, {len(chars)} boxes' + (', + 2 natural-writing pages' if natural else '')
          + f') and {lay}')


if __name__ == '__main__':
    main()
