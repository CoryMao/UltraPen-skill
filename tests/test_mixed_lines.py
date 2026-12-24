#!/usr/bin/env python3
"""Practice lines that mix Chinese and English: picked from the sheet, read back, applied - with font glyphs (~30 s).

  python3 tests/test_mixed_lines.py [--keep DIR]

1. which sheets get them, and which lines: whole clauses with both scripts, simple formulas only;
2. the template: 6 of them on the sentence page, none once they were measured, none for an English sheet;
3. a simulated writer with other room between the scripts and other sizes: calibrate.py finds them, also when the
   writer leaves out a word, and draws a stray mark;
4. a sheet is then drawn with these values instead of the limits; config.json and "neat" still count.
"""
import argparse, json, os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import test_dense as TD
from test_dense import check, run, SCRIPTS, SKILL, CHARS, FAILS

SHEET = ['先写 learning rate 再写 batch size，最后是 weight decay 的大小。',
         '样本 mean 与 variance 的估计：假设 $n$ 较大时 central limit theorem 成立。',
         '模型 loss 不变时，先检验 gradient norm 与 learning rate 的比值。',
         '当 $p < 0.05$ 时拒绝 null hypothesis，否则定为 not significant。',
         '回归模型 linear regression 的误差 $e$ 与 $x$ 无关，均值为 0。',
         '置信区间 confidence interval 覆盖真值，$\\frac{a}{b}$ 与 test power 有关。']
EN = 'The learning rate and the batch size are set before the weight decay is chosen by validation.'
PLANT = {'cjk': {'gap': 0.32, 'size': 1.12},
         'mixed': {'cjk_latin': 0.85, 'word_space': 0.95, 'cjk_math': 0.8, 'word_size': 0.03, 'word_dy': 0.03}}
HABITS = {'word_space': 1.5, 'slant': 0.1, 'width_scale': 0.9}
PX = 300 / 25.4


def test_pick(MX):
    print('1. which lines')
    check(MX.places(SHEET) >= MX.MIN_PLACES and MX.places([EN]) == 0 and MX.places(['先写 rate 再写 $x$。']) == 2,
          f'the scripts meet {MX.places(SHEET)} times on the sheet')
    lines, got = MX.pick(SHEET)
    toks = [MX.tokens(t) for t in lines]
    check(len(lines) == 6 and len(set(lines)) == 6, f'{len(lines)} lines: ' + ' / '.join(lines))
    check(all(MX.counts(t)['hw'] and 14 <= MX.width(t) <= MX.MAX_W for t in toks), 'both scripts in each, one line long')
    check(got['hw'] >= 8 and got['ww'] >= 5 and got['hm'] >= 2, f'neighbours to measure: {got}')
    check(all('frac' not in t and t[0] not in '，。' and t[-1] not in '，。' for t in lines),
          'no formula that cannot be printed in a line; no punctuation at the ends')
    check(not any(t.endswith(('learning', 'batch', 'null', 'central', 'gradient')) for t in lines), 'no phrase is cut')
    check(MX.join(MX.tokens('当$n$较大时central limit成立'), plain=True) == '当 n 较大时 central limit 成立',
          'printed with a space between the scripts')


def plan(tmp, lib, name, text):
    md, out = os.path.join(tmp, name + '.md'), os.path.join(tmp, 'tpl_' + name)
    open(md, 'w', encoding='utf-8').write('\n\n'.join(text))
    log = run([os.path.join(SCRIPTS, 'plan_template.py'), '--content', md, '--library', lib, '--natural-only',
               '--formulas', '0', '--title', '中文 title', '--out', out])
    return md, json.load(open(os.path.join(out, 'plan.json'), encoding='utf-8')), log


