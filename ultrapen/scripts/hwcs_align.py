"""Glyph alignment: every handwritten variant's baseline and size brought in line with its kind.

Box glyphs keep where and how big the writer put them in the box, measured against ONE x-height for the
whole template.  A writer who wrote the capitals of page 1 twice as tall as those of page 3, or lifted a
'p' so its tail ends on the solid line, gets letters that jump up and down and change size on the sheet
(the engine picks a variant at random).  normalize() measures every variant (bottom, top in x-heights)
and, per kind of character, pulls the odd ones toward what the writer usually does:

  x-height letters (a c e m n o ...), tall letters (b d h k l t), capitals, digits
      the bottom snaps to the baseline; the height is pulled toward the character's usual height, itself
      pulled toward the usual height of its kind (a character with few copies follows its kind more)
  letters with tails (g p q y, and the Greek ones)
      the height is pulled the same way, then the letter is moved so its top is at the writer's x-height
      (a tail written above the solid line is moved down)

  CJK cells
      keep the full square, including punctuation bearings. Only manual adjustments apply.

Only index.json changes ('base' and 'ppu' of a variant; the originals are kept as 'base0' / 'ppu0', and
normalize(..., off=True) puts them back and keeps it off for that library).  Manual corrections ('adj': {'up', 'scale'}, libtool.py adjust)
are applied on top and survive a new normalize().  align_sheet() draws the review image the agent looks at:
every variant of these kinds on its guide lines, numbered.
"""
import json, os
import numpy as np
from PIL import Image, ImageDraw

import hwcs_lib as HL
import hwcs_charset as CS

XH = set('acemnorsuvwxz') | set('αεικνοστυω')
ASC = set('bdhklt') | set('δθλ')
CAP = set('ABCDEFGHIKLMNOPRSTUVWXYZ') | set('ΓΔΘΛΞΠΦΨΩΣ')
DIG = set('0123456789')
DESC = set('gpqy') | set('γημρχ')
KINDS = [('x-height letters', XH), ('tall letters', ASC), ('capitals', CAP), ('digits', DIG),
         ('letters with tails', DESC)]
SKIP_SRC = ('Y', 'O')        # synthetic and font glyphs are regular already

SHRINK = 6.0     # copies a character needs before its own usual height counts as much as its kind's
KEEP = 0.2       # share of a variant's own size deviation that is kept (natural variation)
SPREAD = 0.07    # ... but never more than this far from the character's usual height
MIN_CHANGE = 0.03


def kind_of(ch):
    if CS.is_cjk(ch):
        return 'CJK cells'
    for name, s in KINDS:
        if ch in s:
            return name
    return None


def _ink_rows(libdir, g, cache):
    if g['file'] not in cache:
        a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
        ys = np.where(a.max(1) > 0.25)[0]
        cache[g['file']] = (int(ys.min()), int(ys.max()) + 1) if len(ys) else None
    return cache[g['file']]


def _orig(g):
    return float(g.get('base0', g['base'])), float(g.get('ppu0', g['ppu']))


def _apply_adj(g, base, ppu):
    adj = g.get('adj') or {}
    s = float(adj.get('scale', 1.0)) or 1.0
    ppu = ppu / s
    base = base + float(adj.get('up', 0.0)) * ppu
    return round(base, 2), round(ppu, 3)


