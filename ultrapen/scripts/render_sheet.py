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
        self.REGIONS = parse_regions(cfg.get('regions'))      # None: NCOL equal columns
        if self.REGIONS:
            self.NCOL = len(self.REGIONS[0])
        hd = cfg.get('header') or {}
        self.header = bool(hd.get('text')) or bool(hd.get('page_numbers'))
        self.HEADER_MM = 7.5 if self.header else 0.0

    def header_mm(self, xh_mm):
        # room for the header line (scales with the handwriting size; 7.5 mm minimum)
        return max(7.5, 3.6 * xh_mm) if self.header else 0.0

    def cols(self, xh_mm):
        """the size of a column (x-heights, x-heights, mm, mm): the equal columns, or the first page's first region"""
        if self.REGIONS:
            _, _, colw_mm, colh_mm = self.page_slots(0, xh_mm)[0]
        else:
            colw_mm = (self.W - self.ML - self.MR - self.GUT * (self.NCOL - 1)) / self.NCOL
            colh_mm = self.H - self.MT - self.MB - self.header_mm(xh_mm)
        return colw_mm / xh_mm, colh_mm / xh_mm, colw_mm, colh_mm

    def per_page(self, p):
        """how many columns / regions page p has"""
        return len(self.REGIONS[min(p, len(self.REGIONS) - 1)]) if self.REGIONS else self.NCOL

    def nslots(self, pages):
        return sum(self.per_page(p) for p in range(pages))

    def page_slots(self, p, xh_mm):
        """the columns of page p, or its regions in the order the content fills them: [(x, y, w, h)] in mm.  A
        region's sides inside the writing area keep half the gutter, so regions side by side or one above the other
        are a gutter apart"""
        x, y = self.ML, self.MT + self.header_mm(xh_mm)
        tw, th = self.W - self.ML - self.MR, self.H - self.MB - y
        if not self.REGIONS:
            cw = (tw - self.GUT * (self.NCOL - 1)) / self.NCOL
            return [(x + c * (cw + self.GUT), y, cw, th) for c in range(self.NCOL)]
        g, out = self.GUT / 2, []
        for fx, fy, fw, fh in self.REGIONS[min(p, len(self.REGIONS) - 1)]:
            x0 = x + fx * tw + (g if fx > 1e-6 else 0.0)
            x1 = x + (fx + fw) * tw - (g if fx + fw < 1 - 1e-6 else 0.0)
            y0 = y + fy * th + (g if fy > 1e-6 else 0.0)
            y1 = y + (fy + fh) * th - (g if fy + fh < 1 - 1e-6 else 0.0)
            out.append((x0, y0, x1 - x0, y1 - y0))
        return out

    def slot(self, ci, xh_mm):
        """column ci of the sheet (counting on from page to page) -> (page, column on the page, (x, y, w, h) mm)"""
        p = 0
        while ci >= self.per_page(p):
            ci -= self.per_page(p)
            p += 1
        return p, ci, self.page_slots(p, xh_mm)[ci]

    def npages(self, ncols):
        """pages needed for ncols columns"""
        p = 0
        while ncols > 0:
            ncols -= self.per_page(p)
            p += 1
        return max(1, p)

    def room(self, xh_mm):
        """room(ci) -> (width, height, first on its page) of column ci in x-heights (E.flow)"""
        def room(ci):
            p, c, (_, _, w, h) = self.slot(ci, xh_mm)
            return w / xh_mm, h / xh_mm, c == 0
        return room


