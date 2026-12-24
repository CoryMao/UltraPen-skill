#!/usr/bin/env python3
"""Features for dense sheets, with font glyphs instead of real handwriting (~20 s).

  python3 tests/test_dense.py [--keep DIR]

1. tables: tabular/array column specs (alignment, | rules, p{} wrapping, *{n}{..}), \\hline and booktabs rules,
   \\cline, \\multicolumn (breaks the vertical rule it covers), Markdown pipe tables, tex_to_markup keeping a
   tabular as a ruled table, and the text check reading table cells;
2. pen_mm: the same stroke width on paper at two handwriting sizes (without it the strokes follow the size);
3. [box]: content inset in a frame, nested boxes, a box broken over two columns (open where it goes on), colour
   and fill drawn;
4. [row]: cells side by side at their own widths, the text after it below the tallest cell;
5. regions: the "regions" config (rows string, rectangles, page by page), two half regions = two columns, a
   paragraph flowing from a wide region into a narrow one broken again there with nothing lost or repeated, the
   lines between regions, and no empty column at the end;
6. Chinese: Han characters / kana one by one with the line-breaking rules (no closing punctuation at a line start,
   no opening one at its end), the room between them and around Latin text and math, "cjk" size, stand-in glyphs
   from a font (libtool.py add-font --chars-from --missing --standin) listed by qa.py check.  The font is a small
   subset of Xiaolai SC (tests/fonts, SIL OFL 1.1).
"""
import argparse, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
sys.path.insert(0, SCRIPTS)
PY = sys.executable
FAILS = []
CHARS = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:()+-=/|?!%&'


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


def strokes(box):
    """(horizontal, vertical) drawn strokes of a box: [(x0, x1, y0, y1)]"""
    hs, vs = [], []
    for it in box.items:
        if it['k'] != 's':
            continue
        xs = [p[0] for p in it['pts']]
        ys = [p[1] for p in it['pts']]
        r = (min(xs), max(xs), min(ys), max(ys))
        (hs if r[1] - r[0] > r[3] - r[2] else vs).append(r)
    return hs, vs


def glyphs(box, ch=None):
    return [it for it in box.items if it['k'] == 'g' and (ch is None or it['v'].ch == ch)]


def render(tmp, lib, name, content, dpi=None, **cfg):
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    json.dump(dict({'paper': 'A4', 'pages': 1, 'columns': 2, 'xh_range_mm': [1.6, 1.6], 'search_steps': 1,
                    'header': {'text': '', 'page_numbers': False}}, **cfg),
              open(os.path.join(d, 'config.json'), 'w'))
    open(os.path.join(d, 'content.md'), 'w').write(content)
    out = run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(d, 'content.md'), '--library',
               lib, '--config', os.path.join(d, 'config.json'), '--out', os.path.join(d, 'out'), '--no-pdf']
              + (['--dpi', str(dpi)] if dpi else ['--preview']))
    return out, json.load(open(os.path.join(d, 'out', 'report.json')))


