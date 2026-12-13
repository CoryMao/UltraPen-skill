"""Small deterministic print and math fixtures. No handwriting samples required."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'ultrapen'/'scripts'))
import hwcs_press as press
import hwcs_review as review
import hwcs_engine as E
import hwcs_edit as HE
import plan_template as PT

def main():
    rgb = np.full((120,150,3),255,np.uint8)
    rgb[10:-20,30:-40] = (120,90,110)
    edges = review.margins(rgb,254)
    assert edges == dict(left=3,top=1,right=4,bottom=2)
    assert review.margins(rgb[:5],254) is None
    out = press.enhance(rgb,600,True,1.25,.1)
    assert out[9,35,0] < 255 and np.array_equal(out[:,:,0],out[:,:,2])
    assert rgb[9,35,0] == 255
    cfg = {}
    paper = dict(op='paper',format='A4',margin=9)
    assert not HE.check_op(paper,{})
    assert HE.check_op(dict(paper,margin=-1),{})
    press.settings(cfg,dict(edits=[paper,dict(op='legibility',enabled=True)]))
    assert cfg['paper']=='A4' and min(cfg['margins_mm'].values())>9
    E.set_style(cfg)
    E.set_library(PT.font_library(set('x02abh()∂∫iD')),calibrated=False)
    E.keyed(1,1,1)
    st = E.St()
    assert st.frac().frac().size >= .8*.92
    box = E.math_box(r'\pd{b}{x}',st)
    assert [g['v'].ch for g in box.items if g['k']=='g']==list('∂b∂x')
    box = E.math_box(r'(\frac{b_0}{h^2})',st)
    assert box.items[0]['sy']>1 and any(g.get('ink_ratio') for g in box.items)
    root = E.math_box(r'\sqrt{x^2}',st)
    root.items[3]['pts'][-1]=(0,0)
    review.mark_root(root)
    assert root.items[3]['short_root']
    r = dict(columns_used=2, columns_target=1, warnings={'missing':{'D':1}},
             elements=[dict(id=1,places=[])],xh_mm=1,
             items=[dict(id=2,page=1,script_ratio=.9,min_ink_xh=.4,short_root=True)])
    report=review.review(r,[edges],cfg)
    assert {i['kind'] for i in report['issues']} == {
        'margin','overflow','unplaced','large script','small ink','check radical','missing glyph'}
    print('PASS')

if __name__=='__main__':
    main()