def parse_regions(spec):
    """config "regions" -> page templates [[(x, y, w, h) as fractions of the writing area], ...] (the last repeats).
    A template: a list of [x, y, w, h] rectangles (filled in that order); or rows written as a string, top to bottom
    separated by "/", each "[height%] widths" with widths "2:1" (ratios) or "3" (equal columns), e.g.
    "35% 2:1 / 65% 3"; or {"rows": [{"h": 35, "cols": [2, 1]}, {"h": 65, "cols": 3}]}.  A list of templates goes
    page by page."""
    if not spec:
        return None

    def rows(rs):
        rs = [r for r in rs if r is not None]
        hs = [float(r[0]) if r[0] is not None else None for r in rs]
        known = sum(h for h in hs if h is not None)
        free = sum(1 for h in hs if h is None)
        hs = [h if h is not None else max(0.0, 100.0 - known) / free if free else 0 for h in hs]
        tot = sum(hs) or 1.0
        out, y = [], 0.0
        for h, (_, ws) in zip(hs, rs):
            x, ws = 0.0, [float(v) for v in ws]
            for wv in ws:
                out.append((x, y, wv / sum(ws), h / tot))
                x += wv / sum(ws)
            y += h / tot
        return out

    def row_text(t):
        t = t.strip()
        if not t:
            return None
        h = None
        parts = t.split()
        if parts[0].endswith('%'):
            h, parts = float(parts[0][:-1]), parts[1:]
        w = ''.join(parts) or '1'
        ws = [float(v) for v in w.split(':')] if ':' in w else [1.0] * max(1, int(float(w)))
        return (h, ws)

    def template(t):
        if isinstance(t, str):
            return rows([row_text(r) for r in t.split('/')])
        if isinstance(t, dict):
            return rows([(r.get('h'), [1.0] * int(r['cols']) if isinstance(r.get('cols', 1), (int, float))
                          else r['cols']) for r in t.get('rows', [])])
        return [tuple(float(v) for v in r) for r in t]

    if isinstance(spec, (str, dict)) or (spec and isinstance(spec[0], (list, tuple)) and spec[0] and
                                         isinstance(spec[0][0], (int, float))):
        spec = [spec]
    out = [template(t) for t in spec]
    for t in out:
        for r in t:
            if len(r) != 4 or r[2] <= 0 or r[3] <= 0:
                raise SystemExit(f'config "regions": a region is [x, y, w, h] (fractions of the writing area), got {r}')
    return out


def shape(blocks, seed, ids=None, look=None, cache=None):
    """the width-independent shaping of the blocks (ids default to 1, 2, 3...: keyed randomness); cache: E.Memo"""
    return E.shape_blocks(blocks, seed, ids if ids is not None else E.ordinal_ids(blocks), look, cache)


def layout(blocks, geo, xh_mm, seed, ids=None, look=None, shapes=None, final=True):
    """columns of placed items for this x-height.  shapes: from shape() (reused by the fit: the shaping does not
    depend on the x-height); final: count squeezed displays as warnings (the fit's tries do not)"""
    if shapes is None:
        shapes = shape(blocks, seed, ids, look)
    room = geo.room(xh_mm)
    cols = E.flow(shapes, room, warn_squeeze=final)
    used = max(y + E.item_height(it) for y, it in cols[-1]) / room(len(cols) - 1)[1] if cols and cols[-1] else 0
    return cols, used


def fit(blocks, geo, cfg, log=print, ids=None, look=None, shapes=None):
    target = geo.nslots(int(cfg['pages']))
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


HEADER_KEY, RULES_KEY, LOOSE_KEY, BOX_KEY = 1 << 30, (1 << 30) + 1, (1 << 30) + 2, (1 << 30) + 3


CHECK_DPI = 200          # qa.find_collisions draws at this resolution; a render at it checks itself


def item_key(it, XH, colw, rs):
    """what a drawn layout item looks like depends on: its block's shape key (E.shape_blocks with a cache), which
    of the block's items it is, the size and column width, and the render seed; None if it cannot be kept"""
    if it.ck is None or it.kind not in ('line', 'rule', 'display', 'fig'):
        return None
    part = (it.start[1], it.line.nc) if it.kind == 'line' else None     # where a paragraph went on (regions)
    return (it.ck, it.kind, it.li, part, round(XH, 9), round(colw, 9), rs, round(E.PEN_F, 9))


