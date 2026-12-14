#!/usr/bin/env python3
"""End-to-end test of the sheet-first workflow with simulated handwriting (development test, ~5 min).

  python3 tests/test_sheet_first.py [--keep DIR] [--content C --config CFG] [--paper Letter]

A. first template: plan_template.py on a sheet -> boxes filled with font glyphs -> the sheet's own
   sentences and formulas "written" with PLANTED habits -> extract_template.py --layout -> every glyph of
   the sheet is in the library and calibration measures the planted habits back.
B. returning writer: the library from A loses some characters and the math habits it never measured
   (fractions, sums, limits...) -> plan_template.py --library asks only for those -> filled pages of BOTH
   templates are extracted together (pages are routed by template id) -> the habits measured in A keep
   their values, the new ones are measured, coverage is complete.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
S = lambda n: os.path.join(SKILL, 'scripts', n)
sys.path.insert(0, os.path.join(SKILL, 'scripts'))
PY = sys.executable
PX = 300 / 25.4

PLANT_A = {'word_space': 1.0, 'script_scale': 0.9, 'rel_space': 0.75, 'frac_scale': 0.86, 'bigop_display': 2.5}
TOL = {'word_space': 0.15, 'script_scale': 0.1, 'rel_space': 0.2, 'frac_scale': 0.1, 'bigop_display': 0.35,
       'paren_min': 0.3}
# B: A's habits, plus different values for what B has to measure again
PLANT_B = dict(PLANT_A, frac_scale=0.95, bigop_display=2.8)
FORGET = ['frac', 'bigop', 'limits', 'op_limits', 'limit_scale', 'bracket', 'sup_raise']
FORGET_PARAMS = ['frac_scale', 'frac_scale2', 'frac_gap', 'axis', 'bigop_display', 'limits', 'op_limits',
                 'limit_scale', 'bracket_min', 'bracket_drop', 'sup_min', 'sup_max', 'supsub_up']
DROP_CHARS = 'αβγδεπωΔΠ≤≥≠→∈5'


def run(args):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise SystemExit(f'FAILED: {" ".join(os.path.basename(x) for x in args[:1])}')
    return r.stdout


def page_gray(pdf, k):
    import pymupdf as fitz
    pix = fitz.open(pdf)[k].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).astype(np.float32)


def fill_pages(pdf, layout, hand_lib, habits, out_dir, tag, natural_lib=None, kinds=('cells', 'lines')):
    """write the pages of a template: boxes with hand_lib's glyphs; natural lines with the given habits and
    natural_lib's glyphs - the library extracted from the writer's boxes, as for a real writer whose
    sentences and boxes come from the same hand (raw font glyphs there skew the size unit)"""
    import hwcs_engine as E
    from PIL import Image
    lay = json.load(open(layout, encoding='utf-8'))
    files = []
    for pg in lay['pages']:
        if pg.get('kind') not in kinds:
            continue
        g = page_gray(pdf, pg['page'] - 1)
        E.set_style({})
        E.set_library(E.Lib(natural_lib if pg.get('kind') == 'lines' and natural_lib else hand_lib), calibrated=False)
        E.set_hand(habits if pg.get('kind') == 'lines' else {})
        E.HAND['script_ink_max'] = 0.0  # simulate raw handwriting, as in selftest.fill
        E.HAND['math_play'] = 0.0     # the planted habits exactly: calibration must measure them back
        E.RNG = np.random.default_rng(pg['page'])
        if pg.get('kind') == 'cells':
            cv = E.Canvas(g.shape[1], g.shape[0], lay['xh_mm'] * 0.9 * PX)
            for cell in pg['cells']:
                ax, ay, aw, ah = cell['area_mm']
                cv.draw_box(E.glyph_box(cell['ch'], 1.0, False, False, (0, 0, 0)), (ax + 3.5) * PX,
                            (ay + lay['guides_mm']['base']) * PX)
        else:
            XH = 4.0 * 0.92 * PX
            cv = E.Canvas(g.shape[1], g.shape[0], XH)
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
        f = os.path.join(out_dir, f'{tag}_page{pg["page"]}.png')
        Image.fromarray(np.minimum(g, cv.compose().mean(2)).astype(np.uint8)).save(f)
        files.append((pg.get('kind'), f))
    return files


def style(lib):
    st = json.load(open(os.path.join(lib, 'style.json'), encoding='utf-8'))
    import hwcs_engine as E
    return {k: st['params'].get(k, E.DEFAULT_HAND[k]) for k in E.DEFAULT_HAND}, st.get('evidence', {})


def check_habits(lib, plant, keys, label):
    got, ev = style(lib)
    print(f'   {label}: ' + ', '.join(f'{k} {plant[k]} -> {got[k]:.3f}' for k in keys))
    bad = [k for k in keys if abs(got[k] - plant[k]) > TOL[k]]
    return bad, got, ev


def coverage(content, config, lib):
    out = run([S('qa.py'), 'coverage', '--content', content, '--config', config, '--library', lib])
    js = json.loads(out[:out.rindex('}') + 1])
    return js


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', help='keep the test files in this folder')
    ap.add_argument('--content', default=os.path.join(SKILL, 'examples', 'math-stats', 'content.md'))
    ap.add_argument('--config', default=os.path.join(SKILL, 'examples', 'math-stats', 'config.json'))
    ap.add_argument('--paper', help="the sheet and its templates on this paper, A4 or Letter (default: the config's)")
    a = ap.parse_args()
    work = a.keep or tempfile.mkdtemp(prefix='hwcs_sheetfirst_')
    os.makedirs(work, exist_ok=True)
    fails = []
    if a.paper:
        cfg = json.load(open(a.config, encoding='utf-8'))
        cfg['paper'] = a.paper
        a.config = os.path.join(work, 'config.json')
        json.dump(cfg, open(a.config, 'w', encoding='utf-8'), indent=1)
    paper = json.load(open(a.config, encoding='utf-8')).get('paper', 'A4')
    paper = 'Letter' if paper.lower() in ('letter', 'legal') else 'A4'
    hand = os.path.join(work, 'hand')               # the simulated writer's glyph shapes
    if not os.path.exists(os.path.join(hand, 'index.json')):
        run([S('libtool.py'), 'add-font', hand, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'), '--variants', '2'])

    print('A. first template')
    ta = os.path.join(work, 'tA')
    out = run([S('plan_template.py'), '--content', a.content, '--config', a.config, '--out', ta])
    print('   ' + '\n   '.join(l for l in out.splitlines() if l.startswith(('TEMPLATE', '  boxes', '  sent', '  form'))))
    plan = json.load(open(os.path.join(ta, 'plan.json'), encoding='utf-8'))
    if plan['fix_before_writing']:
        fails.append('A: plan reports problems: ' + '; '.join(plan['fix_before_writing']))
    lay_a = os.path.join(ta, 'template_layout.json')
    if json.load(open(lay_a, encoding='utf-8')).get('paper', 'A4') != paper:
        fails.append(f'A: the template is not on {paper} paper')
    boxes_a = fill_pages(os.path.join(ta, 'template.pdf'), lay_a, hand, PLANT_A, work, 'A', kinds=('cells',))
    lib0 = os.path.join(work, 'lib0')              # the writer's glyphs, to write the natural lines with
    run([S('extract_template.py')] + [f for _, f in boxes_a] + ['--library', lib0, '--fresh', '--layout', lay_a])
    files_a = boxes_a + fill_pages(os.path.join(ta, 'template.pdf'), lay_a, hand, PLANT_A, work, 'A',
                                   natural_lib=lib0, kinds=('lines',))
    lib = os.path.join(work, 'lib')
    out = run([S('extract_template.py')] + [f for _, f in files_a] + ['--library', lib, '--fresh', '--layout', lay_a])
    print('   ' + '\n   '.join(l for l in out.splitlines() if 'boxes filled' in l or 'x-height' in l
                               or 'NO GLYPH' in l or 'sentence lines' in l)[:2000])
    cov = coverage(a.content, a.config, lib)
    if cov['missing'] or cov['unknown_cmd']:
        fails.append(f"A: coverage missing {cov['missing']!r} unknown {cov['unknown_cmd']}")
    else:
        print('   coverage: every glyph of the sheet is in the library')
    bad, got_a, ev_a = check_habits(lib, PLANT_A, list(PLANT_A), 'planted -> measured')
    if bad:
        fails.append('A: calibration did not recover ' + ', '.join(bad))

    print('B. returning writer: the library loses some characters and the math habits it measured')
    libb = os.path.join(work, 'libB')
    if os.path.exists(libb):
        shutil.rmtree(libb)
    shutil.copytree(lib, libb)
    idx = json.load(open(os.path.join(libb, 'index.json'), encoding='utf-8'))
    idx['glyphs'] = [g for g in idx['glyphs'] if g['ch'] not in DROP_CHARS]
    json.dump(idx, open(os.path.join(libb, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    st = json.load(open(os.path.join(libb, 'style.json'), encoding='utf-8'))
    for k in FORGET:
        st['evidence'].pop(k, None)
    for k in FORGET_PARAMS:
        st['params'].pop(k, None)
    json.dump(st, open(os.path.join(libb, 'style.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tb = os.path.join(work, 'tB')
    out = run([S('plan_template.py'), '--content', a.content, '--config', a.config, '--library', libb, '--out', tb])
    print('   ' + '\n   '.join(l for l in out.splitlines() if l.startswith(('TEMPLATE', '  boxes', '  sent', '  form', 'library', 'habits'))))
    pb = json.load(open(os.path.join(tb, 'plan.json'), encoding='utf-8'))
    extra = set(pb['boxes']['copies']) - set(DROP_CHARS)
    if not set(DROP_CHARS) <= set(pb['boxes']['copies']):
        fails.append(f"B: dropped characters not asked for: {set(DROP_CHARS) - set(pb['boxes']['copies'])}")
    if extra:
        fails.append(f'B: template asks for characters the library already has: {"".join(sorted(extra))}')
    want_c = {'frac', 'bigop'} & set(pb['constructs']['needed'])
    if want_c != {'frac', 'bigop'} or pb['constructs']['not_covered']:
        fails.append(f"B: formulas do not cover the forgotten habits: {pb['constructs']}")
    if set(pb['constructs']['needed']) & {'rel', 'paren', 'sub'}:
        fails.append(f"B: asks again for habits already measured: {pb['constructs']['needed']}")
    lay_b = os.path.join(tb, 'template_layout.json')
    files_b = fill_pages(os.path.join(tb, 'template.pdf'), lay_b, hand, PLANT_B, work, 'B', natural_lib=lib)
    # one page of template A mixed in: with only B's layout it must be skipped, with both it is read
    mixed = [f for _, f in files_b] + [files_a[0][1]]
    out = run([S('extract_template.py')] + mixed + ['--library', libb, '--layout', lay_b, '--no-calibrate'])
    if 'belongs to another template' not in out:
        fails.append('B: a page of another template was not recognised as such')
    else:
        print('   a page of template A is refused when only B\'s layout is given')
    shutil.rmtree(libb)
    shutil.copytree(lib, libb)
    json.dump(idx, open(os.path.join(libb, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(st, open(os.path.join(libb, 'style.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    out = run([S('extract_template.py')] + mixed + ['--library', libb, '--layout', lay_b, '--layout', lay_a])
    print('   ' + '\n   '.join(l for l in out.splitlines() if 'boxes filled' in l or 'natural writing' in l
                               or 'refining' in l)[:2000])
    cov = coverage(a.content, a.config, libb)
    if cov['missing']:
        fails.append(f"B: coverage missing {cov['missing']!r}")
    else:
        print('   coverage: complete again')
    got_b, ev_b = style(libb)
    kept = ['word_space', 'script_scale', 'rel_space']
    print('   kept from A: ' + ', '.join(f'{k} {got_a[k]:.3f} -> {got_b[k]:.3f}' for k in kept))
    moved = [k for k in kept if abs(got_b[k] - got_a[k]) > 0.5 * TOL[k]]
    if moved:
        fails.append('B: habits measured in A changed: ' + ', '.join(moved))
    bad, _, _ = check_habits(libb, PLANT_B, ['frac_scale', 'bigop_display'], 'new habits planted -> measured')
    if bad:
        fails.append('B: calibration did not recover ' + ', '.join(bad))
    if not {'frac', 'bigop'} <= set(ev_b):
        fails.append(f'B: no evidence for fractions / sums: {sorted(ev_b)}')
    print('files in', work)
    if fails:
        print('FAILED:\n  ' + '\n  '.join(fails))
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
