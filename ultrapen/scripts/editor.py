#!/usr/bin/env python3
"""The graphical editor: one self-contained HTML page (works offline, in any browser) to point at elements of a
rendered sheet, choose changes, and export them as a short code or a file for the agent to apply.

  editor.py build --work hwcs [--out hwcs/out/editor.html]   write the page (usually: hwcs.py editor)
  editor.py serve --work hwcs [--port 8765] [--open]          live mode on this computer: the page applies the
                                                              changes and re-renders by itself (hwcs.py editor --serve)

The page holds the page images (JPEG, at most 200 dpi), the element numbers and places from report.json, the
existing edits, the current writing habits and small pictures of the library variants of the characters the
sheet uses.  It never loads anything from the network.  A code looks like HWCS1:<base64url(deflate(JSON))>;
`hwcs.py edit --import CODE_OR_FILE` applies it.
"""
from pathlib import Path
import argparse, base64, hashlib, io, json, os, secrets, sys, threading, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TEMPLATE = os.path.join(HERE, '..', 'assets', 'editor_template.html')
MAX_DPI = 200
HAND_KEYS = [  # habit, min, max, step (the sliders of the editor)
    ('word_space', 0.2, 1.6, 0.02), ('letter_space', 0.0, 0.4, 0.01), ('slant', -0.3, 0.3, 0.01),
    ('line_tilt', 0.0, 0.02, 0.001), ('jit_rot', 0.0, 3.0, 0.1), ('jit_size', 0.0, 0.12, 0.005),
    ('word_dy', 0.0, 0.15, 0.005), ('script_scale', 0.5, 1.0, 0.01), ('rel_space', 0.1, 1.0, 0.02),
]


def b64(data):
    return base64.b64encode(data).decode('ascii')


def page_jpeg(path, dpi):
    """a page (a PNG file or an RGB array) as a JPEG data URL of at most MAX_DPI: (src, width, height)"""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(path).convert('RGB') if isinstance(path, str) else Image.fromarray(path)
    if dpi > MAX_DPI:
        f = MAX_DPI / dpi
        im = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
    bio = io.BytesIO()
    im.save(bio, 'JPEG', quality=84, optimize=True)
    return 'data:image/jpeg;base64,' + b64(bio.getvalue()), im.width, im.height


def glyph_thumbs(lib, chars, height=40, memo=None):
    """{ch: [{id, src}]}: small pictures of the enabled variants of these characters.  memo: a dict kept between
    calls (the live server): pictures already made for this library are not made again"""
    import numpy as np
    from PIL import Image
    import hwcs_engine as E
    out = {}
    p = os.path.join(lib or '', 'index.json')
    if not lib or not os.path.exists(p):
        return out
    if memo is not None:
        key = (os.path.abspath(lib), os.path.getmtime(p))
        if memo.get('key') != key:
            memo.clear()
            memo.update(key=key, idx=json.load(open(p, encoding='utf-8'))['glyphs'], ch={})
        todo = [c for c in chars if c not in memo['ch']]
        if todo:
            got = glyph_thumbs(lib, set(todo), height)
            for c in todo:
                memo['ch'][c] = got.get(c, [])
        return {c: memo['ch'][c] for c in chars if memo['ch'][c]}
    for g in json.load(open(p, encoding='utf-8'))['glyphs']:
        if not g.get('on', True) or g['ch'] not in chars:
            continue
        try:
            A = E.load_alpha_png(os.path.join(lib, g['file']))
        except OSError:
            continue
        a = (np.clip(A, 0, 1) * 255).astype(np.uint8)
        rgba = np.zeros(a.shape + (4,), np.uint8)
        rgba[..., 3] = a
        im = Image.fromarray(rgba, 'RGBA')
        f = height / max(1, im.height)
        im = im.resize((max(1, int(im.width * f)), height), Image.LANCZOS)
        bio = io.BytesIO()
        im.save(bio, 'PNG', optimize=True)
        out.setdefault(g['ch'], []).append({'id': g.get('id', ''), 'src': 'data:image/png;base64,' + b64(bio.getvalue()),
                                            'kind': g.get('src', '')})
    return out


def element_words(b):
    """the words of an element as edits name them (reroll 'word'), in order, without repeats (none for a formula:
    the page offers its lines)"""
    import hwcs_edit as HE
    return [] if b[0] == 'display' else HE.block_words(b)