def test_tables(tmp, lib, E):
    print('1. tables')
    cols, rules = E.parse_colspec('|l|c|r|')
    check([a for a, _ in cols] == ['l', 'c', 'r'] and rules == [1, 1, 1, 1], f'|l|c|r| -> {cols} {rules}')
    cols, rules = E.parse_colspec('@{}*{2}{c}||p{2cm}@{}')
    check([a for a, _ in cols] == ['c', 'c', 'l'] and rules == [0, 0, 2, 0] and abs(cols[2][1] - 13.2) < 0.01,
          f'@{{}}*{{2}}{{c}}||p{{2cm}}@{{}} -> {cols} {rules}')
    st = E.St(1.0, True, False, 0, (0, 0, 0))

    b = E.math_box(r'\begin{tabular}{|l|r|}\hline ab & 1 \\ \hline cde & 22 \\ fghij & 333 \\ \hline\end{tabular}', st)
    hs, vs = strokes(b)
    check(len(hs) == 3 and len(vs) == 3, f'two columns ruled |l|r| with 3 \\hline: 3 horizontal, 3 vertical '
          f'rules ({len(hs)}, {len(vs)})')
    lefts = [min(E.ink_left(g) for g in glyphs(b, c)) for c in 'acf']
    rights = [max(E.ink_right(g) for g in glyphs(b, c)) for c in '123']
    check(max(lefts) - min(lefts) < 0.35, f'l column: left ink edges line up ({[round(x, 2) for x in lefts]})')
    r3 = [max(E.ink_right(g) for g in glyphs(b, '3'))]
    r1 = max(E.ink_right(g) for g in glyphs(b, '1'))
    check(abs(r1 - r3[0]) < 0.4, f'r column: right ink edges line up ({r1:.2f} vs {r3[0]:.2f})')
    top, bot = max(h[3] for h in hs), min(h[2] for h in hs)
    inside = all(bot - 0.05 < g['y'] < top for g in glyphs(b))
    check(inside, 'every cell sits between the top and the bottom rule')
    x_rules = sorted((v[0] + v[1]) / 2 for v in vs)
    a_ink = [E.ink_right(g) for g in glyphs(b) if g['v'].ch in 'abcdefghij']
    check(x_rules[0] < min(E.ink_left(g) for g in glyphs(b)) and max(a_ink) < x_rules[1] < r1 < x_rules[2],
          'vertical rules stand left of, between and right of the columns')
    rows = sorted({round(g['y'], 1) for g in glyphs(b, 'a') + glyphs(b, 'c') + glyphs(b, 'f')}, reverse=True)
    check(len(rows) == 3, f'three rows on three baselines ({rows})')

    b = E.math_box(r'\begin{tabular}{lll}\toprule a & b & c \\ \midrule d & e & f \\ \bottomrule\end{tabular}', st)
    hs, vs = strokes(b)
    check(len(hs) == 3 and not vs, f'booktabs: three rules, no vertical rule ({len(hs)}, {len(vs)})')

    b = E.math_box(r'\begin{tabular}{|l|c|c|}\hline & \multicolumn{2}{c|}{wide head} \\ \cline{2-3} x & a & b \\'
                   r' \hline\end{tabular}', st)
    hs, vs = strokes(b)
    y_head = glyphs(b, 'w')[0]['y']
    mid = sorted(vs, key=lambda v: (v[0] + v[1]) / 2)[2]           # the rule between the 2nd and 3rd column
    check(mid[3] < y_head, 'a \\multicolumn cell breaks the vertical rule it covers')
    full = max(h[1] - h[0] for h in hs)
    part = [h for h in hs if h[1] - h[0] < 0.8 * full]
    check(len(part) == 1 and part[0][0] > min(E.ink_left(g) for g in glyphs(b, 'x')),
          '\\cline{2-3} draws a partial rule over columns 2-3 only')
    head = [g for g in glyphs(b) if abs(g['y'] - y_head) < 0.3]
    hc = (min(E.ink_left(g) for g in head) + max(E.ink_right(g) for g in head)) / 2
    row = [g for g in glyphs(b) if g['v'].ch in 'ab' and abs(g['y'] - y_head) > 0.5]
    rc = (min(E.ink_left(g) for g in row) + max(E.ink_right(g) for g in row)) / 2
    check(abs(hc - rc) < 1.0, f'the spanning cell is centred over its two columns ({hc:.2f} vs {rc:.2f})')

    long = 'one two three four five six seven eight nine ten'
    b1 = E.math_box(r'\begin{tabular}{|l|}\hline ' + long + r' \\ \hline\end{tabular}', st)
    b2 = E.math_box(r'\begin{tabular}{|p{2cm}|}\hline ' + long + r' \\ \hline\end{tabular}', st)
    check(b2.w < 0.6 * b1.w and b2.h + b2.d > 2 * (b1.h + b1.d) * 0.8,
          f'p{{2cm}} wraps its text: narrower, taller ({b1.w:.1f}x{b1.h + b1.d:.1f} -> {b2.w:.1f}x{b2.h + b2.d:.1f})')

    b = E.math_box(r'\left(\begin{array}{cc|c} 1 & 2 & 3 \\ 4 & 5 & 6 \end{array}\right)', st)
    hs, vs = strokes(b)
    check(len(vs) >= 1 and not hs, 'array cc|c: one vertical rule inside the brackets')

    # Markdown pipe tables
    blocks = E.parse_blocks('Text before.\n| metric | formula |\n|:--|:-:|\n| acc | $(a+b)/n$ |\n| x & y | $|x|$ |\n'
                            'after\n')
    disp = [b for b in blocks if b[0] == 'display']
    src = disp[0][1][0][1] if disp else ''
    check(len(disp) == 1 and src.startswith(r'\begin{tabular}{|l|c|}\hline') and r'x \& y' in src
          and '$|x|$' in src, f'a pipe table becomes one ruled tabular ({src[:60]}...)')
    check(E.pipe_cells(r'| a \| b | $|x|$ |') == ['a | b', '$|x|$'], 'pipe cells: \\| and | in math stay in the cell')

    import hwcs_sketch as SK
    check(SK.cells('stat|scale $\\times|b|$') == ['stat', 'scale $\\times|b|$'],
          'sketch matrix rows: a | inside $...$ is not a cell break')

    # tex_to_markup keeps a tabular, and the text check reads its cells
    tex = os.path.join(tmp, 't.tex')
    open(tex, 'w').write(r'''\documentclass{article}\begin{document}
\section{Tables}
\begin{tabular}{|l|c|}\hline
\textbf{name} & value \\ \hline
\multicolumn{2}{c}{both cols} \\
cat \& dog & $a+b$ \\ \hline
\end{tabular}
\end{document}
''')
    md = os.path.join(tmp, 't.md')
    run([os.path.join(SCRIPTS, 'tex_to_markup.py'), tex, '--out', md])
    txt = open(md).read()
    check(r'$$ \begin{tabular}{|l|c|}' in txt and r'\multicolumn{2}{c}{both cols}' in txt and r'cat \& dog' in txt
          and '**name**' in txt, 'tex_to_markup: the tabular stays a ruled table with inline markup in its cells')
    out = run([os.path.join(SCRIPTS, 'qa.py'), 'text', '--content', md, '--source', tex])
    check(out.strip().endswith('in markup)') and out.strip().splitlines()[-1].startswith('0 differences'),
          'qa.py text: no differences, the table words are read from the cells')

    out, rep = render(tmp, lib, 'tables', open(md).read() + '| a | b |\n|---|---|\n| one | two |\n')
    check(not rep['warnings'].get('unknown_cmd'), f"render: no unknown commands ({rep['warnings'].get('unknown_cmd')})")
    marks = [r for r in rep['items'] if r['kind'] == 'display']
    check(len(marks) == 2 and all('table' in r.get('marks', []) for r in marks),
          'render: both tables are displays marked "table" (QA looks at them first)')


