#!/usr/bin/env python3
"""Measure the writer's HABITS from natural handwriting whose content is known, store them in
LIB/style.json (applied automatically by render_sheet.py) and harvest natural glyph variants.

  calibrate.py filled.pdf [p5.jpg ...] --library LIB [--layout L.json]   the natural-writing pages of a
                                                          template; extract_template.py does this automatically
  calibrate.py --freeform notes.jpg --text notes.txt --library LIB
        any photo/scan/export of the writer's own notes + a transcription: one line of notes.txt per
        written line, top to bottom; plain text, or a whole-line formula as $...$
  options: --no-harvest   --keep (start from the current style.json)   --dry-run (don't write anything)
  calibrate.py --missing --library LIB     only the habits an older style.json lacks, from the lines LIB kept

Boxes on the template give each glyph's SHAPE; only running text and real formulas show what happens
BETWEEN glyphs.  Every measurement below is taken twice - on the writer's line and on the engine's own
rendering of the same line - so the difference is a direct correction:
  sentences: word spacing, letter spacing, letter width, slant, per-word and per-letter baseline/size
             wobble (line tilt from free-form pages only)
  formulas : sub/superscript size and height, operator spacing, ( ) [ ] height and depth, norm bars,
             fraction size/gaps/bar height, big-operator size, limits below or beside, and the width and
             slant of their letters, which are not those of the sentences
Outputs: LIB/style.json, LIB/review/calibration*.png (you / default / calibrated) and
LIB/review/calibration_report.json, LIB/natural/*.png (the real lines: image-generation style reference),
and natural glyph variants (source N) that pass a shape check against the writer's template glyphs.
"""
import argparse, datetime, json, math, os, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS
import hwcs_lib as HL
import hwcs_engine as E
from extract_template import load_pages, normalize, find_markers, PX, DEFAULT_LAYOUTS

THR = 0.5                      # ink threshold on normalized brightness (1 = paper)
REL = set('=<>≤≥≠≈→←⇒⟺∈∼≡⊂⊆∝')
BIN = set('+-−×·±∓∪∩')
HARVEST_MAX = 6                # natural variants kept per character
LIBSTAT = {}                   # char -> (bottom, top, width) medians of the writer's own glyphs (x-heights)

# sane ranges for every calibrated parameter (the engine keeps its math play inside them too)
CLAMP = E.HAND_RANGE


def clamp(k, v):
    lo, hi = CLAMP[k]
    return float(min(hi, max(lo, v)))


def use_hand(P):
    """the engine with habits P, without the random play of the math layout (it would blur every measurement)"""
    E.set_hand(P)
    E.HAND['math_play'] = 0.0


def med(a, default=None):
    a = [x for x in a if x is not None and np.isfinite(x)]
    return float(np.median(a)) if a else default


