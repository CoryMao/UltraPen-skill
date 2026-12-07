#!/usr/bin/env python3
"""Fill glyph gaps with IMAGE GENERATION in the user's own handwriting style.

  1) imagegen.py prepare --library LIB (--chars "ψξ" | --missing missing.txt | --min-variants 2) --out GEN
       -> GEN/style_reference.png  (a sample written with the user's own glyphs = the style to copy)
          GEN/requests.json + GEN/prompts.md  (one request per character: prompt + output path)
  2a) PREFERRED - the agent's built-in image tool (e.g. Codex image_gen, any harness with image generation):
       for each request: give it style_reference.png as the reference image, the prompt verbatim,
       and save the result as the request's "out" PNG.
  2b) or via API:  imagegen.py run GEN --provider openai|gemini [--model ...]   (OPENAI_API_KEY / GEMINI_API_KEY)
  3) imagegen.py ingest GEN --library LIB      -> segments each image into copies, scales them to the
       writer's metrics, adds them as source "G" (weight 0.7) and writes GEN/review.png to check.
Generated glyphs are a stop-gap: real handwriting (template) always wins; review every one.
"""
import argparse, base64, json, os, sys, time, unicodedata
import numpy as np
import cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS
import hwcs_lib as HL
from extract_template import normalize

SAMPLE_LINES = ['The quick brown fox jumps over the lazy dog.',
                'PACK MY BOX WITH FIVE DOZEN LIQUOR JUGS!',
                '0123456789  (a+b)=c,  x<y,  f(x)/2',
                'αβγδεθλμπσω  ΣΔ  ≤ ≥ ≠ ≈ → ⇒ ∈ ∀ ∃ ∞ ∂ ∇ ∫ ±']

PROMPT = ('The reference image shows one person\'s handwriting. Write the single character "{ch}" ({name}) '
          '{n} times in one horizontal row, in exactly this person\'s handwriting style: same pen, stroke '
          'thickness, slant and natural, slightly messy variation between the copies. {extra}Pure white '
          'background, solid black ink only. Leave wide empty gaps between the copies. Each copy about one '
          'quarter of the image height. No guide lines, grid, boxes, labels, captions or any other marks.')


def char_name(ch):
    try:
        return unicodedata.name(ch).lower()
    except ValueError:
        return f'U+{ord(ch):04X}'


def natural_reference(libdir, out_png, k_text=4, k_math=2, W=1600):
    """the writer's REAL lines (saved by calibrate.py) - the best style reference an image model can get"""
    import glob
    d = os.path.join(libdir, 'natural')
    files = sorted(glob.glob(os.path.join(d, 'text_*.png')))[:k_text] + sorted(glob.glob(os.path.join(d, 'math_*.png')))[:k_math]
    ims = [Image.open(f).convert('L') for f in files]
    ims = [im for im in ims if im.size[0] > 40 and im.size[1] > 10]
    if not ims:
        return False
    s = min(1.0, (W - 60) / max(im.size[0] for im in ims))
    ims = [im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))), Image.LANCZOS) for im in ims]
    H = sum(im.size[1] + 24 for im in ims) + 24
    sheet = Image.new('L', (W, H), 255)
    y = 24
    for im in ims:
        sheet.paste(im, (30, y))
        y += im.size[1] + 24
    sheet.convert('RGB').save(out_png)
    return True


def style_reference(libdir, out_png):
    if natural_reference(libdir, out_png):
        return 'real lines from the natural-writing pages'
    import hwcs_engine as E
    lib = E.Lib(libdir, auto_synth=False, skip_src=('Y',))     # only the user's real handwriting
    E.set_library(lib)
    E.set_style({})
    E.RNG = np.random.default_rng(7)
    XH = 34
    lines = []
    for s in SAMPLE_LINES:
        s2 = ''.join(c for c in s if c == ' ' or lib.has(c) or lib.resolve(c))
        if len(s2.strip()) > 5:
            lines.append(s2)
    H = int(XH * 3.0 * (2 * len(lines) + 1))
    W = 1600
    cv = E.Canvas(W, H, XH)
    y = XH * 2.6
    for s in lines:
        chunks = E.para_chunks(s)
        for ln in E.break_lines(chunks, (W - 60) / XH):
            for xx, b in ln.items:
                cv.draw_box(b, 30 + xx * XH, y)
            y += XH * 2.9
    Image.fromarray(cv.compose()[:int(min(H, y - 1.2 * XH))]).save(out_png)
    return 'composited from the template glyphs (the sentence/formula pages give a better reference)'


