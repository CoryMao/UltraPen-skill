#!/usr/bin/env python3
"""Extract glyphs from a FILLED handwriting template into a glyph library - fully automatic.

  python3 extract_template.py filled.pdf [page2.jpg ...] --library my_lib
          [--layout hwcs/template/template_layout.json ...] [--fresh] [--debug DIR]

--layout: the layout JSON of the template that was filled (repeat it when the pages come from several
templates, e.g. a sheet template and a supplement).  Default: the built-in 5-page templates (A4 and
Letter).  Generated templates carry id bits next to the page code, so a page is only ever read with its
own layout; A4 and Letter pages may be mixed (each layout holds its page geometry).

Accepts iPad/tablet exports (PDF or PNG, best), flatbed scans, or flat phone photos (all 4 black corner
squares must be visible; plain background).  Pages may be in any order/rotation: each page carries a code.
Writes LIB/index.json + glyphs, LIB/review/check.png (the library check, qa.py glyphs: only the variants
that may read as another character or are cut badly - the one image to look at) and LIB/review/contact*.png
(every variant, for browsing).
Natural-writing pages (sentences, formulas) are handed to calibrate.py: the writer's spacing, slant and
math-layout habits go to LIB/style.json, plus natural glyph variants (use --no-calibrate to skip).  When the
library already has a style.json, the new lines refine it: habits they do not show keep their old values
(--reset-habits measures from scratch).
"""
import argparse, json, os, sys
import numpy as np
import cv2
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS
import hwcs_lib as HL

DPI = 300
PX = DPI / 25.4
DEFAULT_LAYOUTS = [os.path.join(HERE, '..', 'assets', f'handwriting_template{s}_layout.json') for s in ('', '_letter')]


def load_pages(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        import pymupdf as fitz
        doc = fitz.open(path)
        out = []
        for i, p in enumerate(doc):
            pix = p.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False)
            a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
            out.append((f'{os.path.basename(path)}#{i + 1}', a.copy()))
        return out
    im = ImageOps.exif_transpose(Image.open(path))
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGBA', im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return [(os.path.basename(path), np.asarray(im.convert('L')))]


