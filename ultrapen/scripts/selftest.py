#!/usr/bin/env python3
"""Installation self-test (~15 s, no user data needed).

  python3 selftest.py [--keep DIR]

sample sheet -> plan_template.py (a template for that sheet) -> the template "filled in" with font
glyphs, and its sentences and formulas written with KNOWN habits -> extract_template.py (glyphs, then
calibration, which must measure the habits back) -> coverage -> render the sheet -> the render check, and
the PDF must hold exactly the PNG pixels (lossless). Prints PASS or the failing step.
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable

SAMPLE = r'''== 1 Self-test
-- Markup features
**Bold term:** plain text with $x^2 + y_i \le \frac{a}{b}$ and $\sum_{i=1}^{n} \alpha_i$.
Geometric series converge when the ratio is below one. Estimates are never better than their units.
* bullet with $\|x\|_\infty$ and $P(x \mid e)$; the quick brown fox jumps over the lazy dog.
1. numbered item: pack my box with five dozen liquor jugs.
$$ L(w) = \max_k \sum_{i} p_i\Big[y_{ik} - \gamma x_i\Big]
$$ a_n = a_{n-1} + a_{n-2}, \quad e^{i\pi} + b^2 = c^2
[[#d01c1c|coloured words]] and `code()`.
'''
PLANT = {'word_space': 1.0, 'script_scale': 0.9, 'rel_space': 0.75}
TOL = {'word_space': 0.15, 'script_scale': 0.1, 'rel_space': 0.2}


def run(args, **kw):
    r = subprocess.run([PY] + args, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-3000:])
        raise SystemExit(f'FAILED: {" ".join(os.path.basename(x) for x in args[:2])}')
    return r.stdout


def fill(pdf, layout, hand, habits, out_dir, kind, natural_lib=None):
    """simulate the writer: font glyphs in the boxes (kind 'cells'), or the natural lines (kind 'lines') written
    with the planted habits and natural_lib - the glyphs extracted from those boxes, as for a real writer"""
    import pymupdf as fitz
    from PIL import Image
    import hwcs_engine as E
    lay = json.load(open(layout, encoding='utf-8'))
    doc = fitz.open(pdf)
    PX = 300 / 25.4
    files = []
    for pg in lay['pages']:
        if pg['kind'] != kind:
            continue
        pix = doc[pg['page'] - 1].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
        g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).astype(np.float32)
        E.set_style({})
        E.set_library(E.Lib(natural_lib if kind == 'lines' else hand), calibrated=False)
        E.set_hand(habits if pg['kind'] == 'lines' else {})
        E.HAND['script_ink_max'] = 0.0  # measure the raw writer before print corrections
        E.HAND['math_play'] = 0.0     # the planted habits exactly: calibration must measure them back
        E.RNG = np.random.default_rng(pg['page'])
        if pg['kind'] == 'cells':
            cv = E.Canvas(pix.width, pix.height, lay['xh_mm'] * 0.9 * PX)
            for cell in pg['cells']:
                ax, ay, aw, ah = cell['area_mm']
                cv.draw_box(E.glyph_box(cell['ch'], 1.0, False, False, (0, 0, 0)), (ax + 3.5) * PX,
                            (ay + lay['guides_mm']['base']) * PX)
        else:
            XH = 4.0 * 0.92 * PX
            cv = E.Canvas(pix.width, pix.height, XH)
            for ln in pg['lines']:
                x0, yb = (ln['crop_mm'][0] + 3) * PX, ln['base_mm'] * PX
                if ln['kind'] == 'text':
                    x = 0.0
                    for j, (b, gap) in enumerate(E.para_chunks(ln['text'], color=(0, 0, 0))):
                        X = x + (gap if j else 0.0)
                        cv.draw_box(b, x0 + X * XH, yb)
                        x = X + b.w
                else:
                    cv.draw_box(E.math_box(ln['latex'], E.St(1.0, True, False, 0, (0, 0, 0))), x0, yb)
        f = os.path.join(out_dir, f"filled_page{pg['page']}.png")
        Image.fromarray(np.minimum(g, cv.compose().mean(2)).astype(np.uint8)).save(f)
        files.append(f)
    return files


def pdf_differs(report):
    """None if every PDF page holds exactly the pixels of its PNG page, else what differs"""
    import pymupdf
    from PIL import Image
    rep = json.load(open(report, encoding='utf-8'))
    doc = pymupdf.open(rep['pdf'])
    if len(doc) != len(rep['pages']):
        return f'the PDF has {len(doc)} pages, the render {len(rep["pages"])}'
    for k, pg in enumerate(doc):
        xref = pg.get_images(full=True)[0][0]
        if 'DCTDecode' in doc.xref_object(xref):
            return 'the PDF holds JPEG (lossy) images'
        pix = pymupdf.Pixmap(doc, xref)
        got = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]
        want = np.asarray(Image.open(rep['pages'][k]).convert('RGB'))
        if got.shape != want.shape or not (got == want).all():
            return f'PDF page {k + 1} differs from {rep["pages"][k]}'
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', help='keep the test files in this folder')
    a = ap.parse_args()
    for mod in ('numpy', 'cv2', 'PIL', 'pymupdf'):
        try:
            __import__(mod)
        except ImportError:
            raise SystemExit(f'missing Python package for "{mod}": pip install -r {ROOT}/requirements.txt')
    work = a.keep or tempfile.mkdtemp(prefix='hwcs_selftest_')
    os.makedirs(work, exist_ok=True)
    S = lambda n: os.path.join(HERE, n)
    W = lambda n: os.path.join(work, n)
    sys.path.insert(0, HERE)
    open(W('content.md'), 'w', encoding='utf-8').write(SAMPLE)
    json.dump({'pages': 1, 'columns': 2, 'orientation': 'portrait', 'header': {'text': 'Self test'}},
              open(W('config.json'), 'w'))
    print('1/6 font -> the simulated writer\'s glyph shapes')
    run([S('libtool.py'), 'add-font', W('hand'), os.path.join(ROOT, 'assets', 'DejaVuSans.ttf'), '--variants', '1'])
    print('2/6 plan a template for the sample sheet')
    out = run([S('plan_template.py'), '--content', W('content.md'), '--config', W('config.json'), '--out',
               W('template'), '--effort', 'quick', '--sentences', '4', '--formulas', '3'])
    print('   ' + [l for l in out.splitlines() if l.startswith('TEMPLATE')][0].strip())
    if 'FIX BEFORE WRITING' in out:
        print(out)
        raise SystemExit('FAILED: the dry run found problems in the sample sheet')
    print('3/6 simulate the filled template (planted habits on the sentences and formulas)')
    tpl, lay = W('template/template.pdf'), W('template/template_layout.json')
    boxes = fill(tpl, lay, W('hand'), PLANT, work, 'cells')
    run([S('extract_template.py')] + boxes + ['--library', W('lib0'), '--fresh', '--layout', lay])
    files = boxes + fill(tpl, lay, W('hand'), PLANT, work, 'lines', natural_lib=W('lib0'))
    print('4/6 extract glyphs + calibrate')
    out = run([S('extract_template.py')] + files + ['--library', W('lib'), '--fresh', '--layout',
                                                    W('template/template_layout.json')])
    filled = [l.strip() for l in out.splitlines() if 'boxes filled' in l]
    if not filled:
        print(out)
        raise SystemExit('FAILED: template pages not recognised')
    print('   ' + '; '.join(filled))
    import hwcs_engine as E
    st = json.load(open(W('lib/style.json'), encoding='utf-8'))['params']
    got = {k: st.get(k, E.DEFAULT_HAND[k]) for k in PLANT}
    print('   planted  ' + ', '.join(f'{k} {v}' for k, v in PLANT.items()))
    print('   measured ' + ', '.join(f'{k} {got[k]:.3f}' for k in PLANT))
    bad = [k for k in PLANT if abs(got[k] - PLANT[k]) > TOL[k]]
    if bad:
        print(out[-3000:])
        raise SystemExit('FAILED: calibration did not recover ' + ', '.join(bad))
    cov = run([S('qa.py'), 'coverage', '--content', W('content.md'), '--library', W('lib'), '--config',
               W('config.json')])
    if 'coverage OK' not in cov:
        print(cov)
        raise SystemExit('FAILED: the library lacks glyphs the sheet needs')
    print('5/6 render the sample sheet (calibrated habits)')
    out = run([S('render_sheet.py'), '--content', W('content.md'), '--library', W('lib'), '--config',
               W('config.json'), '--out', W('out'), '--preview'])
    print('   ' + [l for l in out.splitlines() if l.startswith('x-height')][0])
    print('6/6 render check and lossless PDF')
    out = run([S('qa.py'), 'check', '--report', W('out/report.json')])
    print('   ' + out.strip().splitlines()[0])
    if 'PROBLEM' in out:
        print(out)
        raise SystemExit('FAILED: the render check found problems')
    bad = pdf_differs(W('out/report.json'))
    if bad:
        raise SystemExit('FAILED: ' + bad)
    print('   the PDF holds exactly the PNG pixels')
    print(f'PASS - sample render: {W("out/page1.png")}')
    if not a.keep:
        print('(temporary files in', work, ')')


if __name__ == '__main__':
    main()
