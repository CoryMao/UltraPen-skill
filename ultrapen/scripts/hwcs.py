#!/usr/bin/env python3
"""One command per stage of the handwritten cheat sheet: each runs the scripts of that stage in order and
prints what to do next.  The work folder (default hwcs/) keeps the state in hwcs/hwcs.json.

  hwcs.py start  SHEET.tex|SHEET.pdf --paper A4|Letter [--library LIB.zip|LIB/] [--effort quick|standard|thorough]
                 [--figures original|hand]
                 convert the sheet, set the paper, compare the text with the original, plan the template;
                 --figures hand stops before the template to turn the pictures into hand-drawn .sketch figures
  hwcs.py plan   [--preview]            plan the template again (after editing hwcs/content.md)
  hwcs.py ingest FILLED.pdf [p2.jpg ...] [--fresh] [--add-again]
                 extract glyphs and habits from the filled template pages (every template of this work folder),
                 check the library (one review image), check coverage
  hwcs.py supplement [--chars "..."]    a short template with only what is missing (or these characters)
  hwcs.py render [--preview] [--final NAME]
                 render, then the automated check and a few spot crops; --final also zips the library.
                 The previous render moves to out/prev/; after an edit, out/qa/compare.png shows before | after
  hwcs.py elements [--page P] [--col C] [--kind K] [--find TEXT] [--json]
                 the element numbers of the last render: kind, page/column, position, text
  hwcs.py edit OP_JSON [OP_JSON ...]    apply edits (references/edits.md), e.g. '{"op": "color", "id": 12, "color": "red"}'
  hwcs.py edit --list | --undo | --drop N | --lock | --unlock
  hwcs.py edit --import CODE_OR_FILE    apply the changes exported by the graphical editor (HWCS1:... code)
  hwcs.py editor [--serve [--port 8765] [--open]]
                 the graphical editor: out/editor.html, one offline page to send to the user; --serve runs it
                 live on this computer (the page applies the changes and re-renders by itself)
  hwcs.py sketch FIGURE [--width 0.8]
                 a hand-drawn figure (references/figures.md): FIGURE.sketch is drawn alone at the sheet's size
                 (out/sketch/NAME.png and NAME_grid.png); a picture (png/jpg) gets a .sketch to start from:
                 traced in the writer's pen, its lettering left out to be written again
  hwcs.py status                        where things are

--work DIR (before the command name) uses another work folder.  The scripts called are listed in SKILL.md;
run them directly for anything these commands do not cover.
"""
import argparse, glob, json, os, shutil, subprocess, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable
PAPERS = {'a4': 'A4', 'letter': 'Letter', 'usletter': 'Letter', 'legal': 'Legal', 'a3': 'A3'}


def script(name):
    return os.path.join(HERE, name)


def run(args, quiet=False):
    """run a script of this skill, showing its output as it comes (quiet: only on failure); stop on failure"""
    t0 = time.time()
    p = subprocess.Popen([PY] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         env=dict(os.environ, PYTHONUNBUFFERED='1'))
    lines = []
    for line in p.stdout:
        lines.append(line)
        if not quiet:
            print('   ' + line.rstrip(), flush=True)
    p.wait()
    out = ''.join(lines)
    if p.returncode:
        if quiet:
            print(out.rstrip())
        raise SystemExit(f'stopped: {os.path.basename(args[0])} failed (exit {p.returncode})')
    return out, time.time() - t0


