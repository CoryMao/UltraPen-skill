#!/usr/bin/env python3
"""Render a handwritten cheat sheet from content markup + a glyph library.

  python3 render_sheet.py --content content.md --library LIB_DIR [--config config.json]
                          [--figures DIR] [--out OUT_DIR] [--dpi 600] [--xh MM] [--preview]
                          [--ids ids.json] [--edits edits.json]

Fits the handwriting size automatically (binary search on the x-height) so the content fills the
target number of pages/columns, then writes OUT/page1.png..., OUT/sheet.pdf and OUT/report.json.
--ids keeps every element's number in a registry across edits of content.md (without it the numbers are 1, 2, 3...);
--edits applies the edit record (references/edits.md), including a locked handwriting size.
"""
import argparse, json, math, os, struct, sys, time
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hwcs_engine as E
import hwcs_edit as HE

PAPER = {'A4': (210.0, 297.0), 'LETTER': (215.9, 279.4), 'A3': (297.0, 420.0), 'LEGAL': (215.9, 355.6)}
DEFAULT_CFG = {
    'paper': 'A4', 'orientation': 'landscape', 'pages': 2, 'columns': 4,
    'margins_mm': {'left': 6.0, 'right': 6.0, 'top': 5.0, 'bottom': 5.0}, 'gutter_mm': 5.0,
    'header': {'text': '', 'page_numbers': True, 'size': 1.3},
    'column_rules': True,
    'fill_max': 0.93,                 # the last column may be at most this full
    'xh_range_mm': [0.6, 3.0], 'search_steps': 14,
    'seed': 11, 'render_seed': 99,
    'colors': {}, 'palette': {}, 'sizes': {},
}


# "neat" in config.json (0..1) scales these down: the writer's size and baseline wobble, per letter and per word,
# and the drift/tilt of a line (0 = as measured, 0.5 = half, 1 = none).  Explicit "hand" values still win.
NEAT_KEYS = ('word_dy', 'word_size', 'jit_y', 'jit_size', 'line_tilt')


def load_cfg(path):
    cfg = json.loads(json.dumps(DEFAULT_CFG))
    if path:
        user = json.load(open(path, encoding='utf-8'))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


class Geometry:
    def __init__(self, cfg):
        p = cfg['paper']
        w, h = PAPER[p.upper()] if isinstance(p, str) else (float(p[0]), float(p[1]))
        if cfg.get('orientation', 'landscape') == 'landscape':
            w, h = max(w, h), min(w, h)
        else:
            w, h = min(w, h), max(w, h)
        self.W, self.H = w, h
        m = cfg['margins_mm']
        self.ML, self.MR, self.MT, self.MB = m['left'], m['right'], m['top'], m['bottom']
        self.GUT = cfg['gutter_mm']
        self.NCOL = int(cfg['columns'])
        hd = cfg.get('header') or {}
        self.header = bool(hd.get('text')) or bool(hd.get('page_numbers'))
        self.HEADER_MM = 7.5 if self.header else 0.0

    def header_mm(self, xh_mm):
        # room for the header line (scales with the handwriting size; 7.5 mm minimum)
        return max(7.5, 3.6 * xh_mm) if self.header else 0.0

    def cols(self, xh_mm):
        colw_mm = (self.W - self.ML - self.MR - self.GUT * (self.NCOL - 1)) / self.NCOL
        colh_mm = self.H - self.MT - self.MB - self.header_mm(xh_mm)
        return colw_mm / xh_mm, colh_mm / xh_mm, colw_mm, colh_mm


def shape(blocks, seed, ids=None, look=None):
    """the width-independent shaping of the blocks (ids default to 1, 2, 3...: keyed randomness)"""
    return E.shape_blocks(blocks, seed, ids if ids is not None else E.ordinal_ids(blocks), look)


