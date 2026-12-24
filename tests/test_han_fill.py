#!/usr/bin/env python3
"""Chinese characters written by SDT (han_fill.py), with a font for the writer's hand and a stand-in for the model
(~20 s; no torch, no weights).

  python3 tests/test_han_fill.py [--keep DIR]

1. which characters: the 6,763 of GB 2312 go to SDT, traditional and rarer ones to the writer; a character whose SDT
   glyphs were all disabled goes to the writer; fewer than 15 references: stops and says what to write;
2. reference pictures: 64 x 64, a one-pixel line, margin 4, short dots kept;
3. hwcs.py han: the glyphs' source, size, height and pen like the writer's, the review sheet, nothing written twice;
4. the engine draws the writer's own copy, else SDT's, else a font's; the checks tell SDT's from font stand-ins;
5. the template: SDT's characters are not asked for; --sdt asks only for the most frequent ones and those outside the
   table.
"""
import argparse, json, os, shutil, stat, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'ultrapen', 'scripts')
FONT = os.path.join(ROOT, 'tests', 'fonts', 'XiaolaiSC-TestSubset.ttf')
sys.path.insert(0, SCRIPTS)
PY = sys.executable
FAILS = []
LATIN = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:()+-=/|?!%&，。'
OWN = '方差的标准误为样本均值置信区间重复抽时约覆盖真检验与回归模型先写原'     # in the writer's hand (the font has them)
TEXT = '方差的标准误，样本均值。概率分布，概率密度，随机变量与期望。國際赟'

# what the model would write: two strokes across and one down, for every character
STUB = '''import json, sys
job = json.load(open(sys.argv[5], encoding="utf-8"))
st = [[[0, 0.2], [1, 0]], [[0, 1], [0.5, 0.9], [1, 1]], [[0.5, 0], [0.5, 1]]]
json.dump({"sets": [{c: st for c in s["chars"]} for s in job["sets"]], "seconds": 0, "no_content": ""},
          open(sys.argv[6], "w", encoding="utf-8"))
'''


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def run(args, fail=False):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if bool(r.returncode) != fail:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(1)
    return r.stdout + r.stderr


