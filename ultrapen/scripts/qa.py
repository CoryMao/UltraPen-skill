#!/usr/bin/env python3
"""Quality checks.

Once per library (and after glyphs were added):
  qa.py glyphs     --library L                                 the library check: variants that may read as
                                                               another character or are cut badly -> one image
Before rendering:
  qa.py coverage   --content C --library L                     glyphs the content needs but the library lacks,
                                                               unknown LaTeX commands, too-wide displays
  qa.py text       --content C --source orig.pdf|orig.tex      word-level diff of the transcription vs original
After every render:
  qa.py check      --report OUT/report.json [--spots 4]        warnings, overflow, lines touching, ink in the
                                                               gutters, library check status, and a few spot
                                                               crops to look at (the riskiest places: squeezed,
                                                               matrices, cases, stand-in glyphs, deep nesting;
                                                               then the busiest formulas)
Tools:
  qa.py collisions --report OUT/report.json                    lines touching / ink in the gutters only
  qa.py tiles      --report OUT/report.json [--out DIR]        crops of every column, for a full proofread
  qa.py math  --library L "\\frac{a}{b}" ...                   render expressions large (inspect a formula)
  qa.py line  --report OUT/report.json "needle"                render the layout line containing text large
"""
import argparse, json, os, re, sys, time
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_engine as E
import hwcs_lib as HL
import render_sheet as RS

Image.MAX_IMAGE_PIXELS = None


def sheet_from_report(rep):
    """the content, config, element numbers and edits of a render, ready to lay out again exactly as it was"""
    return RS.Sheet(rep['config'], rep['library'], rep.get('figures', []), rep['content'],
                    calibrated=not rep.get('uncalibrated', False), ids_path=rep.get('ids'), edits_path=rep.get('edits'))


def setup_from_report(rep):
    sh = sheet_from_report(rep)
    return sh.cfg, sh.blocks, sh.geo


def cmd_coverage(a):
    cfg, blocks = RS.setup(a.config, a.library, a.figures, a.content)
    lib = E.LIB
    lib.auto_synth = False
    geo = RS.Geometry(cfg)
    E.reset_warnings()
    colw, colh, _, _ = geo.cols(a.xh)
    E.build_items(blocks, colw - 0.3, cfg['seed'])
    miss = E.WARN['missing']
    import hwcs_synth
    synth_ok = ''.join(sorted(c for c in miss if hwcs_synth.G.get(c) is not None))
    no_fallback = ''.join(sorted(c for c in miss if hwcs_synth.G.get(c) is None))
    out = {'missing': ''.join(sorted(miss)), 'missing_counts': miss, 'synthetic_fallback_available': synth_ok,
           'no_fallback': no_fallback, 'unknown_cmd': E.WARN['unknown_cmd']}
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(''.join(sorted(miss)))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if not miss and not E.WARN['unknown_cmd']:
        print('coverage OK')


def words_from_pdf(path):
    """non-math text of the PDF in reading order (columns detected, spaces inferred from glyph gaps)"""
    import pdf_to_markup as P
    import tempfile
    doc, lines, figs, headers, body, ncols = P.extract(path, tempfile.mkdtemp(), None)
    out = []
    for l in lines:
        t = ''.join(s_['text'] if s_['kind'] != 'math' and not s_.get('script') else ' ' for s_ in l.get('spans', []))
        t = t.strip()
        if out and out[-1].endswith('-') and t[:1].islower():
            out[-1] = out[-1][:-1] + t
        else:
            out.append(t)
    return ' '.join(out)


def norm_words(s):
    s = s.replace('ﬀ', 'ff').replace('ﬁ', 'fi').replace('ﬂ', 'fl').replace('’', "'")
    return [w.lower() for w in re.findall(r"[A-Za-z]{2,}", s)]


