"""Glyph-library I/O shared by the extraction / import / review tools.

Library = folder with index.json + glyphs/*.png (8-bit grayscale, 255 = full ink).
index.json: {"version":1, "name":..., "glyphs":[{"id","ch","file","base","ppu","src","w","on","note"[, "mw"]}]}
  base: baseline row in the PNG (px from top), ppu: pixels per x-height, w: pick weight, mw: math-mode weight,
  src: T template | F free-form sample | G image-generated | Y synthetic | O font file | A/S/M/Ms legacy photos
"""
import io, json, os
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
import hwcs_charset as CS

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_WEIGHT = {'T': 1.0, 'F': 1.0, 'N': 1.0, 'O': 0.8, 'G': 0.7, 'Y': 0.35}   # N = cut from natural writing


def crop_ink(A, base, thr=0.06, pad=2):
    ys, xs = np.where(A > thr)
    if len(ys) == 0:
        return None, None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    y0 = max(0, y0 - pad); x0 = max(0, x0 - pad); y1 = min(A.shape[0], y1 + pad); x1 = min(A.shape[1], x1 + pad)
    return A[y0:y1, x0:x1].copy(), base - y0


class LibraryWriter:
    def __init__(self, libdir, name=None, fresh=False):
        self.dir = libdir
        os.makedirs(os.path.join(libdir, 'glyphs'), exist_ok=True)
        p = os.path.join(libdir, 'index.json')
        if os.path.exists(p) and not fresh:
            self.idx = json.load(open(p, encoding='utf-8'))
        else:
            self.idx = {'version': 1, 'name': name or os.path.basename(os.path.abspath(libdir)), 'glyphs': []}
        if name:
            self.idx['name'] = name
        used = {g['id'] for g in self.idx['glyphs']}
        self._n = len(used)
        self._used = used

    def add(self, ch, A, base, ppu, src, w=None, note='', mw=None, gid=None, on=True, square=False):
        A = np.asarray(A, np.float32)
        if not square:
            A, base = crop_ink(A, float(base))
        if A is None:
            return None
        if gid is None or gid in self._used:
            while True:
                self._n += 1
                gid = f'{src.lower()}{self._n:04d}'
                if gid not in self._used:
                    break
        self._used.add(gid)
        fn = f'glyphs/{gid}.png'
        Image.fromarray(np.clip(A * 255 + 0.5, 0, 255).astype(np.uint8), 'L').save(os.path.join(self.dir, fn),
                                                                                    optimize=True)
        e = {'id': gid, 'ch': ch, 'file': fn, 'base': round(float(base), 2), 'ppu': round(float(ppu), 3), 'src': src,
             'w': float(SRC_WEIGHT.get(src, 1.0) if w is None else w), 'on': bool(on), 'note': note}
        if square:
            e['square'] = True
        if mw is not None:
            e['mw'] = mw
        self.idx['glyphs'].append(e)
        return gid

    def save(self):
        json.dump(self.idx, open(os.path.join(self.dir, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False,
                  indent=0)


def load_index(libdir):
    return json.load(open(os.path.join(libdir, 'index.json'), encoding='utf-8'))


def save_index(libdir, idx):
    json.dump(idx, open(os.path.join(libdir, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


def glyph_metrics(libdir, g):
    """(bottom, top, width) of the ink in x-height units"""
    a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
    ys, xs = np.where(a > 0.25)
    if len(ys) == 0:
        return None
    ppu, base = g['ppu'], g['base']
    return ((base - (ys.max() + 1)) / ppu, (base - ys.min()) / ppu, (xs.max() + 1 - xs.min()) / ppu)


def char_stats(libdir, idx=None, include_synth=False):
    idx = idx or load_index(libdir)
    out = {}
    for g in idx['glyphs']:
        if not g.get('on', True) or (g['src'] == 'Y' and not include_synth):
            continue
        m = glyph_metrics(libdir, g)
        if m:
            out.setdefault(g['ch'], []).append(m)
    return {ch: tuple(float(np.median([m[i] for m in ms])) for i in range(3)) for ch, ms in out.items()}


def font(size):
    for p in (os.path.join(HERE, '..', 'assets', 'DejaVuSans.ttf'), '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def contact_sheet(libdir, out_png, chars=None, include_disabled=True, include_synth=True, U=42, max_per_char=12,
                  flags=None):
    """Grid of every variant at a common scale: red = baseline, blue = x-height.
    Caption per variant: id, weight (and OFF if disabled). flags: {id: reason} drawn in orange."""
    idx = load_index(libdir)
    flags = flags or {}
    by = {}
    for g in idx['glyphs']:
        if chars and g['ch'] not in chars:
            continue
        if not include_disabled and not g.get('on', True):
            continue
        if not include_synth and g['src'] == 'Y':
            continue
        by.setdefault(g['ch'], []).append(g)
    keys = sorted(by, key=lambda c: (not c.islower(), not c.isupper(), not c.isdigit(), c))
    cw, rowh = int(U * 2.1), int(U * 3.9)
    ncol = max_per_char + 1
    rows = []
    for ch in keys:
        gs = by[ch]
        for i in range(0, len(gs), max_per_char):
            rows.append((ch, gs[i:i + max_per_char]))
    W, H = cw * ncol, rowh * max(1, len(rows))
    sheet = Image.new('RGB', (W, H), 'white')
    dr = ImageDraw.Draw(sheet)
    f_big, f_small = font(int(U * 0.6)), font(max(9, int(U * 0.27)))
    if any(map(CS.is_cjk, keys)):
        import pymupdf as fitz
        cjk = fitz.Font('china-s')
        wide = ImageFont.truetype(io.BytesIO(cjk.buffer), int(U * 0.6))
    for r, (ch, gs) in enumerate(rows):
        y0 = r * rowh
        base = y0 + int(U * 2.55)
        dr.line([(0, base), (W, base)], fill=(255, 160, 160))
        dr.line([(0, base - U), (W, base - U)], fill=(160, 160, 255))
        dr.line([(0, y0 + rowh - 1), (W, y0 + rowh - 1)], fill=(225, 225, 225))
        # For extensions outside the built-in font, show just the code point.
        if not CS.is_cjk(ch) or cjk.has_glyph(ord(ch)):
            dr.text((6, y0 + 6), ch, fill=(200, 0, 0), font=wide if CS.is_cjk(ch) else f_big)
        dr.text((6, y0 + int(U * 0.95)), f'U+{ord(ch):04X}', fill=(150, 150, 150), font=f_small)
        for j, g in enumerate(gs):
            x = cw * (j + 1) + 4
            a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
            s = U / g['ppu']
            im = cv2.resize(a, (max(1, int(a.shape[1] * s)), max(1, int(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
            yy = int(base - g['base'] * s)
            on = g.get('on', True)
            col = (0, 0, 0) if on else (190, 190, 190)
            ink = Image.new('RGB', (im.shape[1], im.shape[0]), col)
            sheet.paste(ink, (x, yy), Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)))
            cap = f"{g['id']} w{g.get('w', 1):g}" + ('' if on else ' OFF')
            dr.text((x, y0 + 2), cap, fill=(0, 140, 0) if on else (170, 170, 170), font=f_small)
            dr.text((x, y0 + rowh - int(U * 0.42)), g['src'], fill=(120, 120, 120), font=f_small)
            if g['id'] in flags:
                dr.rectangle([x - 2, y0 + int(U * 0.3), x + cw - 6, y0 + rowh - 4], outline=(255, 140, 0), width=2)
                dr.text((x, y0 + rowh - int(U * 0.75)), flags[g['id']][:14], fill=(230, 110, 0), font=f_small)
    # split very tall sheets into parts (viewers downscale huge images)
    paths = []
    part_h = rowh * 14
    if H <= part_h:
        sheet.save(out_png)
        return [out_png]
    stem, ext = os.path.splitext(out_png)
    for k, y in enumerate(range(0, H, part_h)):
        p = f'{stem}_{k + 1}{ext}'
        sheet.crop((0, y, W, min(H, y + part_h))).save(p)
        paths.append(p)
    return paths


def outliers(libdir, idx=None, tol=0.45):
    """variants whose ink box disagrees with the other copies of the same character (wrong char, clipped, ...)."""
    idx = idx or load_index(libdir)
    by = {}
    for g in idx['glyphs']:
        if g.get('on', True) and g['src'] != 'Y':
            m = glyph_metrics(libdir, g)
            if m:
                by.setdefault(g['ch'], []).append((g, m))
    flags = {}
    for ch, lst in by.items():
        if len(lst) < 3:
            continue
        med = [float(np.median([m[i] for _, m in lst])) for i in range(3)]
        for g, m in lst:
            why = []
            if abs(m[0] - med[0]) > tol:
                why.append('bottom')
            if abs(m[1] - med[1]) > tol:
                why.append('top')
            if m[2] > 1.8 * med[2] + 0.1 or m[2] < 0.5 * med[2] - 0.05:
                why.append('width')
            if why:
                flags[g['id']] = 'odd ' + '/'.join(why)
    return flags


# --------------------------------------------------------------------------- library check
# Characters whose shapes are alike by nature (case pairs written the same, 0/O, l/1/|, ...): being
# close to one another is no sign of a misread glyph.
SIMILAR_SHAPES = ['cC', 'oO0°', 'sS', 'uU∪', 'n∩', 'vVν', 'wWω', 'xX×χ', 'zZ', 'kKκ', 'pPρ', 'yY', 'jJ',
                  'l1|Iı', '-−–_', '.·⋅•,', "′'`’", '∑Σ', '∏Π', 'ε∈ϵ', 'Δ∆', 'φϕ']
_SIMILAR = {ch: k for k, grp in enumerate(SIMILAR_SHAPES) for ch in grp}
SHAPE_U = 16                                   # pixels per x-height of the shape descriptor


def alike(a, b):
    return a == b or (a in _SIMILAR and _SIMILAR.get(b) == _SIMILAR[a])


def shape_vector(libdir, g, U=SHAPE_U, top=2.4, bottom=1.4, width=4.0, nbins=12, cell=8):
    """stroke-direction histogram of a glyph in a box fixed to its baseline and x-height (HOG-like): two
    glyphs that read as the same character have close vectors, whatever the pen width"""
    a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
    s = U / g['ppu']
    im = cv2.resize(a, (max(1, round(a.shape[1] * s)), max(1, round(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
    ys, xs = np.where(im > 0.3)
    if len(ys) == 0:
        return None
    H, W = int((top + bottom) * U), int(width * U)
    dy = int(round(top * U - g['base'] * s))
    dx = int(round(W / 2 - (xs.min() + xs.max() + 1) / 2))
    c = np.zeros((H, W), np.float32)
    y0, x0, y1, x1 = max(0, dy), max(0, dx), min(H, dy + im.shape[0]), min(W, dx + im.shape[1])
    if y1 <= y0 or x1 <= x0:
        return None
    c[y0:y1, x0:x1] = im[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
    return _direction_histogram(c, nbins, cell)


def shape_vector_own_size(libdir, g, S=32, nbins=12, cell=8):
    """the same histogram with the glyph scaled to its own ink box: copies written at different sizes or
    heights still match, so a "looks like" from shape_vector that is only a size difference goes away"""
    a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
    ys, xs = np.where(a > 0.3)
    if len(ys) == 0:
        return None
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = (S - 4) / max(a.shape)
    im = cv2.resize(a, (max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), interpolation=cv2.INTER_AREA)
    c = np.zeros((S, S), np.float32)
    y0, x0 = (S - im.shape[0]) // 2, (S - im.shape[1]) // 2
    c[y0:y0 + im.shape[0], x0:x0 + im.shape[1]] = im
    return _direction_histogram(c, nbins, cell)


def _direction_histogram(c, nbins, cell):
    c = cv2.GaussianBlur(c, (0, 0), 1.0)
    H, W = c.shape
    gx, gy = cv2.Sobel(c, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(c, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    b = (np.arctan2(gy, gx) % (2 * np.pi)) / (2 * np.pi) * nbins
    b0, f = np.floor(b).astype(int) % nbins, b - np.floor(b)
    ch, cw = H // cell, W // cell
    out = np.zeros((ch, cw, nbins), np.float32)
    for k in range(nbins):
        w = mag * ((b0 == k) * (1 - f) + (((b0 + 1) % nbins) == k) * f)
        out[:, :, k] = cv2.resize(cv2.GaussianBlur(w, (0, 0), cell / 2), (cw, ch), interpolation=cv2.INTER_AREA)
    v = np.sqrt(out.ravel())
    return v / (np.linalg.norm(v) + 1e-6)


def stray_pieces(a, ppu, gap=0.5, small=0.15):
    """small pieces of ink more than `gap` x-heights from the rest of the glyph"""
    m = (a > 0.35).astype(np.uint8)
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if cnt <= 2:
        return 0
    total = st[1:, cv2.CC_STAT_AREA].sum()
    n = 0
    for i in range(1, cnt):
        if st[i, cv2.CC_STAT_AREA] > small * total:
            continue
        rest = ((lab > 0) & (lab != i)).astype(np.uint8)
        if cv2.distanceTransform(1 - rest, cv2.DIST_L2, 3)[lab == i].min() > gap * ppu:
            n += 1
    return n


def _font_pieces(ch, size=120):
    """number of separate pieces of the character in print (i, j, ;, =, ÷ ... have more than one)"""
    im = Image.new('L', (size * 3, size * 3), 0)
    ImageDraw.Draw(im).text((size, size // 2), ch, fill=255, font=font(size))
    return max(1, cv2.connectedComponents((np.asarray(im) > 128).astype(np.uint8), connectivity=8)[0] - 1)


def check_library(libdir, idx=None, like_ratio=0.7, min_own=1.5, single=1.0, unlike=3.0):
    """Variants a reader could take for ANOTHER character, or that are cut badly - the check run once per
    library, instead of proofreading every glyph on the rendered pages.

    A variant is compared with every other enabled variant (stroke-direction vectors, see shape_vector):
      looks like X       - clearly closer to a variant of X than to any other copy of its own character
                           (characters alike by nature, SIMILAR_SHAPES, are not compared)
      unlike its copies  - far from every other copy of its own character (a bad cut, or the wrong character)
      odd bottom/top/width, stray mark, touches box edge - position, size, pieces, extraction
      odd height for its kind - characters with fewer than 3 copies: bottom or top far from the other
                           characters of the same kind (x-height letters, capitals and digits, descenders...)
    Distances are in units of the library's typical distance between two copies of one character.
    Variants marked ok (libtool.py ok) are not reported again; they still count as examples.
    Returns (findings, info): findings = [{'id', 'ch', 'why', 'like', 'siblings', 'lookalikes'}]."""
    idx = idx or load_index(libdir)
    pool = [g for g in idx['glyphs'] if g.get('on', True) and g['src'] != 'Y']
    keep, V, Vn = [], [], []
    for g in pool:
        v = shape_vector(libdir, g)
        vn = shape_vector_own_size(libdir, g) if v is not None else None
        if vn is not None:
            keep.append(g)
            V.append(v)
            Vn.append(vn)
    info = {'variants': len(keep), 'spread': None, 'checked': [g['id'] for g in keep]}
    if len(keep) < 2:
        return [], info
    chars = [g['ch'] for g in keep]
    groups = {}
    for i, ch in enumerate(chars):
        groups.setdefault(ch, []).append(i)

    def distances(V):
        V = np.array(V)
        D = np.sqrt(np.maximum(0, 2 - 2 * V @ V.T))
        np.fill_diagonal(D, np.inf)
        # nearest other copy; an identical copy (the same page read twice) is no copy
        own = np.array([min((D[i, j] for j in groups[ch] if j != i and D[i, j] > 0.003), default=np.nan)
                        for i, ch in enumerate(chars)])
        spread = float(np.nanmedian(own)) if np.isfinite(own).sum() >= 8 else 0.15
        return D, own, max(spread, 0.05)
    D, own, spread = distances(V)
    Dn, own_n, spread_n = distances(Vn)
    info['spread'] = round(spread, 4)
    flags = {}
    for gid, why in outliers(libdir, idx).items():
        flags[gid] = [why]
    rep = os.path.join(libdir, 'review', 'extract_report.json')
    if os.path.exists(rep):
        for gid, why in json.load(open(rep, encoding='utf-8')).get('flags', {}).items():
            if why == 'touches box edge':
                flags.setdefault(gid, []).append(why)
    # few copies: compare the ink box with characters of the same kind (charset.default_box classes)
    met = {g['id']: glyph_metrics(libdir, g) for g in keep}
    char_box, kinds = {}, {}
    for ch, js in groups.items():
        ms = [met[keep[j]['id']] for j in js if met[keep[j]['id']]]
        if ms:
            char_box[ch] = (float(np.median([m[0] for m in ms])), float(np.median([m[1] for m in ms])))
            if not CS.is_cjk(ch):
                kinds.setdefault(CS.default_box(ch), []).append(ch)
    kind_box = {k: (float(np.median([char_box[c][0] for c in cs])), float(np.median([char_box[c][1] for c in cs])))
                for k, cs in kinds.items() if len(cs) >= 3}
    for ch, js in groups.items():
        if CS.is_cjk(ch):
            continue
        kb = kind_box.get(CS.default_box(ch))
        if len(js) >= 3 or kb is None:
            continue
        for j in js:
            m = met[keep[j]['id']]
            if m and (abs(m[0] - kb[0]) > 0.5 or abs(m[1] - kb[1]) > 0.5):
                flags.setdefault(keep[j]['id'], []).append('odd height for its kind')
    like, pieces = {}, {}
    for i, g in enumerate(keep):
        ch = chars[i]
        other = [(D[i, js].min(), c2, js) for c2, js in groups.items() if not alike(ch, c2)]
        if not other:
            continue
        best, c2, js2 = min(other, key=lambda t: t[0])
        o = own[i]
        # at its own size too: a copy written bigger or higher than the others is not another character
        bn, on = Dn[i, js2].min(), own_n[i]
        same_n = (bn < on) if np.isfinite(on) else (bn < single * spread_n)
        if same_n and ((np.isfinite(o) and best < like_ratio * o and o > min_own * spread) or
                       (not np.isfinite(o) and best < single * spread)):
            flags.setdefault(g['id'], []).append(f'looks like {c2}')
            like[g['id']] = c2
        elif np.isfinite(o) and o > unlike * spread and not (np.isfinite(on) and on < unlike * spread_n):
            flags.setdefault(g['id'], []).append('unlike its copies')
        a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
        if not CS.is_cjk(ch) and stray_pieces(a, g['ppu']):
            if ch not in pieces:
                pieces[ch] = _font_pieces(ch)
            if pieces[ch] == 1:
                flags.setdefault(g['id'], []).append('stray mark')
    pos = {g['id']: i for i, g in enumerate(keep)}
    by_id = {g['id']: g for g in idx['glyphs']}
    out = []
    for gid, whys in flags.items():
        g = by_id.get(gid)
        if g is None or g.get('ok') or not g.get('on', True):
            continue
        i = pos.get(gid)
        sib = sorted((j for j in groups.get(g['ch'], []) if j != i), key=lambda j: D[i, j] if i is not None else 0)
        look = sorted(groups.get(like.get(gid), []), key=lambda j: D[i, j]) if gid in like else []
        out.append({'id': gid, 'ch': g['ch'], 'src': g['src'], 'why': ', '.join(dict.fromkeys(whys)),
                    'like': like.get(gid), 'siblings': [keep[j]['id'] for j in sib],
                    'lookalikes': [keep[j]['id'] for j in look]})
    out.sort(key=lambda f: (f['like'] is None, sort_chars_key(f['ch']), f['id']))
    return out, info


def sort_chars_key(c):
    return (not c.islower(), not c.isupper(), not c.isdigit(), c)


def _cell(libdir, g, U, w, color):
    a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
    s = U / g['ppu']
    im = cv2.resize(a, (max(1, int(a.shape[1] * s)), max(1, int(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
    W, H = int(w * U), int(3.8 * U)
    c = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(c)
    base = int(2.5 * U)
    d.line([(0, base), (W, base)], fill=(255, 175, 175))
    d.line([(0, base - U), (W, base - U)], fill=(175, 175, 255))
    ink = Image.new('RGB', (im.shape[1], im.shape[0]), color)
    c.paste(ink, (max(0, (W - im.shape[1]) // 2), int(base - g['base'] * s)),
            Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)))
    return c


def check_sheet(libdir, findings, out_png, U=36, rows_per_sheet=14):
    """one row per finding: the variant (orange), its other copies, and the character it looks like (blue)"""
    by_id = {g['id']: g for g in load_index(libdir)['glyphs']}
    f_small, f_big = font(max(10, int(U * 0.3))), font(int(U * 0.62))
    cw, rh, lab = int(2.4 * U), int(3.8 * U) + int(U * 0.5), int(3.6 * U)
    W = lab + cw * 8 + 40
    paths = []
    for part in range(0, max(1, len(findings)), rows_per_sheet):
        rows = findings[part:part + rows_per_sheet]
        sheet = Image.new('RGB', (W, rh * max(1, len(rows)) + 4), 'white')
        d = ImageDraw.Draw(sheet)
        for r, f in enumerate(rows):
            y = r * rh
            g = by_id[f['id']]
            d.text((6, y + 4), f['ch'], fill=(200, 0, 0), font=f_big)
            d.text((6 + int(U * 0.75), y + 10), f"{f['id']} ({f['src']})", fill=(90, 90, 90), font=f_small)
            d.multiline_text((6, y + int(U * 1.0)), f['why'].replace(', ', '\n'), fill=(225, 105, 0), font=f_small,
                             spacing=2)
            x, top = lab, y + int(U * 0.5)
            sheet.paste(_cell(libdir, g, U, 2.4, (0, 0, 0)), (x, top))
            d.rectangle([x, top, x + cw - 1, y + rh - 2], outline=(255, 140, 0), width=3)
            x += cw + 12
            d.text((x, y + 3), 'other copies' if f['siblings'] else 'no other copy', fill=(130, 130, 130), font=f_small)
            for sid in f['siblings'][:4]:
                sheet.paste(_cell(libdir, by_id[sid], U, 2.4, (0, 0, 0)), (x, top))
                x += cw
            if f['lookalikes']:
                x = lab + cw * 5 + 24
                d.text((x, y + 3), f'"{f["like"]}" in this hand', fill=(40, 70, 170), font=f_small)
                for lid in f['lookalikes'][:3]:
                    sheet.paste(_cell(libdir, by_id[lid], U, 2.4, (40, 70, 170)), (x, top))
                    x += cw
            d.line([(0, y + rh - 1), (W, y + rh - 1)], fill=(215, 215, 215))
        p = out_png if len(findings) <= rows_per_sheet else \
            f'{os.path.splitext(out_png)[0]}_{part // rows_per_sheet + 1}{os.path.splitext(out_png)[1]}'
        sheet.save(p)
        paths.append(p)
    return paths


# pairs of characters that must read differently but that a quick hand often writes alike; the stroke
# histograms do not tell them apart reliably (an x with a flat top reads as π in "max"), so the check shows
# every variant of both side by side instead (review/confusable.png)
CONFUSABLE = [('x', 'π'), ('n', 'u'), ('u', 'v'), ('v', 'r'), ('n', 'h'), ('a', 'α'), ('a', 'o'), ('e', 'c'),
              ('t', '+'), ('5', 'S'), ('2', 'z'), ('9', 'g'), ('9', 'q'), ('y', 'γ'), ('ε', 'e'), ('1', '7'),
              ('4', '9'), ('B', 'β'), ('b', '6'), ('8', 'δ')]


def confusable_sheet(libdir, out_png, U=30, per_side=7):
    """one row per pair of CONFUSABLE characters the library has: all variants of both, the ones nearest
    to the other character first.  -> (path or None, ['x/π', ...])"""
    idx = load_index(libdir)
    by = {}
    for g in idx['glyphs']:
        if g.get('on', True) and g['src'] != 'Y':
            by.setdefault(g['ch'], []).append(g)
    pairs = [(a, b) for a, b in CONFUSABLE if a in by and b in by]
    if not pairs:
        return None, []
    vec = {}

    def v(g):
        if g['id'] not in vec:
            vec[g['id']] = shape_vector_own_size(libdir, g)
        return vec[g['id']]

    def nearest_first(gs, others):
        ref = [v(o) for o in others if v(o) is not None]
        if not ref:
            return gs
        c = np.mean(ref, 0)
        return sorted(gs, key=lambda g: np.linalg.norm(v(g) - c) if v(g) is not None else 9.0)
    f_lab, f_id = font(int(U * 0.62)), font(max(9, int(U * 0.3)))
    cw, rh, lab = int(2.0 * U), int(3.8 * U) + int(U * 0.45), int(2.6 * U)
    W = lab + cw * per_side * 2 + 40
    sheet = Image.new('RGB', (W, rh * len(pairs) + 4), 'white')
    d = ImageDraw.Draw(sheet)
    for r, (a, b) in enumerate(pairs):
        y = r * rh
        d.text((8, y + int(U * 1.5)), f'{a} / {b}', fill=(0, 0, 0), font=f_lab)
        x = lab
        for ch, color, others in ((a, (0, 0, 0), by[b]), (b, (40, 70, 170), by[a])):
            for g in nearest_first(by[ch], others)[:per_side]:
                sheet.paste(_cell(libdir, g, U, 2.0, color), (x, y + int(U * 0.45)))
                d.text((x + 3, y + 2), g['id'], fill=(120, 120, 120), font=f_id)
                x += cw
            x = lab + cw * per_side + 20
        d.line([(lab + cw * per_side + 10, y + 4), (lab + cw * per_side + 10, y + rh - 6)], fill=(200, 200, 200))
        d.line([(0, y + rh - 1), (W, y + rh - 1)], fill=(215, 215, 215))
    sheet.save(out_png)
    return out_png, [f'{a}/{b}' for a, b in pairs]


def report_check(libdir, out_png=None):
    """align the variants (hwcs_align.normalize), run check_library, write LIB/review/check.json + check.png
    and align.png, and print what to look at"""
    import time
    import hwcs_align as AL
    if not os.path.exists(os.path.join(libdir, 'index.json')):
        raise SystemExit(f'{libdir}: not a glyph-library folder (unzip a library zip first)')
    AL.normalize(libdir, log=print)
    t0 = time.time()
    findings, info = check_library(libdir)
    rev = os.path.join(libdir, 'review')
    os.makedirs(rev, exist_ok=True)
    for old in os.listdir(rev):
        if (old.startswith('check') or old.startswith('align') or old == 'confusable.png') and old.endswith('.png'):
            os.remove(os.path.join(rev, old))
    align = AL.align_sheet(libdir, os.path.join(rev, 'align.png'))
    print('alignment review:', ', '.join(align))
    print('  every letter, capital, digit and tail letter on its guide lines (grey: where its box put it). '
          'One that still sits too high or low, or is too big or small for its row: '
          'libtool.py adjust LIB ID --up 0.1 / --scale 0.9 (or disable it)')
    json.dump({'findings': findings, **info}, open(os.path.join(rev, 'check.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'library check: {info["variants"]} variants compared ({time.time() - t0:.1f}s)')
    conf, pairs = confusable_sheet(libdir, os.path.join(rev, 'confusable.png'))
    if conf:
        print(f'  easily confused pairs ({", ".join(pairs)}): {conf} - a variant that reads as the other character '
              f'of its row (an x with a flat top reads as π): libtool.py disable LIB ID')
    if not findings:
        print('  nothing to look at: no variant reads as another character or is cut badly')
        return findings, []
    sheets = check_sheet(libdir, findings, out_png or os.path.join(rev, 'check.png'))
    print(f'  {len(findings)} variant(s) to look at (orange; its other copies in black, the look-alike in blue):')
    for f in findings:
        print(f"    {f['id']}  {f['ch']!r}  {f['why']}")
    print('  view:', ', '.join(sheets))
    print(f'  then: libtool.py disable LIB ID ...  (wrong or ugly)  /  libtool.py ok LIB ID ...  (fine: not shown again)')
    return findings, sheets
