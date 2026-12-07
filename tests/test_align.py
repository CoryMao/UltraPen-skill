#!/usr/bin/env python3
"""Glyph alignment test with simulated handwriting (development test, ~30 s).

  python3 tests/test_align.py [--keep DIR]

A writer who does not keep to the guide lines fills the generic template's boxes: capitals at very
different heights, letters lifted or sunk, some tail letters (g p q y) written with the tail ending on the
solid line.  After extract_template.py (which aligns the library):
  - every capital, digit, tall and x-height letter sits on the baseline, and the spread of their heights
    shrinks to a few percent of the kind's usual height;
  - every tail letter's top is near the x-height;
  - libtool.py adjust keeps a manual correction through a new alignment; align --off puts every variant back
    where its box had it (manual corrections kept) and stays off through the library check;
  - "neat" in config.json scales the size and baseline wobble down; explicit "hand" values still win.
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import test_sheet_first as T
sys.path.insert(0, os.path.join(T.SKILL, 'scripts'))


def sloppy_pages(work, hand, seed=3):
    import hwcs_engine as E
    from PIL import Image
    pdf = os.path.join(T.SKILL, 'assets', 'handwriting_template.pdf')
    lay = json.load(open(os.path.join(T.SKILL, 'assets', 'handwriting_template_layout.json'), encoding='utf-8'))
    rng = np.random.default_rng(seed)
    files, truth = [], {}
    for pg in lay['pages']:
        if pg['kind'] != 'cells':
            continue
        g = T.page_gray(pdf, pg['page'] - 1)
        E.set_style({})
        E.set_library(E.Lib(hand), calibrated=False)
        E.set_hand({})
        E.RNG = np.random.default_rng(pg['page'])
        XH = lay['xh_mm'] * 0.8 * T.PX
        for cell in pg['cells']:
            ch = cell['ch']
            ax, ay, aw, ah = cell['area_mm']
            s = rng.uniform(0.95, 1.45) if (ch.isupper() or ch.isdigit()) else rng.normal(1.0, 0.08)
            dy = rng.normal(0, 0.12) + (rng.choice([-1, 1]) * rng.uniform(0.4, 0.7) if rng.random() < 0.15 else 0)
            if ch in 'gpqy' and rng.random() < 0.4:
                dy = 0.5                                  # the tail ends on the solid line
            cv = E.Canvas(g.shape[1], g.shape[0], XH * s)
            cv.draw_box(E.glyph_box(ch, 1.0, False, False, (0, 0, 0)), (ax + 3.5) * T.PX,
                        (ay + lay['guides_mm']['base']) * T.PX - dy * XH)
            g = np.minimum(g, cv.compose().mean(2))
        f = os.path.join(work, f'sloppy_page{pg["page"]}.png')
        Image.fromarray(g.astype(np.uint8)).save(f)
        files.append(f)
    return files


def kinds(lib):
    import hwcs_align as AL, hwcs_lib as HL
    out = {}
    for g in HL.load_index(lib)['glyphs']:
        k = AL.kind_of(g['ch'])
        if k and g.get('on', True) and g['src'] not in AL.SKIP_SRC:
            m = HL.glyph_metrics(lib, g)
            out.setdefault(k, []).append((g['id'], m[0], m[1]))
    return out


def spread(rows):
    h = np.array([t - b for _, b, t in rows])
    return float(np.percentile(h, 90) / np.percentile(h, 10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    work = a.keep or tempfile.mkdtemp(prefix='hwcs_align_')
    os.makedirs(work, exist_ok=True)
    fails = []
    hand = os.path.join(work, 'hand')
    if not os.path.exists(os.path.join(hand, 'index.json')):
        T.run([T.S('libtool.py'), 'add-font', hand, os.path.join(T.SKILL, 'assets', 'DejaVuSans.ttf'), '--variants', '2'])
    files = sloppy_pages(work, hand)
    lib = os.path.join(work, 'lib')
    out = T.run([T.S('extract_template.py')] + files + ['--library', lib, '--fresh'])
    print('   ' + '\n   '.join(l for l in out.splitlines() if l.startswith(('alignment', 'measured x-height'))))
    if not os.path.exists(os.path.join(lib, 'review', 'align.png')) and \
            not os.path.exists(os.path.join(lib, 'review', 'align_1.png')):
        fails.append('no alignment review image')
    T.run([T.S('libtool.py'), 'align', lib, '--off'])
    raw = kinds(lib)
    T.run([T.S('libtool.py'), 'align', lib])
    got = kinds(lib)
    for k in ('x-height letters', 'tall letters', 'capitals', 'digits'):
        bots = [b for _, b, _ in got[k]]
        s0, s1 = spread(raw[k]), spread(got[k])
        print(f'   {k}: height p90/p10 {s0:.2f} -> {s1:.2f}; bottoms within {max(abs(b) for b in bots):.3f}')
        if max(abs(b) for b in bots) > 0.02:
            fails.append(f'{k}: a variant is off the baseline')
        if s1 > 1.25 or s1 > s0:
            fails.append(f'{k}: heights still spread {s1:.2f}')
    tops0 = [t for _, _, t in raw['letters with tails']]
    tops = [t for _, _, t in got['letters with tails']]
    print(f'   letters with tails: tops {min(tops0):.2f}..{max(tops0):.2f} -> {min(tops):.2f}..{max(tops):.2f}')
    if max(tops) - min(tops) > 0.35:
        fails.append('letters with tails: tops still far apart')
    # manual corrections survive alignment; align --off restores the boxes and stays off
    gid = got['capitals'][0][0]
    before = {i: (b, t) for i, b, t in got['capitals']}[gid]
    T.run([T.S('libtool.py'), 'adjust', lib, gid, '--up', '0.2'])
    T.run([T.S('libtool.py'), 'align', lib])
    after = {i: (b, t) for i, b, t in kinds(lib)['capitals']}[gid]
    if abs(after[0] - before[0] - 0.2) > 0.02:
        fails.append(f'adjust --up 0.2 moved {gid} by {after[0] - before[0]:.3f}')
    T.run([T.S('libtool.py'), 'align', lib, '--off'])
    T.run([T.S('qa.py'), 'glyphs', '--library', lib])
    off = {i: (b, t) for k in raw for i, b, t in kinds(lib)[k]}
    rawd = {i: (b, t) for k in raw for i, b, t in raw[k]}
    bad = [i for i in rawd if i != gid and max(abs(off[i][0] - rawd[i][0]), abs(off[i][1] - rawd[i][1])) > 1e-3]
    if bad or abs(off[gid][0] - rawd[gid][0] - 0.2) > 0.02:
        fails.append(f'align --off did not restore the boxes ({len(bad)} variants differ)')
    # "neat": 0.5 halves the wobble the library's habits give; "hand" overrides it
    import render_sheet as RS, hwcs_engine as E
    content = os.path.join(work, 'content.md')
    open(content, 'w', encoding='utf-8').write('Neat and tidy.\n')
    for neat, hand in ((0.0, {}), (0.5, {}), (0.5, {'jit_y': 0.07})):
        cfg = os.path.join(work, 'cfg.json')
        json.dump({'paper': 'A4', 'neat': neat, 'hand': hand}, open(cfg, 'w', encoding='utf-8'))
        RS.setup(cfg, lib, [], content)
        got_h = {k: E.HAND[k] for k in RS.NEAT_KEYS}
        if neat == 0.0:
            ref = got_h
            continue
        for k in RS.NEAT_KEYS:
            want = hand.get(k, ref[k] * 0.5)
            if abs(got_h[k] - want) > 1e-9:
                fails.append(f'neat {neat} hand {hand}: {k} {got_h[k]} (want {want})')
    print('   neat 0.5: ' + ', '.join(f'{k} {ref[k]:.3f} -> {ref[k] * 0.5:.3f}' for k in RS.NEAT_KEYS))
    print(f'files in {work}')
    if fails:
        print('FAIL:\n  ' + '\n  '.join(fails))
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
