#!/usr/bin/env python3
"""Tests of the realism measures (docs/how-it-works.md, "Realism"), with font glyphs instead of real handwriting (~20 s).

  python3 tests/test_realism.py [--keep DIR]

1. clipped draws: rn() never leaves +-2 sigma and takes exactly one draw per call (keyed sequences stay aligned);
2. gaps: every gap between two letters of a word, and between two words, lies inside the bounds, also for a variant
   cut with a wide margin; without the clipping that variant leaves a gap outside them;
3. baseline drift: the drift of one line is the same for the same key, stays within 2 sigma, neighbouring words move
   together, and the word-level wobble (own offset + drift) keeps word_dy; report.json records each line's drift and
   the render check draws the lines again exactly as rendered (no collisions on a dense sheet);
4. math play: the same formula drawn twice gets two skeletons, with math_play 0 it gets one; a value at the end of
   its sane range stays inside it;
5. spot crops: the render check looks first at the matrix, the cases, the stand-in glyph and the deep nesting, and
   report.json lists each line's glyph sources and nesting depth;
6. lines in the writer's pen: the pen is measured from the library (a heavier hand gives a heavier pen), and a
   fraction bar and a root sign come out at that stroke width, the bar slightly different each time;
7. drawn lines slide: a rule starts where the pen lands and slides up and down in long arcs (knots at least half a
   drift_len apart), a long rule visibly, a short bar barely, a bar with little room within it; with line_slide 0
   a rule is straight.
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
sys.path.insert(0, SCRIPTS)
PY = sys.executable

CONTENT = r'''== Risks
Plain words fill a line of text here and there, nothing special at all, just words.
$$ A = \begin{pmatrix} a & b \\ c & d \end{pmatrix}
Another paragraph of words goes on for a while, to make a few lines in this column of text.
[colbreak]
$$ T(n) = \begin{cases} n, & n > 1 \\ 1, & n = 1 \end{cases}
More words here, written plainly, with nothing risky in them, so the check has a choice.
[colbreak]
$$ \Theta(n) = n + 1
Words again, and again, a sentence or two, because a column needs some text in it.
[colbreak]
$$ y = \frac{a^{b^{c}}}{d}
The last paragraph closes the sheet with a few more ordinary words in a plain line.
'''
DENSE = ' '.join(['The quick brown fox jumps over the lazy dog, and the dog sleeps on in the warm sun.'] * 40)
CONFIG = {'paper': 'A4', 'orientation': 'landscape', 'pages': 1, 'columns': 4, 'xh_range_mm': [1.5, 4.0],
          'search_steps': 6, 'header': {'text': '', 'page_numbers': False}}
FAILS = []


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def run(args):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise SystemExit(f'FAILED: {" ".join(os.path.basename(x) for x in args[:2])}')
    return r


def letter_gaps(E, box):
    its = [it for it in box.items if it['k'] == 'g']
    return [E.ink_left(b) - E.ink_right(a) for a, b in zip(its, its[1:])
            if a['v'].ch.isalnum() and b['v'].ch.isalnum()]


def word_gaps(E, chunks):
    out = []
    for (a, _), (b, gap) in zip(chunks, chunks[1:]):
        ga, gb = [i for i in a.items if i['k'] == 'g'], [i for i in b.items if i['k'] == 'g']
        out.append(a.w - max(E.ink_right(i) for i in ga) + gap + min(E.ink_left(i) for i in gb))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_realism_')
    os.makedirs(tmp, exist_ok=True)
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):     # no Θ: it is drawn with a synthetic stand-in
        chars = ''.join(c for c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:!?()=+-'
                        'Tk')
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '2', '--chars', chars])
    import hwcs_engine as E

    print('1. clipped draws')
    E.RNG = np.random.default_rng(5)
    v = [E.rn(0.3, 1.0) for _ in range(20000)]
    E.RNG, r2 = np.random.default_rng(5), np.random.default_rng(5)
    for _ in range(1000):
        E.rn(0.5)
    r2.normal(0, 1, 1000)
    check(min(v) >= 1.0 - 0.6 - 1e-12 and max(v) <= 1.0 + 0.6 + 1e-12 and (np.abs(np.array(v) - 1) > 0.59).any(),
          f'draws stay within 2 sigma and reach it ({min(v):.3f} .. {max(v):.3f})')
    check(E.RNG.normal() == r2.normal(), 'one draw per call: the sequence stays aligned')

    print('2. gaps between letters and words')
    E.set_style({})
    E.set_library(E.Lib(lib), calibrated=False)
    ws = 1 + 2 * E.HAND['word_size']          # a word's own size moves its bounds by up to this factor
    lo, hi = E.gap_bounds('letter')
    wlo, whi = E.gap_bounds('word')
    lo, hi = lo / ws, hi * ws
    E.RNG = np.random.default_rng(3)
    chunks = E.para_chunks(DENSE[:600])
    lg = [g for b, _ in chunks for g in letter_gaps(E, b)]
    wg = word_gaps(E, chunks)
    eps = 1e-9
    check(lo - eps <= min(lg) and max(lg) <= hi + eps, f'{len(lg)} letter gaps within {lo:.3f} .. {hi:.3f} '
                                                      f'({min(lg):.3f} .. {max(lg):.3f})')
    check(wlo - eps <= min(wg) and max(wg) <= whi + eps, f'{len(wg)} word gaps within {wlo:.3f} .. {whi:.3f}')
    o = E.LIB.by['o'][0]                      # a variant of 'o' cut with a wide margin on its right
    A = np.zeros((o.A.shape[0], o.A.shape[1] + int(1.2 * o.ppu)), np.float32)
    A[:, :o.A.shape[1]] = o.A
    wide = E.make_var('o', A, o.base, o.ppu, 'T', 'wide-o')
    E.LIB.by['o'], E.LIB.w['o'], E.LIB.mw['o'] = [wide], [1.0], [1.0]
    E.LIB._finalize()
    E.RNG = np.random.default_rng(4)
    g_on = letter_gaps(E, E.word_box('food', 1.0, False, (0, 0, 0)))
    clip = E.clip_letter_gaps
    E.clip_letter_gaps = lambda box, size: None
    E.RNG = np.random.default_rng(4)
    g_off = letter_gaps(E, E.word_box('food', 1.0, False, (0, 0, 0)))
    E.clip_letter_gaps = clip
    check(max(g_off) > hi and max(g_on) <= hi + eps,
          f'a wide-margin variant: gap {max(g_off):.2f} unclipped, {max(g_on):.2f} clipped (bound {hi:.2f})')

    print('3. baseline drift')
    E.set_library(E.Lib(lib), calibrated=False)
    E.set_hand({'word_dy': 0.1})
    xs = list(np.arange(0.0, 60.0, 3.5))
    E.keyed(99, 7, 2)
    d1 = E.line_drift(xs)
    E.keyed(99, 7, 2)
    d2 = E.line_drift(xs)
    sd = 0.1 * np.sqrt(E.HAND['drift_share'])
    check(d1 == d2, 'the same line key gives the same drift')
    allv, own, pairs = [], [], []
    for k in range(400):
        E.keyed(1, k)
        d = E.line_drift(xs)
        allv += d
        pairs += list(zip(d, d[1:]))
        own.append(E.word_box('word', 1.0, False, (0, 0, 0)).items[0]['y'])
    allv = np.array(allv)
    check(np.abs(allv).max() <= 2 * sd + 1e-9, f'the drift stays within 2 sigma ({np.abs(allv).max():.4f} <= {2 * sd:.4f})')
    r1 = np.corrcoef(np.array(pairs).T)[0, 1]
    check(r1 > 0.5, f'neighbouring words move together (correlation {r1:.2f})')
    own = np.array(own) - np.mean(own)            # the word's own offset (plus the letter's jit_y)
    tot = np.sqrt(np.var(allv) + np.var(own) - E.HAND['jit_y'] ** 2 * 0.92)
    check(abs(tot - 0.1) < 0.015, f'own offset + drift keep word_dy: {tot:.3f} (word_dy 0.1)')
    json.dump(CONFIG, open(os.path.join(tmp, 'config.json'), 'w'))
    open(os.path.join(tmp, 'dense.md'), 'w').write('== Dense\n' + DENSE + '\n\n' + DENSE + '\n')
    out = os.path.join(tmp, 'dense')
    run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(tmp, 'dense.md'), '--library', lib,
         '--config', os.path.join(tmp, 'config.json'), '--out', out, '--dpi', '150', '--no-pdf'])
    rep = json.load(open(os.path.join(out, 'report.json'), encoding='utf-8'))
    lines = [r for r in rep['items'] if r['kind'] == 'line']
    check(all(len(r.get('drift', [])) >= 1 and 'tilt' in r for r in lines), f'report.json: tilt and drift of all {len(lines)} lines')
    import qa
    issues = qa.find_collisions(rep)
    check(not issues, f'the render check draws the lines again as rendered: {len(issues)} collisions on a dense sheet')

    print('4. math play')
    E.set_library(E.Lib(lib), calibrated=False)
    E.set_hand({})
    for ch in E.LIB.by:                        # one variant per character: only the layout can differ
        E.LIB.by[ch], E.LIB.w[ch], E.LIB.mw[ch] = E.LIB.by[ch][:1], [1.0], [1.0]
    E.LIB._finalize()

    def skeleton(seed):
        E.keyed(seed, 1)
        b = E.math_box(r'x_i^2 + \frac{a}{b} = y', E.St(1.0, True))
        return [(round(it['x'], 4), round(it['y'], 4), round(it.get('s', 0), 4)) for it in b.items if it['k'] == 'g']
    E.HAND['jit_size'] = E.HAND['jit_width'] = E.HAND['jit_y'] = E.HAND['jit_rot'] = E.HAND['jit_shear'] = 0.0
    E.HAND['jit_space'] = 0.0
    check(skeleton(1) != skeleton(2), 'with play: two uses of one formula get two skeletons')
    E.HAND['math_play'] = 0.0
    check(skeleton(1) == skeleton(2), 'math_play 0: one skeleton')
    E.set_hand({'script_scale': 1.05, 'math_play': 0.2})
    E.RNG = np.random.default_rng(0)
    vals = [E.hp('script_scale') for _ in range(2000)]
    check(max(vals) <= 1.05 + 1e-12 and min(vals) < 1.0, f'a value at the end of its range stays inside it '
                                                          f'({min(vals):.3f} .. {max(vals):.3f}, range end 1.05)')

    print('5. spot crops')
    open(os.path.join(tmp, 'content.md'), 'w').write(CONTENT)
    out = os.path.join(tmp, 'risk')
    run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(tmp, 'content.md'), '--library', lib,
         '--config', os.path.join(tmp, 'config.json'), '--out', out, '--dpi', '150', '--no-pdf'])
    rep = json.load(open(os.path.join(out, 'report.json'), encoding='utf-8'))
    disp = [r for r in rep['items'] if r['kind'] == 'display']
    check(all(isinstance(r.get('src'), dict) and 'depth' in r for r in rep['items'] if r['kind'] in ('line', 'display')),
          'report.json: glyph sources and nesting depth of every line and formula')
    deep = [r for r in disp if 'frac' in r['text'] or r['text'].startswith('y')]
    check(any(r['depth'] >= 3 for r in disp), f"nesting depth of a^(b^c) over d: {[r['depth'] for r in disp]}")
    check(any('Θ' in r.get('standin', '') for r in disp), 'the Θ drawn with a synthetic stand-in is listed')
    r = run([os.path.join(SCRIPTS, 'qa.py'), 'check', '--report', os.path.join(out, 'report.json'), '--spots', '4'])
    res = json.load(open(os.path.join(out, 'qa', 'check.json'), encoding='utf-8'))
    why = ' | '.join(s['why'] for s in res['spots'])
    for w in ('matrix', 'cases', 'stand-in', 'nested'):
        check(w in why, f'a spot for "{w}"')
    check(not any('busiest' in s['why'] for s in res['spots']), f'no plain "busiest" spot before them: {why}')

    print("6. lines in the writer's pen")
    import cv2
    L = E.Lib(lib, auto_synth=False)
    E.set_library(L, calibrated=False)
    ws = []
    for v in (v for vs in L.by.values() for v in vs if v.ch.isalnum()):
        m = (v.A > 0.5).astype(np.uint8)
        dt = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)
        ws.append(2 * np.percentile(dt[dt > 0], 90) / v.ppu)
    check(abs(L.pen - np.median(ws)) < 1e-6 and 0.08 < L.pen < 0.25,
          f'pen measured from the glyphs: {L.pen:.3f} x-height')
    heavy = E.Lib(lib, auto_synth=False)
    for vs in heavy.by.values():
        for v in vs:
            v.A = cv2.dilate(v.A, np.ones((5, 5), np.uint8))
    check(E.pen_width(heavy) > L.pen * 1.15,
          f'a heavier hand gives a heavier pen: {E.pen_width(heavy):.3f} > {L.pen:.3f}')

    def drawn(tex, seed):
        E.RNG = np.random.default_rng(seed)
        b = E.math_box(tex, E.St(1.0, True, False, 0, (0, 0, 0)))
        XH = 60.0
        cv = E.Canvas(int((b.w + 1) * XH), int((b.h + b.d + 1) * XH), XH)
        cv.draw_box(b, 0.5 * XH, (b.h + 0.5) * XH)
        return b, (cv.compose().mean(2) < 128).astype(np.uint8), XH

    b, ink, XH = drawn(r'\frac{a}{b}', 1)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_WIDTH]))                 # the bar: the widest piece of ink
    dt = cv2.distanceTransform(np.pad((lab == k).astype(np.uint8), 1), cv2.DIST_L2, 3)
    bw = 2 * np.percentile(dt[dt > 0], 90) / XH
    check(abs(bw - L.pen) < 0.25 * L.pen, f'the fraction bar is drawn in the pen: {bw:.3f} vs pen {L.pen:.3f}')
    bars = [[it['pts'] for it in drawn(r'\frac{a}{b}', sd)[0].items if it['k'] == 's'] for sd in (1, 2)]
    check(bars[0] != bars[1], 'two fraction bars are not copies (freehand: slide, bow, ends)')
    rs = [it for it in drawn(r'\sqrt{x}', 3)[0].items if it['k'] == 's']
    check(len(rs) == 4 and all(abs(it['thick'] - L.pen) < 1e-9 and abs(it['thin'] - L.pen) < 1e-9 for it in rs),
          'the root sign and its bar: one pen, no thick/thin brush')
    check(rs[3]['pts'][0] == rs[2]['pts'][-1], 'the bar of the root starts where the sign ends')

    print('7. drawn lines slide')
    sd, ell = E.HAND['line_slide'], E.HAND['drift_len']

    def slides(L, n=40):
        out = []
        for seed in range(n):
            E.RNG = np.random.default_rng(100 + seed)
            out.append(E.slide(L, sd, ell))
        return out

    longs = slides(60.0)
    check(all(d[0] == 0.0 for _, d in longs), 'a rule starts where the pen lands (no offset at its start)')
    gaps = [np.diff(ts).min() for ts, _ in longs + slides(61.0) + slides(25.0)]
    check(min(gaps) > ell / 2, f'knots at least half a drift_len apart, so long arcs, not a wobble: {min(gaps):.1f}')
    span = float(np.median([np.ptp(d) for _, d in longs]))
    check(span > sd, f'a long rule (60 x-heights) slides: median range {span:.3f} > line_slide {sd}')
    short = float(np.median([abs(d[-1]) for _, d in slides(2.0)]))
    check(short < 0.4 * span, f'a short bar (2 x-heights) barely moves: median {short:.3f}')
    worst = max(np.abs(d).max() for _, d in longs)
    check(worst <= 2 * E.TRUNC * sd + 1e-9, f'the slide stays within its clipped range: {worst:.3f}')
    lim = 0.5 * (0.16 - 0.5 * E.pen())
    free, kept = [], []
    for seed in range(20):
        for room, out in ((None, free), (0.16, kept)):
            E.RNG = np.random.default_rng(200 + seed)
            out.append(max(abs(y) for _, y in E.hrule(0, 30, 0.0, freehand=False, room=room)['pts']))
    check(max(kept) <= lim + 1e-9 < max(free), f'a line with room 0.16 keeps its slide within {lim:.3f} '
          f'(free: up to {max(free):.3f}), so a fraction bar stays off its numerator')
    keep = dict(E.HAND)
    E.HAND['line_slide'] = 0.0
    ys = {round(y, 12) for _, y in E.hrule(0, 40, 0.5, freehand=False)['pts']}
    E.HAND.clear()
    E.HAND.update(keep)
    check(ys == {0.5}, 'line_slide 0: a rule is straight')

    print(f'files in {tmp}')
    if FAILS:
        print(f'FAIL ({len(FAILS)})')
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
