#!/usr/bin/env python3
"""Write the simplified Chinese characters a library lacks in the writer's style, with SDT (sdt_write.py).

  han_fill.py plan   --library LIB --content content.md --out DIR     what SDT writes, what the writer writes
  han_fill.py write  DIR --sdt SDT_DIR [--device cpu|mps|cuda]        run the model (about 0.2 s a character)
  han_fill.py ingest DIR --library LIB                                into the library, and the review sheet
  han_fill.py fill   --library LIB --content content.md --out DIR --sdt SDT_DIR       all three

SDT knows the 6,763 simplified characters of GB 2312.  Asked for anything else it draws a wrong character that looks
like a real one, so everything outside that table goes to the list the writer writes by hand (DIR/by_hand.txt).  In
the table about 1 rare character in 10 comes out wrong, common ones hardly ever: look at DIR/review*.png and disable
the wrong ones; the next plan puts them on the writer's list.

It needs 15 different Chinese characters in the writer's own hand as references.  The glyphs are source "G" with the
note "SDT"; as soon as the writer's own copy of a character is in the library, the engine uses only that one.

SDT_DIR holds sdt/ (the authors' repository), weights/*.pth and data/Chinese_content.pkl, and may hold .venv/ with
torch.  Neither the weights nor the characters may go into anything published or sold: the training data is for
academic use only.
"""
import argparse, glob, json, os, subprocess, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_engine as E
import hwcs_lib as HL

N_REFS = 15                  # reference characters SDT takes
REF_SIDE, REF_MARGIN = 64, 4   # its reference pictures: a one-pixel line, as in the authors' style samples
PPU = 100                    # pixels per x-height of the glyphs made here


# --------------------------------------------------------------------------- characters
def in_table(ch):
    """True for the 6,763 characters SDT was trained on (the Han characters of GB 2312)"""
    try:
        b = ch.encode('gb2312')
    except UnicodeEncodeError:
        return False
    return len(b) == 2 and 0xB0 <= b[0] <= 0xF7


def rare(ch):
    """a character of GB 2312's second level: SDT gets about 1 in 10 of these wrong, of the first level hardly any"""
    return in_table(ch) and ch.encode('gb2312')[0] >= 0xD8


def split_missing(counts, idx):
    """{Han character: count} and a library index -> (SDT writes, the writer writes, already filled by SDT)"""
    own, filled, refused = set(), set(), set()
    for g in idx['glyphs']:
        on = g.get('on', True)
        if HL.is_sdt(g):
            (filled if on else refused).add(g['ch'])
        elif on and g['src'] not in 'GY':
            own.add(g['ch'])
    need = [ch for ch in sorted(counts, key=lambda c: (-counts[c], c)) if ch not in own]
    sdt = [ch for ch in need if in_table(ch) and ch not in filled and ch not in refused]
    hand = [ch for ch in need if not in_table(ch) or (ch in refused and ch not in filled)]
    return sdt, hand, [ch for ch in need if ch in filled]


# --------------------------------------------------------------------------- shapes
def thin(m):
    """Guo-Hall thinning -> the centre lines, one pixel wide (short slanted dots keep their length)"""
    a = np.pad(m.astype(np.uint8), 1)
    hit = True
    while hit:
        hit = False
        for s in (0, 1):
            p2, p3, p4, p5, p6, p7, p8, p9 = (np.roll(a, d, (0, 1)) for d in
                                              ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1)))
            c = ((1 - p2) & (p3 | p4)) + ((1 - p4) & (p5 | p6)) + ((1 - p6) & (p7 | p8)) + ((1 - p8) & (p9 | p2))
            n = np.minimum((p9 | p2) + (p3 | p4) + (p5 | p6) + (p7 | p8), (p2 | p3) + (p4 | p5) + (p6 | p7) + (p8 | p9))
            t = ((p6 | p7 | (1 - p9)) & p8) if s == 0 else ((p2 | p3 | (1 - p5)) & p4)
            k = (a == 1) & (c == 1) & (n >= 2) & (n <= 3) & (t == 0)
            if k.any():
                a[k] = 0
                hit = True
    return a[1:-1, 1:-1] > 0


def drop_corners(a):
    """a line drawn point by point, without the corner pixels of its stairs (its ends stay)"""
    a = np.pad(a.astype(np.uint8), 1)
    for y, x in np.argwhere(a):
        n, e, s, w = a[y - 1, x], a[y, x + 1], a[y + 1, x], a[y, x - 1]
        if ((n and e and not (s or w or a[y + 1, x - 1])) or (e and s and not (n or w or a[y - 1, x - 1])) or
                (s and w and not (n or e or a[y - 1, x + 1])) or (w and n and not (s or e or a[y + 1, x + 1]))):
            a[y, x] = 0
    return a[1:-1, 1:-1] > 0


