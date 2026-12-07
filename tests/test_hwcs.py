#!/usr/bin/env python3
"""End-to-end test of the one-command flow (hwcs.py) with simulated handwriting, on Letter paper (~15 s).

  python3 tests/test_hwcs.py [--keep DIR] [--paper Letter|A4]

hwcs.py start sample.tex -> the template "filled in" (font glyphs in the boxes, the sentences and formulas
written with planted habits) -> hwcs.py ingest -> hwcs.py render --final.  Checks: the template, the
rendered pages and the PDF are on the asked paper; the PDF holds exactly the PNG pixels (no lossy
compression); the library check and the render check ran; the library zip was written.
"""
import argparse, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, 'ultrapen')
sys.path.insert(0, os.path.join(SKILL, 'scripts'))
PY = sys.executable
TEX = r'''\documentclass[10pt,a4paper]{article}
\usepackage{amsmath,amssymb,multicol,xcolor}
\begin{document}
\begin{multicols}{2}
\section*{Self-test}
\subsection*{Markup features}
\textbf{Bold term:} plain text with $x^2 + y_i \le \frac{a}{b}$ and $\sum_{i=1}^{n} \alpha_i$.
Geometric series converge when the ratio is below one. Estimates are never better than their units.
\begin{itemize}
\item bullet with $\|x\|_\infty$ and $P(x \mid e)$; the quick brown fox jumps over the lazy dog.
\end{itemize}
\[ L(w) = \max_k \sum_{i} p_i\Big[y_{ik} - \gamma x_i\Big] \]
\[ a_n = a_{n-1} + a_{n-2}, \quad e^{i\pi} + b^2 = c^2 \]
\textcolor{red}{coloured words} and \texttt{code()}.
\end{multicols}
\end{document}
'''
PAPER_MM = {'A4': (210.0, 297.0), 'Letter': (215.9, 279.4)}


def hwcs(work, *args):
    r = subprocess.run([PY, os.path.join(SKILL, 'scripts', 'hwcs.py'), '--work', work] + list(args),
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-4000:], r.stderr[-3000:])
        raise SystemExit(f'FAILED: hwcs.py {args[0]}')
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep')
    ap.add_argument('--paper', default='Letter')
    a = ap.parse_args()
    tmp = a.keep or tempfile.mkdtemp(prefix='hwcs_flow_')
    os.makedirs(tmp, exist_ok=True)
    work = os.path.join(tmp, 'hwcs')
    tex = os.path.join(tmp, 'sheet.tex')
    open(tex, 'w', encoding='utf-8').write(TEX)
    fails = []
    import selftest as T
    hand = os.path.join(tmp, 'hand')
    if not os.path.exists(os.path.join(hand, 'index.json')):
        T.run([os.path.join(SKILL, 'scripts', 'libtool.py'), 'add-font', hand,
               os.path.join(SKILL, 'assets', 'DejaVuSans.ttf'), '--variants', '1'])
    print('start')
    out = hwcs(work, 'start', tex, '--paper', a.paper, '--effort', 'quick')
    print('   ' + '\n   '.join(l.strip() for l in out.splitlines() if 'TEMPLATE' in l or 'using' in l or 'differences' in l))
    lay = os.path.join(work, 'template', 'template_layout.json')
    L = json.load(open(lay, encoding='utf-8'))
    if L.get('paper', 'A4') != a.paper or abs(L['page_mm'][0] - PAPER_MM[a.paper][0]) > 0.01:
        fails.append(f'template is not on {a.paper}: {L.get("paper")} {L["page_mm"]}')
    pdf = os.path.join(work, 'template', 'template.pdf')
    boxes = T.fill(pdf, lay, hand, T.PLANT, tmp, 'cells')
    lib0 = os.path.join(tmp, 'lib0')
    T.run([os.path.join(SKILL, 'scripts', 'extract_template.py')] + boxes + ['--library', lib0, '--fresh',
                                                                            '--layout', lay])
    lines = T.fill(pdf, lay, hand, T.PLANT, tmp, 'lines', natural_lib=lib0)
    print('ingest')
    out = hwcs(work, 'ingest', *(boxes + lines))
    print('   ' + '\n   '.join(l.strip() for l in out.splitlines()
                               if 'boxes filled' in l or 'library check' in l or 'every character' in l or 'NO GLYPH' in l))
    if 'every character of the sheet is in the library' not in out:
        fails.append('ingest: coverage incomplete')
    lib = os.path.join(work, 'lib')
    if not os.path.exists(os.path.join(lib, 'review', 'check.json')):
        fails.append('ingest: the library check did not run')
    if not os.path.exists(os.path.join(lib, 'style.json')):
        fails.append('ingest: no habits measured')
    print('render')
    out = hwcs(work, 'render', '--preview', '--final', 'test')
    print('   ' + '\n   '.join(l.strip() for l in out.splitlines() if 'render check' in l or 'PROBLEM' in l or 'spot' in l))
    chk = json.load(open(os.path.join(work, 'out', 'qa', 'check.json'), encoding='utf-8'))
    if chk['problems']:
        fails.append('render check problems: ' + '; '.join(chk['problems']))
    if not chk['spots'] or not all(os.path.exists(s['file']) for s in chk['spots']):
        fails.append('render check: no spot crops')
    if not os.path.exists(os.path.join(work, 'test_handwriting_library.zip')):
        fails.append('render --final: no library zip')
    report = os.path.join(work, 'out', 'report.json')
    import pymupdf
    for k, pg in enumerate(pymupdf.open(json.load(open(report, encoding='utf-8'))['pdf'])):
        w_mm, h_mm = sorted((pg.rect.width / 72 * 25.4, pg.rect.height / 72 * 25.4))
        if abs(w_mm - PAPER_MM[a.paper][0]) > 0.3 or abs(h_mm - PAPER_MM[a.paper][1]) > 0.3:
            fails.append(f'PDF page {k + 1} is {w_mm:.1f} x {h_mm:.1f} mm, not {a.paper}')
    bad = T.pdf_differs(report)
    if bad:
        fails.append(bad)
    print('files in', tmp)
    if fails:
        print('FAILED:\n  ' + '\n  '.join(fails))
        sys.exit(1)
    print('PASS')


if __name__ == '__main__':
    main()