def table_text(m):
    """the words of a table display line (its cells are text): spec, rules and separators dropped"""
    s = m.group(0)
    if '\\begin{tabular' not in s:
        return ' '
    s = re.sub(r'\\begin\{tabular\*?\}(\{[^{}]*\})?\{([^{}]|\{[^{}]*\})*\}', ' ', s)
    s = re.sub(r'\\end\{tabular\*?\}', ' ', s)
    s = re.sub(r'\\multicolumn\{[^}]*\}\{[^}]*\}', ' ', s)
    s = re.sub(r'\\(hline|toprule|midrule|bottomrule)\b(\[[^\]]*\])?|\\(cline|cmidrule)(\([^)]*\))?\{[^}]*\}', ' ', s)
    s = s.replace('\\\\', ' ').replace('\\&', ' ').replace('&', ' ')
    return s[2:].replace('{', ' ').replace('}', ' ')


def strip_markup(t):
    t = re.sub(r'^\|.*\|\s*$', lambda m: ' ' if re.fullmatch(r'[\s|:-]+', m.group(0)) else
               m.group(0).replace('|', ' '), t, flags=re.M)                     # Markdown table rows
    t = re.sub(r'^\$\$.*$', table_text, t, flags=re.M)     # display lines first: "$$" would pair with inline "$"
    t = re.sub(r'\$[^$\n]*\$', ' ', t)
    t = re.sub(r'^%%.*$', ' ', t, flags=re.M)
    t = re.sub(r'^\s*\[(colbreak|columnbreak|space [\d.]+|box(\s[^\]]*)?|/box|endbox|row(\s[^\]]*)?|/row|endrow|next)\]'
               r'\s*$', ' ', t, flags=re.M)                       # layout lines: no words of the sheet
    t = re.sub(r'\[fig [^\]]*\]', ' ', t)
    t = re.sub(r'\[\[[^|\]]*\|', ' ', t).replace(']]', ' ')
    t = t.replace('**', ' ').replace('`', ' ').replace('%% CHECK-MATH', ' ')
    t = re.sub(r'^(==|--|\*\*|\*) ', ' ', t, flags=re.M)
    return t


def cmd_text(a):
    import difflib
    mine = norm_words(strip_markup(open(a.content, encoding='utf-8').read()))
    if a.source.lower().endswith('.pdf'):
        orig = norm_words(words_from_pdf(a.source))
    else:
        import tex_to_markup as T
        md, _, _ = T.convert(a.source)
        orig = norm_words(strip_markup(md))
    sm = difflib.SequenceMatcher(None, orig, mine, autojunk=False)
    n = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        o, m = ' '.join(orig[i1:i2]), ' '.join(mine[j1:j2])
        # ignore hyphenation splits like "infinite space" vs "infinitespace"
        if o.replace(' ', '') == m.replace(' ', ''):
            continue
        n += 1
        ctx = ' '.join(orig[max(0, i1 - 3):i1])
        print(f'{tag:8} ...{ctx} | ORIGINAL: {o!r}  MARKUP: {m!r}')
    sus = suspicious_lines(a.content)
    for k, ln, why in sus:
        print(f'suspect  line {k}: {ln[:70]!r} - {why}')
    print(f'{n} differences ({len(orig)} words in original, {len(mine)} in markup)'
          + (f', {len(sus)} suspicious line(s)' if sus else ''))


def suspicious_lines(content):
    """markup lines that look like conversion leftovers (the word comparison skips numbers and commands):
    a paragraph that is only a number ("\\fontsize{8}{9.1}" -> "9.1"), LaTeX commands in plain text"""
    out = []
    for k, ln in enumerate(open(content, encoding='utf-8'), 1):
        s = ln.strip()
        if not s or s.startswith(('%%', '$$', '[fig', '[space', '[colbreak')):
            continue
        if re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)\s*(\\\\)?', s):
            out.append((k, s, 'only a number (left over from a dropped LaTeX command?)'))
            continue
        text = re.sub(r'`[^`]*`', ' ', re.sub(r'\$[^$]*\$', ' ', s))
        cmd = re.search(r'(?<!\\)\\[a-zA-Z]{2,}', text)
        if cmd:
            out.append((k, s, f'LaTeX command {cmd.group(0)} outside math'))
    return out