def ink_width_mm(png, dpi):
    """median stroke width (mm) of the ink on a rendered page"""
    import numpy as np, cv2
    from PIL import Image
    a = np.asarray(Image.open(png).convert('L'))
    m = (a < 140).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    ridge = (dt >= cv2.dilate(dt, np.ones((3, 3), np.uint8)) - 1e-6) & (dt > 0.7)
    return 2 * float(np.median(dt[ridge])) / (dpi / 25.4)


def test_pen_mm(tmp, lib, E):
    print('2. pen_mm: one pen width on paper at any handwriting size')
    text = 'Some words of plain text to measure the strokes on, and $a+b=c$ with a fraction $\\frac{1}{2}$.\n'
    w = {}
    for name, xh, pm in (('small', 1.0, None), ('large', 2.0, None), ('small_pen', 1.0, 0.3), ('large_pen', 2.0, 0.3)):
        cfg = {'xh_range_mm': [xh, xh], 'columns': 1}
        if pm:
            cfg['pen_mm'] = pm
        _, rep = render(tmp, lib, 'pen_' + name, text * 3, dpi=600, **cfg)
        w[name] = ink_width_mm(os.path.join(tmp, 'pen_' + name, 'out', 'page1.png'), rep['dpi'])
    check(w['large'] > 1.4 * w['small'], f"without pen_mm the strokes follow the size ({w['small']:.3f} -> "
          f"{w['large']:.3f} mm)")
    check(abs(w['small_pen'] - w['large_pen']) < 0.25 * w['large_pen'] and abs(w['small_pen'] - 0.3) < 0.1,
          f"with pen_mm 0.3 both sizes are drawn about 0.3 mm wide ({w['small_pen']:.3f}, {w['large_pen']:.3f} mm)")
    E.set_style({'pen_mm': 0.3})
    f = E.set_pen_scale(1.0)
    check(abs(f * E.LIB.pen * 1.0 - 0.3) < 1e-9, f'PEN_F turns the writer pen into 0.3 mm at x-height 1 mm ({f:.2f})')
    E.set_style({})
    check(E.PEN_F == 1.0, 'a new style without pen_mm draws with the writer pen again')


def layout(E, RS, text, xh=1.6, **cfg):
    c = RS.load_cfg(None)
    c.update({'paper': 'A4', 'pages': 1, 'columns': 1, 'header': {'text': '', 'page_numbers': False}}, **{})
    c.update(cfg)
    geo = RS.Geometry(c)
    cols, _ = RS.layout(E.parse_blocks(text), geo, xh, c['seed'])
    return geo, cols


def line_chars(it):
    return ''.join(g['v'].ch for _, b in it.line.items for g in b.items if g['k'] == 'g')


def line_right(it):
    """right end of a line's last chunk (x-heights from its room's left edge)"""
    xx, b = it.line.items[-1]
    return it.line.indent + xx + b.w


PARA = ('Words of plain text that run on for a while, so that the paragraph needs a good many lines in a narrow '
        'column; then some more words, and more again, to fill the room. ')


