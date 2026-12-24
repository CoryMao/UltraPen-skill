#!/usr/bin/env python3
"""Roots without braces, as a PDF gives them, with font glyphs and no root glyph in the library (~2 s).

  python3 tests/test_roots.py

A PDF prints the root sign and the bar; its text has only the sign, so `√(I/A)` and `√10` arrive as a
character (typed into content.md) or converted to `\\sqrt (I/A)` and `\\sqrt 10` (pdf_to_markup.py).
Checks: the root is drawn even though the library has no `√`; the bar covers a whole (..) group, a whole
number, a minus sign with what follows it; braced roots and roots of one token stay as in TeX; a script after
the group belongs to the root; `\\text{√(x)}` stays text; an unclosed `(` covers only itself.
"""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'ultrapen', 'scripts'))
import numpy as np
import hwcs_engine as E
from plan_template import font_library

FAILS = []


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def covered(src):
    """(glyphs under a root bar, glyphs outside, root signs drawn, a root glyph used, the bar covers its glyphs)"""
    E.keyed(5, len(src))
    b = E.math_box(src, E.St(display=True))
    under = ''.join(it['v'].ch for it in b.items if it['k'] == 'g' and 'sqrt' in it.get('marks', ()))
    outside = ''.join(it['v'].ch for it in b.items if it['k'] == 'g' and 'sqrt' not in it.get('marks', ()))
    bars = [it for it in b.items if it['k'] != 'g' and 'sqrt' not in it.get('marks', ())]
    glyph = any(it['k'] == 'g' and it['v'].ch == '√' for it in b.items)
    inside = [it for it in b.items if it['k'] == 'g' and 'sqrt' in it.get('marks', ())]
    reach = max((x for it in bars for x, _ in it['pts']), default=0.0)
    ok = all(E.ink_right(it) <= reach for it in inside)
    return under, outside, len(bars) // 4, glyph, ok


def main():
    E.set_library(font_library('abxyinIA0123456789()+-/=.π'), calibrated=False)
    E.set_hand({})
    E.HAND['math_play'] = 0.0
    check('√' not in E.LIB.by, 'the library has no root glyph')
    for src, under, outside in [
            (r'\sqrt (I/A)', '(I/A)', ''),          # pdf_to_markup.py output for √(I/A)
            ('√(I/A)', '(I/A)', ''),                # the character typed into content.md
            (r'\sqrt(a+b)+x', '(a+b)', '+x'),
            (r'\sqrt 10', '10', ''),
            ('√10', '10', ''),
            (r'\sqrt 2.5n', '2.5', 'n'),
            ('√2x', '2', 'x'),                      # one digit: one token, as in TeX
            (r'\sqrt x+1', 'x', '+1'),
            (r'\sqrt{x+1}', 'x+1', ''),
            (r'\sqrt[3](a+b)', '(a+b)', '3'),
            ('√(x)^2', '(x)', '2'),                 # the square belongs to the root
            ('√(x', '(', 'x'),                      # never closed: the old single token
            (r'\frac{1}{√(2π)}', '(2π)', '1'),
    ]:
        got, out, roots, glyph, ok = covered(src)
        check(got == under and out == outside and roots == 1 and not glyph and ok,
              f'{src}: under the bar {got!r} (want {under!r}), outside {out!r} (want {outside!r}), '
              f'{roots} root(s) drawn, root glyph used: {glyph}, bar covers its glyphs: {ok}')
    got, out, roots, glyph, ok = covered('√-1')
    check(got == '-1' and roots == 1 and not glyph and ok, f'√-1: the minus and the 1 under the bar ({got!r})')
    E.keyed(5, 0)
    b = E.math_box('√(1+√(I/A))', E.St(display=True))
    strokes = sum(it['k'] != 'g' for it in b.items)
    got = ''.join(it['v'].ch for it in b.items if it['k'] == 'g' and 'sqrt' in it.get('marks', ()))
    check(strokes == 8 and got == '(1+(I/A))', f'√(1+√(I/A)): two roots, all under the outer bar ({got!r})')
    got, out, roots, glyph, ok = covered(r'\text{√(x)} = √2')
    check(roots == 1 and got == '2' and '(x)' in out, rf'\text{{√(x)}}: stays text; √2 after it is a root ({got!r})')
    got, out, roots, glyph, ok = covered('a = √')
    check(roots == 1 and out == 'a=', f'a bare √ is drawn as a root sign ({roots})')
    if FAILS:
        print(f'FAIL: {len(FAILS)} check(s)')
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