def test_template(tmp, lib):
    print('2. the template')
    md, p, log = plan(tmp, lib, 'zh', SHEET)
    lines = [ln for pg in json.load(open(p['layout'], encoding='utf-8'))['pages'] for ln in pg['lines']]
    check([ln['kind'] for ln in lines] == ['mixed'] * 6 + ['text'] * 6 and [ln['text'] for ln in lines[:6]] == p['mixed'],
          '6 mixed lines, then 6 English ones, on one page')
    check('Chinese with English: 6 lines' in log, 'the summary says so')
    import pymupdf
    fonts = {sp['font'] for b in pymupdf.open(p['template'])[0].get_text('dict')['blocks'] for ln in b.get('lines', [])
             for sp in ln['spans'] if any('\u4e00' <= c <= '\u9fff' for c in sp['text'])}
    check(fonts and not any('DejaVu' in f for f in fonts), f'title and lines printed in a font with Chinese ({fonts})')
    _, q, _ = plan(tmp, lib, 'en', [EN] * 3)
    check(q['mixed'] == [] and len(q['sentences']) == 10, 'an English sheet: 10 sentences as before')
    return md, p


def write(tmp, lib, p, E, name, skip=None, stray=False):
    """the simulated writer fills the template"""
    import numpy as np
    import pymupdf as fitz
    from PIL import Image
    lay = json.load(open(p['layout'], encoding='utf-8'))
    pix = fitz.open(p['template'])[0].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
    g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).astype(np.float32)
    E.RNG = np.random.default_rng(4)
    XH = 4 * 0.92 * PX
    cv = E.Canvas(pix.width, pix.height, XH)
    writer = E.Lib(lib)
    for ln in lay['pages'][0]['lines']:
        E.set_style({})
        E.set_library(writer, calibrated=False)
        E.set_hand(HABITS)
        E.HAND['math_play'] = 0.0
        text = ln['text']
        if ln['kind'] == 'mixed':
            E.measured_layout(PLANT)
            E.limit_mixed()
            text = text.replace(skip, '') if skip else text
        x, x0, yb = 0.0, (ln['crop_mm'][0] + 3) * PX, ln['base_mm'] * PX
        for j, (b, gap) in enumerate(E.para_chunks(text, color=(0, 0, 0))):
            x += gap if j else 0.0
            cv.draw_box(b, x0 + x * XH, yb)
            x += b.w
    page = np.minimum(g, cv.compose().mean(2))
    if stray:                                    # a slip of the pen after the second line
        y, x = int((lay['pages'][0]['lines'][1]['base_mm'] - 6) * PX), int(180 * PX)
        page[y:y + 30, x:x + 6] = 0
    f = os.path.join(tmp, name + '.png')
    Image.fromarray(page.astype(np.uint8)).save(f)
    E.set_style({})
    return f