def normalize(gray):
    """divide by an estimate of the paper brightness -> 1.0 = paper, ~0 = ink (handles shadows in photos)"""
    g = gray.astype(np.float32) / 255.0
    k = max(15, (min(g.shape) // 60) | 1)
    bg = cv2.dilate(g, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    bg = cv2.medianBlur((bg * 255).astype(np.uint8), k if k < 255 else 255).astype(np.float32) / 255.0
    return np.clip(g / np.maximum(bg, 0.25), 0, 1)


def find_markers(n):
    H, W = n.shape
    ink = (n < 0.45).astype(np.uint8)
    cnt, lab, st, cen = cv2.connectedComponentsWithStats(ink, 8)
    cands = []
    min_side = 0.012 * min(H, W)
    for i in range(1, cnt):
        x, y, w, h, area = st[i]
        if w < min_side or h < min_side:
            continue
        if not (0.7 < w / h < 1.43):
            continue
        if area / float(w * h) < 0.8:
            continue
        cands.append((area, cen[i][0], cen[i][1]))
    if len(cands) < 4:
        return None
    corners = [(0, 0), (W, 0), (W, H), (0, H)]          # clockwise TL TR BR BL
    picked = []
    for (cx, cy) in corners:
        best = min(cands, key=lambda c: (c[1] - cx) ** 2 + (c[2] - cy) ** 2)
        picked.append(best)
    if len({(p[1], p[2]) for p in picked}) < 4:
        return None
    areas = [p[0] for p in picked]
    if max(areas) > 3.5 * min(areas):
        return None
    return [(p[1], p[2]) for p in picked]               # clockwise from image top-left


def warp(n, quad_cw, layout, rot):
    """quad_cw: detected markers clockwise from image-TL; rot: which detected marker is the page TL."""
    W, H = int(round(layout['page_mm'][0] * PX)), int(round(layout['page_mm'][1] * PX))
    (tl, tr, bl, br) = [np.array(c) * PX for c in layout['markers_mm']]
    dst = np.float32([tl, tr, br, bl])                   # clockwise
    src = np.float32([quad_cw[(i + rot) % 4] for i in range(4)])
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(n, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=1.0)


def read_code(c, layout):
    cd = layout['code']
    half = cd['size_mm'] * 0.3 * PX
    y = cd['y_mm'] * PX
    bits = []
    for x in cd['x_mm']:
        x = x * PX
        patch = c[int(y - half):int(y + half), int(x - half):int(x + half)]
        bits.append(1 if patch.size and patch.mean() < 0.5 else 0)
    if bits[0] != 1:
        return None
    data = bits[1:6]
    if sum(data) % 2 != bits[6]:
        return None
    v = 0
    for b in data:
        v = v * 2 + b
    return v or None


def read_tid(c, layout):
    """template-id bits (generated templates); None when the page has none (start bit not set)"""
    td = layout.get('tid') or {'x_mm': [140.0 + 5.0 * k for k in range(10)], 'y_mm': layout['code']['y_mm'],
                               'size_mm': layout['code']['size_mm']}
    half = td['size_mm'] * 0.3 * PX
    y = td['y_mm'] * PX
    bits = []
    for x in td['x_mm']:
        x = x * PX
        patch = c[int(y - half):int(y + half), int(x - half):int(x + half)]
        bits.append(1 if patch.size and patch.mean() < 0.5 else 0)
    return bits if bits[0] == 1 else None


def geometry(L):
    """what a page must match to be read with layout L: paper, corner squares, page code and id bits"""
    return json.dumps([L['page_mm'], L['markers_mm'], L['code'], (L.get('tid') or {}).get('x_mm')])


def aspect(w, h):
    return min(w, h) / max(w, h)


def by_shape(quad, layouts):
    """the layouts grouped by page geometry, the geometry closest in shape to the found corner squares
    first (A4 0.68, Letter 0.75; a photo's perspective changes it a little)"""
    tl, tr, br, bl = [np.array(p, float) for p in quad]
    seen = aspect(np.linalg.norm(tr - tl) + np.linalg.norm(br - bl), np.linalg.norm(bl - tl) + np.linalg.norm(br - tr))
    groups = {}
    for L in layouts:
        groups.setdefault(geometry(L), []).append(L)

    def dist(group):
        (x0, y0), (x1, _), (_, y1), _ = group[0]['markers_mm']
        return abs(aspect(x1 - x0, y1 - y0) - seen)
    return sorted(groups.values(), key=dist)


def identify(n, quad, layouts):
    """-> (layout, page_no, rectified page) or (None, None, page_tid) when no layout fits"""
    seen_tid = None
    for group in by_shape(quad, layouts):
        geo = group[0]
        for rot in range(4):
            c = warp(n, quad, geo, rot)
            code = read_code(c, geo)
            if code is None:
                continue
            tid = read_tid(c, geo)
            for L in group:
                if code in L['_pages'] and (L.get('tid') or {}).get('bits') == tid:
                    return L, code, c
            seen_tid = tid if tid else seen_tid
    return None, None, seen_tid


def square_cell(cell):
    _, _, w, h = cell['area_mm']
    return w == h and CS.is_cjk(cell['ch'])


def cell_glyph(c, cell, layout):
    ax, ay, aw, ah = cell['area_mm']
    inset = 0.5
    x0, y0 = int(round((ax + inset) * PX)), int(round((ay + inset) * PX))
    x1, y1 = int(round((ax + aw - inset) * PX)), int(round((ay + ah - inset) * PX))
    n = c[y0:y1, x0:x1]
    hard = (n < 0.55).astype(np.uint8)
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(hard, 8)
    keep = np.zeros_like(hard)
    hh, ww = hard.shape
    for i in range(1, cnt):
        x, y, w, h, area = st[i]
        if area < 8:
            continue
        # leftovers of the printed box border (thin & hugging an edge)
        if (h <= 4 and w > 0.5 * ww and (y <= 3 or y + h >= hh - 3)) or \
           (w <= 4 and h > 0.5 * hh and (x <= 3 or x + w >= ww - 3)):
            continue
        keep[lab == i] = 1
    if keep.sum() < 12:
        return None
    mask = cv2.dilate(keep, np.ones((5, 5), np.uint8))
    alpha = np.clip((0.94 - n) / 0.8, 0, 1) * mask
    ys, xs = np.where(alpha > 0.25)
    touches = ys.min() <= 1 or xs.min() <= 1 or ys.max() >= hh - 2 or xs.max() >= ww - 2
    if square_cell(cell):
        # Restore the inset as blank margins so the cell, not the ink, defines the body.
        side = round(aw * PX)
        square = np.zeros((side, side), np.float32)
        x, y = x0 - round(ax * PX), y0 - round(ay * PX)
        square[y:y + hh, x:x + ww] = alpha
        return square, side * CS.CELL_TOP / CS.CELL_SIZE, bool(touches)
    # erase faint printed guide lines next to the ink
    g = layout['guides_mm']
    for key in ('asc', 'xh', 'base', 'desc'):
        r = int(round((ay + g[key]) * PX)) - y0
        for rr in range(r - 2, r + 3):
            if 0 <= rr < hh:
                row = alpha[rr]
                row[n[rr] > 0.5] = 0
    base_row = (ay + g['base']) * PX - y0
    return alpha, float(base_row), bool(touches)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('--library', required=True)
    ap.add_argument('--layout', action='append', default=None,
                    help='layout JSON of the filled template (repeatable); default: the built-in template')
    ap.add_argument('--fresh', action='store_true', help='start a new library instead of appending')
    ap.add_argument('--add-again', action='store_true',
                    help='a page this library has read before adds its glyphs as extra variants (default: they '
                         'replace that page\'s earlier glyphs, keeping disable/ok choices)')
    ap.add_argument('--name', default=None)
    ap.add_argument('--debug', default=None, help='write rectified pages here')
    ap.add_argument('--no-calibrate', action='store_true', help='ignore the natural-writing pages')
    ap.add_argument('--no-harvest', action='store_true', help='calibrate, but add no natural glyph variants')
    ap.add_argument('--reset-habits', action='store_true',
                    help='measure the habits from these natural pages alone (default: refine LIB/style.json)')
    a = ap.parse_args()
    layouts = []
    for p in (a.layout or [p for p in DEFAULT_LAYOUTS if os.path.exists(p)]):
        L = json.load(open(p, encoding='utf-8'))
        L['_pages'] = {pg['page']: pg for pg in L['pages']}
        layouts.append(L)
    # a template without id bits (the original A4 one) may be matched by input order when a page code is
    # unreadable - only when no other layout given has the same page geometry
    plain = [L for L in layouts if not L.get('tid')]
    legacy = plain[0] if len(plain) == 1 and sum(geometry(L) == geometry(plain[0]) for L in layouts) == 1 else None
    natural = []                                 # (page canvas, page layout, source name)
    xh_guide_mm = layouts[0]['xh_mm']
    found = []                                   # (layout, page_no, cell, alpha, base_row, touches)
    seen_pages = set()
    order = 0
    for path in a.inputs:
        for name, gray in load_pages(path):
            order += 1
            n = normalize(gray)
            quad = find_markers(n)
            if quad is None:
                print(f'!! {name}: could not find the 4 corner squares - rescan/re-photograph the whole page flat '
                      f'with all corners visible; skipped')
                continue
            L, page_no, canon = identify(n, quad, layouts)
            if L is None:
                if canon is not None:
                    print(f'!! {name}: this page belongs to another template (id bits {"".join(map(str, canon))}) - '
                          f'pass that template\'s *_layout.json with --layout; skipped')
                    continue
                if legacy is None or by_shape(quad, layouts)[0][0] is not legacy:
                    print(f'!! {name}: page code unreadable or not in the given layout(s); skipped')
                    continue
                L, canon = legacy, warp(n, quad, legacy, 0)
                page_no = order if order in L['_pages'] else None
                print(f'!! {name}: page code unreadable, assuming page {page_no} by input order')
                if page_no is None:
                    continue
            key = (L['template_id'], page_no)
            tag = f'template page {page_no}' if len(layouts) == 1 else f'{L["template_id"]} page {page_no}'
            if key in seen_pages:
                print(f'   {name}: {tag} seen before - its glyphs are added as extra variants')
            seen_pages.add(key)
            if a.debug:
                os.makedirs(a.debug, exist_ok=True)
                Image.fromarray((canon * 255).astype(np.uint8)).save(os.path.join(a.debug, f'page{page_no}_{order}.png'))
            pg = L['_pages'][page_no]
            if pg.get('kind') == 'lines':
                print(f'   {name}: {tag}: natural writing')
                natural.append((canon, pg, name))
                continue
            nfilled = 0
            for cell in pg['cells']:
                r = cell_glyph(canon, cell, L)
                if r is None:
                    continue
                nfilled += 1
                found.append((L, page_no, cell, r[0], r[1], r[2]))
            print(f'   {name}: {tag}: {nfilled}/{len(pg["cells"])} boxes filled')
    if not found:
        if natural and os.path.exists(os.path.join(a.library, 'index.json')):
            run_calibration(a, natural)
            library_check(a.library)
            return
        sys.exit('no glyphs extracted' + (' (natural-writing pages need an existing --library or the box pages too)'
                                         if natural else ''))
    # writer's x-height = median ink height of plain x-height letters
    hs = []
    for _, page_no, cell, A, base, _ in found:
        if cell['ch'] in CS.XH_LATIN:
            ys = np.where(A.max(1) > 0.25)[0]
            if len(ys):
                hs.append(ys.max() + 1 - ys.min())
    ppu = float(np.median(hs)) if len(hs) >= 5 else xh_guide_mm * PX
    print(f'measured x-height: {ppu:.1f} px ({ppu / PX:.2f} mm; guide {xh_guide_mm} mm) from {len(hs)} letters')
    W = HL.LibraryWriter(a.library, name=a.name, fresh=a.fresh)
    if a.fresh:                                  # habits measured for an older library no longer apply
        import shutil
        for old in ('style.json', 'natural'):
            pth = os.path.join(a.library, old)
            if os.path.isdir(pth):
                shutil.rmtree(pth)
            elif os.path.exists(pth):
                os.remove(pth)
    earlier = {} if (a.fresh or a.add_again) else drop_pages_read_before(
        W, {(L.get('template_id', 'template'), page_no) for L, page_no, *_ in found}, a.library)
    touched = {}
    for L, page_no, cell, A, base, touches in found:
        ch = cell['ch']
        ys = np.where(A.max(1) > 0.25)[0]
        bottom = ys.max() + 1
        if ch in CS.SNAP_BASELINE and abs(bottom - base) < 0.35 * ppu:
            base = float(bottom)
        note = f"{L.get('template_id', 'template')} p{page_no} r{cell['row'] + 1} c{cell['col'] + 1}"
        old = earlier.pop(note, None)
        square = square_cell(cell)
        units = A.shape[0] / CS.CELL_SIZE if square else ppu
        gid = W.add(ch, A, base, units, 'T', note=note, on=old.get('on', True) if old else True, square=square)
        if gid and old:                          # the same box read again: the user's choices for it stay
            for k in ('ok', 'w', 'mw'):
                if k in old:
                    W.idx['glyphs'][-1][k] = old[k]
        if touches and gid:
            touched[gid] = 'touches box edge'
    W.save()
    import hwcs_align as AL
    AL.normalize(a.library, log=print)            # before calibration: it measures natural lines against these
    W.idx = idx = HL.load_index(a.library)
    have = {g['ch'] for g in idx['glyphs'] if g.get('on', True) and g['src'] != 'Y'}
    expected = {c['ch'] for L in layouts for p in L['pages'] for c in p.get('cells', [])}
    missing = sorted(expected - have)
    flags = HL.outliers(a.library, idx)
    flags.update(touched)
    os.makedirs(os.path.join(a.library, 'review'), exist_ok=True)
    sheets = HL.contact_sheet(a.library, os.path.join(a.library, 'review', 'contact.png'), flags=flags)
    json.dump({'flags': flags, 'missing': missing, 'ppu': ppu}, open(os.path.join(a.library, 'review', 'extract_report.json'),
                                                                     'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'library: {a.library}  ({sum(1 for g in idx["glyphs"] if g["src"] == "T")} template glyphs)')
    if missing:
        print('NO GLYPH YET for:', ''.join(missing))
    print('all variants (for browsing):', ', '.join(sheets))
    if natural:
        run_calibration(a, natural)
    elif not os.path.exists(os.path.join(a.library, 'style.json')):
        print('no natural-writing pages (4-5) given: spacing / math layout use the defaults until '
              'calibrate.py has run (see SKILL.md)')
    library_check(a.library)


def drop_pages_read_before(W, pages, libdir):
    """template pages this library has glyphs from already (an ingest run again on the same scan): take
    those glyphs out, so the page is not in the library twice.  -> {note: old entry} (its choices are kept)"""
    prefixes = tuple(f'{tid} p{pn} ' for tid, pn in pages)
    old, keep = {}, []
    for g in W.idx['glyphs']:
        if g['src'] == 'T' and g.get('note', '').startswith(prefixes):
            old[g['note']] = g
            try:
                os.remove(os.path.join(libdir, g['file']))
            except OSError:
                pass
        else:
            keep.append(g)
    if old:
        W.idx['glyphs'] = keep
        again = sorted({int(n.split(' p')[1].split()[0]) for n in old})
        print(f'template page(s) {", ".join(map(str, again))} read before: their {len(old)} earlier glyphs are '
              f'replaced (disable/ok choices kept; --add-again adds them as extra variants instead)')
    return old


def library_check(lib):
    """qa.py glyphs, after the natural-writing glyphs are in: the one review image of the library"""
    HL.report_check(lib)


def run_calibration(a, natural):
    if a.no_calibrate:
        return
    import calibrate as K
    bands = []
    for canon, page, name in natural:
        bands += K.page_bands(canon, page, name)
    src = '+'.join(sorted({name for _, _, name in natural}))
    keep = os.path.exists(os.path.join(a.library, 'style.json')) and not a.reset_habits
    if keep:
        try:
            prev = json.load(open(os.path.join(a.library, 'style.json'), encoding='utf-8')).get('source')
        except (ValueError, OSError):
            prev = None
        if prev == src:                           # the same pages read again: measure afresh, not twice
            keep = False
            print('the natural-writing pages were read before: their habits are measured again from scratch')
    if keep:
        print('refining the existing habits (LIB/style.json); habits these lines do not show keep their values')
    K.calibrate(a.library, bands, src, harvest_glyphs=not a.no_harvest, keep=keep)


if __name__ == '__main__':
    main()
