#!/usr/bin/env python3
"""PDF cheat sheet -> DRAFT content markup + page images for checking + config hints.

  python3 pdf_to_markup.py sheet.pdf --out content.md [--config-out config.json] [--figures-out figures/]
                           [--pages-out pages/]

Gets headings (by colour/size), bullets, bold runs, paragraphs and column reading order right
automatically.  Math typeset in math fonts is wrapped as $...$ with a best-effort unicode->LaTeX
mapping and every such paragraph is marked "%% CHECK-MATH" - the agent must rewrite those formulas by
looking at pages/pN_*.png (fractions, sub/superscripts and big operators do not survive PDF text
extraction).  Prefer the .tex source when the user has it (tex_to_markup.py).
"""
import argparse, json, os, re, sys
from collections import Counter
import pymupdf as fitz

MATH_FONT = re.compile(r'(CMMI|CMSY|CMEX|CMBSY|MSAM|MSBM|EUFM|EUSM|RSFS|Math|MATH|Symbol|STIX|XITS|Cambria Math|'
                       r'LMMath|LatinModernMath|Asana|TeXGyre.*Math|rsfs|mathptmx|txsy|txmi|pxsy|pxmi|esint)', re.I)
U2TEX = {'α': r'\alpha', 'β': r'\beta', 'γ': r'\gamma', 'δ': r'\delta', 'ε': r'\varepsilon', 'ϵ': r'\epsilon',
         'ζ': r'\zeta', 'η': r'\eta', 'θ': r'\theta', 'κ': r'\kappa', 'λ': r'\lambda', 'μ': r'\mu', 'ν': r'\nu',
         'ξ': r'\xi', 'π': r'\pi', 'ρ': r'\rho', 'σ': r'\sigma', 'τ': r'\tau', 'φ': r'\phi', 'ϕ': r'\phi',
         'χ': r'\chi', 'ψ': r'\psi', 'ω': r'\omega', 'Γ': r'\Gamma', 'Δ': r'\Delta', 'Θ': r'\Theta',
         'Λ': r'\Lambda', 'Ξ': r'\Xi', 'Π': r'\Pi', 'Σ': r'\Sigma', 'Φ': r'\Phi', 'Ψ': r'\Psi', 'Ω': r'\Omega',
         '≤': r'\le', '≥': r'\ge', '≠': r'\ne', '≈': r'\approx', '≡': r'\equiv', '∼': r'\sim', '∝': r'\propto',
         '→': r'\to', '←': r'\leftarrow', '↔': r'\leftrightarrow', '⇒': r'\Rightarrow', '⇐': r'\Leftarrow',
         '⇔': r'\iff', '⟺': r'\iff', '↦': r'\mapsto', '∈': r'\in', '∉': r'\notin', '⊂': r'\subset',
         '⊆': r'\subseteq', '∪': r'\cup', '∩': r'\cap', '∅': r'\emptyset', '∀': r'\forall', '∃': r'\exists',
         '¬': r'\neg', '∧': r'\wedge', '∨': r'\vee', '⊥': r'\perp', '×': r'\times', '÷': r'\div', '·': r'\cdot',
         '⋅': r'\cdot', '±': r'\pm', '∓': r'\mp', '∞': r'\infty', '∂': r'\partial', '∇': r'\nabla', '∫': r'\int',
         '∑': r'\sum', '∏': r'\prod', '√': r'\sqrt', '′': "'", '≻': r'\succ', '≺': r'\prec', '⊕': r'\oplus',
         '⊗': r'\otimes', '∘': r'\circ', '⟨': r'\langle', '⟩': r'\rangle', '⌊': r'\lfloor', '⌋': r'\rfloor',
         '⌈': r'\lceil', '⌉': r'\rceil', 'ℓ': r'\ell', 'ℝ': r'\mathbb{R}', '−': '-', '∗': '*', '∣': r'\mid',
         '‖': r'\|', '∥': r'\|', '…': r'\ldots', '⋯': r'\cdots', '∆': r'\Delta', '∑': r'\sum'}
LIG = {'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', '’': "'", '‘': "'", '“': '"', '”': '"',
       '−': '-', '∗': '*'}
BULLETS = ('•', '◦', '▪', '–', '·', '∙', '‣', '○', '■', '►')