def draw_pages(cols, geo, cfg, xh_mm, dpi, placed=None, cache=None, check=None):
    """draw the pages; yields one RGB array per page.  placed: a list that receives where every item went (page,
    column, mm box, line tilt, element id).  The random draws at this stage (line tilts, rules, header) are keyed
    by element and line, by page and column, and by page, so changing one element leaves the others as they were.
    Every item is drawn on its own (E.Recorder) and placed at whole pixels, so it looks the same wherever it lands:
    cache (an E.Memo) keeps the drawn items between renders (the editor's live server) and gives the same pixels
    as drawing them again.  check: a list that receives the lines touching and ink past the column edges
    (qa.find_collisions' findings), when dpi is CHECK_DPI."""
    PXMM = dpi / 25.4
    XH = xh_mm * PXMM
    E.set_pen_scale(xh_mm)
    colw, colh, colw_mm, colh_mm = geo.cols(xh_mm)
    W, H = int(round(geo.W * PXMM)), int(round(geo.H * PXMM))
    npages = geo.npages(len(cols))
    rs = int(cfg['render_seed'])
    hd = cfg.get('header') or {}
    loose = n = 0
    checking = check is not None and dpi == CHECK_DPI
    col = Collisions(geo, xh_mm, dpi, H) if checking else None
    ci = 0
    for p in range(npages):
        cv = E.Canvas(W, H, XH)
        dkey = None
        if cache is not None:     # the page's header and column rules depend on these only
            dkey = ('page', p, round(XH, 9), round(E.PEN_F, 9), W, H, rs, repr(sorted(E.HAND.items())), json.dumps(E.STYLE, sort_keys=True,
                    default=str), id(E.LIB), getattr(E.LIB, 'stamp', None), json.dumps(hd, sort_keys=True),
                    bool(cfg.get('column_rules', True)), geo.ML, geo.MR, geo.MT, geo.MB, geo.GUT, geo.NCOL,
                    repr(geo.REGIONS))
        deco = cache.get(dkey) if dkey is not None else None
        if deco is None:
            rec = E.Recorder(XH)
            page_decoration(rec, p, geo, cfg, xh_mm, PXMM, XH, colw_mm, colh_mm, rs, hd)
            deco = rec.raster()
            if dkey is not None:
                cache.put(dkey, deco)
        cv.paste(deco, 0, 0)
        for c, (sx, sy, sw, sh) in enumerate(geo.page_slots(p, xh_mm)):
            if ci >= len(cols):
                break
            col_items = cols[ci]
            ci += 1
            x0 = sx * PXMM
            col_top = sy * PXMM
            for fb, lvl, fx0, fx1, fy0, fy1, ftop, fbot, fo in E.box_frames(col_items):
                E.keyed(rs, BOX_KEY, fb, p, c)                  # [box] frames: drawn first, the writing over them
                fr = E.frame_box(fx0, fx1, -(fy0 + 0.2), -(fy1 - 0.25), ftop, fbot,
                                 E.color_by_name(fo['color']) if fo.get('color') else E.C('rule'), fo.get('fill'))
                cv.draw_box(fr, x0, col_top)
            for (y, it) in col_items:
                if it.kind == 'gap':
                    continue
                ox = int(round(x0 + it.dx * XH))
                Y0 = col_top + y * XH
                oy = int(round(Y0))
                key = item_key(it, XH, it.cw, rs) if cache is not None else None
                got = cache.get(key) if key is not None else None
                if got is None:
                    if it.kind in ('line', 'rule'):
                        if it.bid is not None:
                            E.keyed(rs, it.bid, it.li)
                        else:
                            E.keyed(rs, LOOSE_KEY, loose)
                            loose += 1
                    rec = E.Recorder(XH)
                    bend = draw_item(rec, it, 0.0, 0.0, XH, it.cw)
                    got = {'r': rec.raster(), 'bend': bend}
                    if key is not None:
                        cache.put(key, got)
                cv.paste(got['r'], ox, oy)
                if col is not None and it.kind in ('line', 'display'):
                    if 'ink' not in got:
                        got['ink'] = got['r'].ink()
                    col.add(got['ink'], n, p + 1, c + 1, ox, oy, it, int(round(x0)), sw * PXMM)
                if placed is not None:
                    placed.append(place_record(it, got, p, c, ox, oy, PXMM, it.cw * xh_mm, xh_mm))
                n += 1                                       # the item's index in report.json 'items'
        yield cv.compose()
    if cache is not None:
        cache.done()
    if col is not None:
        check.extend(col.issues)