def normalize(libdir, idx=None, off=None, save=True, log=None):
    """bring every handwritten variant's baseline and size in line with its kind (see module doc).
    off=True turns it off for this library (kept in index.json as 'align_off', so a later library check does
    not turn it on again), off=False turns it on again, None follows the library's setting.
    Returns {gid: (dy, f)}: the change made (dy in x-heights, + = moved up; f = size factor)."""
    idx = idx or HL.load_index(libdir)
    if off is None:
        off = bool(idx.get('align_off', False))
    elif off:
        idx['align_off'] = True
    else:
        idx.pop('align_off', None)
    cache = {}
    rows = []                                            # (g, kind, bottom, top, base, ppu) from the originals
    for g in idx['glyphs']:
        k = kind_of(g['ch'])
        if k is None or g['src'] in SKIP_SRC:
            continue
        base, ppu = _orig(g)
        r = _ink_rows(libdir, g, cache)
        if r is None:
            continue
        rows.append([g, k, (base - r[1]) / ppu, (base - r[0]) / ppu, base, ppu, r])
    changes = {}
    if off:
        for g, *_ in rows:
            g['base'], g['ppu'] = _apply_adj(g, *_orig(g))
            g.pop('norm', None)
            if not g.get('adj'):                       # (a manual correction still needs the original)
                g.pop('base0', None), g.pop('ppu0', None)
        if save:
            HL.save_index(libdir, idx)
        if log:
            log('alignment: off for this library (libtool.py align turns it on)')
        return changes
    # 1. baselines of the letters that sit on it: the ink bottom is the baseline
    for row in rows:
        g, k, bot, top, base, ppu, r = row
        if k not in ('letters with tails', 'CJK cells') and 0.02 < abs(bot) < 0.9:
            base = float(r[1])
            row[2], row[3], row[4] = 0.0, (base - r[0]) / ppu, base
    on = [row for row in rows if row[0].get('on', True)]

    def med(v):
        return float(np.median(v)) if len(v) else None
    # 2. usual heights: per character, then per kind (median over characters)
    height = lambda row: row[3] - row[2]
    by_ch = {}
    for row in on:
        by_ch.setdefault(row[0]['ch'], []).append(row)
    ch_h = {ch: (med([height(r) for r in rs]), len(rs)) for ch, rs in by_ch.items()}
    kind_h = {}
    for name, s in KINDS:
        hs = [h for ch, (h, n) in ch_h.items() if ch in s]
        if len(hs) >= 3:
            kind_h[name] = med(hs)
    x_top = None
    xs = [row[3] for row in on if row[1] == 'x-height letters']
    if len(xs) >= 5:
        x_top = med(xs)
    # 3. pull each variant toward its character's usual height (shrunk toward its kind's); letters with tails
    #    are then moved so their top is at the writer's x-height
    for g, k, bot, top, base, ppu, r in rows:
        K = kind_h.get(k)
        f = 1.0
        if K is not None:
            h_ch, n = ch_h.get(g['ch'], (K, 0))
            w = n / (n + SHRINK)
            target = float(np.exp(w * np.log(h_ch) + (1 - w) * np.log(K)))
            h = top - bot
            want = target * (h / target) ** KEEP
            want = min(max(want, target * (1 - SPREAD)), target * (1 + SPREAD))
            f = want / h
            if abs(f - 1) < MIN_CHANGE:
                f = 1.0
        new_ppu = ppu / f
        new_base = base
        if k == 'letters with tails' and x_top is not None:
            top_now = (base - r[0]) / new_ppu
            tops = [(rr[4] - rr[6][0]) / rr[5] for rr in by_ch.get(g['ch'], [])]
            n = len(tops)
            want_top = (n * med(tops) + SHRINK * x_top) / (n + SHRINK) if n else x_top
            if abs(top_now - want_top) > 0.06:
                new_base = base - (top_now - want_top) * new_ppu
        b0, p0 = _orig(g)
        g['base0'], g['ppu0'] = b0, p0
        dy = (new_base - r[1]) / new_ppu - (b0 - r[1]) / p0          # change of the ink bottom, + = up
        if abs(dy) > 0.005 or f != 1.0:
            g['norm'] = {'dy': round(dy, 3), 'f': round(f, 3)}
            changes[g['id']] = (g['norm']['dy'], g['norm']['f'])
        else:
            g.pop('norm', None)
        g['base'], g['ppu'] = _apply_adj(g, new_base, new_ppu)
    if save:
        HL.save_index(libdir, idx)
    if log:
        n_dy = sum(1 for d, f in changes.values() if abs(d) > 0.02)
        n_f = sum(1 for d, f in changes.values() if f != 1.0)
        log(f'alignment: {len(changes)} of {len(rows)} variants adjusted ({n_dy} moved to the baseline or '
            f'x-height, {n_f} resized toward their usual height)' +
            ''.join(f'; {k} {v:.2f}' for k, v in kind_h.items() if k in ('capitals', 'tall letters', 'digits')))
    return changes


def adjust(libdir, ids, up=None, scale=None, reset=False):
    """manual correction of variants, kept across normalize(): up (x-heights, + = higher), scale (size factor)"""
    idx = HL.load_index(libdir)
    by = {g['id']: g for g in idx['glyphs']}
    for gid in ids:
        g = by.get(gid)
        if g is None:
            raise SystemExit(f'{gid}: no such variant')
        adj = {} if reset else dict(g.get('adj') or {})
        if up is not None:
            adj['up'] = round(float(adj.get('up', 0.0)) + up, 3)
        if scale is not None:
            adj['scale'] = round(float(adj.get('scale', 1.0)) * scale, 3)
        if adj:
            g['adj'] = adj
        else:
            g.pop('adj', None)
    normalize(libdir, idx)
    return [by[i].get('adj') for i in ids]