def to_tex(txt):
    txt = txt.replace('\u0338=', '≠').replace('̸=', '≠').replace('̸∈', '∉').replace('̸', '')
    out = []
    for ch in txt:
        if ch in U2TEX:
            t = U2TEX[ch]
            out.append(t + (' ' if t[-1].isalpha() and t.startswith('\\') else ''))
        elif 0x1D400 <= ord(ch) <= 0x1D7FF:          # math italic/bold alphanumerics -> plain
            import unicodedata
            name = unicodedata.name(ch, '')
            m = re.search(r'(CAPITAL|SMALL) ([A-Z])$', name)
            out.append((m.group(2) if m.group(1) == 'CAPITAL' else m.group(2).lower()) if m else ch)
        else:
            out.append(ch)
    return ''.join(out).strip()


def hexcol(c):
    return '#%06X' % c


def page_chars(page):
    raw = page.get_text('rawdict')
    chars = []
    for b in raw['blocks']:
        if b['type'] != 0:
            continue
        for l in b['lines']:
            for sp in l['spans']:
                for c in sp['chars']:
                    ch = LIG.get(c['c'], c['c'])
                    if not ch.strip() or ord(ch[0]) < 32:
                        continue                      # spaces are re-inferred from the gaps
                    x0, y0, x1, y1 = c['bbox']
                    chars.append({'c': ch, 'x0': x0, 'x1': x1, 'y0': y0, 'y1': y1, 'oy': c['origin'][1],
                                  'size': sp['size'], 'font': sp['font'], 'color': sp['color'], 'flags': sp['flags']})
    return chars


def find_columns(chars, W, H):
    """text columns = x-intervals between vertical white gutters (header/footer bands ignored)"""
    import numpy as np
    body = [c for c in chars if 0.07 * H < c['oy'] < 0.96 * H]
    if not body:
        return [(0, W)]
    cov = np.zeros(int(W) + 3)
    for c in body:
        cov[max(0, int(c['x0'])):int(c['x1']) + 1] += 1
    sm = np.convolve(cov, np.ones(3) / 3, 'same')
    thr = 0.02 * np.percentile(sm[sm > 0], 75)
    xs = np.where(sm > thr)[0]
    lo, hi = int(xs.min()), int(xs.max())
    runs, start = [], None
    for x in range(lo, hi + 1):
        if sm[x] <= thr and start is None:
            start = x
        elif sm[x] > thr and start is not None:
            if x - start >= 3:
                runs.append((start, x))
            start = None
    cols, prev = [], lo
    for (a, b) in runs:
        if a - prev > 0.08 * W:
            cols.append((prev, a))
            prev = b
    cols.append((prev, hi + 1))
    return cols


def is_math(font):
    return bool(MATH_FONT.search(font))


def ref_y(c):
    """baseline-equivalent y: tall glyphs (big operators, big delimiters) hang from their origin, so use
    their vertical centre instead - otherwise a display's sum sign lands in the text line above"""
    if 'CMEX' in c['font'] or 'Extension' in c['font']:
        return c['oy'] + 0.8 * c['size']           # TeX extension glyphs hang DOWN from their origin
    if (c['y1'] - c['y0']) > 1.5 * c['size']:
        return (c['y0'] + c['y1']) / 2 + 0.3 * c['size']
    return c['oy']


