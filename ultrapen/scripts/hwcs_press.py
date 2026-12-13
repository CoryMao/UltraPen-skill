"""Opt-in paper changes, bounded column tuning and raster print proofs."""
import copy
import os
import json
import cv2
import numpy as np


def settings(cfg, edits):
    for op in (edits or {}).get('edits', []):
        if op['op'] == 'paper':
            cfg['paper'] = op['format']
            cfg['safe_mm'] = op['margin']
            cfg['margins_mm'] = {side: op['margin'] + (2.5 if side == 'bottom' else .5)
                                 for side in ('top','bottom','left','right')}
        if op['op'] == 'legibility':
            cfg['legibility'] = op['enabled']


def balance(sh, xh):
    """Try columns independently, then validate the combined plan in actual reading order."""
    import hwcs_engine as E
    import render_sheet as RS
    width, height, _, _ = sh.geo.cols(xh)
    original = sh.shape()
    cols, _ = sh.layout(xh, original, final=False)
    if len(cols) > sh.geo.NCOL * sh.cfg['pages']:
        raise ValueError('Unlock size and fit the page count before balancing.')
    def positions(groups):
        return [(i, c) for c, col in enumerate(groups) for i in
                dict.fromkeys(it.bid for _, it in col if it.bid is not None)]
    where = positions(cols)
    if len(set(i for i, c in where)) != len(where):
        raise ValueError('A block crosses columns. Split it before balancing.')
    def filled(col):
        return max((y + E.item_height(t) for y, t in col), default=0) / height
    def squeezed(col):
        return {t.bid for _, t in col if getattr(t, 'squeezed', False)}
    index = {bid: k for k, bid in enumerate(sh.ids) if bid is not None}
    accepted = []
    result = original[:]
    for n, col in enumerate(cols):
        ids = [i for i, c in where if c == n]
        if not ids:
            continue
        lo, hi = index[ids[0]], index[ids[-1]]+1
        best = None
        for gain in (.16, .10, .06, .03):
            look = copy.deepcopy(sh.look)
            changes = []
            for k in range(lo, hi):
                i, b = sh.ids[k], sh.blocks[k]
                if b[0] == 'fig':
                    w = look.figw.get(i, b[2])
                    if w > .45 and filled(col) > .88:
                        look.figw[i] = round(w*.90, 4)
                        changes.append(dict(op='figure', id=i, width=look.figw[i]))
                elif b[0] in ('para','display','bullet','num'):
                    factor = gain if b[0]=='display' else gain*.48
                    old = look.scale.get(i, 1.)
                    sc = min(3., round(old*(1+factor), 4))
                    if sc > old:
                        changes.append(dict(op='size', id=i, scale=sc))
                        look.scale[i] = sc
            if not any(o['op']=='size' for o in changes):
                continue
            trial = RS.shape(sh.blocks[lo:hi], sh.cfg['seed'], sh.ids[lo:hi], look)
            groups = E.paginate(E.items_from_shapes(trial, width-.3, warn_squeeze=False), height, sh.geo.NCOL)
            if len(groups)!=1 or filled(groups[0]) > .99 or filled(groups[0]) < filled(col)-.005:
                continue
            if squeezed(groups[0]) - squeezed(col):
                continue
            if any(t.kind=='display' and getattr(t,'squeezed',False) for _, t in groups[0]):
                continue
            best = (trial, changes)
            break
        if best:
            result[lo:hi] = best[0]
            accepted.extend(best[1])
    after, _ = sh.layout(xh, result, final=False)
    if positions(after) != where or any(filled(col)>1 for col in after):
        return []
    return accepted


def enhance(rgb, dpi, mono, contrast, stroke):
    if mono:
        rgb = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if contrast != 1:
        curve = np.clip(255 - (255-np.arange(256))*contrast, 0, 255).astype('uint8')
        rgb = cv2.LUT(rgb, curve)
    if stroke:
        # Stroke is the requested total extra line thickness in millimetres.
        delta = stroke*dpi/50.8
        for _ in range(int(delta)):
            rgb = cv2.erode(rgb, cv2.getStructuringElement(cv2.MORPH_CROSS,(3,3)))
        rgb = cv2.addWeighted(rgb, 1-delta%1, cv2.erode(rgb, np.ones((3,3),np.uint8)), delta%1, 0)
    return cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB) if mono else rgb


def proof(st, a):
    import render_sheet as RS
    from hwcs_review import margins, review
    from qa import find_collisions
    from collections import Counter
    from PIL import Image
    if not (1 <= a.contrast <= 2 and 0 <= a.stroke <= .15):
        raise ValueError('Use contrast 1 to 2 and stroke 0 to 0.15 mm.')
    if not 0 <= a.safe <= 25:
        raise ValueError('Safety margin must be between 0 and 25 mm.')
    st.need('config','library','content')
    sh = RS.Sheet(st['config'], st['library'], [st['figures']] if st['figures'] else [],
                  st['content'], ids_path=st.W('ids.json'), edits_path=st.W('edits.json'))
    out = st.W('proof', str(a.dpi))
    rep = RS.make(sh, out, a.dpi, pdf=False)
    edges = []
    for fn in rep['pages']:
        with Image.open(fn) as src:
            image = enhance(np.asarray(src.convert('RGB')), a.dpi, a.mono, a.contrast, a.stroke)
        edges.append(margins(image, a.dpi))
        Image.fromarray(image).save(fn, dpi=(a.dpi,a.dpi), compress_level=2)
    path = os.path.join(out,'proof.pdf')
    RS.write_pdf(rep['pages'],path,a.dpi)
    flip = 'short' if sh.geo.W > sh.geo.H else 'long'
    warnings = []
    if a.flip and a.flip != flip:
        warnings.append('Requested duplex edge would invert the back for side-to-side reading.')
    if len(edges) % 2:
        warnings.append('The final back is blank.')
    if any(not e or min(e.values()) < a.safe for e in edges):
        warnings.append('Blank page or ink within the requested safety margin.')
    if rep['columns_used'] > rep['columns_target'] or rep['warnings']['missing']:
        warnings.append('Overflow or missing glyphs. Review the render report.')
    rep['collisions'] = find_collisions(rep)
    checks = review(rep, edges, dict(sh.cfg, safe_mm=a.safe))
    counts = Counter(x['kind'] for x in checks['issues'])
    if counts:
        warnings.append('Review: ' + ', '.join(f'{kind} ({n})' for kind,n in counts.items()))
    stats = dict(margins=edges, safe_mm=a.safe, issues=checks['issues'], duplex_edge=flip, warnings=warnings, dpi=a.dpi,
                 paper=rep['paper'], pages=len(edges), x_height_mm=rep['xh_mm'],
                 mono=a.mono, stroke_mm=a.stroke, contrast=a.contrast)
    with open(os.path.join(out,'proof.json'),'w',encoding='utf-8') as f:
        json.dump(stats,f,indent=2)
    print(path, json.dumps({k:v for k,v in stats.items() if k!='issues'},indent=2))