def test_boxes(tmp, lib, E, RS):
    print('3. [box]')
    b = E.parse_blocks('[box red fill=yellow]\nInside.\n[/box]\n[box]\nx\n[endbox]')
    check([x[0] for x in b] == ['boxstart', 'para', 'boxend', 'boxstart', 'para', 'boxend'] and
          b[0][1] == {'color': 'red', 'fill': 'yellow'} and b[3][1] == {},
          '[box red fill=yellow] ... [/box] / [box] ... [endbox] parse')
    geo, cols = layout(E, RS, 'Before the box.\n[box red]\nInside the outer box, ' + PARA + '\n[box blue]\nInner box '
                       'text.\n[/box]\n[/box]\nAfter the box.')
    W = geo.cols(1.6)[0]
    col = cols[0]
    lines = [(y, it) for y, it in col if it.kind == 'line']
    depth = {line_chars(it)[:5]: it for _, it in lines}
    before, outer, inner, after = depth['Befor'], depth['Insid'], depth['Inner'], depth['After']
    ins = E.BOX_INSET
    check(before.dx == 0 and abs(before.cw - W) < 1e-9 and after.dx == 0,
          'text outside a box keeps the whole column')
    check(abs(outer.dx - ins) < 1e-9 and abs(outer.cw - (W - 2 * ins)) < 1e-9 and
          abs(inner.dx - 2 * ins) < 1e-9 and abs(inner.cw - (W - 4 * ins)) < 1e-9,
          f'a box insets its content by {ins} x-heights a side, a box in it by as much again')
    check(all(line_right(it) <= it.cw - E.SAFE + 1e-6 for _, it in lines),
          'every line breaks inside its own room')
    fr = E.box_frames(col)
    check(len(fr) == 2 and all(f[6] and f[7] for f in fr) and fr[0][2] < fr[1][2] < fr[1][3] < fr[0][3] and
          fr[0][4] < fr[1][4] < fr[1][5] < fr[0][5] and fr[0][8] == {'color': 'red'},
          'two closed frames, the inner one inside the outer one, with their options')
    yb = [y for y, it in lines if it is before][0]
    ya = [y for y, it in lines if it is after][0]
    check(fr[0][4] >= yb + E.item_height(before) - 1e-9 and fr[0][5] <= ya + 1e-9,
          'the outer frame lies between the text before and after it')
    # a long box over two columns of a small page
    geo, cols = layout(E, RS, 'Start.\n[box red fill=yellow]\n' + PARA * 6 + '\n[/box]\nEnd.', paper=[120, 80], columns=2,
                       margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})
    fr = [E.box_frames(c) for c in cols]
    check(len(cols) >= 2 and all(len(f) == 1 for f in fr) and [(f[0][6], f[0][7]) for f in fr] ==
          [(True, False)] + [(False, False)] * (len(cols) - 2) + [(False, True)],
          f'a box broken over {len(cols)} columns: closed at its top in the first, at its bottom in the last')
    check(all(f[0][8] == {'color': 'red', 'fill': 'yellow'} for f in fr),
          'every piece of a broken box keeps its colour and fill')
    # drawn: colour and fill, nothing past its room
    _, rep = render(tmp, lib, 'box', 'Before.\n[box red fill=yellow]\n' + PARA + '\n[/box]\nAfter.\n', dpi=200,
                    columns=1)
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(tmp, 'box', 'out', 'page1.png')).convert('RGB')).astype(int)
    red = ((a[..., 0] > 170) & (a[..., 1] < 80) & (a[..., 2] < 80)).sum()
    yellow = ((a[..., 0] > 220) & (a[..., 1] > 200) & (a[..., 2] < 160)).sum()
    check(red > 200 and yellow > 2000, f'the frame is drawn red ({red} px) and the box washed yellow ({yellow} px)')
    check(not [c for c in rep.get('collisions', []) if 'past' in c['kind']], 'no ink past the box or column edges')
    # a [colbreak] just before [/box]: the box still closes in the column it fills
    geo, cols = layout(E, RS, '[box]\nIn the box.\n[colbreak]\n[/box]\nAfter.', columns=2)
    fr = [E.box_frames(c) for c in cols]
    check(len(fr[0]) == 1 and fr[0][0][6] and fr[0][0][7] and not fr[1],
          'a [colbreak] right before [/box] leaves the box closed in its column')
    # a box's top edge never stands alone at the bottom of a column (it keeps what its first item keeps)
    alone = []
    for nfill in range(1, 26):
        geo, cols = layout(E, RS, 'Fill. ' * (12 * nfill) + '\n[box]\n== Heading in a box\n' + PARA + '\n[/box]',
                           paper=[120, 80], margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})
        for col in cols:
            for f in E.box_frames(col):
                if f[6] and not any(it.kind != 'gap' and f[0] in [b_ for b_, _ in it.boxes] for _, it in col):
                    alone.append(nfill)
    check(not alone, f'a box top never alone at a column bottom, before a heading too ({alone})')
    # boxes in boxes in a narrow cell: no room below the narrowest
    geo, cols = layout(E, RS, '[row 6]\n[box]\n[box]\n[box]\nab\n[/box]\n[/box]\n[/box]' + '\n[next]\nc' * 5 + '\n[/row]',
                       paper=[60, 60], margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})
    rooms = [it.cw for col in cols for _, it in col if it.kind == 'line']
    check(rooms and min(rooms) >= E.MIN_ROOM - 1e-9, f'nested boxes in a narrow cell keep at least {E.MIN_ROOM} '
          f'x-heights ({min(rooms):.1f})')
    tex = os.path.join(tmp, 'box.tex')
    open(tex, 'w').write('\\documentclass{article}\n\\begin{document}\nBefore.\n'
                         '\\begin{tcolorbox}[colframe=red!60!black, colback=yellow!10]\nIn the box.\n\\end{tcolorbox}\n'
                         '\\begin{mdframed}\nFramed.\n\\end{mdframed}\nAfter.\n\\end{document}\n')
    md = os.path.join(tmp, 'box.md')
    run([os.path.join(SCRIPTS, 'tex_to_markup.py'), tex, '--out', md])
    got = [ln for ln in open(md).read().split('\n') if ln.strip()]
    check(got == ['Before.', '[box red fill=yellow]', 'In the box.', '[/box]', '[box]', 'Framed.', '[/box]', 'After.'],
          f'tex_to_markup: tcolorbox (frame and background colour) and mdframed -> [box] ({got})')
    import qa
    check(qa.strip_markup('\n'.join(got)).split() == ['Before.', 'In', 'the', 'box.', 'Framed.', 'After.'],
          'the text check reads no words from [box] lines')


