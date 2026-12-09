#!/usr/bin/env python3
"""Hand-drawn figures (hwcs_sketch, references/figures.md) with font glyphs instead of real handwriting (~25 s).

  python3 tests/test_sketch.py [--keep DIR]

1. the example sketches parse with no problem, fit the width asked, are drawn with the writer's pen and carry their
   labels as glyphs of the library; the same figure comes out the same twice, another seed differs;
2. freehand: a straight line slides off its course a little (not too much), a polyline keeps its corners, a circle
   runs past its start without meeting it exactly, hatching stays inside its area;
3. a mistake in a sketch is reported with its line number and the rest is still drawn; an empty sketch is reported;
4. tracing a picture: its lines become strokes in the pen, a grey fill becomes hatching, a vignette and a gradient
   do not, lettering is found and left out with notext;
5. in a whole render: [fig f.sketch] and [fig f.png hand] are drawn as ink (no pasted pixels), the render check has no
   sketch problem; a sketch's label characters are part of the template's inventory;
6. a .tex tikzpicture becomes [fig tikz1.sketch 0.8] with its source kept; start lists pictures and drawn figures
   and reminds of the original or hand-drawn choice, --figures hand stops before the template; hwcs.py sketch starts a
   .sketch from a picture and draws it;
7. tables (matrix, grid), arcs, braces, ellipse/diamond/box nodes (w=, fill= as a highlighter, shaded), edges with an
   arrowhead only when asked, `and` regions, labels on two lines, **bold** labels highlighted where they are, labels
   stepping clear of lines (and reported when they cannot), unknown colours reported;
8. a phone photo of a page: the desk, the spiral, the page edge and a shadow are not traced; a faint pencil line is;
9. dashes vary like a hand's (no two alike, none so short it reads as a dot, gaps that stay open), start and end on
   the line's ends (a loop stops a gap short), a short line still gets dashes; a dashed line wanders more than a
   solid one, each side of a corner has its own dashes, a dashed circle is less round; a dotted line has dots; the dashes of a traced picture come out of different lengths.
"""
import argparse, json, math, os, shutil, subprocess, sys, tempfile
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
EXFIG = os.path.join(SKILL, 'examples', 'math-stats', 'figures')
sys.path.insert(0, SCRIPTS)
PY = sys.executable
FAILS = []


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def run(args, cwd=None):
    r = subprocess.run([PY] + args, capture_output=True, text=True, cwd=cwd)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(1)
    return r.stdout


