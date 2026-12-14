"""STEM layout, full partials and independent integral limits."""
import sys
from pathlib import Path
import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / 'ultrapen' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import hwcs_engine as E
import hwcs_edit as HE
from plan_template import font_library


def main():
    E.set_library(font_library('abxh02∫Σ∂()'), calibrated=False)
    E.set_hand(dict(math_play=0, jit_size=0, limit_scale=.68))
    st = E.St(display=True)

    def bounds(expr, scale):
        E.HAND['integral_scale'] = scale
        E.keyed(1, 1, 1)
        return [g['s'] for g in E.math_box(expr, st).items if g['k']=='g' and g['v'].ch=='2']

    E.set_style({})
    assert bounds(r'\int_2', .6) == bounds(r'\int_2', .85)
    E.set_style(dict(legibility=True))
    assert bounds(r'\int_2', .6) != bounds(r'\int_2', .85)
    assert bounds(r'\sum_2', .6) == bounds(r'\sum_2', .85) != []
    assert st.frac().frac().size >= .8*.92
    box = E.math_box(r'\pd{b}{x}', st)
    assert [g['v'].ch for g in box.items if g['k']=='g'] == list('∂b∂x')
    box = E.math_box(r'(\frac{b}{h^2})', st)
    assert box.items[0]['sy'] > 1
    assert HE.check_op(dict(op='legibility', enabled='yes'), {})
    print('PASS')


if __name__ == '__main__':
    main()