def sheet_title(work, cfg):
    """the page's title: the sheet's header text, else the name of the sheet it was made from"""
    t = ((cfg.get('header') or {}).get('text') or '').strip()
    if t:
        return t
    try:
        src = json.load(open(os.path.join(work, 'hwcs.json'), encoding='utf-8')).get('source') or ''
    except (OSError, ValueError):
        src = ''
    name = os.path.splitext(os.path.basename(src.rstrip('/\\')))[0]
    if not name:
        w = os.path.abspath(work)
        name = os.path.basename(os.path.dirname(w)) if os.path.basename(w) == 'hwcs' else os.path.basename(w)
    return name or 'UltraPen'


def revision(work, rep, ids):
    """Bind drafts to the document, element registry, settings and library revision."""
    digest = hashlib.sha256(json.dumps(ids).encode())
    lib = Path(rep['library'])
    for path in [Path(rep['content']), Path(work)/'edits.json', Path(work)/'ids.json',
                 Path(rep['config']), lib/'index.json', lib/'style.json']:
        digest.update(str(path.resolve()).encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b'-')
    # Glyph image replacements can leave index.json unchanged.
    folder = lib/'glyphs'
    if folder.is_dir():
        for f in sorted(folder.glob('*.png')):
            st = f.stat()
            digest.update(repr((f.name, st.st_mtime_ns, st.st_size)).encode())
    return digest.hexdigest()


def restore_plan(work, n, files):
    """Validate every path before even taking the undo snapshot."""
    root = Path(os.path.abspath(work))
    real = root.resolve(strict=True)
    if root.is_symlink() or type(n) is not int or n < 1:
        raise ValueError('Invalid work folder or snapshot')

    def check(path, directory=False, required=False):
        path = Path(os.path.abspath(path))
        relative = path.relative_to(root)
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError('Linked restore path')
        path.resolve().relative_to(real)
        if required or path.exists():
            if directory:
                if not path.is_dir():
                    raise ValueError('Invalid directory')
            elif not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError('Expected a regular file')
        return path

    folder = check(root/'history'/str(n), directory=True, required=True)
    check(root/'hwcs.json', required=True)
    out = check(root/'out', directory=True)
    if out.exists():
        for entry in out.iterdir():
            check(entry, directory=entry.is_dir())
    plan = []
    for f in files:
        dst = check(f)
        check(dst.parent, directory=True, required=True)
        src = check(folder/dst.name)
        absent = check(folder/(dst.name + '.absent'))
        if src.exists() == absent.exists():
            raise ValueError('Incomplete or ambiguous snapshot')
        plan.append((src if src.exists() else None, dst))
    if len({dst.name for _, dst in plan}) != len(files):
        raise ValueError('Ambiguous destinations')
    return plan