def prune(sk, k):
    """drop the spurs shorter than k pixels that thinning leaves at stroke ends and corners"""
    sk = sk.astype(np.uint8)
    ends = np.argwhere((sk == 1) & (cv2.filter2D(sk, -1, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT) == 2))
    for y, x in ends:
        path = [(int(y), int(x))]
        while len(path) <= k:
            y, x = path[-1]
            near = [(y + a, x + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a or b) and
                    0 <= y + a < sk.shape[0] and 0 <= x + b < sk.shape[1] and sk[y + a, x + b] and
                    (y + a, x + b) not in path[-3:]]
            if len(near) != 1:
                break
            path.append(near[0])
        else:
            continue
        if len(near) > 1:                          # it runs into another stroke: a spur
            for p in path[:-1]:
                sk[p] = 0
    return sk > 0


def centre_line(alpha, side=200):
    """glyph bitmap -> points [x, y] of its centre lines, longest side of the ink = 1, from its top left corner"""
    ys, xs = np.where(alpha > 0.4)
    if len(ys) == 0:
        return None
    a = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = side / max(a.shape)
    a = cv2.resize(a, (max(3, round(a.shape[1] * k)), max(3, round(a.shape[0] * k))),
                   interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR) > 0.4
    pen = 2 * float(np.percentile(cv2.distanceTransform(np.pad(a, 1).astype(np.uint8), cv2.DIST_L2, 3)[1:-1, 1:-1][a], 90))
    p = np.argwhere(prune(thin(a), int(0.6 * pen)))[:, ::-1].astype(np.float32)
    if len(p) < 2:
        return None
    p -= p.min(0)
    return p / max(float(p.max()), 1.0)


def reference_picture(p):
    """centre-line points -> the picture SDT was trained on: white, a one-pixel black line, the longest side filling
    the box.  (A wider line makes it join every character into one stroke.)"""
    room = REF_SIDE - 1 - 2 * REF_MARGIN
    q = (p * room + REF_MARGIN + (1 - p.max(0)) * room / 2).round().astype(int)
    a = np.zeros((REF_SIDE, REF_SIDE), bool)
    a[q[:, 1], q[:, 0]] = True
    return np.where(drop_corners(a), 0, 255).astype(np.uint8)


def dense(strokes, step):
    """the strokes' points close enough together to look continuous"""
    out = []
    for s in strokes:
        s = np.asarray(s, np.float32)
        out.append(s[:1])
        for a, b in zip(s[:-1], s[1:]):
            n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
            out.append(a + (b - a) * np.linspace(0, 1, n + 1)[1:, None])
    return np.vstack(out)


def smooth(s, step=4.0, corner=60.0):
    """a stroke's points (pixels) as a curve through them; SDT gives a few points a stroke, and at a real corner (a
    turn of more than `corner` degrees) the curve keeps it"""
    s = np.asarray(s, np.float32)
    s = s[np.r_[True, np.hypot(*np.diff(s, axis=0).T) > 0.5]]
    if len(s) < 3:
        return s
    d = np.diff(s, axis=0)
    n = np.hypot(d[:, 0], d[:, 1])
    u = d / n[:, None]
    soft = (u[:-1] * u[1:]).sum(1) > np.cos(np.radians(corner))
    mid = u[:-1] + u[1:]
    mid /= np.maximum(np.hypot(mid[:, 0], mid[:, 1]), 1e-6)[:, None]
    a = np.vstack([u[:1], np.where(soft[:, None], mid, u[1:])]) * n[:, None]       # directions leaving the points ...
    b = np.vstack([np.where(soft[:, None], mid, u[:-1]), u[-1:]]) * n[:, None]     # ... and arriving at the next ones
    out = [s[:1]]
    for i in range(len(d)):
        t = np.linspace(0, 1, max(1, int(np.ceil(n[i] / step))) + 1)[1:, None]
        out.append((2 * t ** 3 - 3 * t ** 2 + 1) * s[i] + (t ** 3 - 2 * t ** 2 + t) * a[i] +
                   (3 * t ** 2 - 2 * t ** 3) * s[i + 1] + (t ** 3 - t ** 2) * b[i])
    return np.vstack(out)