# --------------------------------------------------------------------------- components / clusters
class Clu:
    def __init__(self, x0, y0, x1, y1, mask):
        self.x0, self.y0, self.x1, self.y1, self.mask = int(x0), int(y0), int(x1), int(y1), mask
        self.w, self.h = self.x1 - self.x0, self.y1 - self.y0
        self.cx, self.cy = (self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0
        self.area = int(mask.sum())
        self.items, self.char, self.tags, self.kind, self.s, self.vh = [], None, (), None, None, None
        self.f = {}

    def pixels(self):
        ys, xs = np.nonzero(self.mask)
        return xs + self.x0, ys + self.y0


def clusters(n, xh, min_area=None):
    """connected components; small pieces (dots, short bars, detached crossbars) join their nearest
    partner that overlaps them horizontally.  Long thin bars (fraction bars) never merge."""
    min_area = min_area or max(4, int((0.05 * xh) ** 2))
    ink = (n < THR).astype(np.uint8)
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    comps = [(i, *st[i][:4]) for i in range(1, cnt) if st[i][4] >= min_area]
    m = len(comps)
    parent = list(range(m))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def is_bar(c):
        return c[3] > 1.8 * xh and c[4] < 0.35 * c[3]

    def small(c):
        w, h = c[3], c[4]
        return not is_bar(c) and ((h < 0.45 * xh and w < 1.6 * xh) or max(w, h) < 0.35 * xh)
    for a in range(m):
        c = comps[a]
        if not small(c):
            continue
        best, bd = None, 1e9
        for b in range(m):
            if b == a or is_bar(comps[b]):
                continue
            d = comps[b]
            ov = min(c[1] + c[3], d[1] + d[3]) - max(c[1], d[1])
            if ov < 0.5 * min(c[3], d[3]):
                continue
            gap = max(d[2] - (c[2] + c[4]), c[2] - (d[2] + d[4]), 0)
            if gap < bd:
                best, bd = b, gap
        if best is not None and bd < 0.7 * xh:
            parent[find(a)] = find(best)
    groups = {}
    for a in range(m):
        groups.setdefault(find(a), []).append(comps[a])
    out = []
    for g in groups.values():
        x0 = min(c[1] for c in g); y0 = min(c[2] for c in g)
        x1 = max(c[1] + c[3] for c in g); y1 = max(c[2] + c[4] for c in g)
        sub = lab[y0:y1, x0:x1]
        mask = np.isin(sub, [c[0] for c in g])
        out.append(Clu(x0, y0, x1, y1, mask))
    out.sort(key=lambda c: c.cx)
    return out


def robust_line(xs, ys, tol):
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if len(xs) == 0:
        return 0.0, 0.0
    if len(xs) < 3 or np.ptp(xs) < 1:
        return 0.0, float(np.median(ys))
    keep = np.abs(ys - np.median(ys)) < 2.5 * tol
    if keep.sum() < 2:
        keep[:] = True
    p = np.polyfit(xs[keep], ys[keep], 1)
    for _ in range(5):
        res = ys - np.polyval(p, xs)
        new = np.abs(res) < tol
        if new.sum() < 2 or (new == keep).all():
            break
        keep = new
        p = np.polyfit(xs[keep], ys[keep], 1)
    return float(p[0]), float(p[1])


def estimate_slant(cl, base_fn, xh):
    """dominant stroke angle in degrees (+ = leaning right), by shearing to the sharpest column profile"""
    xs, ys = [], []
    for c in cl:
        if c.h < 0.4 * xh:
            continue
        x, y = c.pixels()
        xs.append(x); ys.append(y)
    if not xs:
        return 0.0
    xs, ys = np.concatenate(xs).astype(float), np.concatenate(ys).astype(float)
    hgt = base_fn(xs) - ys
    scores = []
    angs = np.arange(-30.0, 30.01, 1.0)
    for a in angs:
        xp = xs - hgt * math.tan(math.radians(a))
        hist = np.bincount((xp - xp.min()).astype(int))
        scores.append(float((hist.astype(float) ** 2).sum()))
    k = int(np.argmax(scores))
    if 0 < k < len(angs) - 1:            # parabolic refinement
        y0, y1, y2 = scores[k - 1], scores[k], scores[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den != 0 else 0.0
        return float(angs[k] + max(-0.5, min(0.5, off)))
    return float(angs[k])


# --------------------------------------------------------------------------- text lines
def analyze_text(n, text, xh_guess):
    words = text.split()
    if not words:
        return None
    cl = clusters(n, xh_guess)
    cl = [c for c in cl if c.area > 0]
    if len(cl) < max(2, len(words)):
        return None
    hs = sorted(c.h for c in cl if c.h > 0.4 * xh_guess)
    if not hs:
        return None
    xh0 = float(np.percentile(hs, 30))
    pts = [(c.cx, c.y1) for c in cl if 0.6 * xh0 <= c.h <= 2.3 * xh0]
    slope, icpt = robust_line([p[0] for p in pts], [p[1] for p in pts], 0.25 * xh0)

    def base_fn(x):
        return slope * np.asarray(x, float) + icpt
    slant = estimate_slant(cl, base_fn, xh0)
    t = math.tan(math.radians(slant))
    for c in cl:                          # deslanted horizontal extent
        x, y = c.pixels()
        xp = x - (base_fn(x) - y) * t
        c.xl, c.xr = float(xp.min()), float(xp.max() + 1)
        c.xm = (c.xl + c.xr) / 2
        c.res = c.y1 - float(base_fn(c.cx))           # + = below the baseline
    iv = sorted((c.xl, c.xr) for c in cl)
    blobs = []
    for a, b in iv:
        if blobs and a <= blobs[-1][1]:
            blobs[-1][1] = max(blobs[-1][1], b)
        else:
            blobs.append([a, b])
    gaps = [(blobs[i + 1][0] - blobs[i][1], (blobs[i][1] + blobs[i + 1][0]) / 2) for i in range(len(blobs) - 1)]
    N = len(words)
    if len(gaps) < N - 1:
        return None
    order = sorted(gaps, key=lambda g: -g[0])
    chosen, rest = order[:N - 1], order[N - 1:]
    conf = (min(g[0] for g in chosen) / max(max((g[0] for g in rest), default=0.5), 0.5)) if chosen else 9.0
    cuts = sorted(g[1] for g in chosen)
    wcl = [[] for _ in range(N)]
    for c in cl:
        wcl[int(np.searchsorted(cuts, c.xm))].append(c)
    out_words = []
    labels = []
    for wi, (wd, cs) in enumerate(zip(words, wcl)):
        cs.sort(key=lambda c: c.xm)
        if not cs:
            return None
        info = {'word': wd, 'xl': min(c.xl for c in cs), 'xr': max(c.xr for c in cs), 'clusters': cs,
                'labeled': len(cs) == len(wd)}
        if info['labeled']:
            for c, ch in zip(cs, wd):
                c.char = ch
                labels.append((c, ch, wi))
        out_words.append(info)
    xl = [c for c, ch, _ in labels if ch in CS.XH_LATIN]
    xh = float(np.median([c.h for c in xl])) if len(xl) >= 4 else xh0
    on = lambda c: abs(c.res) < 0.3 * xh
    w_off, w_xh, l_off, l_size, w_seq, lgaps = [], [], [], [], [], []
    for info in out_words:
        cs = info['clusters']
        bs = [c.res for c in cs if on(c) and c.h > 0.5 * xh]
        w_seq.append(None)
        if info['labeled']:          # gaps between neighbouring letters (ink to ink), for the writer's range
            lgaps += [(b.xl - a.xr) / xh for a, b in zip(cs, cs[1:]) if a.char.isalnum() and b.char.isalnum()]
        if bs:
            m = float(np.median(bs))
            w_off.append(m)
            w_seq[-1] = ((info['xl'] + info['xr']) / 2 / xh, m / xh)
            if info['labeled']:
                l_off += [c.res - m for c in cs if c.char in CS.XH_LATIN and on(c)]
        xs_ = [c.h for c in cs if (c.char in CS.XH_LATIN if info['labeled'] else (on(c) and c.h < 1.3 * xh))]
        if xs_:
            mm = float(np.median(xs_))
            w_xh.append(mm)
            if info['labeled']:
                l_size += [c.h / mm - 1 for c in cs if c.char in CS.XH_LATIN]
    cw = {}
    for c, ch, _ in labels:
        if ch.isalnum():
            cw.setdefault(ch, []).append(c.w / xh)
    return {'xh': xh, 'slope': slope, 'icpt': icpt, 'slant': slant, 'conf': conf, 'words': out_words, 'cw': cw,
            'gaps': [g[0] / xh for g in sorted(chosen, key=lambda g: g[1])],
            'widths': [(w['xr'] - w['xl']) / xh for w in out_words], 'nchars': [len(w['word']) for w in out_words],
            'w_off_sd': float(np.std(w_off) / xh) if len(w_off) >= 3 else None,
            'w_xh_cv': float(np.std(w_xh) / np.mean(w_xh)) if len(w_xh) >= 3 else None,
            'l_off_sd': float(np.std(l_off) / xh) if len(l_off) >= 5 else None,
            'l_size_sd': float(np.std(l_size)) if len(l_size) >= 5 else None,
            'w_seq': w_seq, 'lgaps': lgaps,
            'labels': labels, 'base_fn': base_fn, 'n_labeled': sum(w['labeled'] for w in out_words)}


# --------------------------------------------------------------------------- engine renders
def _alpha(cv):
    a = np.zeros((cv.H, cv.W), np.float32)
    for L in cv.layers.values():
        a = np.maximum(a, L.astype(np.float32) / 255.0)
    return a


def render_text(text, xh_px, seed):
    E.RNG = np.random.default_rng(seed)
    E.LIB.last = {}
    chunks = E.para_chunks(text, color=(0, 0, 0))
    pos, x = [], 0.0
    for k, (b, gap) in enumerate(chunks):
        X = x + (gap if k else 0.0)
        pos.append((X, b))
        x = X + b.w
    W, H = int((x + 4) * xh_px), int(5.4 * xh_px)
    cv = E.Canvas(W, H, xh_px)
    drift = E.line_drift([X + b.w / 2 for X, b in pos])       # as render_sheet.draw_item draws a line
    for (X, b), d in zip(pos, drift):
        cv.draw_box(b, 2 * xh_px + X * xh_px, (3.1 - d) * xh_px)
    return 1.0 - _alpha(cv)


def render_math(latex, xh_px, seed, items=False):
    E.RNG = np.random.default_rng(seed)
    E.LIB.last = {}
    box = E.math_box(latex, E.St(1.0, True, False, 0, (0, 0, 0)))
    W, H = int((box.w + 4) * xh_px), int((box.h + box.d + 3) * xh_px)
    X0, Y = 2 * xh_px, (box.h + 1.5) * xh_px
    cv = E.Canvas(W, H, xh_px)
    cv.draw_box(box, X0, Y)
    n = 1.0 - _alpha(cv)
    if not items:
        return n, Y
    its = []
    for it in box.items:
        c1 = E.Canvas(W, H, xh_px)
        b1 = E.Box()
        b1.items.append(it)
        c1.draw_box(b1, X0, Y)
        vh = None
        if it['k'] == 'g':
            v = it['v']
            if 'vh' not in v.cache:
                rows = np.where(v.A.max(1) > 0.25)[0]
                v.cache['vh'] = (rows.max() + 1 - rows.min()) / v.ppu if len(rows) else None
            vh = v.cache['vh']
        its.append({'char': it['v'].ch if it['k'] == 'g' else None, 'kind': it['k'], 'tags': tuple(it.get('tags', ())),
                    'mask': _alpha(c1) > 0.5, 's': float(it.get('s', 1.0)) * float(it.get('sy', 1.0)), 'vh': vh})
    return n, Y, its


# --------------------------------------------------------------------------- formula alignment
def desc(mask, S=16):
    h, w = mask.shape
    s = (S - 2) / max(h, w)
    m = cv2.resize(mask.astype(np.float32), (max(1, int(round(w * s))), max(1, int(round(h * s)))),
                   interpolation=cv2.INTER_AREA)
    c = np.zeros((S, S), np.float32)
    oy, ox = (S - m.shape[0]) // 2, (S - m.shape[1]) // 2
    c[oy:oy + m.shape[0], ox:ox + m.shape[1]] = m
    c = cv2.GaussianBlur(c, (3, 3), 0.8).ravel()
    return c / (np.linalg.norm(c) + 1e-6)


def assign(C):
    try:
        from scipy.optimize import linear_sum_assignment
        r, c = linear_sum_assignment(C)
        return list(zip(r.tolist(), c.tolist()))
    except ImportError:
        pass
    n = C.shape[0]                       # O(n^3) Hungarian (square matrix)
    u, v, p, way = np.zeros(n + 1), np.zeros(n + 1), np.zeros(n + 1, int), np.zeros(n + 1, int)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = np.full(n + 1, np.inf), np.zeros(n + 1, bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            cur = C[i0 - 1] - u[i0] - v[1:]
            free = ~used[1:]
            upd = free & (cur < minv[1:])
            minv[1:][upd] = cur[upd]
            way[1:][upd] = j0
            cand = np.where(free, minv[1:], np.inf)
            j1 = int(np.argmin(cand)) + 1
            delta = cand[j1 - 1]
            u[p[used]] += delta
            v[used] -= delta
            minv[~used] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    return [(int(p[j]) - 1, j - 1) for j in range(1, n + 1) if p[j]]


def feats(cl, base_fn, xh, xleft):
    for c in cl:
        b = float(base_fn(c.cx))
        c.f = {'l': (c.x0 - xleft) / xh, 'r': (c.x1 - xleft) / xh, 'cx': (c.cx - xleft) / xh,
               'top': (b - c.y0) / xh, 'bot': (b - c.y1) / xh, 'h': c.h / xh, 'w': c.w / xh}
        c.f['cy'] = (c.f['top'] + c.f['bot']) / 2


def match(U, R, xmap):
    """global one-to-one assignment (Hungarian) on position (after the x-warp), size and shape"""
    nU, nR = len(U), len(R)
    if not nU or not nR:
        return []
    T = 14.0
    C = np.zeros((nU + nR, nR + nU))
    C[:nU, nR:] = T
    C[nU:, :nR] = T
    for j, r in enumerate(R):
        stacked = any(':' in t for t in r.tags)
        sx = 0.8 * (1.4 if stacked else 1.0)
        sy = 0.55 * (1.6 if stacked else 1.0)
        px = xmap(r.f['cx'])
        for i, u in enumerate(U):
            dx = (u.f['cx'] - px) / sx
            dy = (u.f['cy'] - r.f['cy']) / sy
            dh = math.log(max(u.f['h'], 0.05) / max(r.f['h'], 0.05)) / 0.5
            dw = math.log(max(u.f['w'], 0.05) / max(r.f['w'], 0.05)) / 0.65
            ds = (1.0 - float(u.d @ r.d)) / 0.2
            C[i, j] = min(dx * dx + dy * dy + dh * dh + dw * dw + ds * ds, 3 * T)
    out = []
    for i, j in assign(C):
        if i < nU and j < nR and C[i, j] < T:
            U[i].sim = float(U[i].d @ R[j].d)
            out.append((U[i], R[j]))
    return out


def nw_anchors(U, R):
    """monotone left-to-right alignment driven by SHAPE (Needleman-Wunsch, free skips): robust to the
    writer's spacing being different from the render's, which is exactly what we are measuring.
    Big glyphs count more than specks, and a weak prior keeps matches at similar relative positions."""
    Us, Rs = sorted(U, key=lambda c: c.f['cx']), sorted(R, key=lambda c: c.f['cx'])
    n, m = len(Us), len(Rs)
    ux0, ux1 = min(u.f['l'] for u in Us), max(u.f['r'] for u in Us)
    rx0, rx1 = min(r.f['l'] for r in Rs), max(r.f['r'] for r in Rs)
    ma = float(np.median([r.area for r in Rs])) or 1.0
    sc = np.zeros((n, m))
    for i, u in enumerate(Us):
        pu = (u.f['cx'] - ux0) / max(ux1 - ux0, 1e-3)
        for j, r in enumerate(Rs):
            pr = (r.f['cx'] - rx0) / max(rx1 - rx0, 1e-3)
            wgt = min(1.0, max(0.2, math.sqrt(min(u.area, r.area) / ma)))
            sc[i, j] = wgt * (float(u.d @ r.d) - 0.72 - 0.12 * abs(u.f['cy'] - r.f['cy'])
                              - 0.25 * abs(math.log(max(u.f['h'], 0.05) / max(r.f['h'], 0.05)))
                              - 0.5 * abs(pu - pr))
    D = np.zeros((n + 1, m + 1))
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i, j] = max(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1] + sc[i - 1, j - 1])
    i, j, out = n, m, []
    while i > 0 and j > 0:
        if sc[i - 1, j - 1] > 0 and D[i, j] == D[i - 1, j - 1] + sc[i - 1, j - 1]:
            Us[i - 1].sim = float(Us[i - 1].d @ Rs[j - 1].d)
            out.append((Us[i - 1], Rs[j - 1]))
            i, j = i - 1, j - 1
        elif D[i, j] == D[i - 1, j]:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def warp_from(pairs):
    if len(pairs) < 3:
        return None
    xr, yu = isotonic([r.f['cx'] for u, r in pairs], [u.f['cx'] for u, r in pairs])
    return lambda x, xr=xr, yu=yu: float(np.interp(x, xr, yu, left=yu[0] + (x - xr[0]), right=yu[-1] + (x - xr[-1])))


def deskew_slope(n):
    """dy/dx of the line, from the sharpest horizontal ink profile (formulas have too few baseline letters
    for a line fit, and a wrong tilt ruins every vertical measurement)"""
    ys, xs = np.nonzero(n < THR)
    if len(xs) < 50:
        return 0.0
    xs, ys = xs.astype(float), ys.astype(float)
    xs -= xs.mean()
    best, bm = -1.0, 0.0
    for m in np.tan(np.radians(np.arange(-5.0, 5.01, 0.25))):
        h = np.bincount((ys + m * xs - (ys + m * xs).min()).astype(int))
        sc = float((h.astype(float) ** 2).sum())
        if sc > best:
            best, bm = sc, m
    return -float(bm)


def frame_from(pairs, xh_u, prior=None, slope=0.0, base_prior=None, c=1.0, pw=4):
    """writer's x-height and baseline from matched main-line glyphs (each implies both)"""
    main = [(u, r) for u, r in pairs if not r.tags and r.kind == 'g' and len(r.items) == 1
            and r.f['h'] > 0.55 and r.char not in '()[]{}|' and getattr(u, 'sim', 0.0) >= 0.7]
    if len(main) < 2:
        return None

    def hb(r):          # expected ink height / bottom of this character: the writer's median glyph if known
        st = LIBSTAT.get(r.char)
        return (c * (st[1] - st[0]), st[0]) if st and st[1] - st[0] > 0.3 else (r.f['h'], r.f['bot'])
    xh_u = float(np.median([u.h / hb(r)[0] for u, r in main]))
    if prior:          # same writer, same page scale: pull a formula with few letters towards the text x-height
        xh_u = float(np.exp((len(main) * np.log(xh_u) + pw * np.log(prior)) / (len(main) + pw)))
    b0 = float(np.median([u.y1 + hb(r)[1] * xh_u - slope * u.cx for u, r in main]))
    if base_prior is not None:   # written on a printed ruled line: trust it like 4 glyphs
        b0 = (len(main) * b0 + 4 * base_prior) / (len(main) + 4)
    return xh_u, (lambda x, b=b0, sl=slope: b + sl * np.asarray(x, float))


def isotonic(x, y):
    """pool-adjacent-violators: non-decreasing fit of y over sorted x"""
    o = np.argsort(x)
    xs, ys = np.asarray(x, float)[o], np.asarray(y, float)[o]
    blocks = [[v, 1.0] for v in ys]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            v2, w2 = out.pop()
            v1, w1 = out.pop()
            out.append([(v1 * w1 + v2 * w2) / (w1 + w2), w1 + w2])
    fit = []
    for v, w in out:
        fit += [v] * int(w)
    return xs, np.array(fit)


def analyze_math(n, latex, xh_guess, seeds=(11,), prior=None, level=False, base_prior=None, pw=4):
    """align the writer's formula with the engine's rendering of it (one render per seed); returns per
    seed the matched pairs, the writer's frame (x-height, baseline) and the measurements"""
    U = clusters(n, xh_guess)
    if not U:
        return None
    slope = 0.0 if level else deskew_slope(n)
    for k, u in enumerate(U):
        u.d = desc(u.mask)
        u.k = k                                   # instance id (same writer glyph across seeds)
    xlu = min(u.x0 for u in U)
    results = []
    for seed in seeds:
        rn_, Yr, items = render_math(latex, xh_guess, seed, items=True)
        R = clusters(rn_, xh_guess)
        for r in R:
            sub_items = []
            for k, it in enumerate(items):
                ov = int(it['mask'][r.y0:r.y1, r.x0:r.x1][r.mask].sum())
                if ov > 0.25 * min(int(it['mask'].sum()) or 1, r.area):
                    sub_items.append((ov, k))
            sub_items.sort(reverse=True)
            r.items = [k for _, k in sub_items]
            if r.items:
                it = items[r.items[0]]
                r.char, r.tags, r.kind, r.s, r.vh = it['char'], it['tags'], it['kind'], it['s'], it['vh']
            r.d = desc(r.mask)
        R = [r for r in R if r.items]
        if not R:
            return None
        xlr = min(r.x0 for r in R)
        feats(R, lambda x: Yr, xh_guess, xlr)
        # thresholded ink is a little shorter than the glyph's ink box: measure that factor on the render
        c = med([r.f['h'] / (r.s * r.vh) for r in R if r.kind == 'g' and len(r.items) == 1 and r.vh
                 and r.vh > 0.5 and r.s and r.f['h'] > 0.3], 1.0)
        # initial vertical frame: map the render's ink extent onto the writer's
        top_r, bot_r = max(r.f['top'] for r in R), min(r.f['bot'] for r in R)
        y_top, y_bot = min(u.y0 for u in U), max(u.y1 for u in U)
        xh_u = xh_guess
        base_y = 0.5 * ((y_top + top_r * xh_u) + (y_bot + bot_r * xh_u)) if base_prior is None else base_prior
        xm = float(np.mean([u.cx for u in U])) if base_prior is None else 0.0
        base_fn = lambda x, b=base_y, sl=slope, xm=xm: b + sl * (np.asarray(x, float) - xm)
        Wr = max(r.f['r'] for r in R)
        feats(U, base_fn, xh_u, xlu)
        Wu = max(u.f['r'] for u in U)
        xmap = lambda x, s=Wu / max(Wr, 1e-3): x * s
        # 1) shape-driven monotone anchors -> frame (x-height, baseline) and x-warp
        anchors = nw_anchors(U, R)
        fr = frame_from(anchors, xh_u, prior, slope, base_prior, c, pw)
        if fr:
            xh_u, base_fn = fr
            feats(U, base_fn, xh_u, xlu)
            anchors = nw_anchors(U, R)
        xmap = warp_from(anchors) or xmap
        # 2) global assignment with the warp; refine frame and warp from the confident pairs
        for it_no in range(2):
            pairs = match(U, R, xmap)
            good = [(u, r) for u, r in pairs if u.sim >= 0.6]
            fr = frame_from(good, xh_u, prior, slope, base_prior, c, pw)
            if fr:
                xh_u, base_fn = fr
                feats(U, base_fn, xh_u, xlu)
            xmap = warp_from(good) or xmap
        pairs = match(U, R, xmap)
        res = {'pairs': pairs, 'U': U, 'R': R, 'xh': xh_u, 'base_fn': base_fn, 'n_render': len(R), 'c': c}
        res['xh_samples'] = [u.h / (c * (LIBSTAT[r.char][1] - LIBSTAT[r.char][0])) for u, r in pairs
                             if not r.tags and r.kind == 'g' and len(r.items) == 1 and r.f['h'] > 0.55
                             and r.char not in '()[]{}|' and u.sim >= 0.7 and r.char in LIBSTAT
                             and LIBSTAT[r.char][1] - LIBSTAT[r.char][0] > 0.3]
        res['obs'] = math_observations(res)       # now, while U carries this seed's frame
        tall_u, tall_r = [u for u in U if u.h > 0.8 * xh_u], [r for r in R if r.h > 0.8 * xh_guess]
        if len(tall_u) >= 5 and len(tall_r) >= 5:
            res['obs'].append(('lean', {'d': estimate_slant(tall_u, base_fn, xh_u) -
                                        estimate_slant(tall_r, lambda x: Yr + 0 * np.asarray(x, float), xh_guess),
                                        'inst': 'line'}))
        res['pairs'] = [(u, r) for u, r in pairs]
        results.append(res)
    return results


def scale_ratio(u, r, c=1.0):
    """how much bigger the writer made this glyph than the engine did: writer's height relative to their
    own median glyph of that character, over the size the engine used (no noise from variant choice)"""
    st = LIBSTAT.get(r.char)
    if st and st[1] - st[0] > 0.3 and getattr(r, 's', None):
        return (u.f['h'] / (c * (st[1] - st[0]))) / r.s
    return u.f['h'] / max(r.f['h'], 0.05)


def core_share(mask):
    """share of a unit's height taken by its largest piece and the pieces level with it (pieces wholly
    above or below the largest one are left out)"""
    cnt, _, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if cnt <= 2:
        return 1.0
    main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    y0, y1 = st[main][1], st[main][1] + st[main][3]
    top, bot = y0, y1
    for i in range(1, cnt):
        t, b = st[i][1], st[i][1] + st[i][3]
        if t < y1 and b > y0:
            top, bot = min(top, t), max(bot, b)
    return float(bot - top) / max(mask.shape[0], 1)


def math_observations(res):
    """turn matched pairs into measurement records"""
    obs = []
    pairs = [(u, r) for u, r in res['pairs'] if getattr(u, 'sim', 0) >= 0.6]     # confident matches only
    by_r = {id(r): u for u, r in pairs}
    R = res['R']
    single = [(u, r) for u, r in pairs if len(r.items) == 1]
    gaps = {}                     # operator -> spacing differences on its left / right
    for u, r in single:
        uf, rf = u.f, r.f
        tags = r.tags
        if r.kind == 'g' and not tags and r.char.isalnum() and r.char in LIBSTAT and LIBSTAT[r.char][2] > 0.35:
            w = LIBSTAT[r.char][2]               # against the writer's median glyph: no noise from variant choice
            obs.append(('width', {'you': uf['w'] / w, 'engine': rf['w'] / w, 'inst': u.k}))
        if r.kind == 'g' and tags in (('sup',), ('sub',)):
            if rf['h'] > 0.25 and r.char.isalnum():      # letters, digits, Greek (∞ * ′ are idiosyncratic)
                obs.append((tags[0], {'digit': r.char.isdigit(), 'ratio': scale_ratio(u, r, res['c']),
                                      'dbot': uf['bot'] - rf['bot'], 'inst': u.k}))
        elif r.kind == 'g' and not tags and r.char in '()':
            obs.append(('paren', {'h_u': uf['h'], 'bot_u': uf['bot'], 'h_r': rf['h'], 'bot_r': rf['bot'], 'inst': u.k}))
        elif r.kind == 'g' and not tags and r.char in '[]':
            obs.append(('bracket', {'h_u': uf['h'], 'bot_u': uf['bot'], 'h_r': rf['h'], 'bot_r': rf['bot'], 'inst': u.k}))
        elif tags == ('norm',):
            obs.append(('norm', {'dtop': uf['top'] - rf['top'], 'dbot': uf['bot'] - rf['bot'], 'inst': u.k}))
        elif r.kind == 'g' and 'bigop' in tags:
            obs.append(('bigop', {'ratio': uf['h'] / max(rf['h'], 0.1), 'inst': u.k}))
        if r.kind == 'g' and not tags and (r.char in REL or r.char in BIN):
            # spacing to the nearest ink on each side (render geometry decides who the neighbours are)
            for side in ('L', 'R'):
                if side == 'L':
                    cand = [q for q in R if q is not r and q.f['r'] <= rf['l'] + 0.05 and q.f['top'] > -0.4
                            and q.f['bot'] < 1.4 and not any(':' in t for t in q.tags)]
                    nb = max(cand, key=lambda q: q.f['r'], default=None)
                else:
                    cand = [q for q in R if q is not r and q.f['l'] >= rf['r'] - 0.05 and q.f['top'] > -0.4
                            and q.f['bot'] < 1.4 and not any(':' in t for t in q.tags)]
                    nb = min(cand, key=lambda q: q.f['l'], default=None)
                if nb is None or id(nb) not in by_r:
                    continue
                un = by_r[id(nb)]
                gr = rf['l'] - nb.f['r'] if side == 'L' else nb.f['l'] - rf['r']
                gu = uf['l'] - un.f['r'] if side == 'L' else un.f['l'] - uf['r']
                if -0.3 < gu < 3.0:
                    gaps.setdefault((u.k, 'rel_gap' if r.char in REL else 'bin_gap'), []).append(gu - gr)
    for (k, kind), ds in gaps.items():       # one number per written operator (mean of both sides)
        obs.append((kind, {'d': float(np.mean(ds)), 'inst': k}))
    # a sum with a small piece right under it (the prime of s') forms one unit with that piece, on the
    # page and in the render alike: measure the sum itself, without the pieces wholly below or above it
    for u, r in pairs:
        if len(r.items) > 1 and r.kind == 'g' and 'bigop' in r.tags:
            hu, hr = u.f['h'] * core_share(u.mask), r.f['h'] * core_share(r.mask)
            obs.append(('bigop', {'ratio': hu / max(hr, 0.1), 'inst': u.k}))
    # norm bars: distance between the two strokes of each pair
    nr = sorted([(u, r) for u, r in single if r.tags == ('norm',)], key=lambda p: p[1].f['cx'])
    for (u1, r1), (u2, r2) in zip(nr[::2], nr[1::2]):
        if 0 < r2.f['cx'] - r1.f['cx'] < 0.9:
            obs.append(('norm_gap', {'d': (u2.f['cx'] - u1.f['cx']) - (r2.f['cx'] - r1.f['cx']), 'inst': u1.k}))
    # fractions
    fr = {}
    for u, r in pairs:
        for t in r.tags:
            if t.startswith('frac'):
                cid, part = t.split(':')
                fr.setdefault(cid, {'bar': [], 'num': [], 'den': []})[part].append((u, r))
                break
    for cid, d in fr.items():
        if len(d['bar']) != 1 or not d['num'] or not d['den']:
            continue
        (ub, rb), = d['bar']
        g_u = min(u.f['bot'] for u, r in d['num']) - ub.f['top']
        g_r = min(r.f['bot'] for u, r in d['num']) - rb.f['top']
        h_u = ub.f['bot'] - max(u.f['top'] for u, r in d['den'])
        h_r = rb.f['bot'] - max(r.f['top'] for u, r in d['den'])
        ext_u = max(max(u.f['r'] for u, r in d['num'] + d['den']) - min(u.f['l'] for u, r in d['num'] + d['den']), 0)
        ext_r = max(max(r.f['r'] for u, r in d['num'] + d['den']) - min(r.f['l'] for u, r in d['num'] + d['den']), 0)
        ratios = [scale_ratio(u, r, res['c']) for u, r in d['num'] + d['den'] if len(r.items) == 1 and r.f['h'] > 0.5
                  and len(r.tags) == 1 and r.kind == 'g']
        obs.append(('frac', {'dgap': 0.5 * ((g_u - g_r) + (h_u - h_r)), 'dover': (ub.f['w'] - ext_u) - (rb.f['w'] - ext_r),
                             'daxis': ub.f['cy'] - rb.f['cy'], 'ratio': med(ratios), 'inst': ub.k}))
    # limits: below/above the operator, or beside it?
    lim = {}
    for u, r in pairs:
        for t in r.tags:
            if t.startswith('lim'):
                cid, part = t.split(':')
                lim.setdefault(cid, {'base': [], 'sub': [], 'sup': []})[part].append((u, r))
                break
    for cid, d in lim.items():
        if not d['base'] or not (d['sub'] or d['sup']):
            continue
        bl = min(u.f['l'] for u, r in d['base']); br = max(u.f['r'] for u, r in d['base'])
        bt = max(u.f['top'] for u, r in d['base']); bb = min(u.f['bot'] for u, r in d['base'])
        is_op = any(r.kind == 'g' and 'bigop' in r.tags for u, r in d['base'])
        for part in ('sub', 'sup'):
            for u, r in d[part]:
                inside = bl - 0.25 <= u.f['cx'] <= br + 0.25
                beyond = (u.f['top'] < bb + 0.15) if part == 'sub' else (u.f['bot'] > bt - 0.15)
                style = 'below' if (inside and beyond) else ('side' if u.f['l'] >= br - 0.35 else None)
                ratio = scale_ratio(u, r, res['c']) if (len(r.items) == 1 and r.f['h'] > 0.3 and r.kind == 'g'
                                                         and r.char.isalnum()) else None
                obs.append(('limit', {'op': 'bigop' if is_op else 'opname', 'style': style, 'ratio': ratio,
                                      'inst': u.k}))
    return obs


# --------------------------------------------------------------------------- measurement passes
def measure(bands, P, seeds_text=(1, 2, 3), seeds_math=(11, 12)):
    """measure every band (writer) and the engine's rendering of it under params P"""
    use_hand(P)
    T, M = [], []
    for bi, b in enumerate(bands):
        if b['kind'] == 'text':
            u = b.get('_ua')
            if u is None:
                u = b['_ua'] = analyze_text(b['n'], b['text'], b['xh_hint'])
            if u is None:
                T.append({'name': b['name'], 'ok': False, 'why': 'could not segment the words'})
                continue
            rs = [analyze_text(render_text(b['text'], u['xh'], s), b['text'], u['xh']) for s in seeds_text]
            rs = [r for r in rs if r is not None]
            if not rs:
                T.append({'name': b['name'], 'ok': False, 'why': 'render could not be segmented'})
                continue
            T.append({'name': b['name'], 'ok': True, 'u': u, 'r': rs, 'free': b.get('free', False)})
        else:
            res = analyze_math(b['n'], b['latex'], b['xh_hint'], seeds=seeds_math, prior=b.get('xh_prior'),
                               level=not b.get('free', False), base_prior=b.get('base_px'), pw=b.get('xh_pw', 4))
            if not res:
                M.append({'name': b['name'], 'ok': False, 'obs': [], 'why': 'no ink / nothing rendered'})
                continue
            obs = []
            for r in res:     # a written glyph = (line, glyph index): the same index on two lines is two glyphs
                obs += [(kind, dict(o, inst=(bi, o['inst']))) for kind, o in r['obs']]
            n_r = res[0]['n_render']
            n_m = len(res[0]['pairs'])
            M.append({'name': b['name'], 'ok': True, 'obs': obs, 'matched': f'{n_m}/{n_r}', 'res': res[0],
                      'xh': res[0]['xh']})
    return T, M


def _ninst(L):
    return len({o['inst'] for o in L})


def math_habit(P, key):
    v = P.get('math_' + key)
    return P[key] if v is None else v


def updates(P, T, M, ev):
    """new parameter values from one measurement pass (ev collects the evidence).  Text corrections are
    taken per line (median over the render seeds) and need >= 2 lines; formula corrections need >= 2
    distinct written glyphs (instances), so one odd glyph cannot move a parameter."""
    Q = dict(P)
    good = [t for t in T if t['ok']]
    # ---- text: letter width first (ratio of the same letters, writer vs. render)
    wr_ratio = []
    for t in good:
        u = t['u']
        per = [med(u['cw'][ch]) / max(med([med(r['cw'][ch]) for r in t['r'] if ch in r['cw']]), 0.05)
               for ch in u['cw'] if any(ch in r['cw'] for r in t['r'])]
        wr_ratio += per
    f_w = med(wr_ratio, 1.0) if len(wr_ratio) >= 8 else 1.0
    if abs(f_w - 1) < 0.03:
        f_w = 1.0
    if f_w != 1.0:
        Q['width_scale'] = clamp('width_scale', P['width_scale'] * f_w)
        ev['width_scale'] = {'letters': len(wr_ratio), 'factor': round(f_w, 3)}
        f_w = Q['width_scale'] / P['width_scale']
    dg, ds, dw_num, dw_den = [], [], 0.0, 0.0
    sd = {'w_off_sd': [], 'w_xh_cv': [], 'l_off_sd': [], 'l_size_sd': []}
    for t in good:
        u, rs = t['u'], t['r']
        g = [med(u['gaps']) - med(r['gaps']) for r in rs if u['conf'] >= 1.15 and r['conf'] >= 1.15
             and u['gaps'] and r['gaps']]
        if g:
            dg.append(med(g))
        ds.append(u['slant'] - med([r['slant'] for r in rs]))
        for r in rs:
            for wu, wr, k in zip(u['widths'], r['widths'], u['nchars']):
                if k >= 2:     # letter widths change by f_w; the rest is letter spacing
                    dw_num += (wu - wr * (1 + 0.8 * (f_w - 1))) * (k - 1)
                    dw_den += (k - 1) ** 2
        for key in sd:
            rv = med([r.get(key) for r in rs])
            if u.get(key) is not None and rv and rv > 1e-3:
                sd[key].append(u[key] / rv)
    if len(dg) >= 2:
        Q['word_space'] = clamp('word_space', P['word_space'] + med(dg))
        ev['word_space'] = {'lines': len(dg), 'delta': round(med(dg), 3)}
    if dw_den > 0 and len(good) >= 2:
        d = dw_num / dw_den
        Q['letter_space'] = clamp('letter_space', P['letter_space'] + d)
        ev['letter_space'] = {'lines': len(good), 'delta': round(d, 3)}
    if len(ds) >= 2 and abs(med(ds)) >= 1.5:
        ang = math.degrees(math.atan(P['slant'])) + med(ds)
        Q['slant'] = clamp('slant', math.tan(math.radians(ang)))
        ev['slant'] = {'lines': len(ds), 'delta_deg': round(med(ds), 1)}
    for key, par in (('w_off_sd', 'word_dy'), ('w_xh_cv', 'word_size'), ('l_off_sd', 'jit_y'),
                     ('l_size_sd', 'jit_size')):
        if len(sd[key]) >= 2:
            f = min(2.5, max(0.4, med(sd[key])))
            Q[par] = clamp(par, P[par] * f)
            ev[par] = {'lines': len(sd[key]), 'factor': round(f, 2)}
    # the writer's range of gaps around the median gap: the engine clips its own gaps to it (Haines draws every gap
    # from the range seen in the writer's sample).  Writer only: the range does not depend on the engine.
    wg = [g for t in good if t['u']['conf'] >= 1.15 for g in t['u']['gaps']]
    lg = [g for t in good for g in t['u'].get('lgaps', [])]
    for key, L, nmin in (('word_gap', wg, 8), ('letter_gap', lg, 15)):
        if len(L) >= nmin:
            m = med(L)
            lo, hi = (float(q) - m for q in np.percentile(L, [2.5, 97.5]))
            Q[key + '_lo'], Q[key + '_hi'] = clamp(key + '_lo', lo), clamp(key + '_hi', hi)
            ev[key] = {'gaps': len(L), 'range': [round(Q[key + '_lo'], 3), round(Q[key + '_hi'], 3)]}
    # how much of the word-level wobble is a smooth drift: the correlation of neighbouring words' offsets, writer
    # vs. engine (same measurement on both, so the bias of measuring around a fitted line cancels)
    def pairs(u):
        sq = u.get('w_seq') or []
        return [(a[1], b[1], b[0] - a[0]) for a, b in zip(sq, sq[1:]) if a and b]

    def corr(L):
        a, b = np.array([p[0] for p in L]), np.array([p[1] for p in L])
        return float(np.corrcoef(a, b)[0, 1]) if a.std() > 1e-6 and b.std() > 1e-6 else None
    pu = [p for t in good for p in pairs(t['u'])]
    pr = [p for t in good for r in t['r'] for p in pairs(r)]
    ru, rr = (corr(pu), corr(pr)) if len(pu) >= 10 and len(pr) >= 10 else (None, None)
    if ru is not None and rr is not None:
        k = float(np.mean([math.exp(-dx / P['drift_len']) for _, _, dx in pu]))
        n = len(pu)
        Q['drift_share'] = clamp('drift_share', P['drift_share'] + (ru - rr) / max(k, 0.3) * n / (n + 20))
        ev['drift_share'] = {'pairs': n, 'r_you': round(ru, 2), 'r_engine': round(rr, 2)}
    free = [t['u'] for t in good if t['free']]
    if len(free) >= 3:
        Q['line_tilt'] = clamp('line_tilt', float(np.std([f['slope'] for f in free])))
        ev['line_tilt'] = {'lines': len(free)}
    # ---- math
    obs = [o for m in M for o in m['obs']]

    def get(kind):
        return [o[1] for o in obs if o[0] == kind]

    def per_glyph(L, key):
        """the median over the renders of each written glyph (or line)"""
        d = {}
        for o in L:
            d.setdefault(o['inst'], []).append(o[key])
        return [med(v) for v in d.values()]
    # the letters and digits of formulas, apart from those of the sentences: many people write them wider and upright
    wd, ln = per_glyph(get('width'), 'you'), per_glyph(get('lean'), 'd')
    if len(wd) >= 12:
        f = med(wd) / med([o['engine'] for o in get('width')])
        Q['math_width_scale'] = clamp('math_width_scale', f * math_habit(P, 'width_scale'))
        ev['math_width'] = {'glyphs': len(wd), 'factor': round(f, 3)}
    if len(ln) >= 4:
        ang = math.degrees(math.atan(math_habit(P, 'slant'))) + med(ln)
        Q['math_slant'] = clamp('math_slant', math.tan(math.radians(ang)))
        ev['math_slant'] = {'lines': len(ln), 'delta_deg': round(med(ln), 1)}
    sups = [o for o in get('sup') if not o['digit']]
    subs = [o for o in get('sub') if not o['digit']]
    digs = [o for o in get('sup') + get('sub') if o['digit']]
    lets = sups + subs

    def shrunk(L, ref, k=2.0):
        """geometric blend of a group's median ratio with the overall one: few glyphs -> small say"""
        if not L:
            return ref
        n = _ninst(L)
        return float(np.exp((n * np.log(med([o['ratio'] for o in L])) + k * np.log(ref)) / (n + k)))
    if _ninst(lets) >= 2 or _ninst(digs) >= 2:
        r_all = med([o['ratio'] for o in lets]) if _ninst(lets) >= 2 else med([o['ratio'] for o in digs])
        r_sup, r_sub = shrunk(sups, r_all), shrunk(subs, r_all)
        Q['script_scale'] = clamp('script_scale', P['script_scale'] * r_sup)
        Q['script_scale2'] = clamp('script_scale', P['script_scale2'] * r_sup)
        Q['sub_factor'] = clamp('sub_factor', P['sub_factor'] * r_sub / r_sup)
        ev['script_scale'] = {'glyphs': _ninst(lets) or _ninst(digs), 'sup_factor': round(r_sup, 3),
                              'sub_factor': round(r_sub, 3)}
        if _ninst(digs) >= 2 and _ninst(lets) >= 2:
            r_dig = shrunk(digs, r_all)
            Q['script_digit'] = clamp('script_digit', P['script_digit'] * r_dig / r_all)
            ev['script_digit'] = {'glyphs': _ninst(digs), 'factor': round(r_dig / r_all, 3)}
    sup = get('sup')
    if _ninst(sup) >= 2:
        d = med([o['dbot'] for o in sup])
        for k in ('sup_min', 'sup_max', 'supsub_up'):
            Q[k] = clamp(k, P[k] + d)
        ev['sup_raise'] = {'glyphs': _ninst(sup), 'delta': round(d, 3)}
    sub = get('sub')
    if _ninst(sub) >= 2:
        d = med([o['dbot'] for o in sub])
        for k in ('sub_drop', 'sub_drop_op', 'supsub_dn'):
            Q[k] = clamp(k, P[k] - d)
        ev['sub_drop'] = {'glyphs': _ninst(sub), 'delta': round(-d, 3)}
    for kind, par in (('rel_gap', 'rel_space'), ('bin_gap', 'bin_space')):
        g = get(kind)
        if _ninst(g) >= 2:
            d = med([o['d'] for o in g])
            Q[par] = clamp(par, P[par] + d)
            ev[par] = {'gaps': _ninst(g), 'delta': round(d, 3)}
    # parentheses: only those the engine draws at its minimum height tell us about that minimum
    pa = get('paren')
    if _ninst(pa) >= 2:
        hu, hr = med([o['h_u'] for o in pa]), med([o['h_r'] for o in pa])
        Q['paren_min'] = clamp('paren_min', P['paren_min'] * hu / hr)
        Q['paren_drop'] = clamp('paren_drop', P['paren_drop'] - med([o['bot_u'] - o['bot_r'] for o in pa]))
        ev['paren'] = {'glyphs': _ninst(pa), 'height_you': round(hu, 2), 'height_engine': round(hr, 2)}
    br = get('bracket')
    if _ninst(br) >= 2:
        hu = med([o['h_u'] for o in br])
        hl = med([LIBSTAT[c][1] - LIBSTAT[c][0] for c in '[]' if c in LIBSTAT]) or med([o['h_r'] for o in br])
        if P['bracket_min'] > 0 or hu > 1.25 * hl:      # formula brackets clearly taller than the boxed glyph
            Q['bracket_min'] = clamp('bracket_min', hu * 0.97)
            Q['bracket_drop'] = clamp('bracket_drop', -med([o['bot_u'] for o in br]))
        ev['bracket'] = {'glyphs': _ninst(br), 'height_you': round(hu, 2), 'height_boxes': round(hl, 2)}
    nb = get('norm')
    if _ninst(nb) >= 2:
        Q['norm_top'] = clamp('norm_top', P['norm_top'] + med([o['dtop'] for o in nb]))
        Q['norm_bot'] = clamp('norm_bot', P['norm_bot'] - med([o['dbot'] for o in nb]))
        ev['norm'] = {'strokes': _ninst(nb)}
    ng = get('norm_gap')
    if _ninst(ng) >= 2:
        Q['norm_gap'] = clamp('norm_gap', P['norm_gap'] + med([o['d'] for o in ng]))
    fr = get('frac')
    if fr:
        rs = [o['ratio'] for o in fr if o['ratio']]
        if rs:
            Q['frac_scale'] = clamp('frac_scale', P['frac_scale'] * med(rs))
            Q['frac_scale2'] = clamp('frac_scale', P['frac_scale2'] * med(rs))
        Q['frac_gap'] = clamp('frac_gap', P['frac_gap'] + med([o['dgap'] for o in fr]))
        Q['axis'] = clamp('axis', P['axis'] + med([o['daxis'] for o in fr]))
        ev['frac'] = {'fractions': _ninst(fr)}
    bo = [o for o in get('bigop') if 0.6 <= o['ratio'] <= 1.7]       # (a sum merged with its limits is no measurement)
    if _ninst(bo) >= 2:
        Q['bigop_display'] = clamp('bigop_display', P['bigop_display'] * med([o['ratio'] for o in bo]))
        ev['bigop'] = {'glyphs': _ninst(bo), 'factor': round(med([o['ratio'] for o in bo]), 3)}
    for op, par in (('bigop', 'limits'), ('opname', 'op_limits')):
        L = [o for o in get('limit') if o['op'] == op]
        below = {o['inst'] for o in L if o['style'] == 'below'}
        side = {o['inst'] for o in L if o['style'] == 'side'}
        if len(below) + len(side) >= 2:
            Q[par] = 'side' if len(side) > len(below) else ('auto' if P[par] == 'side' else P[par])
            ev[par] = {'below': len(below), 'beside': len(side)}
        rr = [o for o in L if o['ratio'] and o['style'] == 'below' and 0.5 <= o['ratio'] <= 1.8]
        if _ninst(rr) >= 2 and op == 'bigop':
            Q['limit_scale'] = clamp('limit_scale', P['limit_scale'] * med([o['ratio'] for o in rr]))
            ev['limit_scale'] = {'glyphs': _ninst(rr)}
    return Q


SUP_K, SUP_CAP = 4, 0.3


def damp_sup_raise(P0, P, ev, k=SUP_K, cap=SUP_CAP):
    """The superscript raise rests on a handful of exponents - on a cheat sheet mostly digits after digits
    (12^2, 2^{30}), which many people write high - and the engine raises every superscript by it, also the
    ones on short letters.  Keep n/(n+k) of the measured change, at most `cap` x-heights either way."""
    e = ev.get('sup_raise')
    if not e:
        return P
    n = e.get('glyphs', 0)
    for key in ('sup_min', 'sup_max', 'supsub_up'):
        d = P[key] - P0[key]
        d2 = max(-cap, min(cap, d * n / (n + k)))
        P[key] = float(min(max(P0[key] + d2, E.HAND_RANGE[key][0]), E.HAND_RANGE[key][1]))
        if key == 'sup_min':
            e['measured'], e['applied'] = round(d, 3), round(d2, 3)
    return P


def damp_lean(P, ev, k=4):
    """the lean of a formula's few letters is a rough number (about 2 degrees either way from five formulas): keep
    n/(n+k) of its difference from the lean of the sentences"""
    if 'math_slant' in ev:
        n = ev['math_slant']['lines']
        P['math_slant'] = P['slant'] + (P['math_slant'] - P['slant']) * n / (n + k)
    return P


# style.json evidence key -> the parameters it sets (for merging an earlier calibration with a new one)
EV_PARAMS = {'width_scale': ['width_scale'], 'word_space': ['word_space'], 'letter_space': ['letter_space'],
             'slant': ['slant'], 'math_width': ['math_width_scale'], 'math_slant': ['math_slant'], 'word_dy': ['word_dy'], 'word_size': ['word_size'], 'jit_y': ['jit_y'],
             'jit_size': ['jit_size'], 'line_tilt': ['line_tilt'],
             'script_scale': ['script_scale', 'script_scale2', 'sub_factor'], 'script_digit': ['script_digit'],
             'sup_raise': ['sup_min', 'sup_max', 'supsub_up'], 'sub_drop': ['sub_drop', 'sub_drop_op', 'supsub_dn'],
             'rel_space': ['rel_space'], 'bin_space': ['bin_space'], 'paren': ['paren_min', 'paren_drop'],
             'bracket': ['bracket_min', 'bracket_drop'], 'norm': ['norm_top', 'norm_bot', 'norm_gap'],
             'frac': ['frac_scale', 'frac_scale2', 'frac_gap', 'axis'], 'bigop': ['bigop_display'],
             'limit_scale': ['limit_scale'], 'word_gap': ['word_gap_lo', 'word_gap_hi'],
             'letter_gap': ['letter_gap_lo', 'letter_gap_hi'], 'drift_share': ['drift_share']}
EV_COUNT = ('lines', 'letters', 'glyphs', 'gaps', 'strokes', 'fractions', 'pairs')


def ev_amount(e):
    for k in EV_COUNT:
        if k in e:
            return e[k]
    return e.get('below', 0) + e.get('beside', 0)


def merge_habits(P_old, ev_old, P_new, ev_new):
    """a habit measured before AND now: average of both, weighted by the amount of evidence - a short new
    session refines the earlier measurement instead of overwriting it.  Returns (params, evidence)."""
    P, ev = dict(P_new), {**ev_old, **ev_new}
    for key in set(ev_old) & set(ev_new):
        n0, n1 = ev_amount(ev_old[key]), ev_amount(ev_new[key])
        if key in ('limits', 'op_limits'):
            b = ev_old[key].get('below', 0) + ev_new[key].get('below', 0)
            sd = ev_old[key].get('beside', 0) + ev_new[key].get('beside', 0)
            P[key] = 'side' if sd > b else ('auto' if P_new[key] == 'side' else P_new[key])
            ev[key] = {'below': b, 'beside': sd}
            continue
        for par in EV_PARAMS.get(key, ()):
            if isinstance(P_old.get(par), float) and isinstance(P_new.get(par), float) and n0 + n1 > 0:
                P[par] = (n0 * P_old[par] + n1 * P_new[par]) / (n0 + n1)
        e = dict(ev_new[key])
        for k in EV_COUNT:
            if k in e:
                e[k] = n0 + n1
                break
        ev[key] = e
    return P, ev


def residuals(T, M):
    """how far the engine still is from the writer (0 = identical); in x-heights unless noted"""
    out = {}
    g = [med(t['u']['gaps']) - med([med(r['gaps']) for r in t['r'] if r['conf'] >= 1.15 and r['gaps']]) for t in T
         if t['ok'] and t['u']['gaps'] and t['u']['conf'] >= 1.15 and any(r['conf'] >= 1.15 and r['gaps'] for r in t['r'])]
    if g:
        out['word_gap'] = round(med(g), 3)
    w = []
    for t in T:
        if t['ok']:
            for r in t['r']:
                if len(r['widths']) == len(t['u']['widths']):
                    w += [wu / wr - 1 for wu, wr in zip(t['u']['widths'], r['widths']) if wr > 0.5]
    if w:
        out['word_width_%'] = round(100 * med(w), 1)
    s = [t['u']['slant'] - med([r['slant'] for r in t['r']]) for t in T if t['ok']]
    if s:
        out['slant_deg'] = round(med(s), 1)
    obs = [o for m in M for o in m['obs']]
    for kind, key in (('sup', 'ratio'), ('sub', 'ratio')):
        v = [o[1][key] for o in obs if o[0] == kind]
        if v:
            out[f'{kind}_size_ratio'] = round(med(v), 3)
    for kind in ('sup', 'sub'):
        v = [o[1]['dbot'] for o in obs if o[0] == kind]
        if v:
            out[f'{kind}_height'] = round(med(v), 3)
    for kind in ('rel_gap', 'bin_gap'):
        v = [o[1]['d'] for o in obs if o[0] == kind]
        if v:
            out[kind] = round(med(v), 3)
    v = [o[1]['h_u'] - o[1]['h_r'] for o in obs if o[0] == 'paren']
    if v:
        out['paren_height'] = round(med(v), 3)
    return out


# --------------------------------------------------------------------------- review sheet
def _crop_ink(n, pad):
    ys, xs = np.nonzero(n < THR)
    if not len(xs):
        return n
    return n[max(0, ys.min() - pad):ys.max() + pad + 1, max(0, xs.min() - pad):xs.max() + pad + 1]


def _to_xh(n, xh, XH):
    s = XH / max(xh, 1e-3)
    return cv2.resize(n, (max(1, int(n.shape[1] * s)), max(1, int(n.shape[0] * s))), interpolation=cv2.INTER_AREA)


def review_sheets(bands, P_default, P_new, out_stem, XH=34, layout=None):
    """layout: the room and sizes measured on lines of Chinese and English ({'cjk': ..., 'mixed': ...})"""
    rows = []
    for b in bands:
        if b['kind'] == 'text':
            xh = (b.get('_ua') or {}).get('xh') or b['xh_hint']
        else:
            xh = b.get('_xh') or b['xh_hint']
        you = _to_xh(_crop_ink(b['n'], int(0.4 * xh)), xh, XH)
        rend = []
        for P in (P_default, P_new):
            use_hand(P)
            if b['kind'] == 'mixed':
                E.set_style({})
                E.measured_layout(layout if P is P_new else None)
                E.limit_mixed()
                r = render_text(b['text'], XH, 5)
                E.set_style({})
            elif b['kind'] == 'text':
                r = render_text(b['text'], XH, 5)
            else:
                r, _ = render_math(b['latex'], XH, 5)
            rend.append(_crop_ink(r, int(0.4 * XH)))
        rows.append((b['name'], [('you', you), ('default', rend[0]), ('calibrated', rend[1])]))
    LW = 120
    W = LW + max(max(im.shape[1] for _, im in r) for _, r in rows) + 20
    pages, cur, H = [], [], 0
    for name, r in rows:
        h = sum(im.shape[0] + 8 for _, im in r) + 26
        if cur and H + h > 2600:
            pages.append(cur)
            cur, H = [], 0
        cur.append((name, r, h))
        H += h
    if cur:
        pages.append(cur)
    paths = []
    f, fs = HL.font(16), HL.font(13)
    for k, pg in enumerate(pages):
        Ht = sum(h for _, _, h in pg) + 10
        sheet = Image.new('RGB', (W, Ht), 'white')
        dr = ImageDraw.Draw(sheet)
        y = 6
        for name, r, h in pg:
            dr.text((8, y), name, fill=(0, 110, 0), font=f)
            y += 22
            for lab, im in r:
                g = Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8))
                sheet.paste(g.convert('RGB'), (LW, y))
                dr.text((10, y + 4), lab, fill=(200, 0, 0) if lab == 'you' else (90, 90, 90), font=fs)
                y += im.shape[0] + 8
            dr.line([(0, y), (W, y)], fill=(210, 210, 210))
            y += 4
        p = f'{out_stem}{k + 1}.png'
        sheet.save(p)
        paths.append(p)
    return paths