def test_rows(tmp, lib, E, RS):
    print('4. [row]')
    b = E.parse_blocks('[row 2:1]\na\n[next]\nb\n[/row]\n[row 3]\nc\n[/row]\n[row]\nd\n[endrow]')
    check([x[0] for x in b] == ['rowstart', 'para', 'rownext', 'para', 'rowend', 'rowstart', 'para', 'rowend',
                                'rowstart', 'para', 'rowend'] and b[0][1] == [2.0, 1.0] and b[5][1] == [1.0] * 3
          and b[8][1] == [], '[row 2:1] / [row 3] / [row] with [next] and [/row] / [endrow] parse')
    geo, cols = layout(E, RS, '[row 2:1]\nLeft ' + PARA + '\n[next]\nRight cell text.\n[/row]\nAfter the row.')
    W = geo.cols(1.6)[0]
    lines = [(y, it) for y, it in cols[0] if it.kind == 'line']
    left = [(y, it) for y, it in lines if it.dx < 1e-9 and line_chars(it)[:5] != 'After']
    right = [(y, it) for y, it in lines if it.dx > 1e-9]
    after = [(y, it) for y, it in lines if line_chars(it).startswith('After')]
    cw = (W - E.ROW_GAP) * 2 / 3
    check(left and right and all(abs(it.cw - cw) < 1e-6 for _, it in left) and
          all(abs(it.dx - (cw + E.ROW_GAP)) < 1e-6 and abs(it.cw - (W - E.ROW_GAP) / 3) < 1e-6 for _, it in right),
          'cells 2:1 side by side, a row gap apart')
    check(right[0][0] == left[0][0] and len(left) >= 2 and len(right) == 1, 'both cells start at the top of the row')
    bottom = max(y + E.item_height(it) for y, it in left + right)
    check(after and after[0][0] >= bottom - 1e-9 and after[0][1].dx == 0,
          'the text after the row starts below its tallest cell, at the column edge')
    check(all(line_right(it) <= it.cw - E.SAFE + 1e-6 for _, it in lines), 'every line breaks inside its cell')