def layout(blocks, geo, xh_mm, seed, ids=None, look=None, shapes=None, final=True):
    """columns of placed items for this x-height.  shapes: from shape() (reused by the fit: the shaping does not
    depend on the x-height); final: count squeezed displays as warnings (the fit's tries do not)"""
    colw, colh, _, _ = geo.cols(xh_mm)
    if shapes is None:
        shapes = shape(blocks, seed, ids, look)
    items = E.items_from_shapes(shapes, colw - 0.3, warn_squeeze=final)
    cols = E.paginate(items, colh, geo.NCOL)
    used = (cols[-1][-1][0] + E.item_height(cols[-1][-1][1])) / colh if cols and cols[-1] else 0
    return cols, used


def fit(blocks, geo, cfg, log=print, ids=None, look=None, shapes=None):
    target = int(cfg['pages']) * geo.NCOL
    lo, hi = cfg['xh_range_mm']
    best = None
    if shapes is None:
        shapes = shape(blocks, cfg['seed'], ids, look)
    for _ in range(int(cfg['search_steps'])):
        mid = (lo + hi) / 2
        cols, used = layout(blocks, geo, mid, cfg['seed'], shapes=shapes, final=False)
        n = len(cols)
        log(f'  x-height {mid:.4f} mm -> {n} columns, last column {used:.0%} full')
        if n < target or (n == target and used < cfg['fill_max']):
            best = mid
            lo = mid
        else:
            hi = mid
    if best is None:
        best = cfg['xh_range_mm'][0]
        log('WARNING: content does not fit even at the minimum x-height; '
            'reduce content, add pages/columns, or lower xh_range_mm[0]')
    return best


def column_x0(geo, c, colw_mm):
    return geo.ML + c * (colw_mm + geo.GUT)


def item_text(it):
    """the characters of a line or display (for reports and checks)"""
    if it.kind == 'line':
        return ' '.join(''.join(g['v'].ch for g in b.items if g['k'] == 'g') for _, b in it.line.items)
    if it.kind == 'display':
        return ''.join(g['v'].ch for g in it.box.items if g['k'] == 'g')
    return ''


def item_parts(it):
    """number of glyphs, rules and strokes drawn for a line or display: how busy it is"""
    if it.kind == 'line':
        return sum(len(b.items) for _, b in it.line.items)
    if it.kind == 'display':
        return len(it.box.items)
    return 0


NEST_TAGS = ('sup', 'sub')
NEST_ENDS = (':num', ':den', ':sub', ':sup')


GEN_SRC = ('G', 'Y')          # image-generated and synthetic glyphs


def stand_in(ch):
    """True if the library has no variant of ch in the writer's own hand (only image-generated or synthetic ones)"""
    return not any(v.src not in GEN_SRC for v in E.LIB.by.get(ch, ()))


def item_risk(it):
    """what makes a line or formula likely to look wrong (docs/how-it-works.md, "Realism"): {glyph source: count} ('G'
    image-generated, 'Y' synthetic, the rest the writer's own), the characters drawn with G or Y glyphs, the deepest
    nesting of scripts, fractions, limits and roots, and the constructs matrix, cases and squeezed"""
    parts = [g for _, b in it.line.items for g in b.items] if it.kind == 'line' else it.box.items
    src, gen, depth, marks = {}, [], 0, set()
    for g in parts:
        if g['k'] == 'g':
            s_ = g['v'].src
            src[s_] = src.get(s_, 0) + 1
            if s_ in GEN_SRC and g['v'].ch not in gen:
                gen.append(g['v'].ch)
        tg, mk = g.get('tags', ()), g.get('marks', ())
        d = sum(1 for t in tg if t in NEST_TAGS or t.endswith(NEST_ENDS)) + mk.count('sqrt')
        depth = max(depth, d)
        marks.update(m for m in mk if m != 'sqrt')
    if it.kind == 'display' and getattr(it, 'squeezed', False):
        marks.add('squeezed')
    return dict(sorted(src.items())), ''.join(gen), depth, sorted(marks)


HEADER_KEY, RULES_KEY, LOOSE_KEY = 1 << 30, (1 << 30) + 1, (1 << 30) + 2


