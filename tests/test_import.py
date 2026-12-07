#!/usr/bin/env python3
"""From a real-world .tex to a clean library, with font glyphs instead of real handwriting (~20 s).

  python3 tests/test_import.py [--keep DIR]

1. tex_to_markup: a macro argument is not glued to the control word before it (\\lvert#1); \\fontsize takes two
   arguments; heading macros with \\needspace/\\baselineskip become ==/--/** headings (no stray numbers) and give
   the heading colours; {\\rm ..} in math; \\includegraphics[trim=..,clip] becomes crop=; an align* row that
   starts with & is a $$> continuation; \\texttt{a}\\allowbreak\\texttt{b} is one code span; margins, gutter,
   column rules, header and the page count of the compiled PDF go to config.json;
2. qa.py text lists a paragraph that is only a number and a LaTeX command left in plain text;
3. the engine reports "\\lvertAx" as an unknown command (never as a missing glyph), and plan_template.py runs;
4. a superscript * sits at the top-right corner of its base whatever sup_min is; a digit exponent follows it;
5. calibration keeps only part of a superscript raise measured on a few exponents;
6. reading the same template page again replaces its glyphs (choices kept); identical copies do not shrink
   the library check's yardstick; the easily-confused-pairs sheet is drawn.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
SCRIPTS = os.path.join(SKILL, 'scripts')
sys.path.insert(0, SCRIPTS)
PY = sys.executable
FAILS = []

TEX = r'''\documentclass[9pt,letterpaper]{extarticle}
\usepackage[hmargin={10mm,12mm},vmargin=8mm,includehead]{geometry}
\usepackage{amsmath,fancyhdr,multicol,xcolor,needspace,graphicx}
\definecolor{headblue}{HTML}{1F4FD1}
\pagestyle{fancy}\fancyhf{}
\fancyhead[C]{\footnotesize Linear Algebra Notes}
\fancyfoot[R]{\thepage}
\setlength{\columnsep}{4mm}
\setlength{\columnseprule}{0.4pt}
\newcommand{\chapterhead}[1]{\par\Needspace{5\baselineskip}\medskip{\Large\bfseries\color{headblue}#1\par}\nobreak\hrule\nobreak\smallskip}
\newcommand{\blockhead}[1]{\par\needspace{3\baselineskip}\smallskip{\bfseries\color{headblue}#1\par}\nobreak}
\newcommand{\minorhead}[1]{\par\needspace{2\baselineskip}{\bfseries #1\par}\nobreak}
\newcommand{\abs}[1]{\left\lvert#1\right\rvert}
\begin{document}
\fontsize{7.5}{8.6}\selectfont
\begin{multicols}{2}
\chapterhead{1\quad Vectors}
\blockhead{Norms}
\minorhead{Triangle inequality}
For all vectors
\[\abs{Ax-b}\le\abs{u}+\abs{v}.\]
Unit length: $x_{\rm unit}=x/\abs{x}$.
\begin{align*}
f(x)={}&a_0+a_1x\\[-2pt]
&+a_2x^2,\\
g(x)&=b_0.
\end{align*}
Call \texttt{solve}\allowbreak\texttt{System} once.
\includegraphics[trim=10bp 20bp 30bp 5bp,clip,width=.5\linewidth]{fig.png}
\includegraphics[trim=10bp 20bp 30bp 5bp,clip,width=.5\linewidth]{fig2.png}
\end{multicols}
\end{document}
'''


def check(ok, msg):
    print(('  ok   ' if ok else '  FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def run(args, ok_codes=(0,)):
    r = subprocess.run([PY] + args, capture_output=True, text=True)
    if r.returncode not in ok_codes:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(1)
    return r.stdout


def sheet(tmp):
    src = os.path.join(tmp, 'src')
    os.makedirs(src, exist_ok=True)
    open(os.path.join(src, 'notes.tex'), 'w').write(TEX)
    Image.new('RGB', (200, 100), 'white').save(os.path.join(src, 'fig.png'))                 # 72 dpi: px = bp
    Image.new('RGB', (400, 200), 'white').save(os.path.join(src, 'fig2.png'), dpi=(144, 144))  # 2 px per bp
    import pymupdf as fitz                                                    # "compiled" PDF, other name
    doc = fitz.open()
    for _ in range(2):
        doc.new_page().insert_text((72, 72), 'For all vectors')
    doc.save(os.path.join(src, 'Linear-notes-final.pdf'))
    return os.path.join(src, 'notes.tex')


def ink_centre(it):
    v = it['v']
    return it['y'] + it['s'] * (v.top - v.dep) / 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_import_')
    os.makedirs(tmp, exist_ok=True)

    print('1. tex_to_markup')
    tex = sheet(tmp)
    work = os.path.join(tmp, 'work')
    os.makedirs(work, exist_ok=True)
    out = run([os.path.join(SCRIPTS, 'tex_to_markup.py'), tex, '--out', os.path.join(work, 'content.md'),
               '--config-out', os.path.join(work, 'config.json'), '--figures-out', os.path.join(work, 'figures')])
    md = open(os.path.join(work, 'content.md')).read()
    cfg = json.load(open(os.path.join(work, 'config.json')))
    lines = md.splitlines()
    print('   ' + '\n   '.join(lines))
    check(r'\left\lvert Ax-b\right\rvert' in md and 'lvertAx' not in md, r'\abs{Ax-b} -> \lvert Ax-b')
    check(not any(ln.strip().replace('.', '').isdigit() for ln in lines), 'no paragraph that is only a number '
                                                                         '(\\fontsize, \\needspace)')
    check('== 1 Vectors' in lines and '-- Norms' in lines and '** Triangle inequality' in lines,
          'heading macros -> ==, --, ** headings')
    check(cfg.get('colors', {}).get('section') == '#1F4FD1' and cfg['colors'].get('subsection') == '#1F4FD1'
          and 'bhead' not in cfg['colors'], f'heading colours from the macros: {cfg.get("colors")}')
    check(r'x_{\mathrm{unit}}' in md and r'\rm' not in md, r'{\rm unit} -> {\mathrm{unit}}')
    disp = [ln for ln in lines if ln.startswith('$$')]
    check(len(disp) == 4 and disp[1].startswith('$$ f(x)') and disp[2].startswith('$$> +a_2')
          and disp[3].startswith('$$ g(x)'), 'align*: a row starting with & continues the row above ($$>)')
    check('`solveSystem`' in md, r'\texttt{solve}\allowbreak\texttt{System} -> one code span')
    check('[fig fig.png 0.5 crop=10,5,170,80]' in md, 'trim=l b r t,clip -> crop= in pixels (72 dpi)')
    check('[fig fig2.png 0.5 crop=20,10,340,160]' in md, 'trim -> crop= at the picture\'s own dpi (144)')
    check(cfg.get('margins_mm') == {'left': 10.0, 'right': 12.0, 'top': 8.0, 'bottom': 8.0}
          and cfg.get('gutter_mm') == 4.0 and cfg.get('column_rules') is True,
          f'margins {cfg.get("margins_mm")}, gutter {cfg.get("gutter_mm")}, rules {cfg.get("column_rules")}')
    check(cfg.get('header') == {'text': 'Linear Algebra Notes', 'page_numbers': True}, f'header {cfg.get("header")}')
    check(cfg.get('pages') == 2, f'pages from the compiled PDF next to the .tex: {cfg.get("pages")}')
    check('CHECK these' not in out, 'nothing left to check')

    print('2. qa.py text: leftovers')
    bad = os.path.join(work, 'bad.md')
    open(bad, 'w').write('9.1\n\n== 1 Vectors\nSome \\needspace text, $a$ and `\\code`.\n$$ x^2\n')
    out = run([os.path.join(SCRIPTS, 'qa.py'), 'text', '--content', bad, '--source',
               os.path.join(work, 'content.md')])
    sus = [ln for ln in out.splitlines() if ln.startswith('suspect')]
    check(len(sus) == 2 and 'line 1' in sus[0] and '\\needspace' in sus[1], 'a lone number and a command in text '
                                                                           f'are listed ({len(sus)})')

    print('3. glued commands')
    lib = os.path.join(tmp, 'lib')
    if not os.path.exists(os.path.join(lib, 'index.json')):
        run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', lib, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
             '--variants', '2', '--chars', 'abcdefghijklmnopqrstuvwxyzACπε0123456789*+-=()|.,:'])
    import hwcs_engine as E
    E.set_style({})
    E.set_library(E.Lib(lib), calibrated=False)
    E.reset_warnings()
    E.math_box(r'\left\lvertAx-b\right\rvert', E.St())
    check('\\lvertAx' in E.WARN['unknown_cmd'] and not any(len(k) > 1 for k in E.WARN['missing']),
          f'"\\lvertAx" is an unknown command, not a missing glyph ({dict(E.WARN["unknown_cmd"])})')
    E.reset_warnings()
    E.math_box(r'N_{\rm world}', E.St())
    check(not E.WARN['unknown_cmd'], r'{\rm world} in the engine')
    glued = os.path.join(work, 'glued.md')
    open(glued, 'w').write('== 1 Test\nResidual: $\\left\\lvertAx-b\\right\\rvert\\le\\epsilon$.\n')
    out = run([os.path.join(SCRIPTS, 'plan_template.py'), '--content', glued, '--config',
               os.path.join(work, 'config.json'), '--out', os.path.join(tmp, 'tpl'), '--formulas', '0',
               '--sentences', '0'])
    check('unknown LaTeX command \\lvertAx' in out, 'plan_template.py: FIX BEFORE WRITING names \\lvertAx')

    print('4. raised superscripts')
    pos = {}
    for sm in (0.62, 1.3):
        E.set_hand({'sup_min': sm, 'sup_max': sm + 0.4, 'math_play': 0.0, 'jit_y': 0.0, 'jit_size': 0.0})
        E.RNG = np.random.default_rng(1)
        b = E.math_box('C^*', E.St())
        C = next(it for it in b.items if it['v'].ch == 'C')
        star = next(it for it in b.items if it['v'].ch == '*')
        b2 = E.math_box('x^2', E.St())
        two = next(it for it in b2.items if it['v'].ch == '2')
        pos[sm] = (ink_centre(star), C['y'] + C['s'] * C['v'].top, two['y'])
    (s1, ctop, t1), (s2, _, t2) = pos[0.62], pos[1.3]
    check(abs(s1 - s2) < 0.05 and abs(s1 - (ctop - 0.08)) < 0.12,
          f'the star of C^* is centred at the top of C ({s1:.2f} vs {ctop:.2f}) whatever sup_min is ({s2:.2f})')
    check(t2 - t1 > 0.5, f'the exponent of x^2 follows sup_min ({t1:.2f} -> {t2:.2f})')
    E.set_hand({})

    print('5. superscript calibration')
    import calibrate as K
    P0 = dict(E.DEFAULT_HAND)
    P = dict(P0, sup_min=P0['sup_min'] + 0.67, sup_max=P0['sup_max'] + 0.67, supsub_up=P0['supsub_up'] + 0.67)
    ev = {'sup_raise': {'glyphs': 4, 'delta': 0.0}}
    Q = K.damp_sup_raise(P0, P, ev)
    check(abs(Q['sup_min'] - (P0['sup_min'] + 0.3)) < 1e-6 and ev['sup_raise']['applied'] == 0.3,
          f'4 exponents measured +0.67: sup_min {P0["sup_min"]} -> {Q["sup_min"]:.2f} (at most +0.3)')
    P = dict(P0, sup_min=P0['sup_min'] + 0.2)
    Q = K.damp_sup_raise(P0, P, {'sup_raise': {'glyphs': 12}})
    check(abs(Q['sup_min'] - (P0['sup_min'] + 0.2 * 12 / 16)) < 1e-6, 'many exponents: most of the change stays')

    print('6. library: pages read again, identical copies, confusable pairs')
    import hwcs_lib as HL
    import extract_template as X
    again = os.path.join(tmp, 'lib_again')
    shutil.rmtree(again, ignore_errors=True)
    shutil.copytree(lib, again)
    W = HL.LibraryWriter(again)
    tid = 'sheet-test-0001'
    for k, g in enumerate(W.idx['glyphs'][:6]):
        g['src'], g['note'] = 'T', f'{tid} p1 r1 c{k + 1}'
    W.idx['glyphs'][0]['on'] = False
    W.save()
    n0 = len(W.idx['glyphs'])
    W = HL.LibraryWriter(again)
    old = X.drop_pages_read_before(W, {(tid, 1)}, again)
    check(len(old) == 6 and len(W.idx['glyphs']) == n0 - 6 and old[f'{tid} p1 r1 c1']['on'] is False
          and not os.path.exists(os.path.join(again, old[f'{tid} p1 r1 c1']['file'])),
          'the page read before: its 6 glyphs are taken out, their choices handed on')
    var = os.path.join(tmp, 'lib_var')                # two copies per character: one sits 0.15 x-heights higher
    shutil.rmtree(var, ignore_errors=True)
    run([os.path.join(SCRIPTS, 'libtool.py'), 'add-font', var, os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'),
         '--variants', '1', '--chars', 'abcdefghijklmnopqrstuvwxyz0123456789'])
    idx = HL.load_index(var)
    idx['glyphs'] += [dict(g, id=g['id'] + 'h', base=g['base'] + 0.15 * g['ppu']) for g in idx['glyphs']]
    json.dump(idx, open(os.path.join(var, 'index.json'), 'w'))
    _, info = HL.check_library(var)
    dup = os.path.join(tmp, 'lib_dup')                # the same library with every glyph twice
    shutil.rmtree(dup, ignore_errors=True)
    shutil.copytree(var, dup)
    idx['glyphs'] += [dict(g, id=g['id'] + 'b') for g in idx['glyphs']]
    json.dump(idx, open(os.path.join(dup, 'index.json'), 'w'))
    f2, info2 = HL.check_library(dup)
    f1 = {f['id'] for f in HL.check_library(var)[0]}
    check(info['spread'] > 0.1 and abs(info2['spread'] - info['spread']) < 0.01 and
          {f['id'].rstrip('b') for f in f2} <= f1,
          f'every glyph twice: the same yardstick ({info["spread"]} / {info2["spread"]}) and no new findings')
    png, pairs = HL.confusable_sheet(lib, os.path.join(tmp, 'confusable.png'))
    check(png and os.path.exists(png) and 'x/π' in pairs, f'easily confused pairs drawn: {", ".join(pairs)}')

    print(f'files in {tmp}')
    if FAILS:
        print(f'FAIL ({len(FAILS)})')
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