def test_regions(tmp, lib, E, RS):
    print('5. regions')
    r = RS.parse_regions('30% 2:1 / 70% 3')[0]
    want = [(0, 0, 2 / 3, .3), (2 / 3, 0, 1 / 3, .3), (0, .3, 1 / 3, .7), (1 / 3, .3, 1 / 3, .7), (2 / 3, .3, 1 / 3, .7)]
    check(len(r) == 5 and all(abs(a - b) < 1e-9 for x, y in zip(r, want) for a, b in zip(x, y)),
          '"30% 2:1 / 70% 3" -> a 2:1 row over three columns')
    r2 = RS.parse_regions({'rows': [{'h': 30, 'cols': [2, 1]}, {'h': 70, 'cols': 3}]})[0]
    check(all(abs(a - b) < 1e-9 for x, y in zip(r2, r) for a, b in zip(x, y)), 'the same as {"rows": [...]}')
    c = RS.load_cfg(None)
    c.update({'columns': 2, 'regions': [[[0, 0, .5, 1], [.5, 0, .5, 1]], '2 / 1']})
    geo = RS.Geometry(c)
    c2 = dict(c, regions=None)
    g2 = RS.Geometry(c2)
    check(all(abs(a - b) < 1e-9 for s1, s2 in zip(geo.page_slots(0, 1.5), g2.page_slots(0, 1.5))
              for a, b in zip(s1, s2)), 'two half-page regions are the two columns, a gutter apart')
    check(geo.per_page(0) == 2 and geo.per_page(1) == 3 and geo.per_page(5) == 3 and geo.nslots(3) == 8 and
          geo.slot(4, 1.5)[:2] == (1, 2) and geo.npages(6) == 3, 'page by page templates, the last repeats')
    text = '== Head\n' + PARA * 8 + '\n- A bullet that goes on: ' + PARA * 3 + '\n'
    geo, cols = layout(E, RS, text, xh=1.6, paper=[150, 100], regions='40% 1 / 60% 2',
                       margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})
    rooms = [geo.slot(k, 1.6)[2][2] / 1.6 for k in range(len(cols))]
    lines = [(k, it) for k, col in enumerate(cols) for y, it in col if it.kind == 'line']
    check(len(cols) >= 2 and all(abs(it.cw - rooms[k]) < 1e-6 and line_right(it) <= rooms[k] - E.SAFE + 1e-6
                                 for k, it in lines),
          f'each line broken at its own region\'s width ({rooms[0]:.0f} then {rooms[1]:.0f} x-heights)')
    para = [it for k, it in lines if not line_chars(it).startswith('Head')]
    got = ''.join(line_chars(it) for it in para).replace('•', '')
    want = ''.join(ch for ch in 'Head' + PARA * 8 + 'A bullet that goes on: ' + PARA * 3 if ch != ' ')[4:]
    check(got == want, f'the paragraph and the bullet carried on into the narrow regions with nothing lost or repeated '
                       f'({len(got)} of {len(want)} characters)')
    lis = [it.li for it in para if it.bid == para[0].bid]
    check(lis == list(range(lis[0], lis[0] + len(lis))), 'the lines keep counting on (their keyed look stays)')
    marks = [it for it in para if it.bid != para[0].bid and it.line.items[0][0] < 0]
    check(len(marks) == 1, 'the bullet mark only on the bullet\'s first line')
    # a line laid out again from the middle of its paragraph is not the same drawing (the live editor's cache)
    shapes = RS.shape(E.parse_blocks(PARA * 2), 11)
    w = geo.slot(0, 1.6)[2][2] / 1.6 - E.SAFE
    one = [it for it in E.items_from_shapes(shapes, w) if it.kind == 'line'][0]
    two = [it for it in E.items_from_shapes(shapes, w, start=(0, (E.ST_BODY, 5), 0, ())) if it.kind == 'line'][0]
    one.ck = two.ck = 'same block'
    check(one.li == two.li and RS.item_key(one, 10, 40, 1) != RS.item_key(two, 10, 40, 1),
          'a line that starts at another chunk of its paragraph gets its own cache key')
    # squeezed displays counted once, where they are put
    E.reset_warnings()
    wide = '$$ ' + ' + '.join(f'a_{{{k}}} b_{{{k}}}' for k in range(14)) + '\n'
    c = RS.load_cfg(None)
    c.update({'paper': [150, 100], 'regions': '40% 1 / 60% 2', 'header': {}})
    g = RS.Geometry(c)
    cols, _ = RS.layout(E.parse_blocks(PARA * 6 + '\n' + wide + PARA * 4 + '\n' + wide), g, 1.6, 11)
    sq = sum(1 for col in cols for _, it in col if it.kind == 'display' and it.squeezed)
    check(sq >= 1 and E.WARN['unknown_cmd'].get('[display squeezed to fit column]', 0) == sq,
          f'squeezed displays are counted once each, as placed ({sq})')
    # no empty column for room that did not fit
    geo, cols = layout(E, RS, 'Short text.\n[space 200]\n', columns=2)
    check(len(cols) == 1, 'a [space] that does not fit leaves no empty column after the text')
    _, rep = render(tmp, lib, 'regions', text, dpi=200, paper=[150, 100], regions='40% 1 / 60% 2',
                    margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5}, xh_range_mm=[1.6, 1.6])
    slots = RS.Geometry(dict(RS.load_cfg(None), paper=[150, 100], regions='40% 1 / 60% 2', header={},
                             margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})).page_slots(0, 1.6)
    inside = all(slots[r['col'] - 1][0] - 0.2 <= r['x_mm'] and
                 r['x_mm'] + r['w_mm'] <= slots[r['col'] - 1][0] + slots[r['col'] - 1][2] + 0.2 for r in rep['items'])
    check(inside and {r['col'] for r in rep['items']} == {1, 2, 3}, 'drawn in the three regions, each item inside its own')
    check(not [c for c in rep.get('collisions', []) if 'past' in c['kind']], 'no ink past the region edges')
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(tmp, 'regions', 'out', 'page1.png')).convert('L'))
    PX = 200 / 25.4
    yr = int((slots[0][1] + slots[0][3] + c['gutter_mm'] / 2) * PX)
    xr = int((slots[1][0] + slots[1][2] + c['gutter_mm'] / 2) * PX)
    hline = (a[yr - 6:yr + 7, :] < 140).any(0).sum() / a.shape[1]
    vline = (a[int(slots[1][1] * PX):int((slots[1][1] + slots[1][3]) * PX), xr - 6:xr + 7] < 140).any(1).mean()
    check(hline > 0.8 and vline > 0.8, f'lines drawn between the regions (across {hline:.0%}, down {vline:.0%})')


ZH = ('方差的标准误为σ/√n，样本均值（$\\bar x$）的置信区间：重复抽样时约95%的区间覆盖真值。“检验”与回归模型；'
      '先写原假设，再算统计量，最后和临界值比较！')


