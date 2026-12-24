#!/usr/bin/env python3
"""Chinese, English and formulas on one sheet, each with its own layout, with font glyphs (~15 s).

  python3 tests/test_three_scripts.py [--keep DIR]

1. habits of formula glyphs ("math", HAND math_*): unset they are the text's to the last digit; set, they change
   formulas only, and the text's change text only;
2. a sheet mainly in Chinese limits the word space and wobble of English and the spacing of inline formulas; an
   English sheet and displays keep the writer's own, and what is set by hand wins;
3. the room where they meet: inside an English phrase no wider than between it and the Chinese around it;
4. calibrate.py --missing finds the width and slant of formula glyphs from the lines kept in the library.
"""
import argparse, json, math, os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import test_dense as TD
from test_dense import check, glyphs, run, SCRIPTS, SKILL, CHARS, FAILS

WRITER = {'word_space': 1.43, 'word_gap_lo': -0.58, 'word_gap_hi': 0.95, 'word_size': 0.11, 'word_dy': 0.05,
          'jit_size': 0.077, 'jit_y': 0.06, 'width_scale': 0.85, 'slant': 0.08, 'rel_space': 0.74, 'bin_space': 0.47}
ZH = '样本 batch size 的方差 $x=a+b$ 为均值，和 weight decay 的回归模型 $y$ 检验假设。'
EN = 'The batch size and the variance $x=a+b$ of the weight decay.'


def shape(box):
    return [(it['v'].ch, it['s'], it['sx'], it['y'], it['sh'], it['rot']) for it in glyphs(box)]


def test_math_habits(E):
    print('1. formulas have habits of their own')

    def both(**hand):
        E.set_hand({**WRITER, **hand})
        a = [shape(b) for b, _ in E.para_chunks('mean value', key=(1, 2, 3))]
        E.keyed(4, 5)
        return a, shape(E.math_box(r'\left(\frac{A_t}{b}\right)+\sum_i\hat c', E.St(1.0, True)))
    t0, m0 = both()
    same = {'math_' + k: E.DEFAULT_HAND[k] for k in ('letter_space', 'jit_width', 'jit_rot', 'jit_shear', 'jit_space')}
    same.update({'math_' + k: WRITER[k] for k in ('width_scale', 'slant', 'jit_size', 'jit_y')})
    check(both(**same) == (t0, m0), "unset, a formula's glyphs are drawn with the text's habits")
    t1, m1 = both(math_width_scale=1.0, math_slant=0.0, math_jit_size=0.0)
    check(t1 == t0 and m1 != m0, 'set, they change formulas and leave the text alone')
    lean = lambda m: sum(g[4] for g in m) / len(m)
    check(lean(m0) > 0.05 and abs(lean(m1)) < 0.02, f'an upright formula in leaning text ({lean(m0):.3f} -> {lean(m1):.3f})')
    t2, m2 = both(**{**same, 'slant': 0.2, 'jit_size': 0.0})
    check(t2 != t0 and m2 == m0, "the text's habits then change the text only")
    E.set_hand({})
    check(E.math_params({'slant': 0.1, 'rel_space': 0.5, 'size': 0.9, 'nonsense': 1}) ==
          {'math_slant': 0.1, 'rel_space': 0.5, 'math_size': 0.9}, '"math" in config.json: names with or without math_')
    E.set_hand({'math_size': 0.8})
    small = E.para_chunks('$x$')[0][0]
    E.set_hand({})
    check(abs(glyphs(small)[0]['s'] / glyphs(E.para_chunks('$x$')[0][0])[0]['s'] - 0.8) < 0.12, '"size" scales formulas')


def setup(tmp, lib, E, RS, text, **cfg):
    """the habits a sheet with this content and config is drawn with"""
    c, m = os.path.join(tmp, 'cfg.json'), os.path.join(tmp, 'three.md')
    json.dump(cfg, open(c, 'w'))
    open(m, 'w', encoding='utf-8').write(text)
    RS.setup(c, lib, [], m)
    return dict(E.HAND)


def test_limits(tmp, lib, E, RS):
    print('2. limits on a Chinese sheet')
    json.dump({'version': 1, 'params': WRITER}, open(os.path.join(lib, 'style.json'), 'w'))
    check(E.mainly_chinese(ZH) and not E.mainly_chinese(EN) and not E.mainly_chinese(EN + '（方差）') and
          not E.mainly_chinese('$$ 方差方差 = x\nmean'), 'which sheets are mainly Chinese')
    en, zh = setup(tmp, lib, E, RS, EN), setup(tmp, lib, E, RS, ZH)
    check(all(en[k] == v for k, v in WRITER.items()) and en['inline_rel_space'] is None,
          "an English sheet keeps the writer's habits")
    M = E.DEFAULT_STYLE['mixed']
    check(all(zh[k] == M[k] for k in ('word_space', 'word_size', 'word_dy', 'jit_size', 'jit_y')) and
          abs(zh['word_gap_hi'] - 0.95 * M['word_space'] / 1.43) < 1e-9, 'a Chinese one limits word space and wobble')
    sp = lambda d: E.line_space('rel_space', E.St(1.0, d))[0]
    check(sp(False) == M['rel_space'] and sp(True) == 0.74, 'and = in a line of text, not in a display')
    check(all(zh[k] == WRITER[k] for k in ('width_scale', 'slant')), 'the letters keep their width and slant')
    on = setup(tmp, lib, E, RS, ZH, hand={'word_space': 0.9, 'rel_space': 0.6}, math={'jit_y': 0.1})
    check(on['word_space'] == 0.9 and sp(False) == 0.6 and on['math_jit_y'] == 0.1 and on['jit_y'] == M['jit_y'],
          'a habit set by hand wins')
    check(setup(tmp, lib, E, RS, ZH, mixed={'limit': False})['word_space'] == 1.43 and
          setup(tmp, lib, E, RS, EN, mixed={'limit': True, 'word_space': 0.7})['word_space'] == 0.7,
          '"limit": true / false decides by hand')