def sheet_data(work, live=False, token=None, rep=None, sh=None, images=None, thumbs=None):
    """everything the page needs, from the work folder's last render (or, live: the report, Sheet and page images
    of the render just made, and the glyph pictures kept in thumbs)"""
    import hwcs_edit as HE
    import hwcs_engine as E
    import hwcs_habits as HB
    import render_sheet as RS
    if rep is None:
        rp = os.path.join(work, 'out', 'report.json')
        if not os.path.exists(rp):
            raise SystemExit('no render yet: hwcs.py render --preview first')
        rep = json.load(open(rp, encoding='utf-8'))
        if 'elements' not in rep:
            raise SystemExit('the last render has no element numbers (older render_sheet.py): render again')
    content = open(rep['content'], encoding='utf-8').read()
    edits = HE.load_edits(os.path.join(work, 'edits.json'))
    if sh is None:
        sh = RS.Sheet(rep['config'], rep['library'], rep.get('figures', []), rep['content'],
                      calibrated=not rep.get('uncalibrated', False), ids_path=rep.get('ids'),
                      edits_path=rep.get('edits'))
    spans = []
    E.parse_blocks(content, spans)
    lines = content.split('\n')
    info = {}
    for b, i, (a, z) in zip(sh.blocks, sh.ids, spans):
        if i is None:
            continue
        d = {'words': element_words(b)}
        sig = HE.block_sig(b)
        if b[0] == 'display':
            d['edit_text'] = '\n'.join(ln for ln in lines[a:z] if ln.startswith('$$'))
            d['lines'] = [src for _, src in b[1]]
        elif b[0] == 'fig':
            d['fig_width'] = sh.look.figw.get(i, b[2])
        else:
            d['edit_text'] = sig[1]
        info[i] = d
    elements = [dict(e, **info.get(e['id'], {})) for e in rep['elements']]
    pages = []
    if images is not None:                 # encode the pages side by side (PIL releases the GIL)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max(1, len(images))) as pool:
            enc = list(pool.map(lambda im: page_jpeg(im, rep['dpi']), images))
    else:
        enc = [page_jpeg(p, rep['dpi']) for p in rep['pages']]
    for src, w, h in enc:
        pages.append({'src': src, 'w': w, 'h': h})
    chars = set()
    for it in rep['items']:
        chars.update(it.get('text', ''))
    chars.discard(' ')
    cfg = sh.cfg
    ranks = None
    if cfg.get('review') and (Path(HERE) / 'hwcs_confusable.py').is_file():
        import hwcs_confusable
        groups, _ = sh.layout(rep['xh_mm'], final=False)
        chars.update(ch for group in groups for _, it in group for ch in RS.item_text(it))
        ranks = hwcs_confusable.rank_glyphs(rep['library'], chars)
    rev = revision(work, rep, sh.ids)
    return {
        'v': 1, 'title': sheet_title(work, cfg), 'made': time.strftime('%Y-%m-%d %H:%M'), 'rev': rev[:16],
        'dpi': rep['dpi'], 'page_mm': rep.get('page_mm') or
        [sh.geo.W, sh.geo.H], 'pages': pages, 'elements': elements,
        'edits': edits.get('edits', []), 'locked': HE.locked_xh(edits), 'xh_mm': rep['xh_mm'],
        'columns_used': rep['columns_used'], 'columns_target': rep['columns_target'],
        'hand': {k: E.HAND[k] for k, *_ in HAND_KEYS}, 'hand_keys': HAND_KEYS,
        'hand_info': {k: {'zh': HB.name(k, 'zh'), 'en': HB.name(k, 'en'), 'zh_desc': HB.explain(k, 'zh'),
                          'en_desc': HB.explain(k, 'en')} for k, *_ in HAND_KEYS},
        'glyphs': glyph_thumbs(rep['library'], chars, memo=thumbs), 'base': hashlib.sha256(content.encode('utf-8')).hexdigest()[:16],
        'colors': {'black': '#000000', 'darkblue': '#13286b', 'blue': '#1f4fd1', 'teal': '#11807a',
                   'green': '#1d8a3a', 'purple': '#493878', 'violet': '#6a2fb0', 'magenta': '#b0208f',
                   'red': '#d01c1c', 'darkred': '#8b0000', 'orange': '#e06c00', 'brown': '#7a4a1c',
                   'gray': '#555555'},
        'live': bool(live), 'token': token or '', 'orphans': rep.get('orphans') or [],
        'problems': live_problems(rep),
        'history': sorted([int(f.name) for f in os.scandir(os.path.join(work, 'history'))
                           if f.name.isdigit() and f.is_dir(follow_symlinks=False)], reverse=True)
                   if live and os.path.isdir(os.path.join(work, 'history')) else [],
        'legibility': cfg.get('legibility',False), 'integral_scale': E.HAND.get('integral_scale'),
        'review': rep.get('review') or {'safe_mm': cfg.get('safe_mm', 9)}, 'ranks': ranks, 'paper': cfg['paper'],
        'workspace': hashlib.sha256(os.path.realpath(work).encode()).hexdigest()[:16],
    }


def live_problems(rep):
    """what the render check would call a PROBLEM, in short (shown in the live page)"""
    out = []
    w = rep.get('warnings', {})
    if w.get('missing'):
        out.append('missing glyphs: ' + ''.join(sorted(w['missing'])))
    if rep['columns_used'] > rep['columns_target']:
        out.append(f"overflow: {rep['columns_used']} columns, {rep['columns_target']} fit" +
                   (' (size locked)' if rep.get('xh_locked') else ''))
    for i in rep.get('collisions') or []:
        out.append(f"page {i['page']} col {i['col']}: {i['kind']}: {i['text'][:50]}")
    return out


def build_html(work, live=False, token=None):
    data = sheet_data(work, live, token)
    tpl = open(TEMPLATE, encoding='utf-8').read()
    js = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return tpl.replace('/*__DATA__*/null', js, 1)