def page_decoration(cv, p, geo, cfg, xh_mm, PXMM, XH, colw_mm, colh_mm, rs, hd):
    """the header of page p (text, page number, rule) and the hand-drawn lines between its columns"""
    top_px = geo.MT * PXMM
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
    if cfg.get('column_rules', True) and geo.REGIONS:
        for k, (a, b, vertical, at, s0, s1) in enumerate(region_rules(geo.page_slots(p, xh_mm), geo.GUT)):
            E.keyed(rs, RULES_KEY, p, k + 1)
            ys, xsj = E.slide((s1 - s0) * PXMM / XH, E.HAND['line_slide'], E.HAND['drift_len'])
            sb = E.Box()
            if vertical:
                sb.items.append(E.stroke_item([(float(a_), -float(b_)) for a_, b_ in zip(xsj, ys)], E.pen(), E.pen(),
                                              E.C('rule')))
                cv.draw_box(sb, at * PXMM, s0 * PXMM)
            else:
                sb.items.append(E.stroke_item([(float(b_), float(a_)) for a_, b_ in zip(xsj, ys)], E.pen(), E.pen(),
                                              E.C('rule')))
                cv.draw_box(sb, s0 * PXMM, at * PXMM)
    elif cfg.get('column_rules', True):
        for c in range(1, geo.NCOL):
            E.keyed(rs, RULES_KEY, p, c)
            xs = (column_x0(geo, c, colw_mm) - geo.GUT / 2) * PXMM
            ys, xsj = E.slide((colh_mm + 1.0) * PXMM / XH, E.HAND['line_slide'], E.HAND['drift_len'])  # like hrule
            sb = E.Box()
            sb.items.append(E.stroke_item([(float(a), -float(b)) for a, b in zip(xsj, ys)], E.pen(), E.pen(),
                                          E.C('rule')))
            cv.draw_box(sb, xs, rule_y + 0.6 * XH)


def region_rules(slots, gut):
    """the lines between regions side by side or one above the other (a gutter apart, overlapping): [(i, j,
    vertical, x or y, from, to)] in mm"""
    out = []
    tol = 0.35 * gut + 0.3
    for i, (ax, ay, aw, ah) in enumerate(slots):
        for j, (bx, by, bw, bh) in enumerate(slots):
            if i == j:
                continue
            if abs(bx - (ax + aw) - gut) < tol:                    # b right of a
                lo, hi = max(ay, by), min(ay + ah, by + bh)
                if hi - lo > 1.0:
                    out.append((i, j, True, ax + aw + gut / 2, lo - 0.5, hi + 0.5))
            if abs(by - (ay + ah) - gut) < tol:                    # b below a
                lo, hi = max(ax, bx), min(ax + aw, bx + bw)
                if hi - lo > 1.0:
                    out.append((i, j, False, ay + ah + gut / 2, lo - 0.5, hi + 0.5))
    return out


def place_record(it, got, p, c, ox, oy, PXMM, colw_mm, xh_mm):
    """where an item went and what it holds (report.json items)"""
    rec = {'page': p + 1, 'col': c + 1, 'kind': it.kind, 'x_mm': round(ox / PXMM, 3),
           'y_mm': round(oy / PXMM, 3), 'w_mm': round(colw_mm, 3),
           'h_mm': round(E.item_height(it) * xh_mm, 3)}
    if it.bid is not None:
        rec['id'], rec['li'] = it.bid, it.li
    if it.kind == 'fig':
        rec['file'] = it.file
    if got['bend'] is not None:
        rec['tilt'], rec['drift'] = got['bend']
    if it.kind in ('line', 'display'):
        if 'info' not in got:
            src, gen, depth, marks = item_risk(it)
            info = {'parts': item_parts(it), 'text': item_text(it)[:120], 'src': src, 'depth': depth}
            if gen:
                info['gen'] = gen                      # drawn with image-generated or synthetic glyphs
                si = ''.join(ch for ch in gen if stand_in(ch))
                if si:
                    info['standin'] = si               # ... and the writer has none of their own
            if marks:
                info['marks'] = marks
            got['info'] = info
        rec.update(got['info'])
    return rec