def placed_items(rep):
    """(position record, layout item) for everything render_sheet drew: the layout is redone with the report's
    settings and matched with the positions the renderer recorded (report['items'])"""
    if not rep.get('items'):
        raise SystemExit('report.json has no item positions (rendered by an older render_sheet.py): render again')
    sh = sheet_from_report(rep)
    cfg, geo = sh.cfg, sh.geo
    cols, _ = sh.layout(rep['xh_mm'])
    flat = [it for col in cols for (y, it) in col if it.kind != 'gap']
    recs = rep['items']
    if len(flat) != len(recs) or any(r['kind'] != it.kind for r, it in zip(recs, flat)):
        raise SystemExit('the content, library or config changed since this render: render again, then check')
    return cfg, geo, list(zip(recs, flat))


def find_collisions(rep, dpi=200):
    """lines whose ink touches the ink of the lines above them, and ink beyond the column edges.  Every line is
    drawn alone on a small canvas, where and as tilted as render_sheet drew it."""
    cfg, geo, pairs = placed_items(rep)
    xh = rep['xh_mm']
    E.set_pen_scale(xh)                   # "pen_mm": the pen the sheet was drawn with
    PXMM = dpi / 25.4
    XH = xh * PXMM
    margin = int(2.5 * XH) + 4
    H = int(round(geo.H * PXMM))
    W = int(round(geo.W * PXMM))
    strips, issues = {}, []
    edge = max(2, int(0.35 * PXMM))
    for k, (rec, it) in enumerate(pairs):
        if it.kind not in ('line', 'display'):
            continue
        x0, Y0 = rec['x_mm'] * PXMM, rec['y_mm'] * PXMM
        sx, sy = int(x0) - margin, int(Y0) - margin
        w, h = int(it.cw * XH) + 2 * margin, int(E.item_height(it) * XH) + 2 * margin
        cv = E.Canvas(w, h, XH)
        RS.draw_item(cv, it, x0 - sx, Y0 - sy, XH, it.cw, tilt=rec.get('tilt'), drift=rec.get('drift'))
        ink = np.zeros((h, w), bool)
        for L in cv.layers.values():
            ink |= L > 60
        key = (rec['page'], rec['col'])
        if key not in strips:                             # page-wide: boxes and [row] cells sit anywhere in it
            strips[key] = [np.zeros((H + 2 * margin, W + 2 * margin), bool), None]
        strip, above = strips[key]
        y0 = sy + margin                                  # the strip starts `margin` above and left of the page
        xs = sx + margin
        a0, a1 = max(0, xs), min(strip.shape[1], xs + w)
        ov = int((strip[y0:y0 + h, a0:a1] & ink[:, a0 - xs:a1 - xs]).sum())
        if ov > 25:
            issues.append({'kind': 'lines touch', 'item': k, 'page': rec['page'], 'col': rec['col'],
                           'px': ov, 'text': rec.get('text', ''), 'above': above})
        strip[y0:y0 + h, a0:a1] |= ink[:, a0 - xs:a1 - xs]
        strips[key][1] = rec.get('text', '')
        right = int(x0 + it.cw * XH) - sx + edge          # the edges of its own room (column, box or cell)
        left = int(x0) - sx - edge
        if ink[:, right:].sum() > 20:
            issues.append({'kind': 'ink past the right column edge', 'item': k, 'page': rec['page'],
                           'col': rec['col'], 'text': rec.get('text', '')})
        if ink[:, :max(0, left)].sum() > 20:
            issues.append({'kind': 'ink past the left column edge', 'item': k, 'page': rec['page'],
                           'col': rec['col'], 'text': rec.get('text', '')})
    return issues


def cmd_collisions(a):
    rep = json.load(open(a.report, encoding='utf-8'))
    issues = find_collisions(rep)
    for i in issues:
        extra = f"  [{i['above']}] / [{i['text']}]" if i['kind'] == 'lines touch' else f"  [{i['text']}]"
        print(f"page {i['page']} col {i['col']}: {i['kind']}" + (f" ({i['px']}px)" if 'px' in i else '') + extra)
    print(f'{len(issues)} collision/overflow issues')


RISKS = ('squeezed', 'matrix', 'table', 'cases', 'stand-ins', 'generated glyphs', 'nesting')