def picture(path):
    """a chart like an image model makes one: grey paper with a vignette, smooth thick curves, a grey shaded band,
    a soft glow, typeset lettering"""
    h, w = 600, 900
    yy, xx = np.mgrid[0:h, 0:w]
    paper = 246 - 18 * (((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2) * 2
    im = np.repeat(paper[..., None], 3, 2).astype(np.float32)
    im[150:420, 380:520] = np.minimum(im[150:420, 380:520], 175)               # a shaded band
    glow = 40 * np.exp(-(((xx - 720) / 70.0) ** 2 + ((yy - 90) / 50.0) ** 2) / 2)   # a soft glow
    im = im - glow[..., None]
    im = np.clip(im, 0, 255).astype(np.uint8).copy()
    cv2.line(im, (80, 520), (860, 520), (20, 20, 20), 4, cv2.LINE_AA)           # axes
    cv2.line(im, (80, 520), (80, 60), (20, 20, 20), 4, cv2.LINE_AA)
    xs = np.linspace(90, 850, 200)
    ys = 500 - 400 * np.exp(-((xs - 450) / 140) ** 2)
    cv2.polylines(im, [np.c_[xs, ys].astype(np.int32)], False, (40, 60, 200), 5, cv2.LINE_AA)
    cv2.circle(im, (700, 250), 60, (20, 20, 20), 3, cv2.LINE_AA)
    cv2.putText(im, 'Total risk', (560, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.putText(im, 'size', (420, 570), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 20, 20), 2, cv2.LINE_AA)
    Image.fromarray(im).save(path, quality=90)


def photo(path):
    """a phone photo of a pencil drawing on a dark desk: the page lit unevenly with a shadow along its left edge, a
    spiral's holes, a box and a fainter line"""
    h, w = 700, 1000
    yy, xx = np.mgrid[0:h, 0:w]
    im = (55 + 15 * xx / w).astype(np.float32)                                # the desk
    page = (xx > 120) & (xx < 930) & (yy > 40) & (yy < 660)
    im[page] = (238 - 12 * yy / h)[page]
    shadow = page & (xx < 200)
    im[shadow] -= (45 * (200 - xx) / 80.0)[shadow]                           # a shadow from the left
    im = np.repeat(im[..., None], 3, 2)
    im = np.clip(im, 0, 255).astype(np.uint8).copy()
    for y in range(80, 640, 45):                                             # the spiral's holes
        cv2.circle(im, (100, y), 14, (20, 20, 20), -1, cv2.LINE_AA)
    cv2.rectangle(im, (350, 200), (650, 420), (140, 140, 145), 4, cv2.LINE_AA)  # pencil
    cv2.line(im, (300, 560), (800, 540), (172, 172, 172), 3, cv2.LINE_AA)       # pressed more lightly
    Image.fromarray(im).save(path, quality=88)


def stroke_width(img, XH):
    m = (np.asarray(img.convert('L')) < 128).astype(np.uint8)
    dt = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)
    return 2 * float(np.percentile(dt[dt > 0], 75)) / XH


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_sketch_')
    os.makedirs(tmp, exist_ok=True)
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '1', '--chars',
             'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,%+-*μσ<>()=|?'])
    import hwcs_engine as E
    import hwcs_sketch as SK
    E.set_style({})
    E.set_library(E.Lib(lib), calibrated=False)
    E.FIG_DIRS[:] = [EXFIG, tmp]

    print('1. the example sketches')
    for name, frac in (('normal_68_95.sketch', 0.9), ('gradient_descent.sketch', 0.85)):
        E.reset_warnings()
        b = ('fig', name, frac, {'crop': None, 'trim': True})
        S = SK.shape(b, (0, 0, 0), 1.0, (11, 7, 0))
        box, info = SK.build_fit(S, 50.0 * frac)
        strokes = [it for it in box.items if it['k'] == 's']
        glyphs = [it for it in box.items if it['k'] == 'g']
        check(not E.WARN['sketch'] and not E.WARN['missing'], f'{name}: no problem ({dict(E.WARN["sketch"])})')
        check(box.w <= 50.0 * frac + 1e-6 and box.h > 5, f'{name}: fits {50 * frac:g} x-heights ({box.w:.1f} wide, '
                                                         f'{box.h:.1f} high)')
        check(len(strokes) > 10 and len(glyphs) >= 4, f'{name}: {len(strokes)} strokes, {len(glyphs)} label glyphs')
        check(all(abs(it['thick'] - E.pen()) < 1e-9 or abs(it['thick'] - SK.HATCH_PEN * E.pen()) < 1e-9 or
                  it['thick'] > E.pen() for it in strokes), 'every line in the pen (hatching lighter, dots wider)')
        box2, _ = SK.build_fit(SK.shape(b, (0, 0, 0), 1.0, (11, 7, 0)), 50.0 * frac)
        box3, _ = SK.build_fit(SK.shape(b, (0, 0, 0), 1.0, (12, 7, 0)), 50.0 * frac)
        pts = lambda bx: [p for it in bx.items if it['k'] == 's' for p in it['pts']]
        check(pts(box) == pts(box2) and pts(box) != pts(box3), 'the same twice; another seed draws it anew')
    XH = 40.0
    cv = E.Canvas(int(box.w * XH) + 80, int(box.h * XH) + 80, XH)
    cv.draw_box(box, 40, 40 + box.h * XH)
    img = Image.fromarray(cv.compose())
    img.save(os.path.join(tmp, 'gradient_descent.png'))
    w = stroke_width(img, XH)
    check(abs(w - E.pen()) < 0.35 * E.pen(), f'drawn lines are the pen wide ({w:.3f} vs pen {E.pen():.3f} x-heights)')

    print('2. freehand')
    E.RNG = np.random.default_rng(3)
    devs = []
    for k in range(20):
        B = SK.Builder(E.pen())
        B.line([(0, 0), (30, 0)], {'col': (0, 0, 0), 'flags': set(), 'kv': {}})
        P = np.array(B.box.items[0]['pts'])
        devs.append(np.abs(P[:, 1]).max())
    check(0.02 < np.median(devs) < 0.6, f'a 30 x-height line leaves its course by {np.median(devs):.2f} x-heights '
                                         f'(median of 20)')
    B = SK.Builder(E.pen())
    B.line([(0, 0), (5, 5), (10, 0)], {'col': (0, 0, 0), 'flags': set(), 'kv': {}})
    P = np.array(B.box.items[0]['pts'])
    check(np.hypot(*(P - (5, 5)).T).min() < 1e-6, 'a polyline keeps its corner')
    ends = []
    for k in range(10):
        Q = SK.circle_pts(0, 0, 3, 3)
        ends.append(np.hypot(*(Q[-1] - Q[0])))
        ang = np.unwrap(np.arctan2(Q[:, 1], Q[:, 0]))
        check(abs(ang[-1] - ang[0]) > 2 * math.pi, 'a circle runs past its start') if k == 0 else None
    check(min(ends) > 0.02, f'... and does not meet it exactly (ends {min(ends):.2f}..{max(ends):.2f} apart)')
    B = SK.Builder(E.pen())
    poly = np.array([(0, 0), (10, 0), (10, 6), (0, 6)], float)
    SK.hatch(B, poly, {'col': (0, 0, 0), 'flags': {'dark'}, 'kv': {}})
    P = np.vstack([np.array(it['pts']) for it in B.box.items])
    check(len(B.box.items) > 10 and P[:, 0].min() > -0.2 and P[:, 0].max() < 10.2 and P[:, 1].min() > -0.2 and
          P[:, 1].max() < 6.2, f'crossed hatching: {len(B.box.items)} strokes, all inside the area')

    print('3. mistakes')
    open(os.path.join(tmp, 'bad.sketch'), 'w').write('view 0 1 0 1\nline 0 0 1 1\nsquiggle 3 4\nplot foo(x)\n'
                                                      'text 0.5 0.5 "ok"\n')
    E.reset_warnings()
    S = SK.shape(('fig', 'bad.sketch', 0.8, {}), (0, 0, 0))
    box, _ = SK.build_fit(S, 30)
    msgs = sorted(E.WARN['sketch'])
    check(any('line 3' in m and 'squiggle' in m for m in msgs) and any('line 4' in m and 'foo' in m for m in msgs),
          f'reported with line numbers: {msgs}')
    check(any(it['k'] == 'g' for it in box.items) and any(it['k'] == 's' for it in box.items),
          'the rest is still drawn')
    open(os.path.join(tmp, 'empty.sketch'), 'w').write('# nothing yet\n')
    E.reset_warnings()
    SK.shape(('fig', 'empty.sketch', 0.8, {}), (0, 0, 0))
    check(any('nothing to draw' in m for m in E.WARN['sketch']), 'an empty sketch is reported')

    print('4. tracing a picture')
    picture(os.path.join(tmp, 'chart.jpg'))
    tr = SK.trace('chart.jpg')
    trn = SK.trace('chart.jpg', notext=True)
    check(len(tr['fills']) == 1, f'one shaded area (the band; not the vignette or the gradient): {len(tr["fills"])}')
    long_ = [s for s in tr['strokes'] if s['len'] > 0.3]
    check(len(long_) >= 3, f'the axes and the curve are long strokes ({len(long_)})')
    words = [t for t in tr['texts'] if not t[4]]
    check(len(words) == 2, f'two pieces of lettering found: {[tuple(round(v, 2) for v in t[:4]) for t in words]}')

    def in_text(s):
        q = s['pts']
        return any(((q[:, 0] > x0) & (q[:, 0] < x1) & (q[:, 1] > y0) & (q[:, 1] < y1)).mean() > 0.8
                   for x0, y0, x1, y1, lone in tr['texts'] if not lone)
    n0, n1 = sum(map(in_text, tr['strokes'])), sum(map(in_text, trn['strokes']))
    check(n0 >= 8 and n1 == 0, f'lettering traced as {n0} strokes, none with notext')

    print('5. in a whole render')
    d = os.path.join(tmp, 'sheet')
    os.makedirs(os.path.join(d, 'figures'), exist_ok=True)
    shutil.copy(os.path.join(EXFIG, 'normal_68_95.sketch'), os.path.join(d, 'figures'))
    shutil.copy(os.path.join(tmp, 'chart.jpg'), os.path.join(d, 'figures'))
    open(os.path.join(d, 'figures', 'omega.sketch'), 'w').write('view 0 1 0 1\ncircle 0.5 0.5 0.3\n'
                                                               'text 0.5 0.5 "Ω"\n')
    open(os.path.join(d, 'content.md'), 'w').write(
        '== Figures\nThe normal curve.\n[fig normal_68_95.sketch 0.9]\nA chart.\n[fig chart.jpg 0.8 hand notext]\n'
        'A circle.\n[fig omega.sketch 0.3]\nThe end.\n')
    json.dump({'paper': 'A4', 'pages': 1, 'columns': 2, 'xh_range_mm': [2.0, 2.0], 'search_steps': 1,
               'header': {'text': '', 'page_numbers': False}}, open(os.path.join(d, 'config.json'), 'w'))
    run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(d, 'content.md'), '--library', lib,
         '--config', os.path.join(d, 'config.json'), '--out', os.path.join(d, 'out'), '--preview', '--no-pdf'])
    rep = json.load(open(os.path.join(d, 'out', 'report.json')))
    figs = [i for i in rep['items'] if i['kind'] == 'fig']
    check(len(figs) == 3 and all(f['h_mm'] > 5 for f in figs), f'three figures placed ({len(figs)})')
    check(list(rep['warnings'].get('sketch', {})) == [], f'no sketch problem: {rep["warnings"].get("sketch")}')
    page = np.asarray(Image.open(os.path.join(d, 'out', 'page1.png')).convert('RGB')).astype(int)
    grey = (np.abs(page[..., 0] - page[..., 2]) < 8) & (page[..., 0] > 140) & (page[..., 0] < 235)
    near_ink = cv2.dilate((page.min(2) < 120).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    n = int((grey & ~near_ink).sum())
    check(n < 200, f'no pasted grey shading or paper tone (grey away from the ink: {n} px)')
    qa = subprocess.run([PY, os.path.join(SCRIPTS, 'qa.py'), 'check', '--report',
                         os.path.join(d, 'out', 'report.json')], capture_output=True, text=True).stdout
    check('hand-drawn figure' not in qa, 'the render check finds no figure problem')
    import plan_template as PT
    import render_sheet as RS
    cfg, blocks = RS.setup(os.path.join(d, 'config.json'), lib, [os.path.join(d, 'figures')],
                           os.path.join(d, 'content.md'))
    freq, _ = PT.inventory(blocks, cfg, RS.Geometry(cfg))
    check(freq.get('Ω', 0) >= 1 and freq.get('σ', 0) >= 1, f'label characters in the template inventory '
                                                            f'(Ω {freq.get("Ω", 0)}, σ {freq.get("σ", 0)})')

    print('6. TikZ and hwcs.py sketch')
    t = os.path.join(tmp, 'tikz')
    os.makedirs(t, exist_ok=True)
    open(os.path.join(t, 's.tex'), 'w').write('\\documentclass{article}\\begin{document}\\section{A}\nText.\n'
                                              '\\begin{tikzpicture}\\draw[->] (0,0) -- (2,0);\\end{tikzpicture}\n'
                                              'More.\\end{document}\n')
    run([os.path.join(SCRIPTS, 'tex_to_markup.py'), os.path.join(t, 's.tex'), '--out', os.path.join(t, 'c.md'),
         '--figures-out', os.path.join(t, 'figures')])
    md = open(os.path.join(t, 'c.md')).read()
    src = open(os.path.join(t, 'figures', 'tikz1.sketch')).read()
    check('[fig tikz1.sketch 0.8]' in md and '\\draw' not in md and '# \\draw[->] (0,0) -- (2,0);' in src,
          'a tikzpicture becomes [fig tikz1.sketch 0.8], its source kept as comments')
    w = os.path.join(tmp, 'work')
    os.makedirs(w, exist_ok=True)
    shutil.copy(os.path.join(d, 'content.md'), w)
    shutil.copy(os.path.join(d, 'config.json'), w)
    json.dump({'content': os.path.join(w, 'content.md'), 'config': os.path.join(w, 'config.json'),
               'figures': os.path.join(w, 'figures'), 'library': lib}, open(os.path.join(w, 'hwcs.json'), 'w'))
    out = run([os.path.join(SCRIPTS, 'hwcs.py'), '--work', w, 'sketch', os.path.join(tmp, 'chart.jpg')])
    sk = open(os.path.join(w, 'figures', 'chart.sketch')).read()
    check('image "chart.jpg" notext' in sk and sk.count('# text ') >= 2 and
          os.path.exists(os.path.join(w, 'out', 'sketch', 'chart_grid.png')) and 'PROBLEM' not in out,
          'hwcs.py sketch starts chart.sketch (traced, lettering left out, labels to write) and draws it')

    st = os.path.join(tmp, 'startw')
    shutil.copy(os.path.join(tmp, 'chart.jpg'), t)
    open(os.path.join(t, 's2.tex'), 'w').write('\\documentclass{article}\\usepackage{graphicx}\\begin{document}'
                                               '\\section{A}\nText.\n\\includegraphics[width=0.8\\linewidth]{chart.jpg}\n'
                                               '\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}\n'
                                               'More.\\end{document}\n')
    out = run([os.path.join(SCRIPTS, 'hwcs.py'), '--work', st, 'start', os.path.join(t, 's2.tex'),
               '--paper', 'A4', '--effort', 'quick'])
    check('1 picture(s) pasted as they are, 1 drawn by hand' in out and 'figures original or drawn by hand?' in out
          and os.path.exists(os.path.join(st, 'template', 'template.pdf')),
          'start without an answer lists the figures, reminds to ask original or hand-drawn, plans the template')
    st2 = os.path.join(tmp, 'startw_hand')
    out = run([os.path.join(SCRIPTS, 'hwcs.py'), '--work', st2, 'start', os.path.join(t, 's2.tex'),
               '--paper', 'A4', '--effort', 'quick', '--figures', 'hand'])
    check('NEXT: draw the figures by hand' in out and 'chart.jpg' in out.split('NEXT:')[-1]
          and not os.path.exists(os.path.join(st2, 'template')),
          'start --figures hand stops before the template and lists the pictures to redraw')

    print('7. richer figures: tables, arcs, braces, node shapes, regions, a highlighter, labels kept clear')
    E.FIG_DIRS[:] = [EXFIG, tmp]
    E.set_library(E.Lib(lib), calibrated=False)          # the inventory above counted with an empty library
    E.reset_warnings()
    open(os.path.join(tmp, 'rich.sketch'), 'w').write('\n'.join([
        'view 0 12 0 8', 'aspect 0.6667',
        'matrix 0 4 3 7 "0 1 1" "1 $x$ 0" ". 2 3"',
        'grid 4 4 6 6 2 2',
        'arc 8 5 1 0 90 "a"',
        'brace 0 3.8 3 3.8 "n" mirror',
        'node A 1 1.5 "Sun" circle',
        'node B 4.5 1.5 "ab" ellipse',
        'node C 7.5 1.5 "x" diamond fill=yellow',
        'node D 10.5 1.5 "box" box w=2 h=1.2 shaded',
        'edge A B',
        'edge B C ->',
        'hatch circle 9 6.5 1 and circle 10.2 6.5 1',
        'text 6 7.5 "two\\\\lines"',
        'text 10.5 3.6 "**hi**"']) + '\n')
    b = ('fig', 'rich.sketch', 1.0, {'crop': None, 'trim': True})
    S = SK.shape(b, (0, 0, 0), 1.0, (21, 1, 0))
    check(not E.WARN['sketch'], f'every new command understood ({dict(E.WARN["sketch"])})')
    texts = [op for op in S.ops if op[0] == 'text']
    check(len(texts) == 10 and sum(op[0] == 'grid' for op in S.ops) == 2,
          f'matrix: a grid and its 8 entries (an empty cell skipped); {len(texts)} labels in all')
    two = [op for op in texts if op[3].d > 1.2]
    check(len(two) == 1, 'a label with \\\\ is written on two lines')
    box, info = SK.build_fit(S, 60.0)
    x0, x1, y0, y1 = info['view']
    sx, sy = info['W'] / (x1 - x0), info['H'] / (y1 - y0)
    data = lambda p: ((p[0] - info['ox']) / sx + x0, (p[1] - info['oy']) / sy + y0)
    hat = [data(p) for it in box.items if it['k'] == 's' and it.get('soft') and not it.get('wash')
           for p in it['pts'] if data(p)[1] > 5.2]
    tol = 0.15
    ok = hat and all(math.hypot(x - 9, y - 6.5) < 1 + tol and math.hypot(x - 10.2, y - 6.5) < 1 + tol for x, y in hat)
    check(bool(ok), f'hatch A and B stays where both are ({len(hat)} points)')
    wash = [it for it in box.items if it.get('wash')]
    check(len(wash) >= 1, 'fill=yellow colours the node in with a highlighter')
    counts = []
    for arrow in ('', ' ->'):
        open(os.path.join(tmp, 'edge.sketch'), 'w').write(f'view 0 4 0 1\nnode A 0.5 0.5 "a"\nnode B 3.5 0.5 "b"\n'
                                                          f'edge A B{arrow}\n')
        bx, _ = SK.build_fit(SK.shape(('fig', 'edge.sketch', 1.0, {'crop': None, 'trim': True}), (0, 0, 0), 1.0,
                                      (23, 1, 0)), 30.0)
        counts.append(sum(1 for it in bx.items if it['k'] == 's'))
    check(counts[1] == counts[0] + 1, f'an edge has an arrowhead only when asked ({counts[0]} and {counts[1]} strokes)')
    fr = SK.node_frame(None, 'ellipse', 4, 2)
    check(abs(SK.frame_dist(fr, 'ellipse', (1, 0)) - 2) < 1e-6 and abs(SK.frame_dist(fr, 'ellipse', (0, 1)) - 1) < 1e-6
          and abs(SK.frame_dist((2, 1), 'diamond', (0.7071, 0.7071)) - 1 / (0.7071 / 2 + 0.7071)) < 1e-3,
          'edges meet ellipse and diamond frames')
    for t in ('Sun', 'box', 'x'):
        lb = SK.label_box(t, 0.9, (0, 0, 0), None)
        r = SK.node_frame(lb, 'circle')[0]
        check(r >= math.hypot(SK.ink_width(lb) / 2, (lb.h + lb.d) / 2) + 0.1, f'a circle node is roomy round "{t}"')
    XH = 30.0
    cv = E.Canvas(int(box.w * XH) + 80, int(box.h * XH) + 80, XH)
    cv.draw_box(box, 40, 40 + box.h * XH)
    img = np.asarray(Image.fromarray(cv.compose()).convert('RGB')).astype(int)
    Image.fromarray(img.astype(np.uint8)).save(os.path.join(tmp, 'rich.png'))
    yel = (img[..., 0] > 200) & (img[..., 1] > 180) & (img[..., 2] < img[..., 1] - 40)
    px = lambda x, y: (40 + (x - x0) * sx * XH + info['ox'] * XH, 40 + box.h * XH - ((y - y0) * sy + info['oy']) * XH)
    cx, cy = px(7.5, 1.5)
    hx, hy = px(10.5, 3.6)
    near = lambda X, Y, r: yel[max(0, int(Y - r)):int(Y + r), max(0, int(X - r)):int(X + r)].sum()
    check(near(cx, cy, 0.6 * XH) > 30, 'the highlighter shows inside the node')
    check(near(hx, hy, 1.2 * XH) > 30, '**bold** in a label: the highlighter under the label, not at the figure\'s foot')
    E.reset_warnings()
    open(os.path.join(tmp, 'clear.sketch'), 'w').write('\n'.join([
        'view 0 20 0 8', 'aspect 0.4', 'line 0 2 20 2', 'line 0 2.4 20 2.4', 'text 10 2 "abc" above',
        'line 0 6 20 6', 'text 10 6 "xyz"', 'line 0 0 1 1 color=chartreuse']) + '\n')
    S = SK.shape(('fig', 'clear.sketch', 1.0, {'crop': None, 'trim': True}), (0, 0, 0), 1.0, (22, 1, 0))
    check(any('unknown colour' in w for w in E.WARN['sketch']), 'an unknown colour is reported')
    box, info = SK.build_fit(S, 40.0)
    check(info['touch'] == ['xyz'], f'a label set on a line steps clear of it; one centred on a line is reported '
                                     f'({info["touch"]})')

    print('8. a photo of a page')
    photo(os.path.join(tmp, 'page.jpg'))
    tr = SK.trace('page.jpg')
    pts = np.vstack([s_['pts'] for s_ in tr['strokes']]) if tr['strokes'] else np.zeros((0, 2))
    W_ = tr['w']
    inside_page = (pts[:, 0] > 125 / 1000) & (pts[:, 0] < 925 / 1000) & (pts[:, 1] > (700 - 655) / 1000) & \
        (pts[:, 1] < (700 - 45) / 1000)
    check(len(pts) and inside_page.all() and not tr['fills'],
          f'only the page is traced: no desk, spiral, page edge or shadow ({len(tr["fills"])} shaded areas, '
          f'{int((~inside_page).sum())} points off the page)')
    faint = [s_ for s_ in tr['strokes'] if s_['len'] > 0.3 and np.all(np.abs(s_['pts'][:, 1] - (700 - 550) / 1000) < 0.03)]
    check(len(faint) >= 1, 'the faint pencil line is traced')
    inbox = sum(s_['len'] for s_ in tr['strokes'] if np.all((s_['pts'][:, 0] > 0.34) & (s_['pts'][:, 0] < 0.66)))
    check(inbox > 0.9, f'the box is traced (strokes {inbox:.2f} long, its outline 1.04)')

    print('9. dashes')
    pen = E.pen()
    on, off = SK.DASH
    line = np.c_[np.linspace(0, 40, 600), np.zeros(600)]
    segs, rr = SK.chop(line, on, off, pen=pen)
    seen = np.array([r[0] for r in rr[:-1]]) + 0.6 * pen             # the last runs to the end: left out
    gaps = np.array([r[1] for r in rr[:-1]]) - 0.6 * pen
    cv = seen.std() / seen.mean()
    check(0.15 < cv < 0.4 and abs(seen.mean() - on) < 0.25 * on,
          f'dashes differ like a hand\'s: {seen.mean():.2f} long on average, spread {cv:.2f}')
    check(seen.min() >= 0.65 * on and seen.max() <= 1.8 * on and gaps.min() >= 0.45 * off and gaps.std() > 0.1 * off,
          f'no dash reads as a dot, no gap closes up (dashes {seen.min():.2f}-{seen.max():.2f}, gaps '
          f'{gaps.min():.2f}-{gaps.max():.2f})')
    check(np.allclose(segs[0][0], line[0], atol=0.05) and np.allclose(segs[-1][-1], line[-1], atol=0.05),
          'the first dash starts on the line\'s start and the last ends on its end (where an arrowhead goes)')
    ring = np.c_[np.cos(np.linspace(0, 2 * np.pi, 300)), np.sin(np.linspace(0, 2 * np.pi, 300))] * 4
    segs, rr = SK.chop(ring, on, off, closed=True, pen=pen)
    check(np.hypot(*(segs[-1][-1] - ring[0])) > 0.5 * off, 'a dashed loop stops a gap short of where it began')
    segs, rr = SK.chop(line[line[:, 0] <= 1.6], on, off, pen=pen)
    check(len(segs) >= 2, f'a short dashed line still has dashes ({len(segs)})')
    B = SK.Builder(pen)
    rows = {}
    for i in range(30):
        n0 = len(B.box.items)
        B.line([(0, 3 * i), (20, 3 * i)], {'flags': {'dashed'}, 'col': (0, 0, 0)})
        q = np.vstack([np.array(it['pts']) for it in B.box.items[n0:]])
        rows[i] = np.abs(q[:, 1] - 3 * i).max()
    B = SK.Builder(pen)
    for i in range(30):
        B.line([(0, 3 * i), (20, 3 * i)], {'flags': set(), 'col': (0, 0, 0)})
    solid = np.mean([np.abs(np.array(it['pts'])[:, 1] - 3 * i).max() for i, it in enumerate(B.box.items)])
    dashed = np.mean(list(rows.values()))
    check(dashed > 1.5 * solid, f'a dashed line wanders off its course more than a solid one (on 20 x-heights: '
                                f'{dashed:.2f} against {solid:.2f})')
    B = SK.Builder(pen)
    B.line([(0, 0), (8, 0), (8, 8)], {'flags': {'dashed'}, 'col': (0, 0, 0)})
    ds = [np.array(it['pts']) for it in B.box.items if it['k'] == 's']
    bent = [q for q in ds if (q[:, 0] < 7.3).any() and (q[:, 1] > 0.7).any()]
    near = [q for q in ds if np.hypot(q[:, 0] - 8, q[:, 1]).min() < 0.2]
    check(not bent and len(near) >= 2, f'round a corner each side has its own dashes, meeting at the corner '
                                       f'({len(bent)} bent round it, {len(near)} reach it)')
    spread = {}
    for kind in ('solid', 'dashed'):
        B = SK.Builder(pen)
        for i in range(20):
            SK.draw_loop(B, SK.circle_pts(0, 0, 4, 4), {'flags': {kind} - {'solid'}, 'col': (0, 0, 0)})
        q = np.vstack([np.array(it['pts']) for it in B.box.items if it['k'] == 's'])
        r = np.hypot(q[:, 0], q[:, 1])
        spread[kind] = r.std() / r.mean()
    check(spread['dashed'] > 1.5 * spread['solid'], f'a dashed circle is less round than a solid one (radius '
                                                    f'spread {spread["dashed"]:.3f} against {spread["solid"]:.3f})')
    B = SK.Builder(pen)
    B.line([(0, 0), (12, 0)], {'flags': {'dotted'}, 'col': (0, 0, 0)})
    dots = [it for it in B.box.items if it['k'] == 's']
    check(len(dots) >= 12 and all(len(it['pts']) >= 2 for it in dots),
          f'a dotted line is drawn as dots ({len(dots)} along 12 x-heights)')
    img = np.full((200, 1400), 255, np.uint8)
    for k in range(14):                                              # a drawing program's dashes: all alike
        cv2.line(img, (60 + k * 90, 100), (60 + k * 90 + 55, 100), 0, 5)
    cv2.imwrite(os.path.join(tmp, 'dashes.png'), img)
    open(os.path.join(tmp, 'dt.sketch'), 'w').write('view 0 10 0 1.4\nimage dashes.png 0 0 10 1.4\n')
    S = SK.shape(('fig', 'dt.sketch', 1.0, {'crop': None, 'trim': True}), (0, 0, 0), 1.0, (23, 1, 0))
    box, info = SK.build_fit(S, 40.0)
    lens = [x for x in (SK.arclen(np.array(it['pts']))[-1] for it in box.items if it['k'] == 's') if x > 0.3]
    check(len(lens) >= 12 and np.std(lens) / np.mean(lens) > 0.05,
          f'a traced picture\'s dashes come out of different lengths (spread {np.std(lens) / max(np.mean(lens), 1e-9):.2f})')

    print(f'files in {tmp}')
    if FAILS:
        print(f'FAIL ({len(FAILS)})')
        sys.exit(1)
    print('PASS')
    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