def test_rooms(tmp, lib, E, RS):
    print('3. where they meet')

    def rooms(**cfg):
        setup(tmp, lib, E, RS, ZH, **cfg)
        ch, out = E.para_chunks(ZH, key=(3, 1, 4)), {}
        name = [''.join(g['v'].ch for g in glyphs(b)) for b, _ in ch]
        left = lambda b: min(it['x'] + E.cjk_ink(it['v'])[0] * it['s'] * it['sx'] for it in glyphs(b))
        right = lambda b: max(it['x'] + E.cjk_ink(it['v'])[1] * it['s'] * it['sx'] for it in glyphs(b))
        for (a, _), (b, g), na, nb in zip(ch, ch[1:], name, name[1:]):
            out[na, nb.rstrip('=')] = a.w - right(a) + g + left(b)
        return out
    r = rooms()
    phrase, edge = max(r['batch', 'size'], r['weight', 'decay']), min(r['size', '的'], r['decay', '的'])
    check(0.3 < phrase < edge + 0.2, f'an English phrase holds together ({phrase:.2f} inside, {edge:.2f} around it)')
    check(r['差', 'x'] > r['的', '方'] and r['差', 'x'] > 0.4, f"room before a formula ({r['差', 'x']:.2f})")
    w = rooms(mixed={'cjk_latin': 0.9})
    v = rooms(mixed={'cjk_math': 0.9})
    d = lambda a, k: a[k] - r[k]
    check(d(w, ('size', '的')) > 0.35 and abs(d(w, ('差', 'x'))) < 0.05 and d(v, ('差', 'x')) > 0.3 and
          abs(d(v, ('size', '的'))) < 0.05, 'English and formulas have a room of their own next to Chinese')
    setup(tmp, lib, E, RS, ZH)
    h = [g for _, g in E.para_chunks('1 样本', bold_all=True)] + [g for _, g in E.para_chunks('1 Mean', bold_all=True)]
    check(h[1] == h[4] == 1.0, "the room after a heading's number does not depend on what follows")


def test_measured(tmp, lib, E):
    print('4. calibrate.py --missing')
    import numpy as np
    import calibrate as K
    want = {'math_width_scale': 1.0, 'math_slant': -0.05}
    text = {'width_scale': 0.88, 'slant': 0.12, 'word_space': 0.8}
    maths = [r'P(AB)=P(A)P(B)', r'E(X+Y)=E(X)+E(Y)', r'N=120+4+305', r'H(K)=U(n)+C(m)', r'F(b)-F(a)=G(h)',
             r'M=ABCD+EFGH']
    lines = [('text', 'the band played until dark'), ('text', 'hold the left handle and pull')]
    lines += [('math', m) for m in maths]
    E.set_style({})
    E.set_library(E.Lib(lib), calibrated=False)
    K.use_hand({**text, **want})
    os.makedirs(os.path.join(lib, 'natural'), exist_ok=True)
    from PIL import Image
    for k, (kind, src) in enumerate(lines):
        n = K.render_text(src, 40, 50 + k) if kind == 'text' else K.render_math(src, 40, 50 + k)[0]
        im = K._crop_ink(n, 6)
        Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).save(
            os.path.join(lib, 'natural', f'{kind}_{k + 1:02d}.png'))
    path = os.path.join(lib, 'style.json')
    json.dump({'version': 1, 'params': {**text, 'rel_space': 0.42}, 'evidence': {'rel_space': {'gaps': 6}},
               'lines': [{'name': str(i), 'kind': k, 'content': c} for i, (k, c) in enumerate(lines)]}, open(path, 'w'))
    cmd = [os.path.join(SCRIPTS, 'calibrate.py'), '--missing', '--library', lib]
    run(cmd)
    st = json.load(open(path, encoding='utf-8'))
    p, n = st['params'], st['evidence'].get('math_slant', {}).get('lines', 0)
    lean = text['slant'] + (want['math_slant'] - text['slant']) * n / (n + 4)       # few formulas: part of the way
    check(abs(p.get('math_width_scale', 0) - 1.0) < 0.05, f"width of formula glyphs 1.0, text 0.88: measured "
          f"{p.get('math_width_scale')}")
    check(n >= 4 and abs(p['math_slant'] - lean) < 0.03, f"slant -0.05, text 0.12: {p.get('math_slant')} from {n} "
          f'formulas (expected {lean:.3f})')
    check(all(p[k] == v for k, v in text.items()) and p['rel_space'] == 0.42, 'what was measured before stays')
    check('nothing new' in run(cmd), 'a second run adds nothing')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_three_')
    os.makedirs(tmp, exist_ok=True)
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        src = os.path.join(tmp, 'chars.md')
        open(src, 'w', encoding='utf-8').write(ZH)
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '1', '--chars', CHARS + '^∑Σ'])
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(ROOT, 'tests', 'fonts',
             'XiaolaiSC-TestSubset.ttf'), '--chars-from', src, '--missing', '--standin', '--variants', '1'])
    import hwcs_engine as E
    import render_sheet as RS
    E.set_library(E.Lib(lib), calibrated=False)
    E.set_style({})
    test_math_habits(E)
    test_limits(tmp, lib, E, RS)
    test_rooms(tmp, lib, E, RS)
    test_measured(tmp, lib, E)
    print()
    if FAILS:
        print(f'{len(FAILS)} FAILED')
        sys.exit(1)
    print('ALL PASSED')


if __name__ == '__main__':
    main()