def render(cols, geo, cfg, xh_mm, dpi, out_dir, prefix='page', placed=None, png_level=3):
    """draw the pages; placed: a list that receives where every item went (page, column, mm box, line tilt, element
    id).  The random draws at this stage (line tilts, rules, header) are keyed by element and line, by page and
    column, and by page, so changing one element leaves the others as they were."""
    PXMM = dpi / 25.4
    XH = xh_mm * PXMM
    colw, colh, colw_mm, colh_mm = geo.cols(xh_mm)
    W, H = int(round(geo.W * PXMM)), int(round(geo.H * PXMM))
    npages = max(1, math.ceil(len(cols) / geo.NCOL))
    rs = int(cfg['render_seed'])
    hd = cfg.get('header') or {}
    paths, saving = [], []
    loose = 0
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(2)          # PNG encoding releases the GIL: save a page while drawing the next
    for p in range(npages):
        cv = E.Canvas(W, H, XH)
        top_px = geo.MT * PXMM
        col_top = (geo.MT + geo.header_mm(xh_mm)) * PXMM
        rule_y = top_px
        E.keyed(rs, HEADER_KEY, p)
        if geo.header:
            base_y = top_px + 2.3 * XH
            hsize = float(hd.get('size', 1.3))
            if hd.get('text'):
                hb = E.Box(0.0)
                for k, wd in enumerate(hd['text'].split()):
                    hb = E.hcat(hb, E.word_box(wd, hsize, True, E.C('header')), 0.6 if k else 0.0)
                cv.draw_box(hb, geo.ML * PXMM, base_y)
            if hd.get('page_numbers', True):
                nb = E.word_box(str(p + 1), float(hd.get('number_size', 1.2)), False, E.C('header'))
                cv.draw_box(nb, (geo.W - geo.MR) * PXMM - nb.w * XH, base_y)
            rule_y = base_y + 0.95 * XH
            r = E.Box()
            r.items.append(E.hrule(0, (geo.W - geo.ML - geo.MR) * PXMM / XH, 0, 1.0, E.C('rule'), freehand=False))
            cv.draw_box(r, geo.ML * PXMM, rule_y)
        if cfg.get('column_rules', True):
            for c in range(1, geo.NCOL):
                E.keyed(rs, RULES_KEY, p, c)
                xs = (column_x0(geo, c, colw_mm) - geo.GUT / 2) * PXMM
                ys, xsj = E.slide((colh_mm + 1.0) * PXMM / XH, E.HAND['line_slide'], E.HAND['drift_len'])  # like hrule
                sb = E.Box()
                sb.items.append(E.stroke_item([(float(a), -float(b)) for a, b in zip(xsj, ys)], E.pen(), E.pen(),
                                              E.C('rule')))
                cv.draw_box(sb, xs, rule_y + 0.6 * XH)
        for c in range(geo.NCOL):
            ci = p * geo.NCOL + c
            if ci >= len(cols):
                continue
            x0 = column_x0(geo, c, colw_mm) * PXMM
            for (y, it) in cols[ci]:
                Y0 = col_top + y * XH
                if it.kind in ('line', 'rule'):
                    if it.bid is not None:
                        E.keyed(rs, it.bid, it.li)
                    else:
                        E.keyed(rs, LOOSE_KEY, loose)
                        loose += 1
                bend = draw_item(cv, it, x0, Y0, XH, colw)
                if placed is not None and it.kind != 'gap':
                    rec = {'page': p + 1, 'col': c + 1, 'kind': it.kind, 'x_mm': round(x0 / PXMM, 3),
                           'y_mm': round(Y0 / PXMM, 3), 'w_mm': round(colw_mm, 3),
                           'h_mm': round(E.item_height(it) * xh_mm, 3)}
                    if it.bid is not None:
                        rec['id'], rec['li'] = it.bid, it.li
                    if it.kind == 'fig':
                        rec['file'] = it.file
                    if bend is not None:
                        rec['tilt'], rec['drift'] = bend
                    if it.kind in ('line', 'display'):
                        rec['parts'] = item_parts(it)
                        rec['text'] = item_text(it)[:120]
                        rec['src'], gen, rec['depth'], marks = item_risk(it)
                        if gen:
                            rec['gen'] = gen                   # drawn with image-generated or synthetic glyphs
                            si = ''.join(c for c in gen if stand_in(c))
                            if si:
                                rec['standin'] = si            # ... and the writer has none of their own
                        if marks:
                            rec['marks'] = marks
                    placed.append(rec)
        img = cv.compose()
        path = os.path.join(out_dir, f'{prefix}{p + 1}.png')
        saving.append(pool.submit(Image.fromarray(img).save, path, dpi=(dpi, dpi), compress_level=png_level))
        paths.append(path)
    for f in saving:
        f.result()
    pool.shutdown()
    return paths