def cmd_prepare(a):
    os.makedirs(a.out, exist_ok=True)
    chars = list(a.chars or '')
    if a.missing:
        chars += list(open(a.missing, encoding='utf-8').read().strip())
    if a.min_variants:
        idx = HL.load_index(a.library)
        cnt = {}
        for g in idx['glyphs']:
            if g.get('on', True) and g['src'] in ('T', 'F', 'N', 'A', 'S', 'M', 'Ms', 'O'):
                cnt[g['ch']] = cnt.get(g['ch'], 0) + 1
        chars += [c for c in CS.ALL_CHARS if cnt.get(c, 0) < a.min_variants]
    chars = [c for c in dict.fromkeys(chars) if not c.isspace()]
    if not chars:
        sys.exit('nothing to generate')
    ref = os.path.join(a.out, 'style_reference.png')
    print('style reference:', style_reference(a.library, ref))
    reqs = []
    for ch in chars:
        extra = 'It is a mathematical symbol. ' if unicodedata.category(ch).startswith('S') else ''
        if ch in CS.GREEK_LOWER or ch in CS.GREEK_UPPER:
            extra = 'It is a Greek letter as written in math notes. '
        reqs.append({'char': ch, 'name': char_name(ch), 'variants': a.variants,
                     'out': os.path.join(a.out, f'U+{ord(ch):04X}.png'),
                     'prompt': PROMPT.format(ch=ch, name=char_name(ch), n=a.variants, extra=extra)})
    json.dump({'reference': ref, 'requests': reqs}, open(os.path.join(a.out, 'requests.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, 'prompts.md'), 'w', encoding='utf-8') as f:
        f.write(f'Reference image: {ref}\n\n')
        for r in reqs:
            f.write(f"### {r['char']}  ->  save as {r['out']}\n{r['prompt']}\n\n")
    print(f'{len(reqs)} requests -> {a.out}/requests.json (reference: {ref})')
    print('characters:', ''.join(r['char'] for r in reqs))


# ------------------------------------------------------------------ API runners (fallback path)
def _post(url, headers, data=None, json_body=None, files=None, timeout=300):
    try:
        import requests
        r = requests.post(url, headers=headers, data=data, json=json_body, files=files, timeout=timeout)
        if r.status_code >= 400:
            raise RuntimeError(f'HTTP {r.status_code}: {r.text[:800]}')
        return r.json()
    except ImportError:
        import urllib.request
        if files:
            raise RuntimeError('pip install requests (needed for multipart uploads)')
        req = urllib.request.Request(url, data=json.dumps(json_body).encode(), headers={**headers, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())


def _find_b64_image(obj):
    """search a JSON response for base64 image bytes (works across API versions)"""
    if isinstance(obj, dict):
        for k in ('b64_json', 'data'):
            v = obj.get(k)
            if isinstance(v, str) and len(v) > 200 and (obj.get('type') in (None, 'image') or k == 'b64_json'):
                if 'mime_type' in obj or 'mimeType' in obj or k == 'b64_json' or obj.get('type') == 'image':
                    return v
        for k in ('inline_data', 'inlineData'):
            if isinstance(obj.get(k), dict) and 'data' in obj[k]:
                return obj[k]['data']
        for v in obj.values():
            r = _find_b64_image(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_b64_image(v)
            if r:
                return r
    return None


def run_openai(req, ref, model, size, quality):
    key = os.environ.get('OPENAI_API_KEY')
    if not key:
        raise RuntimeError('OPENAI_API_KEY not set')
    files = [('image[]', ('style_reference.png', open(ref, 'rb'), 'image/png'))]
    data = {'model': model, 'prompt': req['prompt'], 'size': size, 'n': '1'}
    if quality:
        data['quality'] = quality
    resp = _post('https://api.openai.com/v1/images/edits', {'Authorization': f'Bearer {key}'}, data=data, files=files)
    b64 = _find_b64_image(resp)
    if not b64:
        raise RuntimeError(f'no image in response: {str(resp)[:400]}')
    return base64.b64decode(b64)


def run_gemini(req, ref, model, aspect):
    key = os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
    if not key:
        raise RuntimeError('GEMINI_API_KEY not set')
    img = base64.b64encode(open(ref, 'rb').read()).decode()
    hdr = {'x-goog-api-key': key, 'Content-Type': 'application/json'}
    try:      # Interactions API
        body = {'model': model, 'input': [{'type': 'text', 'text': req['prompt']},
                                          {'type': 'image', 'mime_type': 'image/png', 'data': img}],
                'response_format': {'type': 'image', 'mime_type': 'image/png', 'aspect_ratio': aspect}}
        resp = _post('https://generativelanguage.googleapis.com/v1beta/interactions', hdr, json_body=body)
    except RuntimeError as e:   # older generateContent API
        if 'HTTP 404' not in str(e) and 'HTTP 400' not in str(e):
            raise
        body = {'contents': [{'parts': [{'text': req['prompt']}, {'inline_data': {'mime_type': 'image/png', 'data': img}}]}],
                'generationConfig': {'responseModalities': ['TEXT', 'IMAGE'], 'imageConfig': {'aspectRatio': aspect}}}
        resp = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', hdr, json_body=body)
    b64 = _find_b64_image(resp)
    if not b64:
        raise RuntimeError(f'no image in response: {str(resp)[:400]}')
    return base64.b64decode(b64)


def cmd_run(a):
    spec = json.load(open(os.path.join(a.dir, 'requests.json'), encoding='utf-8'))
    ref = spec['reference']
    for req in spec['requests']:
        if os.path.exists(req['out']) and not a.overwrite:
            continue
        if a.dry_run:
            print('would request', req['char'], '->', req['out'])
            continue
        for attempt in range(3):
            try:
                if a.provider == 'openai':
                    raw = run_openai(req, ref, a.model or 'gpt-image-2', a.size, a.quality)
                else:
                    raw = run_gemini(req, ref, a.model or 'gemini-3.1-flash-image', a.aspect)
                open(req['out'], 'wb').write(raw)
                print('ok', req['char'], '->', req['out'])
                break
            except Exception as e:
                print(f"!! {req['char']}: {e}")
                if 'not set' in str(e) or 'HTTP 401' in str(e) or 'HTTP 403' in str(e):
                    sys.exit('fix credentials/model (check the provider docs for the current image model name)')
                time.sleep(3 * (attempt + 1))


# ------------------------------------------------------------------ ingest
def split_copies(mask, k):
    """split a row of k handwritten copies at the k-1 widest empty column gaps"""
    cols = mask.any(0)
    xs = np.where(cols)[0]
    if len(xs) == 0:
        return []
    x0, x1 = xs.min(), xs.max() + 1
    gaps = []
    run = None
    for x in range(x0, x1):
        if not cols[x]:
            run = x if run is None else run
        elif run is not None:
            gaps.append((x - run, run, x))
            run = None
    gaps = sorted(gaps, reverse=True)[:max(0, k - 1)]
    cuts = sorted([(g[1] + g[2]) // 2 for g in gaps])
    bounds = [x0] + cuts + [x1]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


def cmd_ingest(a):
    spec = json.load(open(os.path.join(a.dir, 'requests.json'), encoding='utf-8'))
    stats = HL.char_stats(a.library)
    xh_real = None
    W = HL.LibraryWriter(a.library)
    added, chars = 0, []
    for req in spec['requests']:
        if not os.path.exists(req['out']):
            print('not generated yet:', req['char'], req['out'])
            continue
        n = normalize(np.asarray(Image.open(req['out']).convert('L')))
        hard = (n < 0.55).astype(np.uint8)
        cnt, lab, st, _ = cv2.connectedComponentsWithStats(hard, 8)
        big = max([st[i][4] for i in range(1, cnt)] or [0])
        keep = np.zeros_like(hard)
        for i in range(1, cnt):
            if st[i][4] >= max(12, 0.004 * big):
                keep[lab == i] = 1
        for (x0, x1) in split_copies(keep.astype(bool), req.get('variants', 3)):
            sub = keep[:, x0:x1]
            ys = np.where(sub.any(1))[0]
            if len(ys) == 0:
                continue
            y0, y1 = ys.min(), ys.max() + 1
            m = cv2.dilate(sub[y0:y1], np.ones((5, 5), np.uint8))
            alpha = np.clip((0.96 - n[y0:y1, x0:x1]) / 0.84, 0, 1) * m
            ch = req['char']
            bottom_u, top_u = (stats[ch][0], stats[ch][1]) if ch in stats else CS.default_box(ch)
            ppu = (y1 - y0) / max(top_u - bottom_u, 0.15)
            base = (y1 - y0) + bottom_u * ppu
            if W.add(ch, alpha, base, ppu, 'G', note=f"image-generated {os.path.basename(req['out'])}"):
                added += 1
        chars.append(req['char'])
    W.save()
    if not chars:
        sys.exit('no generated images found - generate them first (see requests.json)')
    sheets = HL.contact_sheet(a.library, os.path.join(a.dir, 'review.png'), chars=set(chars))
    print(f'added {added} generated variants for {"".join(chars)}; REVIEW: {", ".join(sheets)}')
    print('disable bad ones with: libtool.py disable LIB <id> ...')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('prepare'); p.add_argument('--library', required=True); p.add_argument('--out', required=True)
    p.add_argument('--chars'); p.add_argument('--missing', help='file with the characters to generate')
    p.add_argument('--min-variants', type=int, default=0, help='also generate template chars with fewer real variants')
    p.add_argument('--variants', type=int, default=3)
    p = sp.add_parser('run'); p.add_argument('dir'); p.add_argument('--provider', choices=['openai', 'gemini'], required=True)
    p.add_argument('--model'); p.add_argument('--size', default='1536x1024'); p.add_argument('--quality', default='medium')
    p.add_argument('--aspect', default='3:2'); p.add_argument('--overwrite', action='store_true')
    p.add_argument('--dry-run', action='store_true')
    p = sp.add_parser('ingest'); p.add_argument('dir'); p.add_argument('--library', required=True)
    a = ap.parse_args()
    {'prepare': cmd_prepare, 'run': cmd_run, 'ingest': cmd_ingest}[a.cmd](a)


if __name__ == '__main__':
    main()