# --------------------------------------------------------------------------- codes
def encode_code(payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return 'HWCS1:' + base64.urlsafe_b64encode(c.compress(raw) + c.flush()).decode('ascii').rstrip('=')


def decode_code(text):
    """the payload {ops, remove, size, base} of a code, a JSON text or a file holding either"""
    t = text.strip()
    if os.path.exists(t):
        t = open(t, encoding='utf-8').read().strip()
    if t.startswith('HWCS'):
        kind, _, body = t.partition(':')
        body = ''.join(body.split())
        data = base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))
        if kind == 'HWCS1':
            data = zlib.decompress(data, -15)
        elif kind != 'HWCS0':
            raise ValueError(f'unknown code version {kind}')
        t = data.decode('utf-8')
    d = json.loads(t)
    if isinstance(d, list):
        d = {'ops': d}
    if not isinstance(d, dict):
        raise ValueError('not an edits code')
    d.setdefault('ops', [])
    return d


# --------------------------------------------------------------------------- live mode
def why(e):
    """an exception in one line, with where it happened (for the page's status and the console)"""
    import traceback
    if isinstance(e, SystemExit):
        return str(e)
    tb = traceback.extract_tb(e.__traceback__)
    at = f' ({os.path.basename(tb[-1].filename)}:{tb[-1].lineno})' if tb else ''
    return f'{type(e).__name__}: {e}{at}'