# --------------------------------------------------------------------------- the writer
def own_han(libdir, idx=None):
    """{character: [index entries]} of the Han characters in the writer's own hand"""
    out = {}
    for g in (idx or HL.load_index(libdir))['glyphs']:
        if g.get('on', True) and g['src'] not in 'GY' and E.is_han(g['ch']):
            out.setdefault(g['ch'], []).append(g)
    return out


def load_alpha(libdir, g):
    return np.asarray(Image.open(os.path.join(libdir, g['file'])).convert('L')).astype(np.float32) / 255


def reference_sets(libdir, own, nsets, seed=0):
    """nsets times 15 of the writer's characters, each set spread from simple to complex: another set gives another
    version of every character -> [(characters, pictures)]"""
    rng = np.random.default_rng(seed)
    lines = {}
    for ch in sorted(own):
        g = own[ch][int(rng.integers(len(own[ch])))]
        p = centre_line(load_alpha(libdir, g))
        if p is not None:
            lines[ch] = p
    if len(lines) < N_REFS:
        return []
    order = sorted(lines, key=lambda c: (len(lines[c]), c))
    out = []
    for _ in range(nsets):
        cuts = [round(i * len(order) / N_REFS) for i in range(N_REFS + 1)]
        cs = [order[int(rng.integers(a, b))] for a, b in zip(cuts, cuts[1:])]
        if cs not in [c for c, _ in out]:
            out.append((cs, [reference_picture(lines[c]) for c in cs]))
    return out


def writer_measures(libdir, own):
    """(size, lift, pen) of the writer's Han characters: ink size and the height of the ink's centre against the
    printed character (x-heights per em, x-heights), pen width in x-heights"""
    size, lift, pen = [], [], []
    for ch, gs in own.items():
        r = E.printed_box(ch)
        if r is None or min(r[:2]) < 0.3:                  # 一 and the like say little about the size
            continue
        for g in gs:
            m = HL.glyph_metrics(libdir, g)
            if m is None:
                continue
            bottom, top, w = m
            k = float(np.sqrt(max(w * (top - bottom), 1e-6) / (r[0] * r[1])))
            size.append(k)
            lift.append((bottom + top) / 2 - k * (r[2] + r[1] / 2))
            v = E.make_var(ch, load_alpha(libdir, g), g['base'], g['ppu'])
            if E.var_pen(v):
                pen.append(E.var_pen(v) / g.get('ppu0', g['ppu']))
    if not size:
        return None
    return float(np.median(size)), float(np.median(lift)), float(np.median(pen)) if pen else E.PEN_DEFAULT