def draw_item(cv, it, x0, Y0, XH, colw, tilt=None, drift=None):
    """draw one layout item.  A line gets a random tilt and a smooth drift of its words off the rule (E.line_drift),
    unless given (qa.py draws a line again as it was drawn: tilt and drift from report.json; an older report has no
    drift: none).  Returns (tilt, drift) for a line, else None."""
    if it.kind == 'line':
        ln = it.line
        h = E.item_height(it)
        base = Y0 + (h - max(E.NOM_DEP, ln.dep) - 0.12) * XH
        if tilt is None:
            slope = E.rn(E.HAND['line_tilt'])
            drift = [round(d, 4) for d in E.line_drift([ln.indent + xx + b.w / 2 for xx, b in ln.items])]
        else:
            slope = tilt
            drift = list(drift) if drift else [0.0] * len(ln.items)
        for (xx, b), d in zip(ln.items, drift):
            X = x0 + (ln.indent + xx) * XH
            cv.draw_box(b, X, base + (slope * (ln.indent + xx) - d) * XH)
        cv.highlight()                      # **bold** words of this line: a highlighter stroke behind them
        return float(slope), drift
    elif it.kind == 'rule':
        r = E.Box()
        r.items.append(E.hrule(0, colw, 0, 1.0, E.C('rule'), freehand=False))
        cv.draw_box(r, x0, Y0 - 0.1 * XH)
    elif it.kind == 'display':
        b = it.box
        bx = display_x(it, colw)
        cv.draw_box(b, x0 + bx * XH, Y0 + (it.pad_top + b.h) * XH)
    elif it.kind == 'fig':
        fx = x0 + (colw - it.w) / 2 * XH
        cv.image(it.im, fx, Y0 + 0.35 * XH, it.w * XH, it.h * XH)


def display_x(it, colw):
    b = it.box
    if it.align == 'center':
        return max(0.0, (colw - b.w) / 2)
    if it.align == 'left':
        return 1.2
    return max(0.0, colw - b.w - 0.8)


def png_data(path):
    """(width, height, colours, zlib data) of an 8-bit, non-interlaced grey or RGB PNG; None for any other PNG"""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    pos, ihdr, idat = 8, None, []
    while pos + 8 <= len(data):
        n, typ = struct.unpack('>I4s', data[pos:pos + 8])
        if typ == b'IHDR':
            ihdr = struct.unpack('>IIBBBBB', data[pos + 8:pos + 21])
        elif typ == b'IDAT':
            idat.append(data[pos + 8:pos + 8 + n])
        elif typ == b'IEND':
            break
        pos += 12 + n
    if not ihdr or not idat:
        return None
    w, h, depth, ctype, _, _, interlace = ihdr
    if depth != 8 or interlace or ctype not in (0, 2):
        return None
    return w, h, 1 if ctype == 0 else 3, b''.join(idat)


def write_pdf(paths, pdf_path, dpi):
    """Lossless PDF of the page PNGs, each page at its print size (pixels / dpi).

    The PNG's compressed pixel data goes into the PDF unchanged (Flate with the PNG predictor), so the PDF holds
    exactly the pixels of the PNGs and costs no re-compression. Pillow's PDF writer must not be used: it stores RGB
    pages as JPEG, which blurs thin strokes in print."""
    import pymupdf
    doc = pymupdf.open()
    for path in paths:
        png = png_data(path)
        if png is None:                           # some other PNG: MuPDF decodes it and re-compresses it, still lossless
            with Image.open(path) as im:
                w, h = im.size
            page = doc.new_page(width=w / dpi * 72, height=h / dpi * 72)
            page.insert_image(page.rect, filename=path)
            continue
        w, h, colours, data = png
        page = doc.new_page(width=w / dpi * 72, height=h / dpi * 72)
        xref = doc.get_new_xref()
        doc.update_object(xref, f'<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace '
                                f'/{"DeviceRGB" if colours == 3 else "DeviceGray"} /BitsPerComponent 8 >>')
        doc.update_stream(xref, data, new=True, compress=False)     # this drops the filter keys: set them after it
        doc.xref_set_key(xref, 'Filter', '/FlateDecode')
        doc.xref_set_key(xref, 'DecodeParms', f'<< /Predictor 15 /Colors {colours} /BitsPerComponent 8 /Columns {w} >>')
        page.insert_image(page.rect, xref=xref)
    doc.save(pdf_path, garbage=1, deflate=True, deflate_images=True)