# --------------------------------------------------------------------------- review image
def _glyph_img(libdir, g, s):
    a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
    import cv2
    im = cv2.resize(a, (max(1, round(a.shape[1] * s)), max(1, round(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
    return Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8))


def align_sheet(libdir, out_png, U=34, per_row=16):
    """the alignment review: per kind, every enabled variant drawn on the guide lines (red baseline, blue
    x-height, green = the usual height of the kind), numbered.  Grey = where the box put it before alignment.
    Returns the image path(s)."""
    idx = HL.load_index(libdir)
    lib_kinds = {}
    for g in idx['glyphs']:
        k = kind_of(g['ch'])
        if k and g.get('on', True) and g['src'] not in SKIP_SRC:
            lib_kinds.setdefault(k, []).append(g)
    cache = {}
    tops = {}
    for k, gs in lib_kinds.items():
        if k == 'CJK cells':
            continue
        hs = []
        for g in gs:
            r = _ink_rows(libdir, g, cache)
            if r:
                hs.append((g['base'] - r[0]) / g['ppu'])
        tops[k] = float(np.median(hs)) if hs else None
    f_small, f_mid = HL.font(max(10, int(U * 0.32))), HL.font(int(U * 0.5))
    cw, rh, head = int(1.9 * U), int(3.9 * U), int(0.9 * U)
    W = cw * per_row + 20
    blocks = []
    for name, _ in KINDS + [('CJK cells', None)]:
        gs = sorted(lib_kinds.get(name, []), key=lambda g: (HL.sort_chars_key(g['ch']), g['id']))
        if gs:
            blocks.append((name, gs))
    sheets, cur, cur_h = [], [], 0
    for name, gs in blocks:
        n_rows = (len(gs) + per_row - 1) // per_row
        h = head + n_rows * rh
        if cur and cur_h + h > 22 * U * 2:
            sheets.append(cur)
            cur, cur_h = [], 0
        cur.append((name, gs))
        cur_h += h
    if cur:
        sheets.append(cur)
    paths = []
    for si, blocks in enumerate(sheets):
        H = sum(head + ((len(gs) + per_row - 1) // per_row) * rh for _, gs in blocks) + 10
        im = Image.new('RGB', (W, H), 'white')
        d = ImageDraw.Draw(im)
        y = 0
        for name, gs in blocks:
            label = f'{name} - green line: their usual height ({tops[name]:.2f} x-heights)' if tops.get(name) else name
            d.text((8, y + 6), label, fill=(60, 60, 60), font=f_mid)
            y += head
            for k, g in enumerate(gs):
                r, c = divmod(k, per_row)
                x0, y0 = 10 + c * cw, y + r * rh
                base_y = y0 + int(2.55 * U)
                d.line([(x0, base_y), (x0 + cw - 6, base_y)], fill=(235, 120, 120), width=2)
                d.line([(x0, base_y - U), (x0 + cw - 6, base_y - U)], fill=(140, 160, 235), width=1)
                if tops.get(name):
                    yt = base_y - int(round(tops[name] * U))
                    d.line([(x0, yt), (x0 + cw - 6, yt)], fill=(90, 180, 90), width=1)
                for (base, ppu), col in (((g.get('base0'), g.get('ppu0')), (185, 185, 185)), ((g['base'], g['ppu']), (0, 0, 0))):
                    if base is None:
                        continue
                    s = U / ppu
                    gi = _glyph_img(libdir, g, s)
                    ink = Image.new('RGB', gi.size, col)
                    im.paste(ink, (x0 + (cw - 6 - gi.width) // 2, int(round(base_y - base * s))), gi)
                d.text((x0 + 2, y0 + int(3.1 * U)), f"{g['id']}", fill=(120, 120, 120), font=f_small)
            y += ((len(gs) + per_row - 1) // per_row) * rh
        p = out_png if len(sheets) == 1 else f'{os.path.splitext(out_png)[0]}_{si + 1}{os.path.splitext(out_png)[1]}'
        im.save(p)
        paths.append(p)
    return paths
