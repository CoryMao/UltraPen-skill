"""Paper settings and conservative size adjustments for the live editor."""
import copy


def settings(cfg, edits):
    for op in (edits or {}).get('edits', []):
        if op['op'] == 'paper':
            cfg['paper'] = op['format']
            cfg['safe_mm'] = op['margin']
            cfg['margins_mm'] = {side: op['margin'] + (2.5 if side == 'bottom' else .5)
                                 for side in ('top','bottom','left','right')}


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