class Live:
    """the live editor's side on this computer: the sheet kept in memory (render_sheet.Session), so a change to one
    element draws only that element again.  Edits go through hwcs.py edit (same checks, undo history); the files
    in out/ (pages, sheet.pdf, report.json) are written after the answer, before the next change."""

    def __init__(self, work, token=None, log=print):
        import render_sheet as RS
        import hwcs
        self.work, self.token, self.log = work, token, log
        self.st = hwcs.State(work)
        self.ses = RS.Session()
        self.thumbs = {}
        self.lock = threading.Lock()
        self.writer = None
        self.sh = self.rep = self.data = None
        self.html = None
        self.changed = False               # an edit was applied: out/ holds previews now
        try:
            self.before_dpi = json.load(open(os.path.join(work, 'out', 'report.json'), encoding='utf-8')).get('dpi')
        except (OSError, ValueError):
            self.before_dpi = None

    def render(self):
        """render the work folder from memory (the caller holds the lock); returns seconds"""
        import hwcs
        t0 = time.time()
        if self.writer is not None:
            self.writer.join()
        st = self.st = hwcs.State(self.work)
        st.need('content', 'config', 'library')
        sh = self.ses.sheet(st['config'], st['library'], [st['figures']] if st['figures'] else [], st['content'],
                            ids_path=st.W('ids.json'), edits_path=st.W('edits.json'))
        later, images = [], []
        rep = self.ses.make(sh, st.W('out'), log=lambda m: None, images=images, defer=later)
        self.sh, self.rep = sh, rep
        self.data = sheet_data(self.work, True, self.token, rep=rep, sh=sh, images=images, thumbs=self.thumbs)
        self.html = None
        if st['compare']:
            st['compare'] = None              # the page shows the change; no before | after image here
        self.writer = threading.Thread(target=later[0], daemon=True)
        self.writer.start()
        return time.time() - t0

    def page(self):
        with self.lock:
            if self.data is None:
                self.render()
            if self.html is None:
                tpl = open(TEMPLATE, encoding='utf-8').read()
                self.html = tpl.replace('/*__DATA__*/null', json.dumps(self.data, ensure_ascii=False).replace(
                    '</', '<\\/'), 1).encode('utf-8')
            return self.html

    def edit(self, **kw):
        """hwcs.py edit in this process (kw: import_, undo); then render.  Returns (ok, log, data)"""
        import argparse as ap_
        import contextlib
        import hwcs
        a = ap_.Namespace(ops=[], list=False, undo=False, drop=None, lock=False, unlock=False, import_=None)
        for k, v in kw.items():
            setattr(a, k, v)
        buf = io.StringIO()
        with self.lock:
            if self.writer is not None:
                self.writer.join()
            try:
                with contextlib.redirect_stdout(buf):
                    hwcs.cmd_edit(a, hwcs.State(self.work))
            except SystemExit as e:
                return False, buf.getvalue() + str(e), None
            except Exception as e:             # a bug: the files are as cmd_edit left them, report it
                return False, buf.getvalue() + 'error: ' + why(e), None
            try:
                dt = self.render()
            except (SystemExit, Exception) as e:
                # the edit was saved but the sheet cannot be drawn with it: take it back, so the files, the page and
                # what is kept in memory all stay at the last sheet that worked
                msg = buf.getvalue() + 'error: the sheet could not be drawn with this change: ' + why(e)
                if not kw.get('undo'):
                    import hwcs_edit as HE
                    st = hwcs.State(self.work)
                    HE.undo(st.work, hwcs.edit_files(st))
                    msg += '\nnot applied (nothing changed): the change was taken back'
                    try:
                        self.render()
                    except (SystemExit, Exception) as e2:
                        msg += '\nand the sheet before it does not draw either: ' + why(e2)
                self.log(msg.strip().split('\n')[-1])
                return False, msg, None
            self.changed = True
            self.log(f'applied and re-rendered in {dt:.2f}s')
            return True, buf.getvalue(), self.data

    def restore(self, n):
        import hwcs
        import shutil
        import hwcs_edit as HE
        with self.lock:
            if type(n) is not int or n not in self.data['history']:
                raise ValueError('Unknown snapshot')
            if self.writer:
                self.writer.join()
            files = hwcs.edit_files(self.st)
            if files != hwcs.edit_files(hwcs.State(self.work)):
                raise ValueError('Project changed. Reload before restoring.')
            plan = restore_plan(self.work, n, files)
            HE.snapshot(self.work, files)
            try:
                for src, dst in plan:
                    if src is not None:
                        shutil.copy2(src, dst)
                    else:
                        dst.unlink(missing_ok=True)
                self.render()
                self.changed = True
                return self.data
            except (Exception, SystemExit):
                HE.undo(self.work, files)
                self.render()
                raise

    def preview(self, hand, bid=None, width=24.0, xh_px=28, text=None):
        """one element (bid, else a paragraph or, for math habits, a formula) written now and with the habits
        changed to hand: [(label, data URL)], drawn small and fast; nothing is kept"""
        import numpy as np
        from PIL import Image
        import hwcs_engine as E
        import hwcs_habits as HB
        import render_sheet as RS
        with self.lock:
            if self.sh is None:
                self.render()
            sh = self.sh
            pairs = [(b, i) for b, i in zip(sh.blocks, sh.ids) if i is not None and b[0] in ('para', 'bullet', 'num',
                                                                                              'display')]
            if not pairs:
                return []
            mathy = any(HB.HABITS.get(k, ('',))[0] in ('scripts', 'spacing', 'delims', 'fracs') for k in hand)
            pick = None
            if bid is not None:
                pick = next((p for p in pairs if p[1] == bid), None)
            if pick is None and mathy:
                pick = next((p for p in pairs if p[0][0] == 'display' or '$' in str(p[0][1:])), None)
            if pick is None:
                pick = next((p for p in pairs if p[0][0] == 'para' and len(str(p[0][1])) >= 80), pairs[0])
            b, i = pick
            if text is not None:
                if not isinstance(text, str) or len(text)>4096 or b[0]!='display' or bid!=i:
                    raise ValueError('Select a display equation (4096 characters max)')
                candidate = E.parse_blocks(text)
                if len(candidate)!=1 or candidate[0][0]!='display':
                    raise ValueError('Expected one display block')
                width = min(110, sh.geo.cols(self.rep['xh_mm'])[0])
            saved = dict(E.HAND)
            out = []
            try:
                for label, extra in (('now', {}), ('new', hand)):
                    E.HAND.update({k: (v if isinstance(E.DEFAULT_HAND[k], str) else float(v)) for k, v in extra.items()
                                   if k in E.DEFAULT_HAND})
                    block = candidate[0] if label == 'new' and text is not None else b
                    shapes = E.shape_blocks([block], sh.cfg['seed'], [i], sh.look)
                    items = [it for it in E.items_from_shapes(shapes, width) if it.kind != 'gap'][:4]
                    h = sum(E.item_height(it) for it in items) + 0.6
                    cv = E.Canvas(int((width + 1.0) * xh_px), int(h * xh_px), xh_px)
                    y = 0.3
                    for it in items:
                        if it.kind in ('line', 'rule'):
                            E.keyed(int(sh.cfg['render_seed']), it.bid, it.li)
                        RS.draw_item(cv, it, 0.5 * xh_px, y * xh_px, xh_px, width)
                        y += E.item_height(it)
                    bio = io.BytesIO()
                    Image.fromarray(np.ascontiguousarray(cv.compose())).save(bio, 'PNG', compress_level=1)
                    out.append({'label': label, 'src': 'data:image/png;base64,' + b64(bio.getvalue()), 'id': i})
                    E.HAND.clear()
                    E.HAND.update(saved)
            finally:
                E.HAND.clear()
                E.HAND.update(saved)
            return out


