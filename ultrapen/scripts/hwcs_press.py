"""Raster print proofs with optional grayscale and stroke adjustment."""
import copy
import os
import json
import cv2
import numpy as np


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
    sh.cfg['review'] = True
    sh.cfg['safe_mm'] = a.safe
    RS.E.set_style(sh.cfg)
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
    rep['review'] = checks
    rep['pdf'] = os.path.abspath(path)
    with open(os.path.join(out, 'report.json'), 'w', encoding='utf-8') as f:
        json.dump(rep, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out,'proof.json'),'w',encoding='utf-8') as f:
        json.dump(stats,f,indent=2)
    print(path, json.dumps({k:v for k,v in stats.items() if k!='issues'},indent=2))