def test_chinese(tmp, lib, E, RS):
    print('6. Chinese')
    t = E.cjk_tokens('方差Var(X)的值，（置信）“引”')
    check(t == [('方', True), ('差', True), ('Var(X)', False), ('的', True), ('值，', True), ('（置', True),
                ('信）', True), ('“引”', True)],
          'tokens: one per Han character, a Latin run whole, closing punctuation with the one before, opening with '
          'the one after')
    import shutil
    zl = os.path.join(tmp, 'libzh')
    if not os.path.exists(zl):
        shutil.copytree(lib, zl)
        src = os.path.join(tmp, 'zh.md')
        open(src, 'w', encoding='utf-8').write(ZH)
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', zl, os.path.join(ROOT, 'tests', 'fonts',
             'XiaolaiSC-TestSubset.ttf'), '--chars-from', src, '--missing', '--standin', '--variants', '1'])
    idx = json.load(open(os.path.join(zl, 'index.json'), encoding='utf-8'))
    added = [g for g in idx['glyphs'] if g.get('note', '').startswith('stand-in font')]
    check(added and all(g['src'] == 'Y' for g in added) and not any(g['ch'] in 'xabc' for g in added) and
          {'方', '值', '，'} <= {g['ch'] for g in added},
          f'add-font --chars-from --missing --standin: {len(added)} stand-ins (source Y) for the characters the '
          f'library lacks only')
    E.set_library(E.Lib(zl), calibrated=False)
    E.set_style({})
    han = E.word_box('值', 1.0, False, (0, 0, 0))
    check(1.3 < han.h + han.d < 2.2, f'a Han character is about 1.7 x-heights tall ({han.h + han.d:.2f})')
    E.set_style({'cjk': {'size': 1.3}})
    big = E.word_box('值', 1.0, False, (0, 0, 0))
    check(1.15 < (big.h + big.d) / (han.h + han.d) < 1.45, '"cjk": {"size": 1.3} writes them larger')
    E.set_style({})
    # characters written large and small, high and low: the line evens them out, and Latin habits leave them alone
    a = E.LIB.by['值'][0]
    odd = E.make_var('值', a.A, a.base + 0.4 * a.ppu, a.ppu / 1.35, 'T', 'odd')     # 35% larger, and higher
    ink = lambda v, f, dy: ((E.cjk_ink(v)[3] - E.cjk_ink(v)[2]) * f, (E.cjk_ink(v)[2] + E.cjk_ink(v)[3]) / 2 * f + dy)
    (h0, m0), (h1, m1), (r0, q0), (r1, q1) = (ink(a, *E.cjk_level(a)), ink(odd, *E.cjk_level(odd)), ink(a, 1, 0),
                                              ink(odd, 1, 0))
    check(r1 / r0 > 1.3 and q1 - q0 > 0.4 and h1 / h0 < 1.08 and abs(m1 - m0) < 0.2 * (q1 - q0),
          f'a character 35% larger and {q1 - q0:.2f} higher than another copy: {h1 / h0 - 1:.0%} and {m1 - m0:.2f} left')
    E.set_style({'cjk': {'even': 0}})
    check(E.cjk_level(odd) == (1.0, 0.0), '"even": 0 leaves them as written')
    E.set_style({})
    def line(**hand):
        E.set_hand(hand)
        out = [(b.w, [(it['s'], it['sx'], it['y'], it['sh'], it['rot']) for it in b.items], g)
               for b, g in E.para_chunks('方差的标准误为样本均值', key=(1, 2, 3))]
        E.set_hand({})
        return out
    check(line() == line(width_scale=0.85, slant=0.2, letter_space=0.4, jit_size=0.12, jit_y=0.15, word_dy=0.2,
                         word_size=0.12, word_space_jitter=0.3, drift_share=0.0),
          'habits measured on Latin letters change nothing in a line of Chinese')
    w = [b.w for b, _ in E.para_chunks('方差的标准误为样本均值', key=(1, 2, 3))]
    check(min(w) > 1.2 and max(w) / min(w) < 1.5, f'every character about the same room ({min(w):.2f}-{max(w):.2f})')
    ch = E.para_chunks('样本 mean 值，$x$的')
    texts = [''.join(g['v'].ch for g in b.items if g['k'] == 'g') for b, _ in ch]
    gaps = {tx: g for (b, g), tx in zip(ch, texts)}
    check(texts[:4] == ['样', '本', 'mean', '值，'] and gaps['本'] < gaps['值，'] and gaps['本'] < 0.3 and
          gaps['值，'] > 0.25, f'room between Han characters smaller than around Latin words ({texts}, '
          f'{[round(g, 2) for _, g in ch]})')
    b = E.para_chunks('**方差**：样本 $x$，$y$ 与[[red|均值]]；σ，xy')
    texts2 = [''.join(g['v'].ch for g in c.items if g['k'] == 'g') for c, _ in b]
    room = dict(zip(texts2, [g for _, g in b]))
    check(not any(t[0] in E.CJK_NO_START for t in texts2) and texts2[1] == '差：' and room['样'] > 0.5 and
          room['y'] > 0.5 and room['xy'] > 0.5,
          f'punctuation after bold, coloured text or math stays with it, with room after it ({texts2})')
    it = lambda lead, **k: E.Item('line', line=E.break_lines(E.para_chunks(k.get('t', '样本均值')), 40)[0], keep=0, lead=lead)
    tall = '样本 $\\frac{\\frac{a}{b}}{c}$'
    h = [E.item_height(it(x)) for x in (2.78, 2.3)] + [E.item_height(it(2.3, t=tall))]
    check(h[0] == 2.78 and abs(h[1] - 2.3) < 1e-9 and h[2] > 2.5 and
          abs(E.line_base(it(2.78)) - (2.78 - 0.87)) < 1e-9 and E.line_base(it(2.3)) > 1.65,
          f'"leading" 2.3 sets lines closer ({h[1]:.2f}), a tall formula keeps its room ({h[2]:.2f}), the first line '
          f'clear of what is above ({E.line_base(it(2.3)):.2f})')
    check(len(texts) == 6 and texts[5] == '的' and ch[4][1] > 0.5,
          'math after full-width punctuation: its own chunk, with the room the comma leaves')
    tight = [g for _, g in E.para_chunks('样本$x$的值 mean')]
    typed = [g for _, g in E.para_chunks('样本 $x$ 的值 mean')]
    E.limit_mixed()                                # as on a sheet mainly in Chinese
    head = [g for _, g in E.para_chunks('1 样本', bold_all=True)]
    E.set_hand({})
    E.set_style({})
    check(len(tight) == len(typed) and max(abs(a - b) for a, b in zip(tight, typed)) < 0.3 and head[1] > typed[2],
          f'a space typed between Chinese and Latin / math adds no room ({[round(g, 2) for g in typed]}), one after a '
          f'heading\'s number does ({head[1]:.2f})')
    comma = E.word_box('值，', 1.0, False, (0, 0, 0)).w - E.word_box('值', 1.0, False, (0, 0, 0)).w
    check(comma > E.glyph_box('，', 1.0, False, False, (0, 0, 0)).w + 0.05, 'room between a character and its comma')
    latin = E.Lib(lib)
    check(latin.pick('，').ch == ',' and latin.pick('。').src == 'Y',
          'full-width marks the writer has not written: their own half-width ones, a small circle for 。')
    geo, cols = layout(E, RS, ZH * 3, paper=[60, 120], orientation='portrait',
                       margins_mm={'left': 5, 'right': 5, 'top': 5, 'bottom': 5})
    lines = [it for col in cols for _, it in col if it.kind == 'line']
    starts = [line_chars(it)[:1] for it in lines]
    ends = [line_chars(it)[-1:] for it in lines]
    check(len(lines) > 8 and all(line_right(it) <= it.cw - E.SAFE + 1e-6 for it in lines),
          f'{len(lines)} lines of Chinese, each inside the column')
    check(not any(c in E.CJK_NO_START for c in starts) and not any(c in E.CJK_NO_END for c in ends),
          'no line starts with closing punctuation or ends with opening punctuation')
    want = ''.join(E.CHAR_MAP.get(c, c) for c in (ZH * 3).replace('$\\bar x$', 'x').replace('$', '')
                   if not c.isspace())        # (curly quotes are written as the writer's straight ones)
    got = ''.join(line_chars(it) for it in lines)
    check(got.replace('¯', '') == want, f'every character written once, in order ({len(got)} of {len(want)})')
    check(not E.WARN['missing'], f'nothing missing from the library ({"".join(E.WARN["missing"])})')
    b = E.parse_blocks('第一行的结尾\n第二行 and\nEnglish 接着')
    check(b == [('para', '第一行的结尾第二行 and English 接着')],
          'lines of a paragraph join without a space between two CJK characters')
    tex = os.path.join(tmp, 'zh.tex')
    open(tex, 'w', encoding='utf-8').write('\\documentclass{ctexart}\n\\begin{document}\n{\\heiti 方差}：$x$，样本\n'
                                           '均值。{\\itshape Var}: the variance.\n\\end{document}\n')
    md = os.path.join(tmp, 'zh_tex.md')
    run([os.path.join(SCRIPTS, 'tex_to_markup.py'), tex, '--out', md])
    got = [ln for ln in open(md, encoding='utf-8').read().split('\n') if ln.strip()]
    check(len(got) == 1 and got[0].replace('。 ', '。') == '方差：$x$，样本均值。Var: the variance.',
          f'tex_to_markup: ctex font switches dropped, a {{group}} stays in its paragraph, CJK lines join ({got})')
    _, rep = render(tmp, lib, 'zh', ZH, dpi=200, columns=1)
    E.set_library(E.Lib(lib), calibrated=False)
    d = os.path.join(tmp, 'zh')
    run([os.path.join(SCRIPTS, 'render_sheet.py'), '--content', os.path.join(d, 'content.md'), '--library', zl,
         '--config', os.path.join(d, 'config.json'), '--out', os.path.join(d, 'out'), '--no-pdf', '--dpi', '200'])
    out = run([os.path.join(SCRIPTS, 'qa.py'), 'check', '--report', os.path.join(d, 'out', 'report.json')])
    check('only in stand-in glyphs' in out and 'Chinese/Japanese' in out and '方' in out,
          'qa.py check lists the Chinese stand-ins to write by hand')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_dense_')
    os.makedirs(tmp, exist_ok=True)
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '1', '--chars', CHARS])
    import hwcs_engine as E
    E.set_library(E.Lib(lib), calibrated=False)
    import render_sheet as RS
    test_tables(tmp, lib, E)
    test_pen_mm(tmp, lib, E)
    test_boxes(tmp, lib, E, RS)
    test_rows(tmp, lib, E, RS)
    test_regions(tmp, lib, E, RS)
    test_chinese(tmp, lib, E, RS)
    print()
    if FAILS:
        print(f'{len(FAILS)} FAILED')
        sys.exit(1)
    print('ALL PASSED')


if __name__ == '__main__':
    main()