class Collisions:
    """qa.find_collisions from the drawn items themselves: lines whose ink touches the ink of the lines above
    them in the same column, and ink past the column edges (same thresholds, at CHECK_DPI)"""

    def __init__(self, geo, xh_mm, dpi, H):
        self.geo, self.PXMM = geo, dpi / 25.4
        self.XH = xh_mm * self.PXMM
        self.margin = int(2.5 * self.XH) + 4
        self.edge = max(2, int(0.35 * self.PXMM))
        self.H = H
        self.strips, self.issues = {}, []

    def add(self, ink, k, page, colno, ox, oy, it, cx0, cw_px):
        """ink: (x0, y0, mask) of item k (its index in report.json 'items') drawn with its origin at (ox, oy) in the
        column (region) whose left edge is at cx0, cw_px wide"""
        if ink is None:
            return
        X0, Y0, m = ink
        key = (page, colno)
        if key not in self.strips:
            self.strips[key] = [np.zeros((self.H + 2 * self.margin, int(cw_px) + 2 * self.margin + 2), bool), None]
        strip, above = self.strips[key]
        text = item_text(it)[:120]
        sx, sy = cx0 - self.margin, oy + Y0 + self.margin           # strip coordinates of the mask's corner
        x0 = ox + X0 - sx
        h, w = m.shape
        a0, a1 = max(0, x0), min(strip.shape[1], x0 + w)
        b0, b1 = max(0, sy), min(strip.shape[0], sy + h)
        if a1 > a0 and b1 > b0:
            sub = m[b0 - sy:b1 - sy, a0 - x0:a1 - x0]
            ov = int((strip[b0:b1, a0:a1] & sub).sum())
            if ov > 25:
                self.issues.append({'kind': 'lines touch', 'item': k, 'page': page, 'col': colno, 'px': ov,
                                    'text': text, 'above': above})
            strip[b0:b1, a0:a1] |= sub
        self.strips[key][1] = text
        right = ox + int(it.cw * self.XH) + self.edge          # page x of the edges of its room (column, box, cell)
        left = ox - self.edge
        cnt = m.sum(axis=0)
        gx = ox + X0 + np.arange(w)
        if cnt[gx >= right].sum() > 20:
            self.issues.append({'kind': 'ink past the right column edge', 'item': k, 'page': page,
                                'col': colno, 'text': text})
        if cnt[gx < left].sum() > 20:
            self.issues.append({'kind': 'ink past the left column edge', 'item': k, 'page': page,
                                'col': colno, 'text': text})


def render(cols, geo, cfg, xh_mm, dpi, out_dir, prefix='page', placed=None, png_level=3, cache=None, check=None):
    """draw the pages (draw_pages) and save them as out_dir/{prefix}N.png; returns the paths"""
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(2)          # PNG encoding releases the GIL: save a page while drawing the next
    paths, saving = [], []
    for p, img in enumerate(draw_pages(cols, geo, cfg, xh_mm, dpi, placed, cache, check)):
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
        base = Y0 + E.line_base(it) * XH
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
        if getattr(it, 'box', None) is not None:          # drawn by hand (hwcs_sketch): strokes and glyphs
            cv.draw_box(it.box, fx, Y0 + (0.35 + it.h) * XH)
        else:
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


def apply_habits(cfg, lib, text, calibrated=True, edits=None):
    """the style of the sheet and the habits it is written with.  Later ones win: measured (LIB/style.json), limits
    for English and formulas on a sheet mainly in Chinese (text: its content), "neat", "hand" and "math" in
    config.json, 'hand' edits"""
    E.set_style(cfg)
    E.set_library(lib, calibrated=calibrated)
    if calibrated:
        E.measured_layout(getattr(lib, 'layout', None), cfg)
    lim = E.STYLE['mixed']['limit']
    if lim is True or (lim == 'auto' and E.mainly_chinese(text)):
        E.limit_mixed()                                         # English and formulas between Chinese characters
    neat = min(1.0, max(0.0, float(cfg.get('neat') or 0.0)))
    if neat:                                                    # tidier than measured: less size/height wobble
        for k in NEAT_KEYS:
            E.HAND[k] = E.HAND[k] * (1.0 - neat)
            if E.HAND.get('math_' + k) is not None:             # formulas have their own
                E.HAND['math_' + k] *= 1.0 - neat
        for k in ('jit_size', 'jit_y'):                         # Chinese characters have their own
            E.STYLE['cjk'][k] = E.STYLE['cjk'][k] * (1.0 - neat)
    E.override_hand(cfg.get('hand'))                            # manual overrides from config.json
    E.override_hand(E.math_params(cfg.get('math')))
    if edits:                                                   # 'hand' edits: global writing habits
        E.override_hand(HE.hand_set(edits))


def setup(args_cfg, library, figures, content_path, calibrated=True, edits=None, spans=None, lib=None):
    """load config, library and blocks; edits: an edits document (hwcs_edit.load_edits) whose 'hand' ops apply;
    lib: the library already loaded (E.Lib of library)"""
    cfg = load_cfg(args_cfg)
    apply_habits(cfg, lib if lib is not None else E.Lib(library), open(content_path, encoding='utf-8').read(),
                 calibrated, edits)
    figs = [d for d in (figures or [])] + [os.path.dirname(os.path.abspath(content_path)),
                                            os.path.join(os.path.dirname(os.path.abspath(content_path)), 'figures')]
    E.FIG_DIRS[:] = figs
    blocks = E.load_blocks(content_path, spans)
    return cfg, blocks