def risks(r):
    """(score, reasons) of a line or formula record: where generated handwriting tends to break (DiffMath, appendix
    C.2: rare symbols, dense layouts, deep nesting; image models fail on matrices).  A character the writer never
    wrote (only generated or synthetic glyphs: a stand-in) counts more than a generated variant drawn next to the
    writer's own ones.  Older reports: no risks."""
    marks, depth = r.get('marks', []), r.get('depth', 0)
    si, gen = r.get('standin', ''), r.get('gen', '')
    score, why = 0.0, []
    if 'squeezed' in marks:
        score += 3
        why.append(('squeezed', 'squeezed to fit'))
    for m in ('matrix', 'table', 'cases'):
        if m in marks:
            score += 2
            why.append((m, m))
    if si:
        score += 2 + 0.25 * min(len(si), 4)
        why.append(('stand-ins', 'stand-in glyphs ' + si))
    elif gen:
        score += 0.5 + 0.1 * min(len(gen), 5)
        why.append(('generated glyphs', 'generated/synthetic variants ' + gen))
    if depth >= 2:
        score += depth - 1
        why.append(('nesting', f'nested {depth} deep'))
    return score, why


def spot_crops(rep, issues, n, out_dir, max_w=1000):
    """crops of the rendered pages to look at: places with issues first, then the riskiest places (one of each kind
    of risk first: squeezed, matrix, cases, generated or synthetic glyphs, deep nesting), then the busiest"""
    recs = rep['items']
    dpi = rep['dpi']
    PX = dpi / 25.4
    chosen, why = [], {}
    for i in issues:
        if i['item'] not in chosen and len(chosen) < max(1, n // 2):
            chosen.append(i['item'])
            why[i['item']] = i['kind']
    cand = [k for k, r in enumerate(recs) if r['kind'] in ('display', 'line')]
    rk = {k: risks(recs[k]) for k in cand}
    order = sorted(cand, key=lambda k: (-rk[k][0], recs[k]['kind'] != 'display', -recs[k].get('parts', 0)))

    def free(k, spread_out):
        same = [j for j in chosen if recs[j]['page'] == recs[k]['page'] and recs[j]['col'] == recs[k]['col']]
        return k not in chosen and not (spread_out and same) and \
            not any(abs(recs[j]['y_mm'] - recs[k]['y_mm']) < 16 for j in same)

    def take(k):
        chosen.append(k)
        busiest = 'busiest formula' if recs[k]['kind'] == 'display' else 'busiest line'
        why[k] = ', '.join(w for _, w in rk[k][1]) or busiest
    for spread_out in (True, False):              # first one spot per column, then any place not too close
        covered = {c for j in chosen if j in rk for c, _ in rk[j][1]}
        for risk in RISKS:                         # one place for each kind of risk the sheet has
            if len(chosen) >= n or risk in covered:
                continue
            k = next((k for k in order if risk in [c for c, _ in rk[k][1]] and free(k, spread_out)), None)
            if k is not None:
                take(k)
                covered.update(c for c, _ in rk[k][1])
        for k in order:
            if len(chosen) >= n:
                break
            if free(k, spread_out):
                take(k)
    os.makedirs(out_dir, exist_ok=True)
    for old in os.listdir(out_dir):
        if old.startswith('spot') and old.endswith('.png'):
            os.remove(os.path.join(out_dir, old))
    pages, out = {}, []
    for s_, k in enumerate(chosen):
        r = recs[k]
        if r['page'] not in pages:
            pages[r['page']] = Image.open(rep['pages'][r['page'] - 1])
        im = pages[r['page']]
        group = [r]                                   # the item and what follows it, about 14 mm of the column
        j = k + 1
        while j < len(recs) and recs[j]['page'] == r['page'] and recs[j]['col'] == r['col'] and \
                recs[j]['y_mm'] + recs[j]['h_mm'] - r['y_mm'] < 14 and len(group) < 5:
            group.append(recs[j])
            j += 1
        y0 = r['y_mm'] - 2.0
        if why[k] == 'lines touch' and k > 0:
            y0 = recs[k - 1]['y_mm'] - 0.5
        y1 = max(g['y_mm'] + g['h_mm'] for g in group) + 1.5
        box = (int((r['x_mm'] - 2.5) * PX), int(max(0, y0) * PX), int((r['x_mm'] + r['w_mm'] + 2.5) * PX), int(y1 * PX))
        crop = im.crop(box)
        if crop.width > max_w:
            crop = crop.resize((max_w, int(crop.height * max_w / crop.width)), Image.LANCZOS)
        p = os.path.join(out_dir, f'spot{s_ + 1}.png')
        crop.save(p)
        out.append({'file': p, 'why': why[k], 'page': r['page'], 'col': r['col'], 'text': r.get('text', '')[:80]})
    return out


def by_sdt(rep, ch, cache={}):
    """True if the library this render used draws the Han character ch with a glyph SDT wrote"""
    lib = rep['library']
    if lib not in cache:
        idx = HL.load_index(lib) if os.path.isdir(lib) else {'glyphs': []}
        cache[lib] = {g['ch'] for g in idx['glyphs'] if g.get('on', True) and HL.is_sdt(g)}
    return ch in cache[lib]


def library_status(rep):
    """the library check (qa.py glyphs) for the library this render used: (state, open findings)"""
    lib = rep['library']
    if not os.path.isdir(lib):
        return 'not checked here (zipped library)', []
    p = os.path.join(lib, 'review', 'check.json')
    if not os.path.exists(p):
        return 'NOT CHECKED YET', []
    idx = {g['id']: g for g in json.load(open(os.path.join(lib, 'index.json'), encoding='utf-8'))['glyphs']}
    chk = json.load(open(p, encoding='utf-8'))
    left = [f for f in chk['findings'] if f['id'] in idx and idx[f['id']].get('on', True) and not idx[f['id']].get('ok')]
    seen = set(chk.get('checked', []))
    if any(g.get('on', True) and g['src'] != 'Y' and not HL.is_sdt(g) and gid not in seen for gid, g in idx.items()):
        return 'glyphs added since the last check', left
    return 'checked', left


def cmd_check(a):
    """everything a render should be checked for, without reading every column"""
    t0 = time.time()
    rep = json.load(open(a.report, encoding='utf-8'))
    out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(a.report)), 'qa')
    w = rep.get('warnings', {})
    problems, notes = [], []
    if w.get('missing'):
        problems.append('missing glyphs (drawn blank): ' + ''.join(sorted(w['missing'])))
    if w.get('unknown_cmd'):
        problems.append('unknown LaTeX commands: ' + ', '.join(sorted(w['unknown_cmd'])))
    if w.get('sketch'):
        problems.append('hand-drawn figure (references/figures.md): ' + '; '.join(sorted(w['sketch'])))
    if w.get('synth_used'):
        notes.append('synthetic stand-in glyphs used (write them on a supplement template for your own): ' +
                     ''.join(sorted(w['synth_used'])))
    si = ''.join(sorted({ch for r in rep.get('items', []) for ch in r.get('standin', '')} - set(w.get('synth_used', ''))))
    sdt = ''.join(ch for ch in si if E.is_han(ch) and by_sdt(rep, ch))
    if sdt:
        notes.append(f'{len(sdt)} Chinese character(s) written by SDT in the writer\'s style (han_fill.py; its review '
                     f'sheet shows them under print): {sdt[:80]}{"..." if len(sdt) > 80 else ""}')
        si = ''.join(ch for ch in si if ch not in sdt)
    if si:
        han = ''.join(ch for ch in si if E.is_cjk(ch))
        notes.append(f'{len(si)} character(s) only in stand-in glyphs, not the writer\'s hand (libtool.py add-font '
                     f'--standin, image-generated): {si[:80]}{"..." if len(si) > 80 else ""}' +
                     (f' - {len(han)} of them Chinese/Japanese: write them by hand to replace the stand-ins' if han
                      else ''))
    if rep['columns_used'] > rep['columns_target']:
        problems.append(f"content overflows: {rep['columns_used']} columns for {rep['columns_target']}" +
                        (' (the handwriting size is locked by the edits: undo an edit, or hwcs.py edit --unlock to fit '
                         'the size again)' if rep.get('xh_locked') else ''))
    for op in rep.get('orphans') or []:
        problems.append('edit not applied, its element no longer exists: ' + json.dumps(op, ensure_ascii=False) +
                        ' (hwcs.py edit --list / --drop N)')
    pen_mm, lead = None, E.DEFAULT_STYLE['leading']
    try:
        cfg = json.load(open(rep['config'], encoding='utf-8'))
        lead = float(cfg.get('leading') or lead)
        pen_mm = float(cfg.get('pen_mm') or 0) or None
    except (OSError, TypeError, ValueError, KeyError):
        pass
    words = ''.join(r.get('text', '') for r in rep.get('items', []))
    if rep['xh_mm'] < 1.2 and lead > 2.5 and sum(map(E.is_han, words)) > 0.3 * len(words.replace(' ', '')):
        notes.append(f"dense Chinese page (characters about {1.8 * rep['xh_mm']:.1f} mm tall): \"leading\": 2.45 in "
                     f"config.json sets the lines closer and makes everything larger")
    if rep['xh_mm'] < 0.9:
        notes.append(f"small handwriting: x-height {rep['xh_mm']:.2f} mm (fine pens only; print a page to check)")
    if pen_mm and pen_mm > 0.33 * rep['xh_mm']:
        notes.append(f"pen_mm {pen_mm:g} is {pen_mm / rep['xh_mm']:.0%} of the x-height: small letters may fill in "
                     f"(e, a, 8); look at a spot crop, or lower pen_mm")
    if rep.get('uncalibrated') or 'defaults' in rep.get('habits', ''):
        notes.append('spacing and math layout use the defaults (no style.json): ' + rep.get('habits', ''))
    issues = rep['collisions'] if rep.get('collisions') is not None else find_collisions(rep)   # a 200-dpi render
    for i in issues:
        problems.append(f"page {i['page']} col {i['col']}: {i['kind']}: {i['text'][:60]}")
    state, left = library_status(rep)
    if state != 'checked':
        notes.append(f'library check: {state} - run qa.py glyphs --library {rep["library"]}')
    elif left:
        notes.append(f'library check: {len(left)} flagged variant(s) not decided yet (disable or ok them): ' +
                     ', '.join(f"{f['id']} {f['ch']}" for f in left[:12]))
    spots = spot_crops(rep, issues, a.spots, out_dir)
    res = {'report': os.path.abspath(a.report), 'xh_mm': rep['xh_mm'], 'columns': rep['columns_used'],
           'columns_target': rep['columns_target'], 'last_column_fill': rep['last_column_fill'],
           'problems': problems, 'notes': notes, 'library_check': state, 'spots': spots}
    os.makedirs(out_dir, exist_ok=True)
    json.dump(res, open(os.path.join(out_dir, 'check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"render check ({time.time() - t0:.0f}s): x-height {rep['xh_mm']:.2f} mm, {rep['columns_used']}/"
          f"{rep['columns_target']} columns, last column {rep['last_column_fill']:.0%} full")
    for p_ in problems:
        print('  PROBLEM:', p_)
    for n_ in notes:
        print('  note:', n_)
    if not problems:
        print('  no problems found automatically')
    print(f'  look at {len(spots)} spot(s):')
    for sp in spots:
        print(f"    {sp['file']}  ({sp['why']}, page {sp['page']} col {sp['col']}: {sp['text'][:50]})")
    return res


def cmd_tiles(a):
    rep = json.load(open(a.report, encoding='utf-8'))
    cfg = RS.load_cfg(rep['config'])
    geo = RS.Geometry(cfg)
    out = a.out or os.path.join(os.path.dirname(a.report), 'qa_tiles')
    os.makedirs(out, exist_ok=True)
    xh = rep['xh_mm']
    n = 0
    for pi, path in enumerate(rep['pages']):
        im = Image.open(path)
        dpi = rep['dpi']
        PX = dpi / 25.4
        a_ = np.asarray(im.convert('L'))
        for c, (cx, cy, colw_mm, colh_mm) in enumerate(geo.page_slots(pi, xh)):
            x0 = int(cx * PX) - int(1.5 * PX)
            x1 = int((cx + colw_mm) * PX) + int(1.5 * PX)
            col = a_[int(cy * PX):int((cy + colh_mm) * PX) + int(1.5 * PX), max(0, x0):x1]
            rows = np.where((col < 200).sum(1) > 0)[0] + int(cy * PX)
            if not len(rows):
                continue
            y = int((cy - 1) * PX)
            yend = rows.max() + 20
            th = int(colw_mm * PX * 0.9)          # roughly square tiles: readable when viewed
            k = 0
            while y < yend:
                im.crop((max(0, x0), y, x1, min(y + th, yend))).save(os.path.join(out, f'p{pi + 1}c{c + 1}_{k}.png'))
                k += 1
                n += 1
                y += th - int(4 * xh * PX)       # overlap ~4 lines
    print(f'{n} tiles in {out} - for a full proofread against the original (qa.py check covers the routine checks)')


def cmd_glyphs(a):
    """the library check: run once per library (and after adding glyphs), not per render"""
    HL.report_check(a.library, a.out)


def cmd_math(a):
    E.set_style({})
    E.set_library(E.Lib(a.library))
    XH = 60
    H = 260 * len(a.exprs)
    cv = E.Canvas(2400, H, XH)
    for i, s in enumerate(a.exprs):
        E.RNG = np.random.default_rng(i + 3)
        b = E.math_box(s, E.St(1.0, True, False, 0, (0, 0, 0)))
        cv.draw_box(b, 30, 150 + 260 * i)
    out = a.out or 'math_check.png'
    Image.fromarray(cv.compose()).save(out)
    print(out, '| warnings:', {k: v for k, v in E.WARN.items() if v})


def cmd_line(a):
    rep = json.load(open(a.report, encoding='utf-8'))
    sh = sheet_from_report(rep)
    geo = sh.geo
    cols, used = sh.layout(rep['xh_mm'])
    E.set_pen_scale(rep['xh_mm'])
    XH = 60
    colw, colh, _, _ = geo.cols(rep['xh_mm'])
    for col in cols:
        for (y, it) in col:
            if it.kind != 'line':
                continue
            txt = ' '.join(''.join(i2['v'].ch for i2 in b.items if i2['k'] == 'g') for _, b in it.line.items)
            if a.needle.replace(' ', '') in txt.replace(' ', ''):
                cv = E.Canvas(int((colw + 2) * XH), int(4 * XH), XH)
                for (xx, b) in it.line.items:
                    cv.draw_box(b, (it.line.indent + xx) * XH + 10, 2.6 * XH)
                out = a.out or 'line_check.png'
                Image.fromarray(cv.compose()).save(out)
                print(out, '|', txt)
                return
    print('not found:', a.needle)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('coverage'); p.add_argument('--content', required=True); p.add_argument('--library', required=True)
    p.add_argument('--config'); p.add_argument('--figures', action='append', default=[]); p.add_argument('--xh', type=float, default=1.2)
    p.add_argument('--out', help='write the missing characters to this file (for imagegen/add-synth)')
    p = sp.add_parser('text'); p.add_argument('--content', required=True); p.add_argument('--source', required=True)
    p = sp.add_parser('collisions'); p.add_argument('--report', required=True)
    p = sp.add_parser('check'); p.add_argument('--report', required=True); p.add_argument('--spots', type=int, default=4)
    p.add_argument('--out', help='folder for check.json and the spot crops (default: OUT/qa)')
    p = sp.add_parser('tiles'); p.add_argument('--report', required=True); p.add_argument('--out')
    p = sp.add_parser('glyphs'); p.add_argument('--library', required=True); p.add_argument('--out')
    p = sp.add_parser('math'); p.add_argument('--library', required=True); p.add_argument('exprs', nargs='+'); p.add_argument('--out')
    p = sp.add_parser('line'); p.add_argument('--report', required=True); p.add_argument('needle'); p.add_argument('--out')
    a = ap.parse_args()
    {'coverage': cmd_coverage, 'text': cmd_text, 'collisions': cmd_collisions, 'tiles': cmd_tiles,
     'glyphs': cmd_glyphs, 'check': cmd_check, 'math': cmd_math, 'line': cmd_line}[a.cmd](a)


if __name__ == '__main__':
    main()
