"""Rank glyph variants on explicit request, using the full source inventory."""
import numpy as np


def used_chars(st):
    import render_sheet as RS
    from plan_template import inventory
    sheet = RS.Sheet(st['config'], st['library'], [st['figures']] if st['figures'] else [],
                     st['content'], ids_path=st.W('ids.json'), edits_path=st.W('edits.json'))
    return inventory(sheet.blocks, sheet.cfg, sheet.geo)[0]


def rank_glyphs(path, used=None, threshold=.90):
    """Compare each variant with its closest competing label. Prefer typical, distinct ink."""
    import hwcs_lib as lib
    from collections import defaultdict
    pairs = lib.CONFUSABLE + [('0','D'), ('0','O'), ('1','I'), ('l','1'), ('l','I'),
                              ('p','ρ'), ('p','P'), ('k','κ'), ('v','ν'), ('w','ω'), ('f','s')]
    by = defaultdict(list)
    for g in lib.load_index(path)['glyphs']:
        if g.get('on', True) and g['src'] not in ('Y','G') and (used is None or g['ch'] in used):
            by[g['ch']].append(g)
    vectors = {}
    def vec(g):
        if g['id'] not in vectors:
            vectors[g['id']] = lib.shape_vector_own_size(path, g)
        return vectors[g['id']]
    hits, best = [], {}
    rivals = defaultdict(set)
    for a,b in dict.fromkeys(pairs):
        if not by[a] or not by[b]:
            continue
        rivals[a].add(b)
        rivals[b].add(a)
        similarity = max((float(vec(i) @ vec(j)) for i in by[a] for j in by[b]
                          if vec(i) is not None and vec(j) is not None), default=0)
        if similarity >= threshold:
            hits.append(dict(pair=a+b, similarity=round(similarity, 3)))
    for ch in sorted({ch for h in hits for ch in h['pair']}):
        own = [g for g in by[ch] if vec(g) is not None]
        others = [vec(g) for c in rivals[ch] for g in by[c] if vec(g) is not None]
        def score(g):
            v = vec(g)
            return .35*float(np.mean([v @ vec(o) for o in own])) - max(float(v @ z) for z in others)
        if len(own) > 1:
            best[ch] = max(own, key=score)['id']
    return dict(pairs=sorted(hits, key=lambda h: -h['similarity']), best=best)