class State:
    def __init__(self, work):
        self.work = work
        self.path = os.path.join(work, 'hwcs.json')
        self.d = json.load(open(self.path, encoding='utf-8')) if os.path.exists(self.path) else {}

    def __getitem__(self, k):
        return self.d.get(k)

    def __setitem__(self, k, v):
        self.d[k] = v
        os.makedirs(self.work, exist_ok=True)
        json.dump(self.d, open(self.path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    def need(self, *keys):
        for k in keys:
            if not self.d.get(k):
                raise SystemExit(f'{self.work}: no {k} yet - run "hwcs.py start SHEET --paper A4|Letter" first')

    def W(self, *p):
        return os.path.join(self.work, *p)


def paper_name(p):
    k = p.strip().lower().replace(' ', '').replace('-', '')
    if k not in PAPERS:
        raise SystemExit(f'paper "{p}": use A4 or Letter (Legal and A3 also render; their templates are Letter / A4)')
    return PAPERS[k]


def open_library(src, work):
    """a library folder (with index.json) from a folder or a zip; zips are unpacked into the work folder"""
    if os.path.isdir(src):
        if not os.path.exists(os.path.join(src, 'index.json')):
            raise SystemExit(f'{src}: no index.json - not a glyph library')
        return os.path.abspath(src)
    if not zipfile.is_zipfile(src):
        raise SystemExit(f'{src}: neither a library folder nor a zip')
    dest = os.path.join(work, 'saved_library')
    if os.path.exists(dest):
        shutil.rmtree(dest)
    with zipfile.ZipFile(src) as z:
        for m in z.namelist():                   # no absolute paths or .. in a zip from elsewhere
            if m.startswith('/') or '..' in m.split('/'):
                raise SystemExit(f'{src}: unsafe path in the zip ({m})')
        z.extractall(dest)
    found = sorted(os.path.dirname(p) for p in glob.glob(os.path.join(dest, '**', 'index.json'), recursive=True))
    if not found:
        raise SystemExit(f'{src}: no index.json inside - not a glyph library')
    lib = os.path.join(work, 'lib')
    if os.path.exists(lib):
        raise SystemExit(f'{lib} exists already: remove it or pass that folder as --library')
    shutil.move(found[0], lib)
    shutil.rmtree(dest, ignore_errors=True)
    return os.path.abspath(lib)


def cmd_start(a, st):
    src = os.path.abspath(a.sheet)
    if not os.path.exists(src):
        raise SystemExit(f'{src}: not found')
    paper = paper_name(a.paper)
    os.makedirs(st.work, exist_ok=True)
    st['source'] = src
    st['paper'] = paper
    st['content'], st['config'], st['figures'] = st.W('content.md'), st.W('config.json'), st.W('figures')
    st['effort'] = a.effort
    st['layouts'] = []
    print(f'1. converting {os.path.basename(src)}')
    ext = os.path.splitext(src)[1].lower()
    conv = 'tex_to_markup.py' if ext == '.tex' else 'pdf_to_markup.py' if ext == '.pdf' else None
    if conv is None:
        raise SystemExit('the sheet must be a .tex (best) or .pdf file')
    args = [script(conv), src, '--out', st['content'], '--config-out', st['config'], '--figures-out', st['figures']]
    if conv == 'pdf_to_markup.py':
        args += ['--pages-out', st.W('pages')]
    out, dt = run(args)
    cfg = json.load(open(st['config'], encoding='utf-8'))
    if cfg.get('paper') and str(cfg['paper']).lower() != paper.lower():
        print(f'   the original is on {cfg["paper"]} paper; using {paper} as asked')
    cfg['paper'] = paper
    json.dump(cfg, open(st['config'], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'   paper: {paper}, {cfg.get("orientation", "landscape")}, {cfg.get("pages", 2)} page(s) x '
          f'{cfg.get("columns", 4)} columns ({dt:.0f}s)')
    ref = src
    if ext == '.tex':                # the PDF made from the .tex is an independent reference; the .tex itself
        import tex_to_markup as T    # only checks the converter against itself
        ref = T.compiled_pdf(src) or src
    print('2. comparing the text with the original' + (f' ({os.path.basename(ref)})' if ref != src else
                                                       ' (no PDF of it next to the .tex: compared with itself, '
                                                       'only leftovers are found)' if ext == '.tex' else ''))
    out, dt = run([script('qa.py'), 'text', '--content', st['content'], '--source', ref], quiet=True)
    open(st.W('text_diff.txt'), 'w', encoding='utf-8').write(out)
    lines = out.strip().splitlines()
    print(f'   {lines[-1] if lines else "no output"} - every difference and suspicious line listed in '
          f'{st.W("text_diff.txt")} must be explained (math, hyphenation, header) or fixed in content.md')
    figs = [m.split()[1] for m in open(st['content'], encoding='utf-8').read().splitlines()
            if m.startswith('[fig ') and len(m.split()) > 1]
    pics = [f for f in figs if not f.lower().endswith(('.sketch', '.sk'))]
    if figs:
        print(f'   figures: {len(pics)} picture(s) pasted as they are, {len(figs) - len(pics)} drawn by hand (.sketch)')
    if pics and getattr(a, 'figures', None) is None:
        print('   figures original or drawn by hand? Ask the user (step 0) before sending the template; if hand-drawn: '
              'start again with --figures hand, or turn each picture into a .sketch and run plan again '
              '(references/figures.md)')
    if a.library:
        st['library'] = open_library(a.library, st.work)
        print(f'   saved library: {st["library"]}')
    else:
        st['library'] = None
    checks = sum(1 for ln in open(st['content'], encoding='utf-8') if 'CHECK-MATH' in ln)
    if pics and getattr(a, 'figures', None) == 'hand':
        print(f'\nNEXT: draw the figures by hand before the template, so their labels are in it '
              f'(references/figures.md). For each of {", ".join(pics)}: hwcs.py sketch PICTURE (starts '
              f'a .sketch of the same name from it; best: describe the figure in sketch lines), write its labels, '
              f'and point its [fig ...] line in {st["content"]} at the .sketch; a figure too detailed to '
              f'redraw stays as it is. Then: hwcs.py plan' + (f'. Also re-type the {checks} paragraph(s) marked '
                                                              f'"%% CHECK-MATH" first' if checks else ''))
        return
    if checks:
        print(f'\nNEXT: re-type the formulas of the {checks} paragraph(s) marked "%% CHECK-MATH" in '
              f'{st["content"]} in LaTeX (page images in {st.W("pages")}), delete the markers, then: hwcs.py plan')
        return
    cmd_plan(a, st)


def cmd_plan(a, st):
    st.need('content', 'config')
    if any('CHECK-MATH' in ln for ln in open(st['content'], encoding='utf-8')):
        raise SystemExit(f'{st["content"]} still has "%% CHECK-MATH" paragraphs: re-type their formulas first')
    print('3. planning the handwriting template for this sheet')
    out_dir = st.W('template')
    args = [script('plan_template.py'), '--content', st['content'], '--config', st['config'],
            '--figures', st['figures'], '--out', out_dir, '--effort', st['effort'] or 'standard']
    if st['library']:
        args += ['--library', st['library']]
    if getattr(a, 'preview', False):
        args.append('--preview')
    out, dt = run(args)
    plan = json.load(open(os.path.join(out_dir, 'plan.json'), encoding='utf-8'))
    if plan.get('layout'):
        lays = [l for l in (st['layouts'] or []) if os.path.dirname(l) != os.path.abspath(out_dir)]
        st['layouts'] = lays + [os.path.abspath(plan['layout'])]
    if plan['fix_before_writing']:
        print('\nNEXT: fix the markup as listed under FIX BEFORE WRITING, then: hwcs.py plan')
    elif plan.get('template'):
        print(f'\nNEXT: send {plan["template"]} ({plan["pages"]} {plan.get("paper", "")} page(s), about '
              f'{max(1, round(plan["minutes"]))} min) with the writing instructions (SKILL.md step 3); '
              f'when the filled pages are back: hwcs.py ingest FILLED.pdf')
    else:
        print('\nNEXT: nothing to write - hwcs.py render')


def cmd_ingest(a, st):
    st.need('content', 'config')
    lib = st['library'] or os.path.abspath(st.W('lib'))
    fresh = not os.path.exists(os.path.join(lib, 'index.json'))
    print(f'4. extracting {len(a.files)} file(s) into {lib}' + (' (new library)' if fresh else ''))
    args = [script('extract_template.py')] + [os.path.abspath(f) for f in a.files] + ['--library', lib]
    for lay in st['layouts'] or []:
        args += ['--layout', lay]
    if fresh or a.fresh:
        args.append('--fresh')
    elif getattr(a, 'add_again', False):
        args.append('--add-again')
    run(args)
    st['library'] = lib
    coverage(st)


def coverage(st):
    print('5. coverage')
    miss_file = st.W('missing.txt')
    out, _ = run([script('qa.py'), 'coverage', '--content', st['content'], '--library', st['library'],
                  '--config', st['config'], '--figures', st['figures'], '--out', miss_file], quiet=True)
    missing = open(miss_file, encoding='utf-8').read().strip() if os.path.exists(miss_file) else ''
    if missing:
        print(f'   NO GLYPH for: {missing}')
        print('\nNEXT: hwcs.py supplement (a short template with only these, in their own hand); image generation '
              'only if the user asks for it (SKILL.md step 5)')
    else:
        print('   every character of the sheet is in the library')
        print('\nNEXT: look at the library check image if one was listed above and at the alignment review '
              '(lib/review/align*.png), then: hwcs.py render')
    return missing


def cmd_supplement(a, st):
    st.need('content', 'config', 'library')
    k = 1
    while os.path.exists(st.W(f'supplement{k}')):
        k += 1
    out_dir = st.W(f'supplement{k}')
    if getattr(a, 'confusable', False):
        import hwcs_review
        rep = last_report(st)
        used = set(''.join(i.get('text', '') for i in rep['items'])) if rep else None
        if not 0 <= a.threshold <= 1:
            raise SystemExit('Use a threshold between 0 and 1.')
        ranked = hwcs_review.rank_glyphs(st['library'], used, a.threshold)
        a.chars = ''.join(dict.fromkeys(''.join(p['pair'] for p in ranked['pairs'])))
        if not a.chars:
            print('No pairs above the similarity threshold.')
            return
        print('Review pairs:', ' '.join(p['pair'] for p in ranked['pairs']))
    if a.chars:
        os.makedirs(out_dir, exist_ok=True)
        out, _ = run([script('make_template.py'), '--chars', a.chars, '--copies', str(getattr(a,'copies',None) or
                      (4 if getattr(a,'confusable',False) else 2)), '--paper', (last_report(st) or {}).get('paper') or st['paper'] or 'A4',
                      '--out', os.path.join(out_dir, 'template.pdf'), '--id', f'{os.path.basename(st.work)}-sup{k}',
                      '--title', 'Supplement'])
        lay = os.path.join(out_dir, 'template_layout.json')
    else:
        out, _ = run([script('plan_template.py'), '--content', st['content'], '--config', st['config'],
                      '--figures', st['figures'], '--library', st['library'], '--out', out_dir,
                      '--effort', st['effort'] or 'standard'])
        plan = json.load(open(os.path.join(out_dir, 'plan.json'), encoding='utf-8'))
        lay = plan.get('layout')
        if not lay:
            shutil.rmtree(out_dir, ignore_errors=True)
            print('\nNEXT: nothing is missing - hwcs.py render')
            return
    st['layouts'] = (st['layouts'] or []) + [os.path.abspath(lay)]
    print(f'\nNEXT: send {os.path.join(out_dir, "template.pdf")}; when it is back: hwcs.py ingest FILLED.pdf')


def move_to_prev(out_dir):
    """keep the last render as out/prev/ (pages and report), for the before | after comparison"""
    rep = os.path.join(out_dir, 'report.json')
    if not os.path.exists(rep):
        return
    prev = os.path.join(out_dir, 'prev')
    shutil.rmtree(prev, ignore_errors=True)
    os.makedirs(prev)
    r = json.load(open(rep, encoding='utf-8'))
    pages = []
    for p in r.get('pages', []):
        if os.path.exists(p):
            dst = os.path.join(prev, os.path.basename(p))
            shutil.move(p, dst)
            pages.append(dst)
    r['pages'] = pages
    json.dump(r, open(os.path.join(prev, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    os.remove(rep)


def cmd_render(a, st):
    st.need('content', 'config', 'library')
    out_dir = st.W('out')
    print('6. rendering' + (' (200-dpi preview)' if a.preview else ''))
    move_to_prev(out_dir)
    args = [script('render_sheet.py'), '--content', st['content'], '--library', st['library'],
            '--config', st['config'], '--figures', st['figures'], '--out', out_dir,
            '--ids', st.W('ids.json'), '--edits', st.W('edits.json')]
    if a.preview:
        args.append('--preview')
    out, dt = run(args)
    print('7. checking the render')
    run([script('qa.py'), 'check', '--report', os.path.join(out_dir, 'report.json')])
    if st['compare']:
        import hwcs_compare
        p = hwcs_compare.compare(os.path.join(out_dir, 'prev', 'report.json'), os.path.join(out_dir, 'report.json'),
                                 st['compare'], os.path.join(out_dir, 'qa', 'compare.png'))
        if p:
            print(f'   before | after of the edited elements: {p}')
        st['compare'] = None
    if a.final:
        z = st.W(f'{a.final}_handwriting_library.zip')
        run([script('libtool.py'), 'zip', st['library'], z], quiet=True)
        print(f'library saved for next time: {z}')
    print(f'\nNEXT: view the spot crops listed above; fix PROBLEMs (SKILL.md step 7), then send '
          f'{os.path.join(out_dir, "sheet.pdf")} and the page PNGs' + ('' if a.final else
                                                                       ' (hwcs.py render --final NAME also zips the library)'))


# --------------------------------------------------------------------------- editing
def last_report(st):
    p = st.W('out', 'report.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def cmd_elements(a, st):
    st.need('content')
    rep = last_report(st)
    if not rep or 'elements' not in rep:
        raise SystemExit('no render with element numbers yet: hwcs.py render --preview')
    if os.path.getmtime(st['content']) > os.path.getmtime(st.W('out', 'report.json')):
        print('note: content.md changed since the last render - positions are from that render')
    kind = {'subsection': 'subsec', 'formula': 'display', 'figure': 'fig', 'heading': 'bhead',
            'paragraph': 'para'}.get(a.kind, a.kind)
    rows = []
    for e in rep['elements']:
        if kind and e['kind'] != kind:
            continue
        if a.find and a.find.lower() not in e['text'].lower():
            continue
        pl = [p for p in e['places'] if (a.page is None or p['page'] == a.page) and (a.col is None or p['col'] == a.col)]
        if (a.page is not None or a.col is not None) and not pl:
            continue
        rows.append(dict(e, places=pl or e['places']))
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    for e in rows:
        where = '; '.join(f"p{p['page']} c{p['col']} y{p['y_mm']:.0f}-{p['y_mm'] + p['h_mm']:.0f}mm"
                          for p in e['places']) or 'not drawn'
        print(f"#{e['id']:<4} {e['kind']:8} {where:24} {e['text'][:90]}")
    print(f'{len(rows)} element(s)' + (f' (of {len(rep["elements"])})' if len(rows) != len(rep['elements']) else ''))


def library_glyph_ids(lib):
    out = {}
    p = os.path.join(lib or '', 'index.json')
    if lib and os.path.exists(p):
        for g in json.load(open(p, encoding='utf-8'))['glyphs']:
            if g.get('on', True):
                out.setdefault(g['ch'], []).append(g.get('id', ''))
    return out


def edit_files(st):
    return [st['content'], st.W('edits.json'), st.W('ids.json')]


def describe(op):
    return json.dumps(op, ensure_ascii=False)


def cmd_edit(a, st):
    import hwcs_edit as HE
    import hwcs_engine as E
    st.need('content', 'config')
    epath, ipath = st.W('edits.json'), st.W('ids.json')
    doc = HE.load_edits(epath)
    files = edit_files(st)
    if a.undo:
        n = HE.undo(st.work, files)
        if n is None:
            raise SystemExit('nothing to undo')
        print(f'undone: restored content.md and edits.json from history/{n}')
        st['compare'] = st['compare_undo'] or None
        print('\nNEXT: hwcs.py render --preview')
        return
    if a.list:
        lx = HE.locked_xh(doc)
        print(f'size: {"locked at x-height %.4f mm" % lx if lx else "fitted to the pages"}')
        ids = HE.assign_ids(E.load_blocks(st['content']), ipath)
        orph = HE.orphans(doc, ids)
        for k, op in enumerate(doc['edits'], 1):
            print(f'{k:3}. {describe(op)}' + ('   <- ORPHANED: its element no longer exists' if op in orph else ''))
        if not doc['edits']:
            print('no edits')
        return
    rep = last_report(st)
    if a.lock or a.unlock or a.drop:
        HE.snapshot(st.work, files)
        if a.lock:
            if not rep:
                raise SystemExit('no render yet to take the size from')
            doc['xh_mm'], doc['lock'] = rep['xh_mm'], True
            print(f'size locked at x-height {rep["xh_mm"]:.4f} mm')
        elif a.unlock:
            doc.pop('xh_mm', None)
            doc['lock'] = False
            print('size unlocked: the next render fits the handwriting size to the pages again')
        else:
            if not 1 <= a.drop <= len(doc['edits']):
                raise SystemExit(f'--drop: there are {len(doc["edits"])} edits (hwcs.py edit --list)')
            print('dropped:', describe(doc['edits'].pop(a.drop - 1)))
        HE.save_json(epath, doc)
        print('\nNEXT: hwcs.py render --preview')
        return
    size_req, remove = None, []
    ops = []
    if a.import_:
        import editor as ED
        try:
            pay = ED.decode_code(a.import_)
        except (ValueError, OSError) as e:
            raise SystemExit(f'not an editor code or file: {e}')
        ops, remove, size_req = list(pay.get('ops') or []), list(pay.get('remove') or []), pay.get('size')
        import hashlib
        cur = hashlib.sha256(open(st['content'], encoding='utf-8').read().encode('utf-8')).hexdigest()[:16]
        if pay.get('base') and pay['base'] != cur:
            print('note: content.md changed after the editor page was made; element numbers are stable, applying')
        if not ops and not remove and not size_req:
            raise SystemExit('the code holds no changes')
    elif not a.ops:
        raise SystemExit('give one or more edits as JSON, or --list / --undo / --drop N / --lock / --unlock / --import')
    for x in a.ops:
        try:
            v = json.loads(x)
        except ValueError as e:
            raise SystemExit(f'not JSON: {x} ({e})')
        ops += v if isinstance(v, list) else [v]
    lib_ids = library_glyph_ids(st['library'])
    text = open(st['content'], encoding='utf-8').read()
    blocks = E.parse_blocks(text)
    ids = HE.assign_ids(blocks, ipath)

    def facts():
        pairs = [(b, i) for b, i in zip(blocks, ids) if i is not None]
        return {i: b[0] for b, i in pairs}, {i: HE.block_words(b) for b, i in pairs}

    kinds, words = facts()
    # a quick look at every op before anything is written; ops after a content op are checked again below, against
    # the sheet as that op leaves it (it can delete an element or bring a new word)
    first = True
    for op in ops:
        err = HE.check_op(op, kinds, lib_ids or None, words) if first else HE.check_op(op, kinds)
        if err and (first or 'there is no element' not in err):
            raise SystemExit(f'not applied (nothing changed): {err}\n  {describe(op)}')
        first = first and op.get('op') not in HE.CONTENT
    n = HE.snapshot(st.work, files)
    touched = []
    try:
        for op in remove:
            if op in doc['edits']:
                doc['edits'].remove(op)
                touched += targets_of(op, blocks, ids) if op.get('op') in HE.PRESENTATION else []
                print('removed:', describe(op))
            else:
                print('already gone:', describe(op))
        for op in ops:
            err = HE.check_op(op, kinds, lib_ids or None, words)
            if err:
                raise ValueError(f'{err}\n  {describe(op)}')
            if op['op'] in HE.CONTENT:
                new_text, want = HE.apply_content(text, ids, op)
                nblocks = E.parse_blocks(new_text)
                if want is not None:
                    reg = HE.load_registry(ipath)
                    nxt = max([int(reg.get('next', 1))] + [i + 1 for i in ids if i is not None])
                    fresh = []
                    for k, w in enumerate(want):
                        if w == 'new':
                            want[k] = nxt
                            fresh.append(nxt)
                            nxt += 1
                    nids, it = [], iter(want)
                    for b in nblocks:
                        nids.append(next(it) if HE.block_sig(b) else None)
                    HE.write_registry(ipath, nblocks, nids)
                else:
                    nids = HE.assign_ids(nblocks, ipath)
                    fresh = sorted(set(i for i in nids if i is not None) - set(kinds))
                open(st['content'], 'w', encoding='utf-8').write(new_text)
                text, blocks, ids = new_text, nblocks, nids
                kinds, words = facts()
                touched += fresh if op['op'] == 'insert' else [op['id']]
                print('content:', describe(op) + (f'  -> new element(s) #{", #".join(map(str, fresh))}' if fresh else ''))
            else:
                HE.add_presentation(doc, op)
                touched += targets_of(op, blocks, ids)
                print('edit:', describe(op))
        if size_req == 'unlock':
            doc.pop('xh_mm', None)
            doc['lock'] = False
            print('size unlocked: the next render fits the handwriting size to the pages again')
        elif size_req == 'lock' and rep:
            doc['xh_mm'], doc['lock'] = rep['xh_mm'], True
            print(f'size locked at x-height {rep["xh_mm"]:.4f} mm')
        elif HE.locked_xh(doc) is None and doc.get('lock', True) is not False:
            if rep:
                doc['xh_mm'], doc['lock'] = rep['xh_mm'], True
                print(f'size locked at the last render\'s x-height {rep["xh_mm"]:.4f} mm, so the rest of the sheet '
                      f'keeps its size (hwcs.py edit --unlock fits it again)')
        HE.save_json(epath, doc)
    except (ValueError, KeyError) as e:
        HE.undo(st.work, files)
        raise SystemExit(f'not applied (nothing changed): {e}')
    seen = []
    for i in touched:
        if i not in seen:
            seen.append(i)
    st['compare'] = seen[:4]
    st['compare_undo'] = seen[:4]
    print(f'saved (undo: hwcs.py edit --undo, snapshot history/{n})')
    print('\nNEXT: hwcs.py render --preview, then send out/qa/compare.png and say what was changed, with the numbers')


def cmd_editor(a, st):
    st.need('content', 'config', 'library')
    import editor as ED
    if not os.path.exists(st.W('out', 'report.json')):
        raise SystemExit('no render yet: hwcs.py render --preview first')
    if a.serve:
        ED.serve(st.work, a.port, a.open)
        return
    out = st.W('out', 'editor.html')
    html = ED.build_html(st.work)
    open(out, 'w', encoding='utf-8').write(html)
    print(f'wrote {out} ({len(html) / 1e6:.1f} MB): one page, works offline in any browser')
    print(f'\nNEXT: send {out} to the user. They point at elements, choose changes and copy a code (HWCS1:...) '
          f'or download a file; apply it with: hwcs.py edit --import "CODE" (or the file), then render --preview. '
          f'On the user\'s own computer, hwcs.py editor --serve applies and re-renders live.')


def cmd_sketch(a, st):
    st.need('content', 'config')
    import render_sheet as RS
    import hwcs_engine as E
    import hwcs_sketch as SK
    figdir = st['figures'] or st.W('figures')
    os.makedirs(figdir, exist_ok=True)
    name = os.path.basename(a.figure)
    if os.path.isfile(a.figure) and not os.path.exists(os.path.join(figdir, name)):
        shutil.copy(a.figure, os.path.join(figdir, name))          # a picture from elsewhere joins the figures
    lib = st['library']
    cfg, blocks = RS.setup(st['config'], lib, [figdir], st['content'], lib=None if lib else E.Lib(None))
    if not name.lower().endswith(SK.SKETCH_EXT):
        if SK.find_file(name) is None:
            raise SystemExit(f'{name}: not found in {", ".join(E.FIG_DIRS)}')
        sk_name = name.rsplit('.', 1)[0] + '.sketch'
        sk_path = os.path.join(figdir, sk_name)
        if os.path.exists(sk_path):
            print(f'{sk_path} exists already: drawing it (delete it to start again from the picture)')
        else:
            text, nw, nl = SK.starter(name)
            open(sk_path, 'w', encoding='utf-8').write(text)
            print(f'wrote {sk_path}: the picture traced without its lettering; {nw} labels found to write again'
                  + (f', {nl} single letter-sized marks to check' if nl else ''))
        name = sk_name
    frac = a.width
    for b in blocks:
        if b[0] == 'fig' and b[1] == name and a.width is None:
            frac = b[2]
    frac = 0.8 if frac is None else frac
    geo = RS.Geometry(cfg)
    rep = st.W('out', 'report.json')
    xh = json.load(open(rep, encoding='utf-8'))['xh_mm'] if os.path.exists(rep) else \
        sum(cfg['xh_range_mm']) / 2
    colw = geo.cols(xh)[0]
    out_dir = st.W('out', 'sketch')
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name.rsplit('.', 1)[0] + '.png')
    probs = SK.preview(('fig', name, frac, {'crop': None, 'trim': True}), xh, colw, out)
    print(f'wrote {out} and {out.rsplit(".", 1)[0]}_grid.png (x-height {xh:.2f} mm, {frac:g} of a {geo.cols(xh)[2]:.0f} '
          f'mm column' + ('' if lib else '; no library yet: placeholder glyphs') + ')')
    for p in probs:
        print('  PROBLEM ' + p)
    used = any(b[0] == 'fig' and b[1] == name for b in blocks)
    print(f'\nNEXT: view both images and compare with the original figure: every curve, arrow and label there, '
          f'labels clear of the lines (move them with the grid). Edit {os.path.join(figdir, name)} and run this '
          f'again until it reads right' + ('' if used else f'; then put [fig {name} {frac:g}] in content.md') + '.')


def targets_of(op, blocks, ids):
    """element ids whose look an op changes, for the before | after comparison (at most a few for global ops)"""
    if op.get('id') is not None:
        return [op['id']]
    pairs = [(b, i) for b, i in zip(blocks, ids) if i is not None]
    if op['op'] == 'color':
        import hwcs_engine as E
        k = E.KIND_ALIAS.get(op['kind'], op['kind'])
        return [i for b, i in pairs if b[0] == k][:2]
    if op['op'] == 'variant':
        import hwcs_edit as HE
        return [i for b, i in pairs if op['char'] in HE.block_sig(b)[1]][:2]
    return [i for b, i in pairs if b[0] == 'para'][:2]


def cmd_proof(a, st):
    import hwcs_press
    hwcs_press.proof(st, a)


def cmd_status(a, st):
    if not st.d:
        print(f'{st.work}: nothing yet - hwcs.py start SHEET --paper A4|Letter')
        return
    for k in ('source', 'paper', 'content', 'config', 'library', 'layouts'):
        print(f'{k:8}: {st[k]}')
    rep = st.W('out', 'report.json')
    if os.path.exists(rep):
        r = json.load(open(rep, encoding='utf-8'))
        print(f'render  : {r["columns_used"]}/{r["columns_target"]} columns, x-height {r["xh_mm"]:.2f} mm, {r["dpi"]} dpi')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work', default='hwcs', help='work folder (default hwcs)')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('start')
    p.add_argument('sheet')
    p.add_argument('--paper', required=True, help='A4 or Letter - ask the user first')
    p.add_argument('--library', help='saved handwriting library (zip or folder)')
    p.add_argument('--effort', default='standard', choices=('quick', 'standard', 'thorough'))
    p.add_argument('--figures', choices=('original', 'hand'),
                   help="the user's answer: figures pasted as they are, or drawn by hand in their pen")
    p.add_argument('--preview', action='store_true', help='also write template/preview*.png (dry-run layout)')
    p = sp.add_parser('plan')
    p.add_argument('--preview', action='store_true')
    p = sp.add_parser('ingest')
    p.add_argument('files', nargs='+')
    p.add_argument('--fresh', action='store_true', help='start the library anew')
    p.add_argument('--add-again', action='store_true', help='pages read before add extra variants '
                   '(default: they replace that page\'s earlier glyphs)')
    p = sp.add_parser('supplement')
    choice = p.add_mutually_exclusive_group()
    choice.add_argument('--chars', help='boxes for exactly these characters (default: whatever the sheet still lacks)')
    choice.add_argument('--confusable', action='store_true', help='practice similar-looking pairs from the last render')
    p.add_argument('--copies', choices=range(1, 6), type=int)
    p.add_argument('--threshold', type=float, default=.90)
    p = sp.add_parser('render')
    p.add_argument('--preview', action='store_true', help='fast 200-dpi draft')
    p.add_argument('--final', metavar='NAME', help='also zip the library as NAME_handwriting_library.zip')
    p = sp.add_parser('elements')
    p.add_argument('--page', type=int)
    p.add_argument('--col', type=int)
    p.add_argument('--kind', help='section, subsec, bhead, para, bullet, num, display, fig')
    p.add_argument('--find', help='only elements whose text contains this')
    p.add_argument('--json', action='store_true')
    p = sp.add_parser('edit')
    p.add_argument('ops', nargs='*', help='edits as JSON objects (or one JSON list)')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--list', action='store_true', help='the edits so far')
    g.add_argument('--undo', action='store_true', help='restore content.md and edits.json from before the last change')
    g.add_argument('--drop', type=int, metavar='N', help='remove edit N of --list')
    g.add_argument('--lock', action='store_true', help="lock the handwriting size at the last render's")
    g.add_argument('--unlock', action='store_true', help='fit the handwriting size to the pages again')
    g.add_argument('--import', dest='import_', metavar='CODE_OR_FILE',
                   help='apply the changes exported by the graphical editor')
    p = sp.add_parser('editor')
    p.add_argument('--serve', action='store_true', help='live mode on this computer (a local server)')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--open', action='store_true', help='open it in the default browser')
    p = sp.add_parser('sketch')
    p.add_argument('figure', help='NAME.sketch to draw, or a picture to start one from')
    p.add_argument('--width', type=float, help='share of the column width (default: as in content.md, else 0.8)')
    p = sp.add_parser('proof', help='export a separate print proof and measure edge clearance')
    p.add_argument('--dpi', choices=(300,600), type=int, default=300)
    p.add_argument('--mono', action='store_true')
    p.add_argument('--contrast', type=float, default=1.)
    p.add_argument('--stroke', type=float, default=0., help='extra stroke width in mm')
    p.add_argument('--safe', type=float, default=8.)
    p.add_argument('--flip', choices=('short','long'))
    sp.add_parser('status')
    a = ap.parse_args()
    st = State(os.path.abspath(a.work))
    t0 = time.time()
    {'start': cmd_start, 'plan': cmd_plan, 'ingest': cmd_ingest, 'supplement': cmd_supplement,
     'render': cmd_render, 'status': cmd_status, 'proof': cmd_proof, 'elements': cmd_elements, 'edit': cmd_edit,
     'editor': cmd_editor, 'sketch': cmd_sketch}[a.cmd](a, st)
    if a.cmd not in ('status', 'elements', 'edit', 'editor', 'sketch'):
        print(f'({time.time() - t0:.0f}s)')


if __name__ == '__main__':
    main()