def add_font(lib, chars, *more):
    return run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, FONT, '--chars', chars, '--variants', '1', *more])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_han_')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    import numpy as np
    import han_fill as HF
    import hwcs_engine as E
    import hwcs_lib as HL
    import qa

    print('1. which characters')
    table = [ch for ch in map(chr, range(0x3400, 0xA000)) if HF.in_table(ch)]
    check(len(table) == 6763, f'{len(table)} characters in the table')
    check(all(map(HF.in_table, '概率赔彘')) and not any(map(HF.in_table, '國際赟囧aΣ，1')),
          'simplified ones in it; traditional, rarer, letters, digits, punctuation not')
    lib = os.path.join(tmp, 'lib')
    run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SCRIPTS, '..', 'assets', 'DejaVuSans.ttf'),
         '--chars', LATIN, '--variants', '1'])
    few = os.path.join(tmp, 'few')
    shutil.copytree(lib, few)
    add_font(few, OWN[:9])
    add_font(lib, OWN)
    content = os.path.join(tmp, 'sheet.md')
    open(content, 'w', encoding='utf-8').write(f'# 概率\n\n{TEXT}\n')
    out = run([os.path.join(SCRIPTS, 'han_fill.py'), 'plan', '--library', few, '--content', content, '--out',
               os.path.join(tmp, 'h0')], fail=True)
    check('needs 15' in out and 'has 9' in out and '--chars "概率' in out, 'too few references: says what to write')
    counts = HF.han_counts(content)
    idx = HL.load_index(lib)
    sdt, hand, filled = HF.split_missing(counts, idx)
    check(counts['概'] == 3 and '，' not in counts and set(sdt) == set('概率分布密度随机变量期望') and
          set(hand) == set('國際赟') and not filled and sdt[:2] == ['概', '率'],
          f'SDT: {"".join(sdt)}; by hand: {"".join(hand)}')

    print('2. reference pictures')
    own = HF.own_han(lib, idx)
    sets = HF.reference_sets(lib, own, 2)
    check(len(sets) == 2 and all(len(set(cs)) == 15 and set(cs) <= set(OWN) for cs, _ in sets) and
          sets[0][0] != sets[1][0], 'two different sets of 15 of the writer\'s characters')
    ok = True
    for p in sets[0][1] + sets[1][1]:
        ys, xs = np.where(p == 0)
        m = np.pad(p == 0, 1).astype(int)
        blocks = m[:-1, :-1] + m[1:, :-1] + m[:-1, 1:] + m[1:, 1:]
        ok &= (p.shape == (64, 64) and set(np.unique(p)) == {0, 255} and (blocks == 4).sum() <= 3 and
               max(np.ptp(ys), np.ptp(xs)) == 55 and min(ys.min(), xs.min()) >= 4 and max(ys.max(), xs.max()) <= 59)
    check(ok, 'black line one pixel wide on white, the longest side filling the box inside a margin of 4')
    dot = np.zeros((200, 200), np.float32)
    import cv2
    cv2.line(dot, (20, 180), (180, 180), 1.0, 16)
    cv2.line(dot, (90, 30), (120, 60), 1.0, 16)
    r = HF.reference_picture(HF.centre_line(dot)) == 0
    check(r[:40].sum() >= 7, f'a short slanted dot stays a stroke ({r[:40].sum()} pixels)')

    print('3. hwcs.py han')
    sd = os.path.join(tmp, 'sdt')
    for d in ('sdt/models', 'weights', 'data', '.venv/bin'):
        os.makedirs(os.path.join(sd, d))
    for f in ('sdt/models/model.py', 'weights/w.pth', 'data/Chinese_content.pkl'):
        open(os.path.join(sd, f), 'w').close()
    open(os.path.join(sd, 'stub.py'), 'w').write(STUB)
    py = os.path.join(sd, '.venv', 'bin', 'python')
    open(py, 'w').write(f'#!/bin/sh\nexec "{PY}" "{sd}/stub.py" "$@"\n')
    os.chmod(py, os.stat(py).st_mode | stat.S_IXUSR)
    work = os.path.join(tmp, 'work')
    os.makedirs(work)
    cfg = os.path.join(tmp, 'config.json')
    json.dump({'pages': 1, 'columns': 2}, open(cfg, 'w'))
    json.dump({'content': content, 'config': cfg, 'library': lib, 'figures': tmp, 'paper': 'A4'},
              open(os.path.join(work, 'hwcs.json'), 'w'))
    H = [os.path.join(SCRIPTS, 'hwcs.py'), '--work', work]
    out = run(H + ['--sdt', sd, 'han'])
    idx = HL.load_index(lib)
    new = [g for g in idx['glyphs'] if HL.is_sdt(g)]
    check({g['ch'] for g in new} == set(sdt) and all(g['src'] == 'G' for g in new) and
          sum(g['ch'] == '概' for g in new) == 2 and sum(g['ch'] == '机' for g in new) == 1,
          f'{len(new)} glyphs: two versions of a character used more than once, one of the others')
    check('BY HAND (3)' in out and set(open(os.path.join(work, 'han', 'by_hand.txt'), encoding='utf-8').read()) ==
          set('國際赟') and 'NO GLYPH for' in out, 'the characters for the writer are listed')
    check(os.path.exists(os.path.join(work, 'han', 'review.png')), 'review sheet')
    size, lift, pen = HF.writer_measures(lib, HF.own_han(lib, idx))
    own_h = np.median([np.subtract(*HL.glyph_metrics(lib, g)[1::-1]) for gs in own.values() for g in gs])
    own_mid = np.median([sum(HL.glyph_metrics(lib, g)[:2]) / 2 for gs in own.values() for g in gs])
    ms = [HL.glyph_metrics(lib, g) for g in new]
    vs = [E.make_var(g['ch'], HF.load_alpha(lib, g), g['base'], g['ppu']) for g in new]
    pens = [E.var_pen(v) / v.ppu for v in vs]
    check(abs(np.median([m[1] - m[0] for m in ms]) / own_h - 1) < 0.2 and
          abs(np.median([(m[0] + m[1]) / 2 for m in ms]) - own_mid) < 0.15 and
          abs(np.median(pens) / pen - 1) < 0.15,
          f'height {np.median([m[1] - m[0] for m in ms]):.2f} (writer {own_h:.2f}), middle '
          f'{np.median([(m[0] + m[1]) / 2 for m in ms]):.2f} ({own_mid:.2f}), pen {np.median(pens):.3f} ({pen:.3f})')
    out = run(H + ['han'])
    check('nothing for SDT to write' in out and len(HL.load_index(lib)['glyphs']) == len(idx['glyphs']),
          'run again: nothing written twice')
    gone = [g['id'] for g in new if g['ch'] == '布']
    run([os.path.join(SCRIPTS, 'libtool.py'), 'disable', lib] + gone)
    s2, h2, _ = HF.split_missing(counts, HL.load_index(lib))
    check(not s2 and set(h2) == set('國際赟布'), 'a disabled one is the writer\'s to write')

    print('4. which glyph is drawn')
    add_font(lib, '概值', '--standin')                       # a font's stand-in next to SDT's / the writer's own
    L = E.Lib(lib)
    got = {ch: {L.pick(ch).src for _ in range(40)} for ch in '概值'}
    check(got == {'概': {'G'}, '值': {'O'}}, f'own copy first, then SDT\'s, a font\'s last ({got})')
    W = HL.LibraryWriter(lib)
    one = next(g for g in new if g['ch'] == '率')
    W.add('率', HF.load_alpha(lib, one), one['base'], one['ppu'], 'T')
    W.save()
    L = E.Lib(lib)
    check({L.pick('率').src for _ in range(40)} == {'T'}, 'written by hand later: only that copy is used')
    rep = {'library': lib}
    check(qa.by_sdt(rep, '概') and not qa.by_sdt(rep, '值') and not qa.by_sdt(rep, '布'), 'qa.py knows SDT\'s glyphs')
    f, info = HL.check_library(lib)
    check(not set(info['checked']) & {g['id'] for g in new}, 'the library check leaves them to their review sheet')

    print('5. the template')
    import plan_template as PT
    freq = {**counts, 'x': 5}
    real, _, _ = PT.library_state(lib)
    left = PT.left_to_sdt(freq, real, lib, 'standard', False)
    check(left == set('概分密度随机变量期望'), f'not asked for: what SDT wrote ({"".join(sorted(left))})')
    many = {ch: 100 - i for i, ch in enumerate(table[:80])}
    left = PT.left_to_sdt({**many, '國': 1}, {}, None, 'quick', True)
    check(left == set(table[20:80]), '--sdt, first template: the 20 most frequent and those outside the table are asked for')
    check(not PT.left_to_sdt(many, {}, None, 'quick', False), 'without --sdt: all of them')

    if not a.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n' + ('ALL PASSED' if not FAILS else f'{len(FAILS)} FAILED: ' + '; '.join(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