# --------------------------------------------------------------------------- natural glyph harvest
def gdesc(A, base, ppu, S=12):
    """glyph descriptor in x-height units: rows +2.0..-1.0 around the baseline, centred on the ink"""
    s = S / ppu
    a = cv2.resize(A.astype(np.float32), (max(1, int(round(A.shape[1] * s))), max(1, int(round(A.shape[0] * s)))),
                   interpolation=cv2.INTER_AREA)
    Hc, Wc = 3 * S, int(2.6 * S)
    c = np.zeros((Hc, Wc), np.float32)
    ys, xs = np.nonzero(a > 0.2)
    if not len(xs):
        return None
    cx = (xs.min() + xs.max()) / 2
    oy = int(round(2 * S - base * s))
    ox = int(round(Wc / 2 - cx))
    y0, x0 = max(0, oy), max(0, ox)
    y1, x1 = min(Hc, oy + a.shape[0]), min(Wc, ox + a.shape[1])
    if y1 <= y0 or x1 <= x0:
        return None
    c[y0:y1, x0:x1] = a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    c = cv2.GaussianBlur(c, (5, 5), 1.0).ravel()
    return c / (np.linalg.norm(c) + 1e-6)


class GlyphCheck:
    """does a cut-out look like the writer's own template glyph of the labelled character?"""
    SAME = [set('lI|1'), set('oO0'), set('sS'), set('cC'), set('vV'), set('wW'), set('xX×'), set('zZ'), set('uU'),
            set("'′`,"), set('.·'), set('-−_'), set('pP'), set('kK')]

    def __init__(self, libdir):
        idx = HL.load_index(libdir)
        self.d = {}
        for g in idx['glyphs']:
            if not g.get('on', True) or g['src'] in ('Y', 'G', 'N'):
                continue
            a = np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255
            v = gdesc(a, g['base'], g['ppu'])
            if v is not None:
                self.d.setdefault(g['ch'], []).append(v)
        self.chars = list(self.d)
        self.M = np.array([v for ch in self.chars for v in self.d[ch]]) if self.d else None
        self.owner = [ch for ch in self.chars for _ in self.d[ch]]

    def ok(self, ch, A, base, ppu):
        v = gdesc(A, base, ppu)
        if v is None or self.M is None or ch not in self.d:
            return False, 0.0
        sims = self.M @ v
        best = {}
        for o, s in zip(self.owner, sims):
            best[o] = max(best.get(o, -1), float(s))
        mine = best[ch]
        same = next((g for g in self.SAME if ch in g), {ch})
        rival = max((s for o, s in best.items() if o not in same), default=0.0)
        return (mine >= 0.62 and mine >= rival - 0.02), mine