def build_rows(chars, body_size):
    """cluster chars into text rows by baseline; small raised/lowered chars become ^{}/_{} scripts"""
    import numpy as np
    for c in chars:
        c['ry'] = ref_y(c)
    big = sorted([c for c in chars if c['size'] >= 0.85 * body_size], key=lambda c: c['ry'])
    rows = []
    for c in big:
        if rows and abs(c['ry'] - rows[-1]['base']) < 0.35 * max(body_size, c['size']):
            rows[-1]['ys'].append(c['ry'])
            rows[-1]['base'] = float(np.median(rows[-1]['ys']))
        else:
            rows.append({'base': c['ry'], 'ys': [c['ry']], 'chars': []})
    if not rows:
        return []
    for c in chars:
        r = min(rows, key=lambda r: abs(r['base'] - c['ry']))
        if abs(r['base'] - c['ry']) < 1.0 * body_size:
            r['chars'].append(c)
    out = []
    for r in rows:
        cs = sorted(r['chars'], key=lambda c: (c['x0'] + c['x1']) / 2)   # centres: zero-width ligature parts stay put
        merged = []
        skip = False
        for k, c in enumerate(cs):            # combining 'not' slash + next glyph -> one symbol
            if skip:
                skip = False
                continue
            if c['c'] == '\u0338' and k + 1 < len(cs):
                nx = dict(cs[k + 1])
                nx['c'] = {'=': '≠', '∈': '∉', '⊂': '⊄', '∃': '∄', '|': '∤'}.get(nx['c'], nx['c'])
                nx['font'] = c['font']
                merged.append(nx)
                skip = True
                continue
            merged.append(c)
        cs = merged
        if not cs:
            continue
        main = max(c['size'] for c in cs)
        toks = []
        prev = None
        for c in cs:
            script = None
            if c['size'] < 0.85 * main:
                if c['oy'] < r['base'] - 0.15 * c['size']:
                    script = 'sup'
                elif c['oy'] > r['base'] + 0.08 * c['size']:
                    script = 'sub'
            space = prev is not None and c['x0'] - prev['x1'] > 0.17 * min(c['size'], prev['size'])
            kind = 'math' if is_math(c['font']) else ('code' if ('Mono' in c['font'] or 'Courier' in c['font'] or
                                                               'CMTT' in c['font'].upper()) else
                                                      ('bold' if ('Bold' in c['font'] or c['flags'] & 16) else 'text'))
            toks.append({'c': c['c'], 'space': space, 'script': script, 'kind': kind, 'color': c['color'],
                         'size': c['size'], 'font': c['font'], 'flags': c['flags']})
            prev = c
        # spans: runs of same (kind, color, script)
        spans = []
        for t in toks:
            key = (t['kind'], t['color'], t['script'])
            if spans and spans[-1]['key'] == key:
                spans[-1]['text'] += (' ' if t['space'] else '') + t['c']
            else:
                spans.append({'key': key, 'text': (' ' if t['space'] else '') + t['c'], 'kind': t['kind'],
                              'color': t['color'], 'script': t['script'], 'size': t['size'], 'font': t['font'],
                              'flags': t['flags']})
        bbox = (min(c['x0'] for c in cs), min(c['y0'] for c in cs), max(c['x1'] for c in cs), max(c['y1'] for c in cs))
        out.append({'bbox': bbox, 'spans': spans})
    return out


def visible_part(rect, chars):
    """part of an image box not covered by page text: LaTeX often clips an image (trim/clip) and lets
    the following text run over the hidden part of the image's box"""
    inside = [c for c in chars if rect.x0 <= (c['x0'] + c['x1']) / 2 <= rect.x1 and rect.y0 < c['oy'] < rect.y1]
    top, bot = rect.y0, rect.y1
    below = [c['y0'] for c in inside if c['oy'] > rect.y0 + 0.3 * rect.height]
    above = [c['y1'] for c in inside if c['oy'] <= rect.y0 + 0.3 * rect.height]
    if below:
        bot = min(below) - 1
    if above:
        top = max(above) + 1
    return fitz.Rect(rect.x0, top, rect.x1, max(top + 5, bot))


def save_figure(doc, page, info, rect, path, chars=()):
    """the embedded image itself (no text that overlaps its box), alpha composited on white and cut to
    its visible part; falls back to rendering the page region"""
    vis = visible_part(rect, chars)
    xref = info.get('xref', 0)
    if xref:
        try:
            pix = fitz.Pixmap(doc, xref)
            if pix.colorspace and pix.colorspace.n > 3:
                pix = fitz.Pixmap(fitz.csRGB, pix)
            from PIL import Image
            mode = {1: 'L', 3: 'RGB'}.get(pix.n - pix.alpha, 'RGB')
            im = Image.frombytes(mode + ('A' if pix.alpha else ''), (pix.width, pix.height), pix.samples)
            smask = doc.xref_get_key(xref, 'SMask')
            if smask and smask[0] == 'xref' and not pix.alpha:
                try:
                    m = fitz.Pixmap(doc, int(smask[1].split()[0]))
                    mim = Image.frombytes('L', (m.width, m.height), m.samples).resize(im.size)
                    im = im.convert('RGB')
                    im.putalpha(mim)
                except Exception:
                    pass
            if im.mode in ('RGBA', 'LA'):
                bg = Image.new('RGBA', im.size, (255, 255, 255, 255))
                bg.alpha_composite(im.convert('RGBA'))
                im = bg
            fy0 = (vis.y0 - rect.y0) / rect.height
            fy1 = (vis.y1 - rect.y0) / rect.height
            im = im.crop((0, int(fy0 * im.height), im.width, int(round(fy1 * im.height))))
            im.convert('RGB').save(path)
            return
        except Exception:
            pass
    page.get_pixmap(dpi=300, clip=vis).save(path)


