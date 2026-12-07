#!/usr/bin/env python3
"""Tests of the editing foundation (element numbers, the edit record, keyed randomness) and the speed-ups
(~1 min, font glyphs instead of real handwriting).

  python3 tests/test_editing.py [--keep DIR]

1. element numbers stay: insert a paragraph in the middle of content.md and delete another; the other blocks
   keep their numbers, and an edit of the deleted block is reported as orphaned, not applied elsewhere;
2. an edit changes only its target: colour, drawing one word anew, a variant for one block - pixels outside the
   target's region are identical; with a size edit the blocks after it move but keep their glyph draws;
3. hwcs.py edit: content ops keep the numbers, the size is locked, --undo restores content.md and edits.json,
   render writes the before | after comparison;
4. the fit with the shaping done once gives the same x-height and pixels as reshaping on every try;
5. composing in integers equals the float blend for one colour (and differs by at most 1 where colours overlap);
6. the graphical editor: the page is self-contained (no network address), its codes round-trip, hwcs.py edit
   --import applies them, and the live server refuses requests without the page's token and applies those with it.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
sys.path.insert(0, SCRIPTS)
PY = sys.executable

CONTENT = r'''== Series
-- Basics
**Sorting:** merge sort splits halves; a queue holds runs; quicksort pivot $p$; heap $h$; total $n + k$.

Geometric series converge when the ratio is below one. Estimates are never better than their units.

* bullet with $\|x\|_\infty$ and $P(x \mid e)$; the quick brown fox jumps over the lazy dog.
$$ L(w) = \max_k \sum_{i} p_i\Big[y_{ik} - \gamma x_i\Big]
$$ a_n = a_{n-1} + a_{n-2}

A third paragraph about convexity: the chord lies above the graph between every pair of points.

-- More
Fourth paragraph, with a formula $x^2 + y_i \le \frac{a}{b}$ and some words to fill the column nicely.

Fifth paragraph: the alpha beta and gamma angles of a triangle always add up to a straight angle.
'''
CONFIG = {'paper': 'A4', 'orientation': 'landscape', 'pages': 1, 'columns': 4, 'xh_range_mm': [1.5, 4.0],
          'search_steps': 8, 'header': {'text': 'Test', 'page_numbers': True}}


def run(args, check=True):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if check and r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise SystemExit(f'FAILED: {" ".join(os.path.basename(x) for x in args[:2])}')
    return r


def make_library(tmp):
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '2'])
    return lib


def gray(path):
    from PIL import Image
    return np.asarray(Image.open(path).convert('L')).astype(np.int16)


def render(tmp, name, edits=None, ids=None, xh=None, content=None):
    out = os.path.join(tmp, name)
    args = [os.path.join(SCRIPTS, 'render_sheet.py'), '--content', content or os.path.join(tmp, 'content.md'),
            '--library', os.path.join(tmp, 'lib'), '--config', os.path.join(tmp, 'config.json'), '--out', out,
            '--dpi', '150', '--no-pdf']
    if edits is not None:
        p = os.path.join(tmp, name + '_edits.json')
        json.dump(edits, open(p, 'w'))
        args += ['--edits', p]
    if ids:
        args += ['--ids', ids]
    if xh:
        args += ['--xh', str(xh)]
    run(args)
    return json.load(open(os.path.join(out, 'report.json'), encoding='utf-8'))


def changed_outside(rep_a, rep_b, eids, pad_mm=1.5):
    """pixels that differ between two renders outside the regions of the given elements (in either render)"""
    dpi = rep_a['dpi']
    k = dpi / 25.4
    bad = 0
    for p, (pa, pb) in enumerate(zip(rep_a['pages'], rep_b['pages'])):
        d = gray(pa) != gray(pb)
        for rep in (rep_a, rep_b):
            for e in rep['elements']:
                if e['id'] in eids:
                    for pl in e['places']:
                        if pl['page'] == p + 1:
                            y0, y1 = int((pl['y_mm'] - pad_mm) * k), int((pl['y_mm'] + pl['h_mm'] + pad_mm) * k)
                            x0, x1 = int((pl['x_mm'] - pad_mm) * k), int((pl['x_mm'] + pl['w_mm'] + pad_mm) * k)
                            d[max(0, y0):y1, max(0, x0):x1] = False
        bad += int(d.sum())
    return bad


def total_changed(rep_a, rep_b):
    return sum(int((gray(a) != gray(b)).sum()) for a, b in zip(rep_a['pages'], rep_b['pages']))


def eid(rep, needle):
    for e in rep['elements']:
        if needle in e['text']:
            return e['id']
    raise KeyError(needle)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_edit_')
    os.makedirs(tmp, exist_ok=True)
    fails = []

    def ok(cond, msg):
        print(('  ok   ' if cond else '  FAIL ') + msg)
        if not cond:
            fails.append(msg)

    make_library(tmp)
    open(os.path.join(tmp, 'content.md'), 'w', encoding='utf-8').write(CONTENT)
    json.dump(CONFIG, open(os.path.join(tmp, 'config.json'), 'w'))
    import hwcs_engine as E
    import hwcs_edit as HE
    import render_sheet as RS

    print('1. element numbers')
    reg = os.path.join(tmp, 'ids.json')
    b0 = E.parse_blocks(CONTENT)
    ids0 = HE.assign_ids(b0, reg)
    sig0 = {i: HE.block_sig(b) for b, i in zip(b0, ids0) if i}
    third = next(i for i, s in sig0.items() if s[1].startswith('A third'))
    text1 = CONTENT.replace('A third paragraph about convexity: the chord lies above the graph between every pair of '
                            'points.\n', '').replace('-- More\n', '-- More\nAn inserted paragraph in the middle.\n\n')
    text1 = text1.replace('Geometric series converge', 'Geometric series surely converge')    # a small edit
    b1 = E.parse_blocks(text1)
    ids1 = HE.assign_ids(b1, reg)
    sig1 = {i: HE.block_sig(b) for b, i in zip(b1, ids1) if i}
    kept = [i for i, s in sig0.items() if i != third and s[1] != 'An inserted' and
            (s if not s[1].startswith('Geometric') else (s[0], s[1].replace('series ', 'series surely '))) == sig1.get(i)]
    ok(len(kept) == len(sig0) - 1, f'{len(kept)} of {len(sig0) - 1} other blocks kept their numbers (one of them edited)')
    new = [i for i in sig1 if i not in sig0]
    ok(len(new) == 1 and sig1[new[0]][1].startswith('An inserted') and new[0] > max(sig0),
       f'the inserted paragraph got a new number (#{new})')
    ok(third not in sig1, f'the deleted paragraph\'s number #{third} is gone')
    doc = {'edits': [{'op': 'color', 'id': third, 'color': 'red'}]}
    ok(HE.orphans(doc, ids1) == doc['edits'] and E.Look(doc['edits'], ids1).color == {},
       'an edit of the deleted block is orphaned and applied nowhere')
    os.remove(reg)

    print('2. an edit changes only its target')
    base = render(tmp, 'base', edits={'edits': []})
    xh = base['xh_mm']
    ok(base['columns_used'] <= base['columns_target'], f'base render fits ({base["columns_used"]} columns)')
    sorting, value, bullet = eid(base, 'Sorting'), eid(base, 'Geometric series'), eid(base, 'bullet with')
    disp = eid(base, 'L(w) = ')
    cases = [
        ('colour', [{'op': 'color', 'id': value, 'color': '#1f3b8f'}], [value]),
        ('one word drawn anew', [{'op': 'reroll', 'id': sorting, 'word': 'queue'}], [sorting]),
        ('block drawn anew', [{'op': 'reroll', 'id': bullet}], [bullet]),
    ]
    lib_e = [g['id'] for g in json.load(open(os.path.join(tmp, 'lib', 'index.json')))['glyphs'] if g['ch'] == 'e']
    for g in lib_e:
        cases.append((f'variant {g} for "e" in one block', [{'op': 'variant', 'id': value, 'char': 'e', 'glyph': g}],
                      [value]))
    changed_variant = 0
    for name, ops, targets in cases:
        r = render(tmp, 'e_' + name.replace(' ', '_').replace('"', ''), edits={'xh_mm': xh, 'edits': ops})
        ch, out = total_changed(base, r), changed_outside(base, r, targets)
        if name.startswith('variant'):
            changed_variant += ch > 0
            ok(out == 0, f'{name}: {ch} pixels changed, {out} outside #{targets}')
        else:
            ok(ch > 0 and out == 0, f'{name}: {ch} pixels changed, {out} outside #{targets}')
    ok(changed_variant >= 1, 'forcing a variant changes the block')
    # a formula line drawn anew may change its height: what follows moves, but only moves
    r = render(tmp, 'e_formula_line', edits={'xh_mm': xh, 'edits': [{'op': 'reroll', 'id': disp, 'line': 2}]})
    moved = [e['id'] for e, f in zip(base['elements'], r['elements']) if e['places'] != f['places']]
    ch, out = total_changed(base, r), changed_outside(base, r, [disp] + moved)
    ok(ch > 0 and out == 0, f'one formula line anew: {ch} pixels changed, {out} outside #{disp} and the '
                            f'{len(moved)} element(s) that moved')
    # a word drawn anew: only that word's line changes (other lines of the same paragraph stay)
    r = render(tmp, 'e_word2', edits={'xh_mm': xh, 'edits': [{'op': 'reroll', 'id': sorting, 'word': 'queue'}]})
    lines_b = [x for x in base['items'] if x.get('id') == sorting]
    lines_r = [x for x in r['items'] if x.get('id') == sorting]
    k = base['dpi'] / 25.4
    nl = 0
    for lb, lr in zip(lines_b, lines_r):
        pa, pb = gray(base['pages'][lb['page'] - 1]), gray(r['pages'][lr['page'] - 1])
        y0, y1 = int(lb['y_mm'] * k), int((lb['y_mm'] + lb['h_mm']) * k)
        x0, x1 = int(lb['x_mm'] * k), int((lb['x_mm'] + lb['w_mm']) * k)
        nl += int((pa[y0:y1, x0:x1] != pb[y0:y1, x0:x1]).any())
    ok(nl == 1, f'drawing one word anew changed {nl} of {len(lines_b)} lines of its paragraph')
    # size: later blocks move, their draws stay
    sh = RS.Sheet(os.path.join(tmp, 'config.json'), os.path.join(tmp, 'lib'), [], os.path.join(tmp, 'content.md'))
    s0 = sh.shape()
    look = E.Look([{'op': 'size', 'id': sorting, 'scale': 1.3}], sh.ids)
    s1 = RS.shape(sh.blocks, sh.cfg['seed'], sh.ids, look)

    def draws(shp):
        out = []
        for x in (shp.get('chunks') or []):
            out.append([(it['v'].id, round(it['s'], 9), round(it['rot'], 9), round(it['y'], 9))
                        for it in x[0].items if it['k'] == 'g'])
        for _, bx in (shp.get('boxes') or []):
            out.append([(it['v'].id, round(it['s'], 9), round(it['rot'], 9)) for it in bx.items if it['k'] == 'g'])
        return out
    pos = [i for i, x in enumerate(s0) if x.get('bid') == sorting][0]
    same_after = all(draws(x) == draws(y) for x, y in zip(s0[pos + 1:], s1[pos + 1:]))
    ok(same_after and draws(s0[pos]) != draws(s1[pos]), 'size: the blocks after it keep their glyph draws')
    r = render(tmp, 'e_size', edits={'xh_mm': xh, 'edits': [{'op': 'size', 'id': sorting, 'scale': 1.3}]})
    moved = [e['id'] for e, f in zip(base['elements'], r['elements']) if e['places'] != f['places']]
    ok(sorting in moved and len(moved) > 1, f'size: the block and those after it moved ({len(moved)} elements)')
    r = render(tmp, 'e_break', edits={'xh_mm': xh, 'edits': [{'op': 'break', 'id': value, 'before': 'column'}]})
    pv = [e for e in r['elements'] if e['id'] == value][0]['places'][0]
    ok(pv['col'] == 2 and pv['y_mm'] < 25, f'break: the block starts column 2 (col {pv["col"]}, y {pv["y_mm"]:.0f} mm)')

    print('3. hwcs.py edit / render')
    work = os.path.join(tmp, 'hwcs')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    shutil.copy(os.path.join(tmp, 'content.md'), work)
    shutil.copy(os.path.join(tmp, 'config.json'), work)
    json.dump({'content': os.path.join(work, 'content.md'), 'config': os.path.join(work, 'config.json'),
               'figures': os.path.join(work, 'figures'), 'library': os.path.join(tmp, 'lib'), 'paper': 'A4'},
              open(os.path.join(work, 'hwcs.json'), 'w'))
    H = [os.path.join(SCRIPTS, 'hwcs.py'), '--work', work]
    run(H + ['render', '--preview'])
    rep0 = json.load(open(os.path.join(work, 'out', 'report.json'), encoding='utf-8'))
    c0 = open(os.path.join(work, 'content.md'), encoding='utf-8').read()
    el = run(H + ['elements', '--find', 'Fifth']).stdout
    fifth = int(el.split()[0].lstrip('#'))
    ops = [{'op': 'text', 'id': fifth, 'find': 'alpha beta', 'replace': 'alpha-beta'},
           {'op': 'color', 'id': fifth, 'color': 'red'}]
    run(H + ['edit'] + [json.dumps(o) for o in ops])
    d = json.load(open(os.path.join(work, 'edits.json'), encoding='utf-8'))
    ok(abs(d.get('xh_mm', 0) - rep0['xh_mm']) < 1e-9, 'the first edit locks the size of the last render')
    out = run(H + ['render', '--preview']).stdout
    rep1 = json.load(open(os.path.join(work, 'out', 'report.json'), encoding='utf-8'))
    ok(os.path.exists(os.path.join(work, 'out', 'qa', 'compare.png')) and 'compare.png' in out,
       'render after an edit writes out/qa/compare.png')
    ok([e['id'] for e in rep0['elements']] == [e['id'] for e in rep1['elements']], 'a text edit keeps every number')
    ok('alpha-beta' in [e for e in rep1['elements'] if e['id'] == fifth][0]['text'], 'the text edit is in content.md')
    r = run(H + ['edit', json.dumps({'op': 'color', 'id': 9999, 'color': 'red'})], check=False)
    ok(r.returncode != 0 and 'no element #9999' in (r.stdout + r.stderr), 'an edit of a missing number is refused')
    r = run(H + ['edit', json.dumps({'op': 'reroll', 'id': fifth, 'word': 'zebra'})], check=False)
    ok(r.returncode != 0, 'drawing anew a word the element does not have is refused')
    run(H + ['edit', '--undo'])
    c1 = open(os.path.join(work, 'content.md'), encoding='utf-8').read()
    d1 = json.load(open(os.path.join(work, 'edits.json'), encoding='utf-8')) \
        if os.path.exists(os.path.join(work, 'edits.json')) else {'edits': []}
    ok(c1 == c0 and not d1['edits'] and 'xh_mm' not in d1, 'undo restores content.md and edits.json')
    run(H + ['edit', json.dumps({'op': 'insert', 'after': fifth - 1, 'markup': 'A new paragraph.'}),
             json.dumps({'op': 'move', 'id': fifth, 'after': 0}), json.dumps({'op': 'delete', 'id': fifth - 2})])
    run(H + ['render', '--preview'])
    rep2 = json.load(open(os.path.join(work, 'out', 'report.json'), encoding='utf-8'))
    ids2 = [e['id'] for e in rep2['elements']]
    old = [e['id'] for e in rep0['elements'] if e['id'] not in (fifth, fifth - 2)]
    ok(ids2[0] == fifth and [i for i in ids2 if i in old] == old and len(ids2) == len(old) + 2,
       f'insert / move / delete keep the other numbers ({ids2})')

    print('4. fit with the shaping done once')
    sh = RS.Sheet(os.path.join(tmp, 'config.json'), os.path.join(tmp, 'lib'), [], os.path.join(tmp, 'content.md'))
    xa = RS.fit(sh.blocks, sh.geo, sh.cfg, log=lambda *_: None, ids=sh.ids)
    lo, hi = sh.cfg['xh_range_mm']
    best = None
    target = int(sh.cfg['pages']) * sh.geo.NCOL
    for _ in range(int(sh.cfg['search_steps'])):          # the old way: everything reshaped on every try
        mid = (lo + hi) / 2
        cols, used = RS.layout(sh.blocks, sh.geo, mid, sh.cfg['seed'], sh.ids)
        if len(cols) < target or (len(cols) == target and used < sh.cfg['fill_max']):
            best, lo = mid, mid
        else:
            hi = mid
    ok(xa == best, f'same x-height ({xa:.5f} / {best:.5f})')
    ca, _ = RS.layout(sh.blocks, sh.geo, xa, sh.cfg['seed'], sh.ids, shapes=sh.shape())
    cb, _ = RS.layout(sh.blocks, sh.geo, xa, sh.cfg['seed'], sh.ids)
    pa = RS.render(ca, sh.geo, sh.cfg, xa, 100, tmp, prefix='cached')
    pb = RS.render(cb, sh.geo, sh.cfg, xa, 100, tmp, prefix='fresh')
    ok(all((gray(x) == gray(y)).all() for x, y in zip(pa, pb)), 'same pixels')

    print('5. composing in integers')
    cv = E.Canvas(600, 300, 40)
    E.keyed(5)
    cv.draw_box(E.para_chunks('integer compose test', color=(0, 0, 0))[0][0], 20, 100)
    cv.draw_box(E.para_chunks('overlap', color=(200, 30, 30))[0][0], 30, 110)
    cv.rgb[150:250, 300:500] = 128
    one = E.Canvas(600, 300, 40)
    one.layers, one.dirty, one.rgb = {(0, 0, 0): cv.layers[(0, 0, 0)]}, {(0, 0, 0): cv.dirty[(0, 0, 0)]}, cv.rgb
    ok((one.compose() == one.compose_float()).all(), 'one colour: identical to the float blend')
    dd = np.abs(cv.compose().astype(int) - cv.compose_float().astype(int))
    ok(dd.max() <= 1, f'two colours: at most 1 apart ({int((dd > 0).sum())} values differ)')

    print('6. graphical editor')
    import editor as ED
    run(H + ['editor'])
    html = open(os.path.join(work, 'out', 'editor.html'), encoding='utf-8').read()
    import re
    ok(not re.search(r'https?://', html), 'the page loads nothing from the network')
    data = json.loads(re.search(r'const D = (\{.*?\});\n', html, re.S).group(1))
    ok([e['id'] for e in data['elements']] == ids2 and len(data['pages']) == len(rep2['pages']) and
       all(p['src'].startswith('data:image/jpeg;base64,') for p in data['pages']),
       'the page holds the elements and the page images')
    pay = {'v': 1, 'base': data['base'], 'ops': [{'op': 'color', 'id': ids2[1], 'color': '#11807a'},
                                                 {'op': 'reroll', 'id': ids2[1]}], 'size': 'unlock'}
    code = ED.encode_code(pay)
    ok(ED.decode_code(code) == pay and len(code) < 200, f'a code round-trips ({len(code)} characters)')
    import base64
    raw = 'HWCS0:' + base64.urlsafe_b64encode(json.dumps(pay).encode()).decode().rstrip('=')
    ok(ED.decode_code(raw) == pay and ED.decode_code(json.dumps(pay['ops']))['ops'] == pay['ops'],
       'uncompressed codes and plain JSON are read too')
    run(H + ['edit', '--import', code])
    d = json.load(open(os.path.join(work, 'edits.json'), encoding='utf-8'))
    ok(pay['ops'][0] in d['edits'] and d.get('lock') is False and 'xh_mm' not in d,
       'edit --import applies the ops and the size request')
    rm = {'v': 1, 'ops': [], 'remove': [pay['ops'][0]]}
    run(H + ['edit', '--import', ED.encode_code(rm)])
    d = json.load(open(os.path.join(work, 'edits.json'), encoding='utf-8'))
    ok(pay['ops'][0] not in d['edits'] and pay['ops'][1] in d['edits'], 'edit --import removes existing edits')
    import socket, time, urllib.request, urllib.error
    with socket.socket() as so:
        so.bind(('127.0.0.1', 0))
        port = so.getsockname()[1]
    srv = subprocess.Popen([PY] + H + ['editor', '--serve', '--port', str(port)], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
    try:
        url = f'http://127.0.0.1:{port}/'
        for _ in range(60):
            try:
                page = urllib.request.urlopen(url, timeout=30).read().decode('utf-8')
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.5)
        live = json.loads(re.search(r'const D = (\{.*?\});\n', page, re.S).group(1))
        ok(live['live'] and len(live['token']) > 10, 'the live page carries its token')
        body = json.dumps({'ops': [{'op': 'color', 'id': ids2[2], 'color': 'red'}]}).encode()
        try:
            urllib.request.urlopen(urllib.request.Request(url + 'api/apply', data=body, method='POST'), timeout=30)
            code_ = 200
        except urllib.error.HTTPError as e:
            code_ = e.code
        ok(code_ == 403, 'the server refuses a request without the token')
        r = urllib.request.urlopen(urllib.request.Request(url + 'api/apply', data=body, method='POST',
                                                          headers={'X-HWCS-Token': live['token']}), timeout=120)
        res = json.loads(r.read().decode('utf-8'))
        d = json.load(open(os.path.join(work, 'edits.json'), encoding='utf-8'))
        ok(res['ok'] and {'op': 'color', 'id': ids2[2], 'color': 'red'} in d['edits'] and
           os.path.getmtime(os.path.join(work, 'out', 'report.json')) > os.path.getmtime(os.path.join(work, 'out', 'editor.html')),
           'the server applies the changes and re-renders')
    finally:
        srv.terminate()
        srv.wait()

    print('files in', tmp)
    if fails:
        print('FAILED:\n  ' + '\n  '.join(fails))
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