def harvest(libdir, bands, source):
    """add natural glyph variants (src N) cut from labelled words / matched formula glyphs"""
    chk = GlyphCheck(libdir)
    W = HL.LibraryWriter(libdir)
    tag = f'natural:{source}'
    W.idx['glyphs'] = [g for g in W.idx['glyphs'] if not (g['src'] == 'N' and g.get('note', '').startswith(tag))]
    have = {}
    for g in W.idx['glyphs']:
        if g['src'] == 'N' and g.get('on', True):
            have[g['ch']] = have.get(g['ch'], 0) + 1
    added, rejected = 0, 0
    for b in bands:
        cand = []
        if b['kind'] == 'text':
            u = b.get('_ua')
            if not u:
                continue
            for c, ch, wi in u['labels']:
                cand.append((c, ch, float(u['base_fn'](c.cx)), u['xh']))
        else:
            res = b.get('_res')
            if not res:
                continue
            for uc, r in res['pairs']:
                if len(r.items) == 1 and r.kind == 'g' and not r.tags and r.char and r.f['h'] > 0.45 \
                        and r.char not in '()[]{}|':
                    cand.append((uc, r.char, float(res['base_fn'](uc.cx)), res['xh']))
        n = b['n']
        for c, ch, base_y, xh in cand:
            if ch in ".,;:'′`\"-_" or ch.isspace() or have.get(ch, 0) >= HARVEST_MAX:
                continue
            if ch in 'ij' and cv2.connectedComponents(c.mask.astype(np.uint8))[0] < 3:
                continue                                  # the dot was not captured
            pad = int(0.15 * xh) + 2
            y0, x0 = max(0, c.y0 - pad), max(0, c.x0 - pad)
            y1, x1 = min(n.shape[0], c.y1 + pad), min(n.shape[1], c.x1 + pad)
            m = np.zeros((y1 - y0, x1 - x0), np.uint8)
            m[c.y0 - y0:c.y1 - y0, c.x0 - x0:c.x1 - x0] = c.mask
            m = cv2.dilate(m, np.ones((3, 3), np.uint8))
            A = np.clip((0.94 - n[y0:y1, x0:x1]) / 0.8, 0, 1) * m
            ok, score = chk.ok(ch, A, base_y - y0, xh)
            if not ok:
                rejected += 1
                continue
            if W.add(ch, A, base_y - y0, xh, 'N', note=f"{tag} {b['name']}"):
                have[ch] = have.get(ch, 0) + 1
                added += 1
    W.save()
    return added, rejected


