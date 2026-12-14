"""Geometry regressions using only the bundled font."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ultrapen' / 'scripts'))
import hwcs_engine as E
from plan_template import font_library


def test_math_ink():
    E.set_library(font_library('abxyiLQ0123456789I()/A+Dσθγr|=−'))
    st = E.St()
    for seed in range(20):
        E.RNG = np.random.default_rng(seed)
        E.set_hand(dict(script_scale=1.05, script_digit=1.35, sub_factor=1.5, script_ink_max=.74))
        for formula in ('b_0', 'x_i', 'x^2', 'Q^{-1}', 'σ_{rθ}', 'x_i^2'):
            b = E.math_box(formula, st)
            main = E.glyph_height(b.items[0])
            assert len(b.items) > 1
            for it in b.items[1:]:
                assert E.glyph_height(it) <= .740001 * main
                assert it['y'] > 0 if 'sup' in it['tags'] else it['y'] < 0
        for f in ('√(I/A)', r'\sqrt(I/A)', r'\sqrt[3](I/A)', '√(1+√(I/A))', r'\sqrt{\frac{a^2}{b_0}}'):
            b = E.math_box(f, st)
            ink = [it for it in b.items if 'sqrt' in it.get('marks', ())]
            assert ink and b.tall
            if 'I/A' in f:
                assert 'I/A)' in ''.join(it['v'].ch for it in ink if it['k'] == 'g')
            bar = [it for it in b.items if it['k'] == 's' and not it.get('marks')][-1]
            assert bar['pts'][-1][0] >= max(E.ink_right(it) for it in ink if it['k'] == 'g')
            assert bar['pts'][-1][0] < b.w
        b = E.math_box(r'x_{\sqrt{a+b}}', st)
        assert all(-.01 <= x <= b.w + .01 for it in b.items for x, y in it.get('pts', []))
        b = E.math_box('√(a+b)+x', st)
        assert b.items[-1]['v'].ch == 'x' and 'sqrt' not in b.items[-1].get('marks', ())
        for cap in (.5, .9):
            E.set_hand(dict(script_scale=1.05, script_digit=1.35, script_ink_max=cap))
            main, power = E.math_box('x^2', st).items
            assert abs(E.glyph_height(power) / E.glyph_height(main) - cap) < 1e-6
        E.set_hand(dict(script_scale=.5, sub_factor=.7, script_ink_max=.74))
        b = E.math_box('b_i', st)
        assert E.glyph_height(b.items[1]) <= .741 * E.glyph_height(b.items[0])
    E.set_hand(dict(sup_max=.5, jit_y=0))
    assert E.HAND['script_ink_max'] == 0
    assert E.math_box('x^2', st).items[-1]['y'] == .5
    for f in ('√(x', r'\text{√(x)}'):
        assert not any('sqrt' in it.get('marks', ()) for it in E.math_box(f, st).items)
    for f in (r'√[{a]}](x)', r'\sqrt[{a]}](x)'):
        assert any('sqrt' in g.get('marks', ()) and g['v'].ch == 'x'
                   for g in E.math_box(f, st).items if g['k']=='g')
    E.set_hand(dict(script_ink_max=.74))
    for rows in (0, 1):
        base, sub = E.math_box('b', st), E.math_box('i', st)
        g = sub.items[0]
        import copy
        v = g['v'] = copy.copy(g['v'])
        v.cache = {}
        v.A = np.zeros_like(v.A)
        v.A[:rows] = 1
        before = g['s']
        E.fit_script(base, sub, 1.)
        assert np.isclose(g['s']/before, 1.2 if rows else 1.)
    print('PASS')


if __name__ == '__main__':
    test_math_ink()