def serve(work, port=8765, open_browser=False, ready=None):
    """a local server: the page, plus POST /api/apply and /api/undo (hwcs.py edit, then a render from memory) and
    /api/preview (one element with changed habits).  Listens on 127.0.0.1 only; every POST must carry the page's
    token.  The answer of apply and undo holds the new page data: the page updates without reloading."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import render_sheet as RS
    token = secrets.token_urlsafe(16)
    live = Live(work, token)
    print('preparing the sheet (the first render keeps everything in memory)...', flush=True)
    with live.lock:
        dt = live.render()
    print(f'ready ({dt:.1f}s)', flush=True)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype='application/json'):
            try:
                self.send_response(code)
                self.send_header('Content-Type', ctype + '; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass                           # the browser closed the tab or gave up waiting: nothing to tell

        def do_GET(self):
            path = self.path.split('?')[0]
            if path in ('/', '/index.html'):
                try:
                    self.send(200, live.page(), 'text/html')
                except (SystemExit, Exception) as e:
                    self.send(500, ('the sheet could not be drawn: ' + why(e)).encode('utf-8'), 'text/plain')
            elif path == '/api/ping':
                self.send(200, b'{"live": true}')
            elif path == '/favicon.ico':
                try:
                    self.send_response(204)
                    self.end_headers()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
            else:
                self.send(404, b'{}')

        def do_POST(self):
            if self.headers.get('X-HWCS-Token') != token or self.headers.get('Host', '').split(':')[0] not in (
                    '127.0.0.1', 'localhost'):
                self.send(403, b'{"ok": false, "log": "forbidden"}')
                return
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n).decode('utf-8') if n else '{}'
            if self.path in ('/api/balance','/api/restore'):
                import hwcs_balance
                try:
                    if self.path == '/api/restore':
                        res = dict(ok=True, data=live.restore(json.loads(body)['n']))
                    else:
                        with live.lock:
                            res = dict(ok=True, ops=hwcs_balance.balance(live.sh, live.rep['xh_mm']))
                except (Exception, SystemExit) as exc:
                    res = dict(ok=False, log=str(exc))
                self.send(200, json.dumps(res).encode('utf-8'))
                return
            if self.path == '/api/apply':
                ok, log, data = live.edit(import_=body)
            elif self.path == '/api/undo':
                ok, log, data = live.edit(undo=True)
            elif self.path == '/api/preview':
                try:
                    q = json.loads(body)
                    res = {'ok': True, 'images': live.preview(dict(q.get('set') or {}), q.get('id'), text=q.get('text'))}
                except (ValueError, KeyError, TypeError) as e:
                    res = {'ok': False, 'log': str(e)}
                self.send(200, json.dumps(res).encode('utf-8'))
                return
            else:
                self.send(404, b'{}')
                return
            self.send(200, json.dumps({'ok': ok, 'log': log, 'data': data}, ensure_ascii=False).replace(
                '</', '<\\/').encode('utf-8'))

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
                return                         # a closed connection, not a problem
            super().handle_error(request, client_address)

    srv = Server(('127.0.0.1', port), H)
    if ready is not None:
        ready(srv, live)
    url = f'http://127.0.0.1:{srv.server_port}/'
    print(f'editor (live): {url}  - open it in a browser on this computer; Ctrl+C stops it', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    if (live.before_dpi or 0) > RS.CHECK_DPI:
        print(f'note: out/ held a {live.before_dpi}-dpi render; the live editor writes {RS.CHECK_DPI}-dpi previews '
              f'there. When you are done, run hwcs.py render for the final pages.', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    srv.server_close()
    if live.writer is not None:
        live.writer.join()
    if live.changed:
        print(f'\nout/ now holds a {RS.CHECK_DPI}-dpi preview of the edited sheet: run hwcs.py render for the final '
              f'pages and sheet.pdf.', flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('build')
    p.add_argument('--work', default='hwcs')
    p.add_argument('--out')
    p = sp.add_parser('serve')
    p.add_argument('--work', default='hwcs')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--open', action='store_true')
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    if a.cmd == 'build':
        out = a.out or os.path.join(work, 'out', 'editor.html')
        html = build_html(work)
        open(out, 'w', encoding='utf-8').write(html)
        print(f'wrote {out} ({len(html) / 1e6:.1f} MB)')
    else:
        serve(work, a.port, a.open)


if __name__ == '__main__':
    main()
