"""Local print and handwriting checks. All distances are physical mm unless noted."""
import numpy as np
import cv2


def margins(rgb, dpi):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if rgb.ndim == 3 else rgb
    rows = np.flatnonzero(gray.min(1) < 235)
    cols = np.flatnonzero(gray.min(0) < 235)
    if not rows.size:
        return None
    return {k: round(float(v) * 25.4 / dpi, 2) for k, v in zip(
        ('left', 'top', 'right', 'bottom'),
        (cols[0], rows[0], gray.shape[1]-1-cols[-1], gray.shape[0]-1-rows[-1]))}


def height(g):
    v = g['v']
    if 'review_height' not in v.cache:
        rows = np.flatnonzero(v.A.max(1) > .22)
        v.cache['review_height'] = float(rows[-1]-rows[0]+1)/v.ppu if rows.size else 0
    return v.cache['review_height'] * g['s'] * abs(g['sy'])


def mark_scripts(parent, result):
    main = max((height(g) for g in parent.items if g['k'] == 'g'), default=0)
    if main <= 0:
        return
    for g in result.items[len(parent.items):]:
        if g['k'] == 'g' and set(g.get('tags', ())).intersection(('sub', 'sup')):
            g['ink_ratio'] = max(g.get('ink_ratio', 0), height(g)/main)


def mark_root(box):
    from hwcs_engine import ink_right
    rule = box.items[3]
    edge = max([ink_right(g) for g in box.items[4:] if g['k'] == 'g']
               + [x for g in box.items[4:] for x, _ in g.get('pts', ())], default=0)
    if edge > rule['pts'][-1][0]:
        rule['short_root'] = True


def line_metrics(it):
    pieces = [g for _, b in it.line.items for g in b.items] if it.kind == 'line' else it.box.items
    letters = [g for g in pieces if g['k'] == 'g' and g['v'].ch.isalnum()]
    return dict(min_ink_xh=round(min(map(height, letters), default=0), 4),
                script_ratio=round(max((g.get('ink_ratio', 0) for g in letters), default=0), 4),
                short_root=any(g.get('short_root') or (g['k'] == 'g' and g['v'].ch == '√') for g in pieces))


def review(rep, edges, cfg):
    issues = []
    def note(kind, r=None, **kw):
        r = r or {}
        issues.append(dict(kind=kind, id=r.get('id'), page=r.get('page'), **kw))

    safe = float(cfg.get('safe_mm', 8))
    tiny = float(cfg.get('min_ink_mm', .65))
    cap = float(cfg.get('max_script_ratio', .80))
    for page, edge in enumerate(edges, 1):
        if not edge:
            note('blank page', {'page': page})
        elif min(edge.values()) < safe:
            note('margin', {'page': page}, mm=min(edge.values()))
    if rep['columns_used'] > rep['columns_target']:
        note('overflow')
    for e in rep['elements']:
        if not e['places']:
            note('unplaced', e)
    for c in rep.get('collisions', []):
        note(c['kind'], rep['items'][c['item']])
    for r in rep['items']:
        h = r.get('min_ink_xh', 0)*rep['xh_mm']
        if 0 < h < tiny:
            note('small ink', r, mm=round(h, 2))
        if r.get('script_ratio', 0) > cap + .001:
            note('large script', r, ratio=r['script_ratio'])
        if r.get('short_root'):
            note('check radical', r)
        if 'squeezed' in r.get('marks', []):
            note('compressed formula', r)
    for ch in rep['warnings'].get('missing', {}):
        note('missing glyph', char=ch)
    return dict(margins=edges, safe_mm=safe, issues=issues, collisions_checked='collisions' in rep)