def test_measure(tmp, lib, p, E):
    print('3. read back')
    import shutil
    from concurrent.futures import ThreadPoolExecutor
    jobs = [('written', None, False), ('slips', 'size', True)]
    pages = [write(tmp, lib, p, E, *j) for j in jobs]

    def go(j, page):
        out = os.path.join(tmp, 'lib_' + j[0])
        shutil.rmtree(out, ignore_errors=True)
        shutil.copytree(lib, out)
        log = run([os.path.join(SCRIPTS, 'calibrate.py'), page, '--library', out, '--layout', p['layout'], '--no-harvest'])
        return out, log
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(go, jobs, pages))
    near = {'gap': 0.06, 'size': 0.06, 'cjk_latin': 0.1, 'word_space': 0.15}
    for (name, _, _), (out, log) in zip(jobs, res):
        st = json.load(open(os.path.join(out, 'style.json'), encoding='utf-8'))
        for k, tol in near.items():
            s = 'cjk' if k in PLANT['cjk'] else 'mixed'
            v = st.get(s, {}).get(k)
            check(v is not None and abs(v - PLANT[s][k]) <= tol, f'{name}: {s}.{k} {PLANT[s][k]} -> {v}')
        check(log.count('characters and words followed') >= 5, f'{name}: the lines were followed')
        check(abs(st['params'].get('word_space', 0) - 1.5) < 0.25,
              f"{name}: the word space of English lines stays apart ({st['params'].get('word_space')})")
    out = res[0][0]
    st = json.load(open(os.path.join(out, 'style.json'), encoding='utf-8'))
    check(st['evidence']['mixed_room']['places'] >= 8 and
          os.path.exists(os.path.join(out, 'natural', 'mixed_01.png')) and
          os.path.exists(os.path.join(out, 'natural', 'text_07.png')), 'evidence and the written lines are kept')
    sec = {k: st.pop(k) for k in ('cjk', 'mixed')}
    st['evidence'] = {k: v for k, v in st['evidence'].items() if not k.startswith(('mixed', 'han'))}
    old = os.path.join(tmp, 'lib_slips')
    shutil.rmtree(old)
    shutil.copytree(out, old)
    json.dump(st, open(os.path.join(old, 'style.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    run([os.path.join(SCRIPTS, 'calibrate.py'), '--missing', '--library', old])
    again = json.load(open(os.path.join(old, 'style.json'), encoding='utf-8'))
    check(abs(again['mixed']['cjk_latin'] - sec['mixed']['cjk_latin']) < 0.06, '--missing: the same from the saved lines')
    _, q, _ = plan(tmp, out, 'again', SHEET)
    check(q['mixed'] == [], 'the next template does not ask for them again')
    return out


def test_applied(tmp, md, out, E, RS, MX):
    print('4. on the sheet')
    st = json.load(open(os.path.join(out, 'style.json'), encoding='utf-8'))

    def setup(**cfg):
        c = os.path.join(tmp, 'cfg.json')
        json.dump(cfg, open(c, 'w'))
        RS.setup(c, out, [], md)
        return json.loads(json.dumps(E.STYLE)), dict(E.HAND)
    S, H = setup()
    check(all(S[s][k] == v for s in ('cjk', 'mixed') for k, v in st[s].items()), 'the measured values are used')
    check(abs(H['word_space'] - st['mixed']['word_space']) < 1e-9, f"words {H['word_space']:.2f} apart, not the limit "
          f"{E.DEFAULT_STYLE['mixed']['word_space']}")
    S, H = setup(cjk={'gap': 0.1}, mixed={'word_space': 0.4}, neat=0.5)
    check(S['cjk']['gap'] == 0.1 and abs(H['word_space'] - 0.4) < 1e-9 and S['mixed']['cjk_latin'] == st['mixed']['cjk_latin'],
          'config.json wins, key by key')
    full = st['mixed'].get('word_dy', E.DEFAULT_STYLE['mixed']['word_dy'])
    check(abs(H['word_dy'] - full / 2) < 1e-9, '"neat" calms these values too')
    a, b = MX.merge({'cjk': {}, 'mixed': {'cjk_latin': 0.4}}, {'mixed_room': {'places': 10}},
                    {'mixed': {'cjk_latin': 0.7}}, {'mixed_room': {'places': 5}})
    check(a == {'mixed': {'cjk_latin': 0.5}} and b['mixed_room']['places'] == 15, 'two sessions are averaged by places')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_mixed_')
    os.makedirs(tmp, exist_ok=True)
    import hwcs_engine as E
    import hwcs_mixed as MX
    import render_sheet as RS
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        src = os.path.join(tmp, 'chars.md')
        open(src, 'w', encoding='utf-8').write('\n'.join(SHEET))
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '1', '--chars', CHARS + "<>'"])
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(ROOT, 'tests', 'fonts',
             'XiaolaiSC-TestSubset.ttf'), '--chars-from', src, '--missing', '--standin', '--variants', '1'])
    test_pick(MX)
    md, p = test_template(tmp, lib)
    out = test_measure(tmp, lib, p, E)
    test_applied(tmp, md, out, E, RS, MX)
    print()
    if FAILS:
        print(f'{len(FAILS)} FAILED')
        sys.exit(1)
    print('ALL PASSED')


if __name__ == '__main__':
    main()
