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
import argparse, base64, hashlib, io, json, os, secrets, subprocess, sys, threading, time, zlib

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
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(path).convert('RGB')
    if dpi > MAX_DPI:
        f = MAX_DPI / dpi
        im = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
    bio = io.BytesIO()
    im.save(bio, 'JPEG', quality=84, optimize=True)
    return 'data:image/jpeg;base64,' + b64(bio.getvalue()), im.width, im.height


def glyph_thumbs(lib, chars, height=40):
    """{ch: [{id, src}]}: small pictures of the enabled variants of these characters"""
    import numpy as np
    from PIL import Image
    import hwcs_engine as E
    out = {}
    p = os.path.join(lib or '', 'index.json')
    if not lib or not os.path.exists(p):
        return out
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
    """the words of an element as edits name them (reroll 'word'), in order, without repeats"""
    import re
    import hwcs_engine as E
    k = b[0]
    text = {'num': lambda: b[2], 'display': lambda: ''}.get(k, lambda: b[1] if len(b) > 1 and isinstance(b[1], str)
                                                         else '')()
    if k == 'fig':
        return []
    out = []
    for kind, content, _, _ in E.parse_inline(text):
        parts = [content] if kind == 'math' else [p for p in re.split(r' +', content) if p]
        for p in parts:
            w = E.norm_word(p)
            if w and w not in out:
                out.append(w)
    return out


def sheet_data(work, live=False, token=None):
    """everything the page needs, from the work folder's last render"""
    import hwcs_edit as HE
    import hwcs_engine as E
    import render_sheet as RS
    rp = os.path.join(work, 'out', 'report.json')
    if not os.path.exists(rp):
        raise SystemExit('no render yet: hwcs.py render --preview first')
    rep = json.load(open(rp, encoding='utf-8'))
    if 'elements' not in rep:
        raise SystemExit('the last render has no element numbers (older render_sheet.py): render again')
    content = open(rep['content'], encoding='utf-8').read()
    edits = HE.load_edits(os.path.join(work, 'edits.json'))
    sh = RS.Sheet(rep['config'], rep['library'], rep.get('figures', []), rep['content'],
                  calibrated=not rep.get('uncalibrated', False), ids_path=rep.get('ids'), edits_path=rep.get('edits'))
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
    for p in rep['pages']:
        src, w, h = page_jpeg(p, rep['dpi'])
        pages.append({'src': src, 'w': w, 'h': h})
    chars = set()
    for it in rep['items']:
        chars.update(it.get('text', ''))
    chars.discard(' ')
    cfg = sh.cfg
    hdr = (cfg.get('header') or {}).get('text') or os.path.basename(os.path.dirname(rep['content']))
    return {
        'v': 1, 'title': hdr, 'made': time.strftime('%Y-%m-%d %H:%M'), 'page_mm': rep.get('page_mm') or
        [sh.geo.W, sh.geo.H], 'pages': pages, 'elements': elements,
        'edits': edits.get('edits', []), 'locked': HE.locked_xh(edits), 'xh_mm': rep['xh_mm'],
        'columns_used': rep['columns_used'], 'columns_target': rep['columns_target'],
        'hand': {k: E.HAND[k] for k, *_ in HAND_KEYS}, 'hand_keys': HAND_KEYS,
        'glyphs': glyph_thumbs(rep['library'], chars), 'base': hashlib.sha256(content.encode('utf-8')).hexdigest()[:16],
        'colors': {'black': '#000000', 'darkblue': '#13286b', 'blue': '#1f4fd1', 'teal': '#11807a',
                   'green': '#1d8a3a', 'purple': '#493878', 'violet': '#6a2fb0', 'magenta': '#b0208f',
                   'red': '#d01c1c', 'darkred': '#8b0000', 'orange': '#e06c00', 'brown': '#7a4a1c',
                   'gray': '#555555'},
        'live': bool(live), 'token': token or '', 'orphans': rep.get('orphans') or [],
    }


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
def serve(work, port=8765, open_browser=False):
    """a local server: the page, plus POST /api/apply and /api/undo, which run hwcs.py edit and render --preview.
    Listens on 127.0.0.1 only; every POST must carry the page's token."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    token = secrets.token_urlsafe(16)
    lock = threading.Lock()
    cache = {}
    hwcs = [sys.executable, os.path.join(HERE, 'hwcs.py'), '--work', work]

    def page():
        rp = os.path.join(work, 'out', 'report.json')
        key = (os.path.getmtime(rp) if os.path.exists(rp) else 0,
               os.path.getmtime(os.path.join(work, 'edits.json')) if os.path.exists(os.path.join(work, 'edits.json'))
               else 0)
        if cache.get('key') != key:
            cache['html'] = build_html(work, live=True, token=token).encode('utf-8')
            cache['key'] = key
        return cache['html']

    def run(args):
        r = subprocess.run(hwcs + args, capture_output=True, text=True)
        return r.returncode == 0, (r.stdout + r.stderr)[-6000:]

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', ctype + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split('?')[0] in ('/', '/index.html'):
                try:
                    self.send(200, page(), 'text/html')
                except SystemExit as e:
                    self.send(500, str(e).encode('utf-8'), 'text/plain')
            elif self.path == '/api/ping':
                self.send(200, b'{"live": true}')
            else:
                self.send(404, b'{}')

        def do_POST(self):
            if self.headers.get('X-HWCS-Token') != token or self.headers.get('Host', '').split(':')[0] not in (
                    '127.0.0.1', 'localhost'):
                self.send(403, b'{"ok": false, "log": "forbidden"}')
                return
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n).decode('utf-8') if n else '{}'
            with lock:
                if self.path == '/api/apply':
                    ok, log = run(['edit', '--import', body])
                elif self.path == '/api/undo':
                    ok, log = run(['edit', '--undo'])
                else:
                    self.send(404, b'{}')
                    return
                if ok:
                    ok2, log2 = run(['render', '--preview'])
                    ok, log = ok2, log + '\n' + log2
            self.send(200, json.dumps({'ok': ok, 'log': log}, ensure_ascii=False).encode('utf-8'))

    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    url = f'http://127.0.0.1:{port}/'
    print(f'editor (live): {url}  - open it in a browser on this computer; Ctrl+C stops it', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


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