def extract(pdf, figdir, pagesdir):
    from collections import Counter as _C
    doc = fitz.open(pdf)
    all_lines, figs, headers = [], [], []
    sizes = _C()
    pages = []
    for page in doc:
        ch = page_chars(page)
        pages.append(ch)
        for c in ch:
            sizes[round(c['size'], 1)] += 1
    body_size = sizes.most_common(1)[0][0] if sizes else 10
    for pno, page in enumerate(doc):
        W, H = page.rect.width, page.rect.height
        chars = pages[pno]
        cols = find_columns(chars, W, H)
        lines = []
        # header/footer rows that run across the column gutters
        rule_y = None
        for d in page.get_drawings():
            for it in d['items']:
                if it[0] == 'l':
                    p1, p2 = it[1], it[2]
                    if abs(p1.y - p2.y) < 1 and abs(p2.x - p1.x) > 0.75 * W and p1.y < 0.12 * H:
                        rule_y = p1.y if rule_y is None else min(rule_y, p1.y)
                elif it[0] == 're':
                    rr = it[1]
                    if rr.height < 1.5 and rr.width > 0.75 * W and rr.y0 < 0.12 * H:
                        rule_y = rr.y0 if rule_y is None else min(rule_y, rr.y0)
        if rule_y is not None:
            head = [c for c in chars if c['oy'] < rule_y]
        else:
            head = []
            for r in build_rows([c for c in chars if c['oy'] < 0.04 * H], body_size):
                if r['bbox'][2] - r['bbox'][0] > 0.5 * W:
                    head += [c for c in chars if c['oy'] < 0.04 * H and r['bbox'][1] - 1 <= c['oy'] <= r['bbox'][3] + 1]
        foot = [c for c in chars if c['oy'] > 0.975 * H and c['c'].isdigit()]
        drop = {id(c) for c in head + foot}
        rest = [c for c in chars if id(c) not in drop]
        for r in build_rows(head, body_size):
            headers.append(' '.join(s['text'].strip() for s in r['spans']))
        for ci, (a, b) in enumerate(cols):
            cc = [c for c in rest if a - 2 <= (c['x0'] + c['x1']) / 2 <= b + 2]
            for r in build_rows(cc, body_size):
                r.update({'page': pno, 'col': ci, 'colw': b - a, 'colx': a})
                lines.append(r)
        for k, info in enumerate(page.get_image_info(xrefs=True)):
            rr = fitz.Rect(info['bbox'])
            if rr.width < 30 or rr.height < 20:
                continue
            os.makedirs(figdir, exist_ok=True)
            fn = f'p{pno + 1}_fig{k + 1}.png'
            save_figure(doc, page, info, rr, os.path.join(figdir, fn), chars)
            figs.append((pno, rr, fn))
            cx = (rr.x0 + rr.x1) / 2
            ci = min(range(len(cols)), key=lambda i: 0 if cols[i][0] <= cx <= cols[i][1] else
                     min(abs(cx - cols[i][0]), abs(cx - cols[i][1])))
            lines.append({'bbox': tuple(rr), 'fig': fn, 'page': pno, 'spans': [], 'col': ci,
                          'colw': cols[ci][1] - cols[ci][0], 'colx': cols[ci][0]})
        lines.sort(key=lambda l: (l['col'], l['bbox'][1], l['bbox'][0]))
        all_lines.extend(lines)
        if pagesdir:
            os.makedirs(pagesdir, exist_ok=True)
            page.get_pixmap(dpi=110).save(os.path.join(pagesdir, f'p{pno + 1}.png'))
            for ci, (x0, x1) in enumerate(cols):
                for half in range(2):
                    h = H / 2
                    clip = fitz.Rect(max(0, x0 - 4), max(0, half * h - 6), min(W, x1 + 4), min(H, (half + 1) * h + 6))
                    page.get_pixmap(dpi=220, clip=clip).save(os.path.join(pagesdir, f'p{pno + 1}_col{ci + 1}_{half + 1}.png'))
    return doc, all_lines, figs, headers, body_size, [len(find_columns(pages[i], doc[i].rect.width, doc[i].rect.height)) for i in range(len(doc))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdf')
    ap.add_argument('--out', required=True)
    ap.add_argument('--config-out')
    ap.add_argument('--figures-out')
    ap.add_argument('--pages-out')
    a = ap.parse_args()
    base = os.path.dirname(os.path.abspath(a.out))
    figdir = a.figures_out or os.path.join(base, 'figures')
    pagesdir = a.pages_out or os.path.join(base, 'pages')
    doc, lines, figs, headers, body_size_x, ncols = extract(a.pdf, figdir, pagesdir)
    # body style = most common (size, color) by characters
    sz, col = Counter(), Counter()
    for l in lines:
        for s in l['spans']:
            n = len(s['text'])
            sz[round(s['size'], 1)] += n
            col[s['color']] += n
    body_size = sz.most_common(1)[0][0]
    body_color = col.most_common(1)[0][0]
    # heading candidates: lines whose spans are all non-body colour or clearly larger
    def dom_size(l):
        w = Counter()
        for s_ in l['spans']:
            if s_['kind'] != 'math':
                w[round(s_['size'], 1)] += len(s_['text'].strip())
        return w.most_common(1)[0][0] if w else body_size

    def is_heading(l):
        ss = [s_ for s_ in l['spans'] if s_['text'].strip()]
        txt = [s_ for s_ in ss if s_['kind'] != 'math']
        letters = sum(ch.isalpha() for s_ in txt for ch in s_['text'])
        if letters < 3:
            return False
        colored = all(s_['color'] != body_color for s_ in txt)
        return colored or dom_size(l) > body_size * 1.08
    hsizes = sorted({dom_size(l) for l in lines if not l.get('fig') and is_heading(l)}, reverse=True)

    def line_kind(l):
        if l.get('fig'):
            return 'fig'
        ss = l['spans']
        if is_heading(l):
            d = dom_size(l)
            if len(hsizes) >= 2:
                return 'section' if d == hsizes[0] else 'subsection'
            return 'section' if d > body_size * 1.1 else 'subsection'
        bold = all(s_['kind'] == 'bold' for s_ in ss if s_['text'].strip())
        if bold and len(''.join(s_['text'] for s_ in ss)) < 60 and (l['bbox'][2] - l['bbox'][0]) < 0.75 * l['colw']:
            return 'bhead'
        return 'text'
    heading_colors = Counter()
    for l in lines:
        k = line_kind(l)
        l['kind'] = k
        if k in ('section', 'subsection'):
            heading_colors[(k, l['spans'][0]['color'])] += 1

    def span_markup(s):
        t = s['text']
        k = s['kind']
        if s.get('script'):
            lead = ' ' if t.startswith(' ') else ''
            t = lead + ('^{' if s['script'] == 'sup' else '_{') + to_tex(t.strip()) + '}'
            return ('math', t)
        if k == 'math':
            if 'CMEX' in s['font'] or 'Extension' in s['font']:
                t = ''.join({'P': '∑', 'X': '∑', 'Q': '∏', 'Y': '∏', 'R': '∫', 'Z': '∫'}.get(ch, ch) for ch in t)
            return ('math', (' ' if t.startswith(' ') else '') + to_tex(t))
        return (k, t)

    def line_markup(l):
        out = []
        cur_kind = None
        has_math = False
        for s in l['spans']:
            k, t = span_markup(s)
            if s['color'] != body_color and l['kind'] == 'text' and k != 'math':
                t = f'[[{hexcol(s["color"])}|{t}]]'
            if k == 'math':
                has_math = True
            if k != cur_kind:
                if cur_kind == 'bold':
                    out.append('**')
                elif cur_kind == 'math':
                    out.append('$')
                elif cur_kind == 'code':
                    out.append('`')
                if t.startswith(' '):
                    out.append(' ')
                    t = t[1:]
                if k == 'bold':
                    out.append('**')
                elif k == 'math':
                    out.append('$')
                elif k == 'code':
                    out.append('`')
                cur_kind = k
            out.append(t)
        if cur_kind == 'bold':
            out.append('**')
        elif cur_kind == 'math':
            out.append('$')
        elif cur_kind == 'code':
            out.append('`')
        txt = ''.join(out)
        txt = txt.replace('$$', '').replace('****', '')
        return ' '.join(txt.split()), has_math

    md = []
    para, para_math = '', False
    prev = None

    def flush():
        nonlocal para, para_math
        if para.strip():
            md.append(para.strip() + ('   %% CHECK-MATH' if para_math else ''))
        para, para_math = '', False
    for l in lines:
        k = l['kind']
        if k == 'fig':
            flush()
            frac = min(1.0, (l['bbox'][2] - l['bbox'][0]) / max(1.0, l['colw']))
            md.append(f"[fig {l['fig']} {frac:.2f} trim=0]")
            prev = l
            continue
        txt, hm = line_markup(l)
        plain = ''.join(s['text'] for s in l['spans']).strip()
        if k in ('section', 'subsection', 'bhead'):
            flush()
            t = txt.replace('**', '')
            t = re.sub(r'\[\[[^|]*\|([^\]]*)\]\]', r'\1', t)
            md.append({'section': '== ', 'subsection': '-- ', 'bhead': '** '}[k] + t)
            prev = l
            continue
        new_para = prev is None or prev.get('fig') or prev['kind'] != 'text' or prev['col'] != l['col'] or \
            prev['page'] != l['page']
        if not new_para:
            gap = l['bbox'][1] - prev['bbox'][3]
            lh = prev['bbox'][3] - prev['bbox'][1]
            if gap > 0.6 * lh or l['bbox'][0] - prev['bbox'][0] > 0.04 * l['colw'] or \
                    (prev['bbox'][2] < prev['bbox'][0] + 0.7 * l['colw'] and not plain[:1].islower()):
                new_para = True
        if plain.startswith(BULLETS):
            flush()
            txt = re.sub(r'^\s*(\*\*)?\s*[' + ''.join(BULLETS) + r']\s*', lambda m: m.group(1) or '', txt)
            para = '* ' + txt
            para_math = hm
            prev = l
            continue
        m = re.match(r'^(\d+)[.)]\s*\D', plain)
        if m:
            flush()
            para = txt
            para_math = hm
            prev = l
            continue
        if new_para and not (prev and prev['kind'] == 'text' and para.startswith('* ') and
                             l['bbox'][0] > prev['bbox'][0] - 2 and l['col'] == prev['col'] and
                             l['bbox'][1] - prev['bbox'][3] < 0.6 * (prev['bbox'][3] - prev['bbox'][1])):
            flush()
            para = txt
        else:
            if para.endswith('-') and txt[:1].islower():
                para = para[:-1] + txt
            else:
                para += ' ' + txt
        para_math = para_math or hm
        prev = l
    flush()

    def tidy(t):
        t = re.sub(r'(\w)-\*\* \*\*(\w)', r'\1\2', t)            # Prob-** **lem -> Problem (bold continues)
        t = re.sub(r'\*\* \*\*', ' ', t)                            # merge adjacent bold runs
        t = re.sub(r'\$\s*\$', '', t)
        t = re.sub(r'(\S)(\*\*[A-Z])', r'\1 \2', t)
        return t.replace(' ,', ',').replace(' .', '.').strip()
    md = [tidy(x) if not x.startswith('[fig') else x for x in md]
    out = []
    for ln in md:
        if ln.startswith(('== ', '-- ')) and out and out[-1] != '':
            out.append('')
        out.append(ln)
    open(a.out, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    page = doc[0].rect
    cfg = {'paper': 'Letter' if abs(min(page.width, page.height) - 612) < 10 else 'A4',
           'orientation': 'landscape' if page.width > page.height else 'portrait',
           'pages': len(doc),
           'columns': Counter(ncols).most_common(1)[0][0],
           'colors': {'body': hexcol(body_color)}}
    if headers:
        h = Counter(re.sub(r'\s*\d+\s*$', '', x).strip() for x in headers).most_common(1)[0][0]
        if h:
            cfg['header'] = {'text': h, 'page_numbers': any(re.search(r'\d\s*$', x) for x in headers)}
    for (k, c), n in heading_colors.most_common():
        cfg['colors'].setdefault(k, hexcol(c))
    if a.config_out:
        json.dump(cfg, open(a.config_out, 'w'), indent=1)
    nm = sum(1 for x in out if 'CHECK-MATH' in x)
    print(f'wrote {a.out}: {len(out)} lines, {len(figs)} figures -> {figdir}; page images -> {pagesdir}')
    print('config hints:', json.dumps(cfg))
    print(f'{nm} paragraphs contain math: rewrite each "%% CHECK-MATH" paragraph\'s formulas in LaTeX from the page images,'
          ' then delete the marker.')


if __name__ == '__main__':
    main()