def setup(args_cfg, library, figures, content_path, calibrated=True, edits=None, spans=None):
    """load config, library and blocks; edits: an edits document (hwcs_edit.load_edits) whose 'hand' ops apply"""
    cfg = load_cfg(args_cfg)
    E.set_style(cfg)
    E.set_library(E.Lib(library), calibrated=calibrated)     # applies LIB/style.json (writer's habits)
    neat = min(1.0, max(0.0, float(cfg.get('neat') or 0.0)))
    if neat:                                                    # tidier than measured: less size/height wobble
        for k in NEAT_KEYS:
            E.HAND[k] = E.HAND[k] * (1.0 - neat)
    if cfg.get('hand'):                                         # manual overrides from config.json
        E.HAND.update({k: v for k, v in cfg['hand'].items() if k in E.DEFAULT_HAND})
    if edits:                                                   # 'hand' edits: global writing habits
        E.HAND.update({k: (v if isinstance(E.DEFAULT_HAND[k], str) else float(v))
                       for k, v in HE.hand_set(edits).items() if k in E.DEFAULT_HAND})
    figs = [d for d in (figures or [])] + [os.path.dirname(os.path.abspath(content_path)),
                                            os.path.join(os.path.dirname(os.path.abspath(content_path)), 'figures')]
    E.FIG_DIRS[:] = figs
    blocks = E.load_blocks(content_path, spans)
    return cfg, blocks