# --------------------------------------------------------------------------- inputs -> bands
def template_bands(inputs, layouts):
    """natural-writing bands of filled template pages; layouts: one layout dict or a list (pages are matched
    by page code and template-id bits, as in extract_template.py)"""
    from extract_template import identify
    layouts = layouts if isinstance(layouts, list) else [layouts]
    for L in layouts:
        L.setdefault('_pages', {pg['page']: pg for pg in L['pages']})
    bands, seen = [], set()
    for path in inputs:
        for name, gray in load_pages(path):
            n = normalize(gray)
            quad = find_markers(n)
            if quad is None:
                continue
            L, code, c = identify(n, quad, layouts)
            if L is not None and L['_pages'][code].get('kind') == 'lines':
                bands += page_bands(c, L['_pages'][code], name)
                seen.add((L['template_id'], code))
    return bands, sorted(seen)


def page_bands(c, page, src):
    out = []
    for k, ln in enumerate(page['lines']):
        x, y, w, h = ln['crop_mm']
        x0, y0, x1, y1 = (int(round(v * PX)) for v in (x, y, x + w, y + h))
        n = c[y0:y1, x0:x1].copy()
        for gy in ln['guides_mm']:                       # faint printed guide lines
            r = int(round(gy * PX)) - y0
            for rr in range(r - 3, r + 4):
                if 0 <= rr < n.shape[0]:
                    row = n[rr]
                    row[row > 0.42] = 1.0
        if (n < THR).sum() < 30:
            continue                                      # line left empty
        b = {'name': f"p{page['page']} line {k + 1}", 'n': n, 'xh_hint': ln['xh_mm'] * PX, 'src': src,
             'free': False, 'base_px': ln['base_mm'] * PX - y0}
        if ln['kind'] in ('text', 'mixed'):
            b.update(kind=ln['kind'], text=ln['text'])
        else:
            b.update(kind='math', latex=ln['latex'])
        out.append(b)
    return out