class Sheet:
    """content + config + edits, ready to lay out: cfg, blocks, ids (element numbers), look (presentation edits),
    edits (the edits document), orphans (edits whose element no longer exists)"""

    def __init__(self, cfg_path, library, figures, content_path, calibrated=True, ids_path=None, edits_path=None,
                 lib=None):
        self.edits = HE.load_edits(edits_path)
        self.cfg, self.blocks = setup(cfg_path, library, figures, content_path, calibrated, self.edits, lib=lib)
        self.paths = {'content': content_path, 'library': library, 'config': cfg_path, 'figures': figures,
                      'ids': ids_path, 'edits': edits_path}
        self.calibrated = calibrated
        self.ids = HE.assign_ids(self.blocks, ids_path)
        self.look = HE.look_for(self.edits, self.ids)
        self.orphans = HE.orphans(self.edits, self.ids)
        self.geo = Geometry(self.cfg)

    def shape(self, cache=None):
        return shape(self.blocks, self.cfg['seed'], self.ids, self.look, cache)

    def layout(self, xh, shapes=None, final=True):
        return layout(self.blocks, self.geo, xh, self.cfg['seed'], self.ids, self.look, shapes, final)


def make(sh, out_dir, dpi, xh=None, png_level=3, pdf=True, log=print, shape_cache=None, item_cache=None,
         images=None, defer=None):
    """lay out and draw a Sheet: out_dir/page*.png, sheet.pdf and report.json; returns the report.  xh: a fixed
    x-height (else the locked one, else the fit).  shape_cache, item_cache: E.Memo's kept between renders
    (Session).  images: a list that receives the pages as RGB arrays.  defer: a list that receives a function
    writing the files, to call later (the live editor answers first); without it they are written now."""
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    cfg, blocks, geo, P = sh.cfg, sh.blocks, sh.geo, sh.paths
    hand_src = 'defaults (--uncalibrated)' if not sh.calibrated else (
        'calibrated (LIB/style.json)' if E.LIB.hand else 'defaults (no LIB/style.json - see calibrate.py)')
    log('handwriting habits: ' + hand_src)
    n_edits = len(sh.edits['edits'])
    if n_edits:
        log(f'edits: {n_edits} from {P["edits"]}')
    for op in sh.orphans:
        log('ORPHANED EDIT (its element no longer exists; not applied): ' + json.dumps(op, ensure_ascii=False))
    E.reset_warnings()
    t1 = time.time()
    shapes = sh.shape(shape_cache)
    locked = HE.locked_xh(sh.edits)
    fixed = bool(xh)
    if fixed:
        pass
    elif locked:
        xh = locked
        log(f'handwriting size locked by the edits: x-height {xh:.4f} mm (hwcs.py edit --unlock fits again)')
    else:
        log('fitting handwriting size...')
        xh = fit(blocks, geo, cfg, log=log, ids=sh.ids, look=sh.look, shapes=shapes)
    cols, used = sh.layout(xh, shapes=shapes)
    t_layout = time.time() - t1
    log(f'x-height {xh:.4f} mm, {len(cols)} columns (target {cfg["pages"]}x{geo.NCOL}), last column {used:.0%} full')
    placed, check = [], []
    t1 = time.time()
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(2)          # PNG encoding releases the GIL: save a page while drawing the next
    paths, saving, later = [], [], []
    for p, img in enumerate(draw_pages(cols, geo, cfg, xh, dpi, placed, item_cache, check)):
        path = os.path.join(out_dir, f'page{p + 1}.png')
        save = (lambda im, pa: lambda: Image.fromarray(im).save(pa, dpi=(dpi, dpi), compress_level=png_level))(img, path)
        if defer is None:
            saving.append(pool.submit(save))
        else:
            later.append(save)
        paths.append(path)
        if images is not None:
            images.append(img)
    for f in saving:
        f.result()
    t_render = time.time() - t1
    t_pdf = 0.0
    ab = lambda f: os.path.abspath(f) if f else None   # noqa: E731
    report = {'xh_mm': xh, 'xh_locked': bool(locked and not fixed), 'dpi': dpi, 'columns_used': len(cols),
              'columns_target': int(cfg['pages']) * geo.NCOL,
              'last_column_fill': round(used, 3), 'pages': paths,
              'pdf': os.path.join(out_dir, 'sheet.pdf') if pdf else None,
              'content': ab(P['content']), 'library': ab(P['library']), 'config': ab(P['config']),
              'figures': [os.path.abspath(f) for f in P['figures'] or []], 'ids': ab(P['ids']),
              'edits': ab(P['edits']), 'orphans': sh.orphans,
              'habits': hand_src, 'uncalibrated': not sh.calibrated,
              'warnings': {k: dict(v) for k, v in E.WARN.items()},
              'paper': cfg['paper'], 'orientation': cfg.get('orientation', 'landscape'),
              'page_mm': [geo.W, geo.H], 'seconds': {'layout': round(t_layout, 2), 'render': round(t_render, 2),
                                                     'pdf': round(t_pdf, 2)},
              'items': placed, 'elements': HE.elements(blocks, sh.ids, placed)}
    if dpi == CHECK_DPI:
        report['collisions'] = check            # qa.py check reads these instead of drawing every line again

    def write():
        for f in [pool.submit(fn) for fn in later]:
            f.result()
        pool.shutdown()
        t = time.time()
        if pdf:
            write_pdf(paths, os.path.join(out_dir, 'sheet.pdf'), dpi)
        report['seconds']['pdf'] = round(time.time() - t, 2)
        json.dump(report, open(os.path.join(out_dir, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False,
                  indent=1)
    if defer is None:
        write()
    else:
        defer.append(write)
    w = report['warnings']
    if w['missing']:
        log('MISSING GLYPHS (rendered as blanks): ' + ''.join(sorted(w['missing'])))
    if w['synth_used']:
        log('synthetic fallback glyphs used: ' + ''.join(sorted(w['synth_used'])))
    if w['unknown_cmd']:
        log('unknown LaTeX commands: ' + ', '.join(sorted(w['unknown_cmd'])))
    if w.get('sketch'):
        log('hand-drawn figure problems: ' + '; '.join(sorted(w['sketch'])))
    if len(cols) > int(cfg['pages']) * geo.NCOL:
        log(f'WARNING: content overflows to {len(cols)} columns ({math.ceil(len(cols) / geo.NCOL)} pages)'
            + (' - the size is locked: hwcs.py edit --unlock fits it again' if report['xh_locked'] else ''))
    log('wrote ' + ', '.join(paths) + f' ({time.time() - t0:.0f}s)')
    return report


class Session:
    """a work folder's sheet kept in memory between renders (the editor's live server): the loaded library, the
    shapes of the blocks and the drawn items.  A change to one element then shapes and draws only that element;
    the rest is placed again as it was drawn (the same pixels as a render from scratch)."""

    def __init__(self):
        self.lib, self.lib_key = None, None
        self.shapes, self.items = E.Memo(), E.Memo()

    def library(self, path):
        stamp = lambda f: os.path.getmtime(f) if os.path.exists(f) else 0   # noqa: E731
        key = (os.path.abspath(path), stamp(os.path.join(path, 'index.json')), stamp(os.path.join(path, 'style.json')))
        if key != self.lib_key:
            self.lib, self.lib_key = E.Lib(path), key
            self.lib.stamp = key
            self.shapes, self.items = E.Memo(), E.Memo()
        return self.lib

    def sheet(self, cfg_path, library, figures, content, calibrated=True, ids_path=None, edits_path=None):
        return Sheet(cfg_path, library, figures, content, calibrated, ids_path, edits_path, lib=self.library(library))

    def make(self, sh, out_dir, dpi=CHECK_DPI, log=print, images=None, defer=None):
        return make(sh, out_dir, dpi, png_level=1, log=log, shape_cache=self.shapes, item_cache=self.items,
                    images=images, defer=defer)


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
    sh = Sheet(a.config, a.library, a.figures, a.content, calibrated=not a.uncalibrated, ids_path=a.ids,
               edits_path=a.edits)
    dpi = 200 if a.preview else a.dpi
    level = a.png_level if a.png_level is not None else (1 if a.preview else 3)
    make(sh, a.out, dpi, xh=a.xh, png_level=level, pdf=not a.no_pdf)


if __name__ == '__main__':
    main()