def draw(strokes, ch, measures, ppu=PPU):
    """SDT's strokes -> (alpha, baseline row) in the writer's size, height and pen.  SDT writes every character at one
    size; how large and how high this one sits comes from print, scaled to the writer"""
    size, lift, pen = measures
    p = dense(strokes, 0.02)
    lo, wh = p.min(0), np.maximum(np.ptp(p, 0), 1e-3)
    r = E.printed_box(ch) or (0.85, 0.85, -0.05)
    w, h = r[0] * size, r[1] * size
    if min(wh) / max(wh) > 0.15 and min(w, h) / max(w, h) > 0.15:
        k = float(np.sqrt(w * h / (wh[0] * wh[1])))
    else:
        k = max(w, h) / float(max(wh))
    S = 4                                          # drawn four times larger, then averaged
    k *= ppu * S
    rad = pen * ppu * S / 2
    pad = int(np.ceil(rad / S + 2)) * S
    q = [(np.asarray(s, np.float32) - lo) * k + pad for s in strokes]
    W, H = ((int(np.ceil(v * k / S)) * S + 2 * pad) for v in wh)
    m = np.zeros((H, W), np.uint8)
    for s in q:
        cv2.polylines(m, [np.round(smooth(s) * 16).astype(np.int32)], False, 255, max(1, round(2 * rad)), cv2.LINE_AA, 4)
    a = m.reshape(H // S, S, W // S, S).mean((1, 3)).astype(np.float32) / 255
    centre = pad + wh[1] * k / 2                   # the ink's middle row, S times larger
    return a, centre / S + (size * (r[2] + r[1] / 2) + lift) * ppu


# --------------------------------------------------------------------------- commands
def han_counts(content, config=None, figures=()):
    """{Han character: times on the sheet}"""
    import plan_template as PT
    import render_sheet as RS
    cfg = RS.load_cfg(config)
    E.set_style(cfg)
    d = os.path.dirname(os.path.abspath(content))
    E.FIG_DIRS[:] = list(figures) + [d, os.path.join(d, 'figures')]
    freq, _ = PT.inventory(E.load_blocks(content), cfg, RS.Geometry(cfg))
    return {ch: n for ch, n in freq.items() if E.is_han(ch)}


def cmd_plan(a):
    counts = han_counts(a.content, a.config, a.figures) if a.content else {}
    for ch in a.chars or '':
        if E.is_han(ch):
            counts.setdefault(ch, 1)
    idx = HL.load_index(a.library)
    sdt, hand, filled = split_missing(counts, idx)
    os.makedirs(a.out, exist_ok=True)
    for f in ('job.json', 'strokes.json'):         # of an earlier plan
        if os.path.exists(os.path.join(a.out, f)):
            os.remove(os.path.join(a.out, f))
    open(os.path.join(a.out, 'by_hand.txt'), 'w', encoding='utf-8').write(''.join(hand))
    print(f'Chinese characters on the sheet: {len(counts)} different, {sum(counts.values())} in total; '
          f'{len(counts) - len(sdt) - len(hand) - len(filled)} in the writer\'s own hand'
          + (f', {len(filled)} written by SDT before' if filled else ''))
    if hand:
        print(f'  BY HAND ({len(hand)}): {"".join(hand)}\n    outside SDT\'s table, or its version was disabled: '
              f'hwcs.py supplement --chars "{"".join(hand)}"')
    if not sdt:
        print('  nothing for SDT to write')
        return False
    own = own_han(a.library, idx)
    sets = reference_sets(a.library, own, a.variants)
    if not sets:
        ask = [ch for ch in sdt if min(E.printed_box(ch)[:2]) >= 0.3][:N_REFS + 5 - len(own)]
        raise SystemExit(f'SDT needs {N_REFS} different Chinese characters in the writer\'s own hand as references; the '
                         f'library has {len(own)}. The most useful ones for this sheet: hwcs.py supplement --chars '
                         f'"{"".join(ask)}"')
    job = {'sets': [{'refs': [p.tolist() for p in pics], 'ref_chars': ''.join(cs),
                     'chars': ''.join(ch for ch in sdt if counts[ch] > k)} for k, (cs, pics) in enumerate(sets)]}
    job['sets'] = [s for s in job['sets'] if s['chars']]
    json.dump(job, open(os.path.join(a.out, 'job.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    n = sum(len(s['chars']) for s in job['sets'])
    print(f'  SDT ({len(sdt)} characters, {n} glyphs): {"".join(sdt[:80])}{"..." if len(sdt) > 80 else ""}')
    for s in job['sets']:
        print(f'    references: {s["ref_chars"]}')
    return True


def find_sdt(d):
    """(python, repository, checkpoint, content table) of an SDT folder"""
    d = os.path.abspath(os.path.expanduser(d))
    ck = sorted(glob.glob(os.path.join(d, 'weights', '*.pth')))
    repo, content = os.path.join(d, 'sdt'), os.path.join(d, 'data', 'Chinese_content.pkl')
    gone = [n for n, ok in (('sdt/models/model.py', os.path.exists(os.path.join(repo, 'models', 'model.py'))),
                            ('weights/*.pth', ck), ('data/Chinese_content.pkl', os.path.exists(content))) if not ok]
    if gone:
        raise SystemExit(f'--sdt {d}: no {", ".join(gone)}')
    py = os.path.join(d, '.venv', 'bin', 'python')
    return py if os.path.exists(py) else sys.executable, repo, ck[-1], content


def cmd_write(a):
    job = os.path.join(a.dir, 'job.json')
    if not os.path.exists(job):
        raise SystemExit(f'{job} not found: han_fill.py plan first')
    py, repo, ck, content = find_sdt(a.sdt)
    r = subprocess.run([py, os.path.join(HERE, 'sdt_write.py'), repo, ck, content, job,
                        os.path.join(a.dir, 'strokes.json'), '--device', a.device])
    if r.returncode:
        raise SystemExit('sdt_write.py failed')


def cmd_ingest(a):
    f = os.path.join(a.dir, 'strokes.json')
    if not os.path.exists(f):
        raise SystemExit(f'{f} not found: han_fill.py write first')
    got = json.load(open(f, encoding='utf-8'))['sets']
    refs = [s['ref_chars'] for s in json.load(open(os.path.join(a.dir, 'job.json'), encoding='utf-8'))['sets']]
    idx = HL.load_index(a.library)
    m = writer_measures(a.library, own_han(a.library, idx))
    if m is None:
        raise SystemExit('no Chinese characters in the writer\'s own hand to measure size and pen from')
    have = {(g['ch'], g.get('note')) for g in idx['glyphs']}
    W = HL.LibraryWriter(a.library)
    rows = []
    for cs, chars in zip(refs, got):
        note = f'{HL.SDT_NOTE}, references {cs}'
        for ch, st in chars.items():
            if not st or not in_table(ch) or (ch, note) in have:
                continue
            alpha, base = draw(st, ch, m)
            gid = W.add(ch, alpha, base, PPU, 'G', note=note)
            if gid:
                rows.append((ch, gid))
    W.save()
    print(f'added {len(rows)} glyphs written by SDT (size {m[0]:.2f} x-heights per em, pen {m[2]:.3f})')
    if rows:
        paths = review_sheet(a.library, rows, os.path.join(a.dir, 'review.png'))
        n = len({ch for ch, _ in rows if rare(ch)})
        print(f'REVIEW: {", ".join(paths)} - printed (grey) above written (blue)' +
              (f'; the {n} rare characters come first, in orange: most mistakes are there' if n else ''))
        print('  a wrong or unreadable one: libtool.py disable LIB ID ...  - the next plan lists the character for the '
              'writer to write by hand')
    return rows


def review_sheet(libdir, rows, out, cols=16, cell=92, per_page=8):
    """every new glyph under the printed character, the rare characters first.  (The distance to the printed shape does
    not find the wrong ones: they look like other characters, not like bad ones.  Somebody has to look.)"""
    by = {g['id']: g for g in HL.load_index(libdir)['glyphs']}
    rows = sorted(rows, key=lambda r: not rare(r[0]))
    small = HL.font(13)
    H = 2 * cell + 26

    def tile(a, color):
        k = (cell - 12) / max(max(a.shape), 1)
        im = cv2.resize(a, (max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), interpolation=cv2.INTER_AREA)
        t = Image.new('RGB', (cell, cell), 'white')
        t.paste(Image.new('RGB', im.shape[::-1], color), ((cell - im.shape[1]) // 2, (cell - im.shape[0]) // 2),
                Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)))
        return t
    paths, n = [], cols * per_page
    for k in range(0, len(rows), n):
        part = rows[k:k + n]
        sheet = Image.new('RGB', (cols * cell, ((len(part) - 1) // cols + 1) * H), 'white')
        d = ImageDraw.Draw(sheet)
        for i, (ch, gid) in enumerate(part):
            x, y = i % cols * cell, i // cols * H
            color = (220, 110, 0) if rare(ch) else (20, 60, 150)
            r = E.printed(ch)
            if r is not None:
                sheet.paste(tile(r[0], (150, 150, 150)), (x, y + 20))
            sheet.paste(tile(load_alpha(libdir, by[gid]), color), (x, y + 20 + cell))
            d.text((x + 6, y + 3), gid, fill=color, font=small)
            d.line([(x, y), (x + cell, y)], fill=(225, 225, 225))
        p = out if len(rows) <= n else f'{os.path.splitext(out)[0]}_{k // n + 1}.png'
        sheet.save(p)
        paths.append(p)
    return paths


def cmd_fill(a):
    a.dir = a.out
    if cmd_plan(a):
        cmd_write(a)
        cmd_ingest(a)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('plan', 'fill'):
        p = sp.add_parser(name)
        p.add_argument('--library', required=True)
        p.add_argument('--content')
        p.add_argument('--config')
        p.add_argument('--figures', action='append', default=[])
        p.add_argument('--chars', help='also these characters')
        p.add_argument('--out', required=True)
        p.add_argument('--variants', type=int, default=2, help='versions of a character that appears more than once')
        if name == 'plan':
            continue
        p.add_argument('--sdt', required=True, help='SDT folder: sdt/, weights/*.pth, data/Chinese_content.pkl')
        p.add_argument('--device', default='cpu')
    p = sp.add_parser('write')
    p.add_argument('dir')
    p.add_argument('--sdt', required=True)
    p.add_argument('--device', default='cpu')
    p = sp.add_parser('ingest'); p.add_argument('dir'); p.add_argument('--library', required=True)
    a = ap.parse_args()
    {'plan': cmd_plan, 'write': cmd_write, 'ingest': cmd_ingest, 'fill': cmd_fill}[a.cmd](a)


if __name__ == '__main__':
    main()