def freeform_bands(path, lines):
    name, gray = load_pages(path)[0]
    n = normalize(gray)
    ink = (n < THR).astype(np.uint8)
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    for i in range(1, cnt):                # scroll bars, page edges, ruler lines: not handwriting
        x, y, w, h, a = st[i]
        if (h > 0.3 * n.shape[0] and h > 15 * w) or (w > 0.6 * n.shape[1] and w > 25 * h) or a < 4:
            ink[lab == i] = 0
            n[lab == i] = 1.0
    rows = ink.sum(1) > max(2, 0.002 * ink.shape[1])
    runs, y = [], 0
    while y < len(rows):
        if rows[y]:
            y2 = y
            while y2 < len(rows) and rows[y2]:
                y2 += 1
            runs.append([y, y2])
            y = y2
        else:
            y += 1
    N = len(lines)
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    cy = st[:, 1] + st[:, 3] / 2.0
    # merge the closest neighbouring runs until there is one run per transcribed line
    while len(runs) > N:
        gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1)]
        i = int(np.argmin(gaps))
        runs[i] = [runs[i][0], runs[i + 1][1]]
        del runs[i + 1]
    if len(runs) != N:
        # lines touch (descenders reach the next line): use the N densest rows (line cores) instead
        hs = st[1:, 3][st[1:, 3] > 5]
        xh = float(np.percentile(hs, 30)) if len(hs) else 30.0
        prof = cv2.GaussianBlur(ink.sum(1).astype(np.float32).reshape(-1, 1), (1, 0), sigmaX=0.1,
                                sigmaY=max(1.0, xh / 3)).ravel()
        peaks, p = [], prof.copy()
        while len(peaks) < N and p.max() > 0:
            y = int(np.argmax(p))
            peaks.append(y)
            p[max(0, int(y - 1.3 * xh)):int(y + 1.3 * xh) + 1] = 0
        if len(peaks) != N:
            sys.exit(f'could not find {N} written lines in {path} (one per transcription line)')
        peaks.sort()
        cuts = [0] + [int(peaks[i] + np.argmin(prof[peaks[i]:peaks[i + 1]])) for i in range(N - 1)] + [len(prof)]
        runs = [[cuts[i], cuts[i + 1]] for i in range(N)]
        mids = np.array(peaks, float)
        line_of = {i: int(np.argmin(np.abs(mids - cy[i]))) for i in range(1, cnt)}
    else:
        line_of = {i: next((k for k, (a, b) in enumerate(runs) if a <= cy[i] < b), -1) for i in range(1, cnt)}
    bands = []
    for k, txt in enumerate(lines):
        keep = [i for i in range(1, cnt) if line_of.get(i) == k and st[i][4] >= 4]
        if not keep:
            continue
        y0 = max(0, min(st[i][1] for i in keep) - 10); y1 = min(n.shape[0], max(st[i][1] + st[i][3] for i in keep) + 10)
        x0 = max(0, min(st[i][0] for i in keep) - 10); x1 = min(n.shape[1], max(st[i][0] + st[i][2] for i in keep) + 10)
        m = np.isin(lab[y0:y1, x0:x1], keep)
        m = cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        nb = np.where(m, n[y0:y1, x0:x1], 1.0)
        t = txt.strip()
        bd = {'name': f'{os.path.basename(path)} line {k + 1}', 'n': nb, 'src': name, 'free': True}
        if t.startswith('$') and t.endswith('$') and len(t) > 2:
            bd.update(kind='math', latex=t.strip('$').strip())
        else:
            bd.update(kind='mixed' if any(map(E.is_han, t)) else 'text', text=t)
        bands.append(bd)
    return bands


