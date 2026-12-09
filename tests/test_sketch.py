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
   and reminds of the original or hand-drawn choice, --figures hand stops before the template; hwcs.py sketch starts a .sketch from a
   picture and draws it.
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
             'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,%+-*μσ<>()=|'])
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

    print(f'files in {tmp}')
    if FAILS:
        print(f'FAIL ({len(FAILS)})')
        sys.exit(1)
    print('PASS')
    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