class Sheet:
    """content + config + edits, ready to lay out: cfg, blocks, ids (element numbers), look (presentation edits),
    edits (the edits document), orphans (edits whose element no longer exists)"""

    def __init__(self, cfg_path, library, figures, content_path, calibrated=True, ids_path=None, edits_path=None):
        self.edits = HE.load_edits(edits_path)
        self.cfg, self.blocks = setup(cfg_path, library, figures, content_path, calibrated, self.edits)
        self.ids = HE.assign_ids(self.blocks, ids_path)
        self.look = HE.look_for(self.edits, self.ids)
        self.orphans = HE.orphans(self.edits, self.ids)
        self.geo = Geometry(self.cfg)

    def shape(self):
        return shape(self.blocks, self.cfg['seed'], self.ids, self.look)

    def layout(self, xh, shapes=None, final=True):
        return layout(self.blocks, self.geo, xh, self.cfg['seed'], self.ids, self.look, shapes, final)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--content', required=True)
    ap.add_argument('--library', required=True)
    ap.add_argument('--config')
    ap.add_argument('--figures', action='append', default=[])
    ap.add_argument('--out', default='out')
    ap.add_argument('--dpi', type=int, default=600)
    ap.add_argument('--xh', type=float, help='fixed x-height in mm (skip the fitting search)')
    ap.add_argument('--preview', action='store_true', help='fast 200-dpi render')
    ap.add_argument('--no-pdf', action='store_true')
    ap.add_argument('--uncalibrated', action='store_true',
                    help="ignore LIB/style.json (the writer's measured habits) and use the default spacing/layout")
    ap.add_argument('--ids', help='element number registry (kept across edits of the content); default 1, 2, 3...')
    ap.add_argument('--edits', help='edit record (references/edits.md)')
    ap.add_argument('--png-level', type=int, help='PNG compression 0-9 (default 1 for --preview, 3 otherwise: smaller and faster than 6; '
                                                  'the PDF embeds the same data)')
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(a.out, exist_ok=True)
    sh = Sheet(a.config, a.library, a.figures, a.content, calibrated=not a.uncalibrated, ids_path=a.ids,
               edits_path=a.edits)
    cfg, blocks, geo = sh.cfg, sh.blocks, sh.geo
    hand_src = 'defaults (--uncalibrated)' if a.uncalibrated else (
        'calibrated (LIB/style.json)' if E.LIB.hand else 'defaults (no LIB/style.json - see calibrate.py)')
    print('handwriting habits:', hand_src)
    n_edits = len(sh.edits['edits'])
    if n_edits:
        print(f'edits: {n_edits} from {a.edits}')
    for op in sh.orphans:
        print('ORPHANED EDIT (its element no longer exists; not applied):', json.dumps(op, ensure_ascii=False))
    E.reset_warnings()
    t1 = time.time()
    shapes = sh.shape()
    locked = HE.locked_xh(sh.edits)
    if a.xh:
        xh = a.xh
    elif locked:
        xh = locked
        print(f'handwriting size locked by the edits: x-height {xh:.4f} mm (hwcs.py edit --unlock fits again)')
    else:
        print('fitting handwriting size...')
        xh = fit(blocks, geo, cfg, ids=sh.ids, look=sh.look, shapes=shapes)
    cols, used = sh.layout(xh, shapes=shapes)
    t_layout = time.time() - t1
    dpi = 200 if a.preview else a.dpi
    level = a.png_level if a.png_level is not None else (1 if a.preview else 3)
    print(f'x-height {xh:.4f} mm, {len(cols)} columns (target {cfg["pages"]}x{geo.NCOL}), last column {used:.0%} full')
    placed = []
    t1 = time.time()
    paths = render(cols, geo, cfg, xh, dpi, a.out, placed=placed, png_level=level)
    t_render = time.time() - t1
    t1 = time.time()
    if not a.no_pdf:
        write_pdf(paths, os.path.join(a.out, 'sheet.pdf'), dpi)
    t_pdf = time.time() - t1
    report = {'xh_mm': xh, 'xh_locked': bool(locked and not a.xh), 'dpi': dpi, 'columns_used': len(cols),
              'columns_target': int(cfg['pages']) * geo.NCOL,
              'last_column_fill': round(used, 3), 'pages': paths,
              'pdf': None if a.no_pdf else os.path.join(a.out, 'sheet.pdf'),
              'content': os.path.abspath(a.content), 'library': os.path.abspath(a.library),
              'config': os.path.abspath(a.config) if a.config else None,
              'figures': [os.path.abspath(f) for f in a.figures],
              'ids': os.path.abspath(a.ids) if a.ids else None,
              'edits': os.path.abspath(a.edits) if a.edits else None, 'orphans': sh.orphans,
              'habits': hand_src, 'uncalibrated': bool(a.uncalibrated),
              'warnings': {k: dict(v) for k, v in E.WARN.items()},
              'paper': cfg['paper'], 'orientation': cfg.get('orientation', 'landscape'),
              'page_mm': [geo.W, geo.H], 'seconds': {'layout': round(t_layout, 2), 'render': round(t_render, 2),
                                                     'pdf': round(t_pdf, 2)},
              'items': placed, 'elements': HE.elements(blocks, sh.ids, placed)}
    json.dump(report, open(os.path.join(a.out, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    w = report['warnings']
    if w['missing']:
        print('MISSING GLYPHS (rendered as blanks):', ''.join(sorted(w['missing'])))
    if w['synth_used']:
        print('synthetic fallback glyphs used:', ''.join(sorted(w['synth_used'])))
    if w['unknown_cmd']:
        print('unknown LaTeX commands:', ', '.join(sorted(w['unknown_cmd'])))
    if len(cols) > int(cfg['pages']) * geo.NCOL:
        print(f'WARNING: content overflows to {len(cols)} columns ({math.ceil(len(cols) / geo.NCOL)} pages)'
              + (' - the size is locked: hwcs.py edit --unlock fits it again' if report['xh_locked'] else ''))
    print('wrote', ', '.join(paths), f'({time.time() - t0:.0f}s)')


if __name__ == '__main__':
    main()