# --------------------------------------------------------------------------- main entry
def calibrate(libdir, bands, source, harvest_glyphs=True, keep=False, dry=False, log=print):
    if not bands:
        log('calibration: no natural-writing lines found')
        return None
    E.set_style({})
    lib = E.Lib(libdir)
    E.set_library(lib, calibrated=False)
    LIBSTAT.clear()
    LIBSTAT.update(HL.char_stats(libdir))
    P0 = dict(E.DEFAULT_HAND)
    old = {}
    if keep and os.path.exists(os.path.join(libdir, 'style.json')):
        try:
            old = json.load(open(os.path.join(libdir, 'style.json'), encoding='utf-8'))
        except (ValueError, OSError):
            old = {}
    if keep and lib.hand:
        P0.update(lib.hand)
    everything = bands                                   # lines of Chinese and English are measured afterwards
    mixed = [b for b in bands if b['kind'] == 'mixed']
    bands = [b for b in bands if b['kind'] != 'mixed']
    # x-height hints: free-form pages have none -> take the median of the text lines first
    for b in bands:
        if b.get('xh_hint') is None and b['kind'] == 'text':
            hs = [c.h for c in clusters(b['n'], 30) if c.h > 8]
            b['xh_hint'] = float(np.percentile(hs, 30)) if hs else 30.0
            u = analyze_text(b['n'], b['text'], b['xh_hint'])
            if u:
                b['xh_hint'] = u['xh']
    tx = [b['xh_hint'] for b in bands if b['kind'] == 'text' and b.get('xh_hint')]
    for b in bands:
        if b.get('xh_hint') is None:
            b['xh_hint'] = med(tx, 40.0)
    # x-height prior for formulas: the text lines written at the same scale (template pages share one
    # scale; a free-form image only with itself).  Measured x-heights are thresholded ink heights while the
    # engine's unit is the writer's x-letter box: render each text line once at a known unit to convert.
    for b in bands:
        if b['kind'] == 'text' and b.get('_ua') is None:
            b['_ua'] = analyze_text(b['n'], b['text'], b['xh_hint'])
    use_hand(P0)
    units = {}
    for b in bands:
        u = b.get('_ua')
        if b['kind'] == 'text' and u:
            r = analyze_text(render_text(b['text'], u['xh'], 1), b['text'], u['xh'])
            if r and r['xh'] > 0:
                units.setdefault(b['src'] if b.get('free') else 'template', []).append(u['xh'] * u['xh'] / r['xh'])
    for b in bands:
        if b['kind'] == 'math':
            b['xh_prior'] = med(units.get(b['src'] if b.get('free') else 'template', []))
            if b['xh_prior']:
                b['xh_hint'] = b['xh_prior']
    # one writer, one size: pool the per-glyph x-height estimates of all formulas of a page group
    # (single glyphs vary +-15% around the writer's median, a whole page of them does not)
    pool = {}
    use_hand(P0)
    for b in bands:
        if b['kind'] == 'math':
            res = analyze_math(b['n'], b['latex'], b['xh_hint'], prior=b.get('xh_prior'),
                               level=not b.get('free', False), base_prior=b.get('base_px'))
            if res:
                pool.setdefault(b['src'] if b.get('free') else 'template', []).extend(res[0]['xh_samples'])
    for b in bands:
        smp = pool.get(b['src'] if b.get('free') else 'template', [])
        if b['kind'] == 'math' and len(smp) >= 8:
            b['xh_prior'] = b['xh_hint'] = med(smp)
            b['xh_pw'] = 10
    log(f'calibration: {sum(b["kind"] == "text" for b in bands)} sentence lines, '
        f'{sum(b["kind"] == "math" for b in bands)} formulas' +
        (f', {len(mixed)} lines of Chinese and English' if mixed else ''))
    P, ev = dict(P0), {}
    for it in range(3 if bands else 1):
        T, M = measure(bands, P)
        if it == 0:
            res0 = residuals(T, M)
            for t in T:
                if not t['ok']:
                    log(f"   {t['name']}: skipped ({t['why']})")
            for m in M:
                log(f"   {m['name']}: " + (f"{m['matched']} glyphs matched, {len(m['obs'])} measurements"
                                         if m['ok'] else f"skipped ({m.get('why')})"))
        P = updates(P, T, M, ev)
    P = damp_lean(damp_sup_raise(P0, P, ev), ev)
    if old.get('evidence'):
        P, ev = merge_habits(P0, old['evidence'], P, ev)
    T, M = measure(bands, P)
    res1 = residuals(T, M)
    for b, m in zip([b for b in bands if b['kind'] == 'math'], M):
        if m.get('ok'):
            b['_res'], b['_xh'] = m['res'], m['xh']
    changed = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in P.items() if P[k] != E.DEFAULT_HAND[k]}
    log('measured habits (default -> yours):')
    for k, v in changed.items():
        dv = E.DEFAULT_HAND[k]
        log(f'   {k:16s} {round(dv, 3) if isinstance(dv, float) else dv or "as text"!s:>7} -> {v}')
    log('remaining difference engine vs. you, before -> after: ' +
        ', '.join(f'{k} {res0.get(k)} -> {res1.get(k)}' for k in res1))
    layout = {k: old[k] for k in ('cjk', 'mixed') if old.get(k)}
    if mixed:
        for b in mixed:
            if b.get('xh_hint') is None:
                b['xh_hint'] = med(units.get(b['src'], []), 40.0)
        layout, ev_mixed = measure_mixed(mixed, P, layout, old.get('evidence', {}), med(units.get('template', [])), log)
        ev = {**ev, **ev_mixed}
    if dry:
        return P
    os.makedirs(os.path.join(libdir, 'review'), exist_ok=True)
    os.makedirs(os.path.join(libdir, 'natural'), exist_ok=True)
    bands = everything
    lines = [{'name': b['name'], 'kind': b['kind'], 'content': b.get('text', b.get('latex'))} for b in bands]
    style = {'version': 1, 'created': datetime.datetime.now().isoformat(timespec='seconds'),
             'source': '+'.join(x for x in (old.get('source'), source) if x),
             'params': changed, **layout, 'evidence': {**old.get('evidence', {}), **ev},
             'residual_before': res0, 'residual_after': res1, 'lines': old.get('lines', []) + lines}
    json.dump(style, open(os.path.join(libdir, 'style.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rep = {'text': [{k: v for k, v in t.items() if k in ('name', 'ok', 'why')} |
                    ({'slant_you': round(t['u']['slant'], 1), 'word_gap_you': round(med(t['u']['gaps'], 0), 3),
                      'xh_px': round(t['u']['xh'], 1)} if t['ok'] else {}) for t in T],
           'math': [{'name': m['name'], 'ok': m['ok'], 'matched': m.get('matched'),
                     'measurements': len(m['obs'])} for m in M]}
    json.dump(rep, open(os.path.join(libdir, 'review', 'calibration_report.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    # the writer's real lines (style reference for image generation); earlier lines are kept when refining
    k0 = len(old.get('lines', [])) if keep else 0
    for k, b in enumerate(bands):
        im = _crop_ink(b['n'], 6)
        Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).save(
            os.path.join(libdir, 'natural', f"{b['kind']}_{k0 + k + 1:02d}.png"))
    sheets = review_sheets(bands, dict(E.DEFAULT_HAND), P, os.path.join(libdir, 'review', 'calibration'), layout=layout)
    log('review (you / default / calibrated): ' + ', '.join(sheets))
    if harvest_glyphs:
        use_hand(P)
        a, r = harvest(libdir, bands, source)
        log(f'natural glyph variants added: {a} (rejected by the shape check: {r})')
        if a:
            import hwcs_align as AL
            AL.normalize(libdir, log=log)
    log(f'wrote {os.path.join(libdir, "style.json")} - render_sheet.py applies it automatically')
    return P


def measure_mixed(bands, P, layout, evidence, xh=None, log=print):
    """lines that mix Chinese and English (hwcs_mixed.py) -> (style.json sections "cjk" and "mixed", their evidence);
    layout, evidence: from earlier sessions"""
    import hwcs_mixed as MX
    new, ev = MX.measure(bands, P, layout, LIBSTAT, render_text, desc, xh, log)
    out, ev = MX.merge(layout, evidence, new, ev)
    log('between Chinese and English (default -> yours): ' +
        (', '.join(f'{s}.{k} {E.DEFAULT_STYLE[s][k]} -> {v}' for s in out for k, v in out[s].items())
         or 'too few places to measure'))
    return out, ev


def saved_bands(libdir, style):
    """the writer's lines kept in the library (natural/*.png, their texts in style.json)"""
    out = []
    for k, ln in enumerate(style.get('lines', [])):
        path = os.path.join(libdir, 'natural', f"{ln['kind']}_{k + 1:02d}.png")
        if os.path.exists(path):
            n = np.asarray(Image.open(path).convert('L')).astype(np.float32) / 255
            out.append({'name': ln['name'], 'kind': ln['kind'], 'n': n, 'src': 'saved', 'free': False,
                        'latex' if ln['kind'] == 'math' else 'text': ln['content']})
    return out


def measure_missing(libdir, log=print):
    """habits an earlier version did not measure, from the lines kept in the library; the others stay as they are"""
    path = os.path.join(libdir, 'style.json')
    if not os.path.exists(path):
        sys.exit(f'{path} not found: this library was never calibrated')
    style = json.load(open(path, encoding='utf-8'))
    bands = saved_bands(libdir, style)
    E.set_style({})
    E.set_library(E.Lib(libdir), calibrated=False)
    LIBSTAT.clear()
    LIBSTAT.update(HL.char_stats(libdir))
    P0 = {**E.DEFAULT_HAND, **{k: v for k, v in style['params'].items() if k in E.DEFAULT_HAND}}
    xhs = []
    for b in bands:
        if b['kind'] == 'text':
            hs = [c.h for c in clusters(b['n'], 30) if c.h > 8]
            u = analyze_text(b['n'], b['text'], float(np.percentile(hs, 30)) if hs else 30.0)
            xhs += [u['xh']] if u else []
    mixed = [b for b in bands if b['kind'] == 'mixed']
    bands = [b for b in bands if b['kind'] == 'math']
    for b in bands:
        b['xh_hint'] = med(xhs, 35.0)
        b['xh_prior'] = med(xhs)
    P, new = dict(P0), {}
    for _ in range(3):
        ev = {}
        Q = updates(P, [], measure(bands, P, seeds_math=(11, 12, 13, 14))[1], ev)
        new = {k: e for k, e in ev.items() if k not in style.get('evidence', {})}
        for key in new:
            for par in EV_PARAMS.get(key, ()):
                P[par] = Q[par]
    damp_lean(P, new)
    changed = {k: round(v, 4) if isinstance(v, float) else v for k, v in P.items() if v != P0[k]}
    log('measured from the saved lines: ' + (', '.join(f'{k} {v}' for k, v in changed.items()) or 'nothing new'))
    if mixed and not style.get('mixed'):
        layout, ev = measure_mixed(mixed, P, {}, {}, med(xhs), log)
        style.update(layout)
        new.update(ev)
        changed.update({f'{s}.{k}': v for s in layout for k, v in layout[s].items()})
    if changed:
        style['params'].update({k: v for k, v in changed.items() if '.' not in k})
        style.setdefault('evidence', {}).update(new)
        json.dump(style, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return changed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('inputs', nargs='*', help='filled natural-writing pages of a template (PDF/PNG/JPG, any order)')
    ap.add_argument('--library', required=True)
    ap.add_argument('--layout', action='append', default=None,
                    help='layout JSON of the filled template (repeatable); default: the built-in templates')
    ap.add_argument('--freeform', action='append', default=[], help='photo/scan of notes (repeatable)')
    ap.add_argument('--text', action='append', default=[], help='transcription for each --freeform image, in order')
    ap.add_argument('--no-harvest', action='store_true', help='do not add natural glyph variants')
    ap.add_argument('--keep', action='store_true', help="start from the library's current style.json")
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--missing', action='store_true',
                    help='only measure habits style.json lacks, from the lines kept in the library')
    a = ap.parse_args()
    if a.missing:
        measure_missing(a.library)
        return
    bands, src = [], []
    if a.inputs:
        layouts = [json.load(open(p, encoding='utf-8'))
                   for p in (a.layout or [p for p in DEFAULT_LAYOUTS if os.path.exists(p)])]
        b, seen = template_bands(a.inputs, layouts)
        if not seen:
            print('!! no natural-writing template page found in', ', '.join(a.inputs),
                  '(wrong --layout? a generated template needs its own *_layout.json)')
        bands += b
        src += [os.path.basename(p) for p in a.inputs]
    if len(a.text) != len(a.freeform):
        sys.exit('give one --text transcription per --freeform image')
    for img, txt in zip(a.freeform, a.text):
        lines = [ln.rstrip('\n') for ln in open(txt, encoding='utf-8') if ln.strip() and not ln.startswith('#')]
        bands += freeform_bands(img, lines)
        src.append(os.path.basename(img))
    if not bands:
        sys.exit('nothing to calibrate from')
    calibrate(a.library, bands, '+'.join(src), harvest_glyphs=not a.no_harvest, keep=a.keep, dry=a.dry_run)


if __name__ == '__main__':
    main()
