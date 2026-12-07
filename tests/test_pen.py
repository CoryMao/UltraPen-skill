#!/usr/bin/env python3
"""One pen at every size, and **bold** as a highlighter, with font glyphs instead of real handwriting (~15 s).

  python3 tests/test_pen.py [--keep DIR]

1. even pen: a letter drawn small, at the body size and large comes out with nearly the same stroke width (the
   writer's pen); with "pen": "scaled" the width grows with the size, as before;
2. a variant written with a heavier hand keeps only a small share of its extra weight;
3. **bold** in text: its words are written like any other ("bold": "highlight", the default) with a highlighter
   stroke behind them; the ink is exactly the ink of "plain"; "heavy" thickens the strokes and draws no
   highlighter; headings stay heavy; the highlighter stays under the ink and compose() matches compose_float().
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
sys.path.insert(0, SCRIPTS)
PY = sys.executable
FAILS = []
CONTENT = '''== Heading
Plain words come first in this line. **Marked words here** and then plain words again, on and on.
'''


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def run(args):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(1)
    return r.stdout


def width(E, v, s, XH=48.0):
    """stroke width (x-heights of the body) of variant v drawn at size s"""
    cv = E.Canvas(int(8 * XH), int(6 * XH), XH)
    it = dict(k='g', v=v, x=0.0, y=0.0, s=s, sx=1.0, sy=1.0, rot=0.0, sh=0.0, bold=False, color=(0, 0, 0))
    cv.glyph(it, 2 * XH, 4 * XH)
    m = (cv.layers[(0, 0, 0)] > 127).astype(np.uint8)
    dt = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)
    return 2 * float(np.percentile(dt[dt > 0], 90)) / XH


def render(tmp, lib, name, **cfg):
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    json.dump(dict({'paper': 'A4', 'pages': 1, 'columns': 2, 'xh_range_mm': [2.4, 2.4], 'search_steps': 1,
                    'header': {'text': '', 'page_numbers': False}}, **cfg),
              open(os.path.join(d, 'config.json'), 'w'))
    open(os.path.join(d, 'content.md'), 'w').write(CONTENT)
    run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(d, 'content.md'), '--library', lib,
         '--config', os.path.join(d, 'config.json'), '--out', os.path.join(d, 'out'), '--preview', '--no-pdf'])
    return np.asarray(Image.open(os.path.join(d, 'out', 'page1.png')).convert('RGB')).astype(np.int16)


def yellow(img):
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    return (r > 200) & (g > 170) & (r - b > 50)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_pen_')
    os.makedirs(tmp, exist_ok=True)
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '1', '--chars', 'abcdefghijklmnopqrstuvwxyzHMPW.,'])
    import hwcs_engine as E

    print('1. one pen at every size')
    E.set_style({})
    E.set_library(E.Lib(lib), calibrated=False)
    v = E.LIB.by['o'][0]
    sizes = (0.6, 1.0, 1.6)
    even = [width(E, v, s) for s in sizes]
    E.set_style({'pen': 'scaled'})
    scaled = [width(E, v, s) for s in sizes]
    print('   pen %.3f; even %s; scaled %s' % (E.LIB.pen, ' '.join(f'{w:.3f}' for w in even),
                                             ' '.join(f'{w:.3f}' for w in scaled)))
    check(max(even) / min(even) < 1.2, f'"even": sizes 0.6 .. 1.6 give strokes within 20% '
                                        f'({max(even) / min(even):.2f}x)')
    check(scaled[2] / scaled[0] > 2.0, f'"scaled": the stroke grows with the size ({scaled[2] / scaled[0]:.2f}x)')
    check(abs(even[1] - E.LIB.pen) < 0.25 * E.LIB.pen, f'"even" at the body size is the pen: {even[1]:.3f}')

    print('2. a heavier hand')
    E.set_style({})
    r = max(1, int(round(0.03 * v.ppu)))
    heavy = E.make_var('o', cv2.dilate(v.A, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)),
                       v.base, v.ppu, 'T', 'heavy-o')
    q = E.var_pen(heavy) / E.var_pen(v)
    wh = width(E, heavy, 1.0)
    E.set_style({'pen': 'scaled'})
    whs = width(E, heavy, 1.0)
    print(f'   variant {q:.2f}x the pen: drawn {wh / even[1]:.2f}x ("even"), {whs / scaled[1]:.2f}x ("scaled")')
    check(wh / even[1] < 1 + 0.5 * (q - 1) and whs / scaled[1] > 1 + 0.7 * (q - 1),
          '"even" keeps a small share of the extra weight, "scaled" all of it')

    print('3. bold as a highlighter')
    E.set_style({})
    E.RNG = np.random.default_rng(1)
    items = [it for b, _ in E.para_chunks('plain **marked** plain') for it in b.items]
    hl = ''.join(it['v'].ch for it in items if it.get('hl'))
    check(hl == 'marked' and not any(it['bold'] for it in items), f'only the marked word is highlighted ({hl!r}), '
                                                                  'written with the normal pen')
    items = [it for b, _ in E.para_chunks('A **heading**', bold_all=True) for it in b.items]
    check(all(it['bold'] and not it.get('hl') for it in items), 'headings stay heavy, no highlighter')
    E.set_style({'bold': 'heavy'})
    items = [it for b, _ in E.para_chunks('plain **marked** plain') for it in b.items]
    check(sum(it['bold'] for it in items) == 6 and not any(it.get('hl') for it in items), '"heavy": thick strokes')
    hi = render(tmp, lib, 'highlight')
    pl = render(tmp, lib, 'plain', bold='plain')
    hv = render(tmp, lib, 'heavy', bold='heavy')
    n = int(yellow(hi).sum())
    check(n > 2000 and not yellow(pl).any() and not yellow(hv).any(),
          f'a highlighter stroke with "highlight" ({n} px), none with "plain" or "heavy"')
    check(np.array_equal(hi[..., 0], pl[..., 0]), 'the ink is exactly the ink of "plain" (the red channel, which '
                                                  'yellow leaves alone, is identical)')
    check((hv[..., 0] < 128).sum() > (pl[..., 0] < 128).sum() * 1.03, '"heavy" puts down more ink')
    ink = (pl[..., 0] < 60)
    check((hi[..., 2][ink] < 70).all(), 'the ink stays dark on the highlighter')
    E.set_style({})
    cv = E.Canvas(400, 120, 40.0)
    cv.draw_box(E.mark_hl(E.word_box('marked', 1.0, False, (0, 0, 0))), 40, 80)
    a1, a2 = cv.compose().astype(int), cv.compose_float().astype(int)
    check(np.abs(a1 - a2).max() <= 1 and yellow(a1).any(), 'compose() matches compose_float() with a highlighter')

    print(f'files in {tmp}')
    if FAILS:
        print(f'FAIL ({len(FAILS)})')
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
