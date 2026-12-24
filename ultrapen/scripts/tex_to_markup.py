#!/usr/bin/env python3
"""LaTeX cheat sheet -> content markup (references/markup.md) + a suggested render config.

  python3 tex_to_markup.py sheet.tex --out content.md [--config-out config.json] [--figures-out figures/]

Handles: \\input, comments, \\newcommand/\\def/\\DeclareMathOperator expansion, sections, itemize/enumerate/
description, inline + display math (equation/align/gather/...), \\textbf/\\emph/\\texttt/\\textcolor/{\\color ..},
\\includegraphics (PDF figures rendered to PNG), \\columnbreak, tabular (as rows), colours (\\definecolor),
paper/orientation/multicols hints.  Anything unknown is kept as text and listed - always skim the result.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
WARN = {}


def warn(k):
    WARN[k] = WARN.get(k, 0) + 1


# --------------------------------------------------------------------------- low-level helpers
def strip_comments(s):
    out = []
    for line in s.split('\n'):
        i = 0
        while True:
            j = line.find('%', i)
            if j == -1:
                out.append(line)
                break
            k = j - 1
            nb = 0
            while k >= 0 and line[k] == '\\':
                nb += 1
                k -= 1
            if nb % 2 == 0:
                out.append(line[:j] + ('' if line[:j].strip() else '\x00'))
                break
            i = j + 1
    return '\n'.join(l for l in out if l != '\x00')


def read_group(s, i):
    """s[i] == '{' -> (content, index after the closing brace)"""
    assert s[i] == '{'
    depth = 0
    j = i
    while j < len(s):
        c = s[j]
        if c == '\\':
            j += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


BOX_ENVS = ('tcolorbox', 'mdframed', 'framed', 'shaded', 'fbox')
BOX_FRAME_KEYS = ('colframe', 'linecolor', 'framecolor', 'bordercolor')
BOX_FILL_KEYS = ('colback', 'backgroundcolor', 'bgcolor')


def box_args(opts):
    """tcolorbox / mdframed options -> ' red fill=yellow' for [box ...]: the frame and background colours by name
    (red!60!black -> red); a white or near-white background is no fill"""
    out = ''
    kv = dict((a.strip(), b.strip()) for a, _, b in (o.partition('=') for o in opts.split(',')) if b)
    for keys, pre in ((BOX_FRAME_KEYS, ' '), (BOX_FILL_KEYS, ' fill=')):
        v = next((kv[k] for k in keys if k in kv), None)
        if not v:
            continue
        name = v.split('!')[0].strip()
        mix = v.split('!')[1].strip() if '!' in v else '100'
        if name and name != 'white' and re.fullmatch(r'[A-Za-z]+', name) and not (pre == ' fill=' and
                                                                                 mix.isdigit() and int(mix) < 3):
            out += pre + name.lower()
    return out


def read_opt(s, i):
    """optional [..] at s[i] (after whitespace) -> (content or None, new index)"""
    j = i
    while j < len(s) and s[j] in ' \t\n':
        j += 1
    if j < len(s) and s[j] == '[':
        depth = 0
        k = j
        while k < len(s):
            if s[k] == '{':
                depth += 1
            elif s[k] == '}':
                depth -= 1
            elif s[k] == ']' and depth == 0:
                return s[j + 1:k], k + 1
            k += 1
    return None, i


def read_arg(s, i):
    """mandatory argument: {group} or a single token"""
    j = i
    while j < len(s) and s[j] in ' \t\n':
        j += 1
    if j >= len(s):
        return '', j
    if s[j] == '{':
        return read_group(s, j)
    if s[j] == '\\':
        m = re.match(r'\\([a-zA-Z]+|.)', s[j:])
        return m.group(0), j + len(m.group(0))
    return s[j], j + 1


def find_env_end(s, i, env):
    """index of the matching \\end{env} starting the search at i, handles nesting"""
    depth = 1
    pat = re.compile(r'\\(begin|end)\{' + re.escape(env) + r'\}')
    for m in pat.finditer(s, i):
        depth += 1 if m.group(1) == 'begin' else -1
        if depth == 0:
            return m.start(), m.end()
    return len(s), len(s)


# --------------------------------------------------------------------------- macros
def collect_macros(s):
    macros = {}
    i = 0
    pat = re.compile(r'\\(newcommand|renewcommand|providecommand|DeclareMathOperator|def)(?![a-zA-Z])\*?')
    while True:
        m = pat.search(s, i)
        if not m:
            break
        kind = m.group(1)
        star = s[m.start():m.end()].endswith('*')
        j = m.end()
        try:
            if kind == 'def':
                mm = re.match(r'\s*\\([a-zA-Z]+)((?:#\d)*)\s*', s[j:])
                if not mm:
                    i = j
                    continue
                name = mm.group(1)
                nargs = len(re.findall(r'#\d', mm.group(2)))
                j += mm.end()
                if j < len(s) and s[j] == '{':
                    body, j = read_group(s, j)
                    macros[name] = (nargs, None, body)
            else:
                while s[j] in ' \t\n':
                    j += 1
                if s[j] == '{':
                    nm, j = read_group(s, j)
                else:
                    mm = re.match(r'\\[a-zA-Z]+', s[j:])
                    nm = mm.group(0)
                    j += len(nm)
                name = nm.strip().lstrip('\\')
                if kind == 'DeclareMathOperator':
                    body, j = read_arg(s, j)
                    macros[name] = (0, None, '\\operatorname' + ('*' if star else '') + '{' + body + '}')
                else:
                    nargs, j2 = read_opt(s, j)
                    nargs = int(nargs) if nargs else 0
                    j = j2
                    default, j = read_opt(s, j)
                    body, j = read_arg(s, j)
                    if kind == 'providecommand' and name in macros:
                        pass
                    else:
                        macros[name] = (nargs, default, body)
        except (IndexError, AttributeError, AssertionError):
            pass
        i = max(j, m.end())
    return macros


CONTROL_WORD_END = re.compile(r'(?<!\\)(?:\\\\)*\\[a-zA-Z]+$')


def tex_join(left, right):
    """left + right, with a space where a control word at the end of left would otherwise swallow the letters
    at the start of right (TeX reads \\lvert#1 as two tokens: \\lvert + Ax, never \\lvertAx)"""
    if right[:1].isalpha() and CONTROL_WORD_END.search(left):
        return left + ' ' + right
    return left + right


def substitute(body, args):
    """the macro body with #1..#9 replaced by the arguments"""
    out = ''
    for piece in re.split(r'(#\d)', body):
        if re.fullmatch(r'#\d', piece):
            k = int(piece[1]) - 1
            piece = args[k] if 0 <= k < len(args) else ''
        out = tex_join(out, piece)
    return out


def expand_macros(s, macros, rounds=8):
    if not macros:
        return s
    names = sorted(macros, key=len, reverse=True)
    pat = re.compile(r'\\(' + '|'.join(re.escape(n) for n in names) + r')(?![a-zA-Z])')
    for _ in range(rounds):
        out = ''
        i = 0
        changed = False
        for m in pat.finditer(s):
            if m.start() < i:
                continue
            name = m.group(1)
            nargs, default, body = macros[name]
            j = m.end()
            args = []
            if nargs:
                if default is not None:
                    opt, j = read_opt(s, j)
                    args.append(opt if opt is not None else default)
                while len(args) < nargs:
                    a, j = read_arg(s, j)
                    args.append(a)
            if nargs == 0:                   # TeX skips the spaces after a control word
                while j < len(s) and s[j] in ' \t':
                    j += 1
                if j < len(s) and s[j] == '{' and s[j + 1:j + 2] == '}':
                    j += 2                   # \\foo{} = \\foo
            rep = substitute(body, args)
            out = tex_join(tex_join(out, s[i:m.start()]), rep)
            nxt = s[j:j + 1]
            if nxt.isalpha() and CONTROL_WORD_END.search(rep):
                out += ' '
            elif nargs == 0 and nxt.isalpha() and j > m.end():
                out += ' '                   # "\\foo bar": keep the word apart from the expansion
            i = j
            changed = True
        s = tex_join(out, s[i:])
        if not changed:
            break
    return s


def strip_definitions(s):
    """remove \\newcommand / \\def ... definitions from the body (already collected)"""
    out = []
    i = 0
    pat = re.compile(r'\\(newcommand|renewcommand|providecommand|DeclareMathOperator|def|definecolor|colorlet|'
                     r'setlength|newlength|setcounter|usepackage|pagestyle|thispagestyle|geometry|hypersetup)(?![a-zA-Z])\*?')
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            break
        out.append(s[i:m.start()])
        j = m.end()
        kind = m.group(1)
        if kind == 'def':
            mm = re.match(r'\s*\\[a-zA-Z]+(?:#\d)*\s*', s[j:])
            j += mm.end() if mm else 0
            if j < len(s) and s[j] == '{':
                _, j = read_group(s, j)
        else:
            nmand = {'newcommand': 2, 'renewcommand': 2, 'providecommand': 2, 'DeclareMathOperator': 2,
                     'definecolor': 3, 'colorlet': 2, 'setlength': 2, 'newlength': 1, 'setcounter': 2,
                     'usepackage': 1, 'pagestyle': 1, 'thispagestyle': 1, 'geometry': 1, 'hypersetup': 1}[kind]
            got = 0
            while got < nmand and j < len(s):
                while j < len(s) and s[j] in ' \t\n':
                    j += 1
                if j < len(s) and s[j] == '[':
                    _, j = read_opt(s, j)
                    continue
                _, j = read_arg(s, j)
                got += 1
        i = j
    return ''.join(out)


# --------------------------------------------------------------------------- colours & config hints
def color_hex(model, spec):
    """an xcolor model + spec -> '#RRGGBB' (None if not understood)"""
    try:
        if model == 'HTML':
            return '#' + spec.strip().upper()
        if model == 'RGB':
            r, g, b = [int(float(v)) for v in spec.split(',')]
            return f'#{r:02X}{g:02X}{b:02X}'
        if model == 'rgb':
            r, g, b = [float(v) for v in spec.split(',')]
            return f'#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}'
        if model == 'gray':
            v = int(float(spec) * 255)
            return f'#{v:02X}{v:02X}{v:02X}'
        if model == 'cmyk':
            c, mm, y, k = [float(v) for v in spec.split(',')]
            return '#%02X%02X%02X' % tuple(int(255 * (1 - x) * (1 - k)) for x in (c, mm, y))
    except ValueError:
        pass
    return None


def collect_colors(s):
    pal = {}
    for m in re.finditer(r'\\definecolor\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}', s):
        c = color_hex(m.group(2).strip(), m.group(3).strip())
        if c:
            pal[m.group(1)] = c
    for m in re.finditer(r'\\colorlet\{([^}]*)\}\{([^}!]*)', s):
        if m.group(2) in pal:
            pal[m.group(1)] = pal[m.group(2)]
    return pal


UNIT_MM = {'mm': 1.0, 'cm': 10.0, 'in': 25.4, 'pt': 25.4 / 72.27, 'bp': 25.4 / 72, 'pc': 12 * 25.4 / 72.27,
           'dd': 0.3759, 'cc': 4.5108}


def dim_mm(t):
    """'8mm', '0.5in', '.2pt' -> millimetres (None for anything else, e.g. '0.1\\textwidth')"""
    m = re.fullmatch(r'\s*\{?\s*(-?(?:\d+\.?\d*|\.\d+))\s*(mm|cm|in|pt|bp|pc|dd|cc)\s*\}?\s*', t or '')
    return float(m.group(1)) * UNIT_MM[m.group(2)] if m else None


def keyvals(opts):
    """'margin=8mm,includehead,hmargin={1cm,2cm}' -> {'margin': '8mm', 'includehead': '', 'hmargin': '1cm,2cm'}"""
    out, parts, depth, last = {}, [], 0, 0
    opts = opts or ''
    for k, c in enumerate(opts):
        depth += (c == '{') - (c == '}')
        if c == ',' and depth == 0:
            parts.append(opts[last:k])
            last = k + 1
    parts.append(opts[last:])
    for part in parts:
        part = part.strip()
        if not part:
            continue
        k, _, v = part.partition('=')
        v = v.strip()
        if v.startswith('{') and v.endswith('}'):
            v = v[1:-1]
        out[k.strip()] = v
    return out


def geometry_margins(src):
    """margins_mm from \\usepackage[..]{geometry} / \\geometry{..} (only the sides it sets)"""
    kv = {}
    for m in re.finditer(r'\\usepackage\s*\[([^\]]*)\]\s*\{geometry\}', src):
        kv.update(keyvals(m.group(1)))
    for m in re.finditer(r'\\(?:geometry|newgeometry)\s*\{', src):
        body, _ = read_group(src, m.end() - 1)
        kv.update(keyvals(body))
    sides = {}

    def put(names, v):
        mm = dim_mm(v)
        if mm is not None:
            for n in names:
                sides[n] = round(mm, 1)
    for key in ('margin', 'hmargin', 'vmargin', 'left', 'lmargin', 'inner', 'right', 'rmargin', 'outer', 'top',
                'tmargin', 'bottom', 'bmargin'):
        if key not in kv:
            continue
        v = kv[key]
        if key == 'margin':
            put(('left', 'right', 'top', 'bottom'), v)
        elif key in ('hmargin', 'vmargin'):
            a, _, b = v.partition(',')
            names = ('left', 'right') if key == 'hmargin' else ('top', 'bottom')
            put(names[:1], a)
            put(names[1:], b or a)
        else:
            put(({'lmargin': 'left', 'inner': 'left', 'rmargin': 'right', 'outer': 'right', 'tmargin': 'top',
                  'bmargin': 'bottom'}.get(key, key),), v)
    return sides


def length_setting(src, name):
    """the value of \\setlength{\\NAME}{..} (last one wins), in mm"""
    val = None
    for m in re.finditer(r'\\setlength\s*\{?\s*\\' + name + r'\s*\}?\s*\{([^}]*)\}', src):
        v = dim_mm(m.group(1))
        if v is not None:
            val = v
    return val


def header_hint(src):
    """the page header of the original: fancyhdr text and \\thepage, \\pagestyle{empty}, or \\title"""
    texts, numbers, fancy = [], False, False
    for m in re.finditer(r'\\(fancyhead|fancyfoot|lhead|chead|rhead|lfoot|cfoot|rfoot)(?![a-zA-Z])', src):
        fancy = True
        _, j = read_opt(src, m.end())
        arg, _ = read_arg(src, j)
        if '\\thepage' in arg:
            numbers = True
            arg = arg.replace('\\thepage', ' ')
        t = Converter().inline(arg)
        t = re.sub(r'\[\[[^|\]]*\|', '', t).replace(']]', '').replace('**', '').replace('`', '')
        t = ' '.join(t.split())
        if t and t not in texts:
            texts.append(t)
    styles = re.findall(r'\\pagestyle\s*\{(\w+)\}', src)
    style = styles[-1] if styles else None
    if style == 'empty':
        return {'text': '', 'page_numbers': False}
    if fancy or style == 'fancy':
        return {'text': '  '.join(texts), 'page_numbers': numbers}
    m = re.search(r'\\title\{([^}]*)\}', src)
    if m:
        return {'text': re.sub(r'\\[a-zA-Z]+', '', m.group(1)).strip(), 'page_numbers': True}
    return None


def compiled_pdf(tex_path, src=None):
    """the PDF made from this .tex, next to it: same name, or the only PDF in the folder that is not a figure"""
    tex_path = os.path.abspath(tex_path)
    d, stem = os.path.dirname(tex_path), os.path.splitext(os.path.basename(tex_path))[0]
    same = os.path.join(d, stem + '.pdf')
    if os.path.exists(same):
        return same
    if src is None:
        src = open(tex_path, encoding='utf-8', errors='replace').read()
    figs = {os.path.basename(m) for m in re.findall(r'\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}', src)}
    figs |= {os.path.splitext(f)[0] for f in figs}
    cand = [f for f in os.listdir(d) if f.lower().endswith('.pdf') and f not in figs
            and os.path.splitext(f)[0] not in figs]
    return os.path.join(d, cand[0]) if len(cand) == 1 else None


def config_hints(pre, body, pal):
    cfg = {}
    allsrc = pre + body
    if re.search(r'letterpaper', allsrc):
        cfg['paper'] = 'Letter'
    elif re.search(r'a4paper', allsrc):
        cfg['paper'] = 'A4'
    cfg['orientation'] = 'landscape' if re.search(r'landscape', allsrc) else 'portrait'
    m = re.search(r'\\begin\{multicols\*?\}\{(\d+)\}', body)
    if m:
        cfg['columns'] = int(m.group(1))
    margins = geometry_margins(pre)
    if margins:
        cfg['margins_mm'] = margins
    gut = length_setting(allsrc, 'columnsep')
    if gut is not None:
        cfg['gutter_mm'] = round(gut, 1)
    rule = length_setting(allsrc, 'columnseprule')
    if rule is not None:
        cfg['column_rules'] = rule > 0
    colors = {}
    for lvl, key in (('section', 'section'), ('subsection', 'subsection')):
        m = re.search(r'\\titleformat\{\\' + lvl + r'\}.*?\\color\{([^}]*)\}', allsrc, re.S) or \
            re.search(r'\\' + lvl + r'font\{[^}]*\\color\{([^}]*)\}', allsrc)
        if m:
            c = m.group(1)
            colors[key] = pal.get(c, c if c.startswith('#') else c)
    if colors:
        cfg['colors'] = colors
    if pal:
        cfg['palette'] = pal
    hd = header_hint(pre + body[:2000])
    if hd is not None:
        cfg['header'] = hd
    return cfg


# --------------------------------------------------------------------------- body conversion
CJK_FONTS = {'heiti', 'kaishu', 'songti', 'fangsong', 'lishu', 'youyuan', 'CJKfamilyswitch_'}   # ctex font switches
CJK_RUN = r'[\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]'


def join_cjk(t):
    """no space where a line break fell between two CJK characters (TeX's xeCJK / ctex drop it too)"""
    return re.sub(r'(?<=' + CJK_RUN + r')\s+(?=' + CJK_RUN + r')', '', t)


TEXT_DROP0 = {'noindent', 'centering', 'raggedright', 'raggedleft', 'small', 'footnotesize', 'scriptsize', 'tiny',
              'normalsize', 'large', 'Large', 'LARGE', 'huge', 'Huge', 'itshape', 'upshape', 'rmfamily',
              'sffamily', 'ttfamily', 'normalfont', 'vfill', 'hfill', 'medskip', 'smallskip', 'bigskip',
              'clearpage', 'newpage', 'pagebreak', 'maketitle', 'tableofcontents', 'protect', 'relax',
              'hline', 'toprule', 'midrule', 'bottomrule', 'linewidth', 'columnwidth', 'textwidth', 'par',
              'selectfont', 'nopagebreak', 'allowbreak', 'centerline', 'leavevmode', 'indent', 'strut', 'quad',
              'qquad', 'mdseries', 'bfseries_', 'onecolumn', 'twocolumn', 'nobreak', 'goodbreak', 'filbreak',
              'hrule', 'hrulefill', 'dotfill', 'raggedcolumns', 'flushbottom', 'raggedbottom', 'normalcolor',
              'it', 'rm', 'sf', 'tt', 'sl', 'em', 'sc', 'slshape', 'scshape', 'unskip', 'ignorespaces', 'null',
              'hfil', 'vfil', 'hss', 'sloppy', 'fussy', 'frenchspacing', 'nonfrenchspacing'} | CJK_FONTS
# length registers: a number written in front of one ("6\baselineskip") goes with it
LENGTHS = {'baselineskip', 'linewidth', 'columnwidth', 'textwidth', 'textheight', 'parskip', 'parindent', 'hsize',
           'vsize', 'columnsep', 'paperwidth', 'paperheight', 'fill', 'stretch', 'normalbaselineskip', 'tabcolsep',
           'arraystretch', 'itemsep', 'topsep', 'leftmargin', 'labelsep', 'unitlength', 'jot'}
TEXT_DROP1 = {'vspace', 'hspace', 'label', 'cite', 'setcounter', 'addtolength', 'linespread', 'CJKfamily',
              'pagenumbering', 'enlargethispage', 'phantom', 'vphantom', 'hphantom', 'rule', 'cline', 'cmidrule',
              'addvspace', 'thispagestyle', 'pagestyle', 'columnseprule', 'setstretch', 'needspace', 'Needspace',
              'stepcounter', 'refstepcounter', 'fancyhf', 'fancyhead', 'fancyfoot',
              'lhead', 'chead', 'rhead', 'lfoot', 'cfoot', 'rfoot', 'setlist', 'titlespacing'}
TEXT_DROP2 = {'fontsize', 'addtocounter'}          # two arguments, e.g. \fontsize{8}{9.1}
# a {group} that starts with these declarations: bold, size and colour make a heading (when the group is a
# paragraph of its own) or inline bold/colour; the others only change things the markup does not have
DECL_SIZE = {'large': 1, 'Large': 2, 'LARGE': 3, 'huge': 4, 'Huge': 4}
DECL_SKIP = {'raggedright', 'raggedleft', 'centering', 'noindent', 'small', 'normalsize', 'footnotesize',
             'scriptsize', 'itshape', 'upshape', 'sffamily', 'rmfamily', 'ttfamily', 'normalfont', 'mdseries',
             'it', 'rm', 'sf', 'sl', 'em', 'sc', 'scshape', 'slshape', 'selectfont', 'leavevmode', 'strut',
             'nobreak', 'normalcolor', 'boldmath'} | CJK_FONTS
DIMEN = r'\s*-?(?:\d+\.?\d*|\.\d+)\s*(?:pt|bp|mm|cm|in|em|ex|pc|sp|dd|mu|\\[a-zA-Z]+)'
TEXT_PASS1 = {'textit', 'emph', 'textsl', 'underline', 'textsc', 'textup', 'textrm', 'textsf', 'mbox', 'text',
              'textnormal', 'uline', 'hbox', 'fbox', 'framebox', 'makebox', 'centerline', 'textmd', 'ensuremath_'}
SYMBOL_TEXT = {'&': '&', '%': '%', '#': '#', '_': '_', '{': '{', '}': '}', ' ': ' ', ',': ' ', ';': ' ', ':': ' ',
               '!': '', '-': '', '/': '', '\\': None, '$': '\\$'}
WORD_TEXT = {'ldots': '...', 'dots': '...', 'textellipsis': '...', 'LaTeX': 'LaTeX', 'TeX': 'TeX',
             'textbullet': '•', 'textendash': '-', 'textemdash': '-', 'textbackslash': '\\\\', 'textasciitilde': '~',
             'textasciicircum': '^', 'textless': '<', 'textgreater': '>', 'textbar': '|', 'S': '§', 'checkmark': '✓',
             'copyright': '(c)', 'degree': '°', 'textdegree': '°', 'times': '×', 'ss': 'ss', 'quad': '  ',
             'qquad': '    ', 'enspace': ' ', 'thinspace': ' ', 'today': '', 'item': None}
DISPLAY_ENVS = {'equation', 'equation*', 'align', 'align*', 'gather', 'gather*', 'multline', 'multline*',
                'displaymath', 'eqnarray', 'eqnarray*', 'flalign', 'flalign*', 'alignat', 'alignat*', 'math'}
LIST_ENVS = {'itemize': '*', 'enumerate': '1', 'description': 'd', 'compactitem': '*', 'compactenum': '1',
             'tightitemize': '*', 'tightlist': '*', 'inparaenum': '1'}
VERB_ENVS = {'verbatim', 'lstlisting', 'minted', 'Verbatim', 'alltt'}


def color_arg(s, j):
    """\\color[model]{spec} or \\color{name} at s[j:] -> (colour name or #hex, index after it)"""
    model, j = read_opt(s, j)
    spec, j = read_arg(s, j)
    spec = spec.strip()
    if model:
        hexc = color_hex(model.strip(), spec)
        if hexc:
            return hexc, j
    return spec, j


def group_style(body):
    """leading declarations of a {group} -> (bold, colour, size level, the rest of the group)"""
    bold, color, size, i = False, None, 0, 0
    while True:
        m = re.match(r'\s*\\([a-zA-Z]+)\*?', body[i:])
        if not m:
            break
        name, j = m.group(1), i + m.end()
        if name in ('bfseries', 'bf'):
            bold = True
        elif name == 'color':
            color, j = color_arg(body, j)
        elif name in DECL_SIZE:
            size = max(size, DECL_SIZE[name])
        elif name in DECL_SKIP:
            pass
        else:
            break
        i = j
    return bold, color, size, body[i:]


def split_top(s, sep):
    """split on sep at brace depth 0 and outside nested \\begin..\\end"""
    parts, depth, env, i, last = [], 0, 0, 0, 0
    while i < len(s):
        if s.startswith('\\begin{', i):
            env += 1
        elif s.startswith('\\end{', i):
            env -= 1
        c = s[i]
        if c == '\\' and s.startswith(sep, i) and depth == 0 and env == 0:
            parts.append(s[last:i])
            i += len(sep)
            last = i
            continue
        if c == '\\':
            i += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        elif c == sep and depth == 0 and env == 0 and sep == '&':
            parts.append(s[last:i])
            last = i + 1
        i += 1
    parts.append(s[last:])
    return parts


OLD_FONTS = {'rm': 'mathrm', 'bf': 'mathbf', 'it': 'mathit', 'cal': 'mathcal', 'sf': 'mathsf', 'tt': 'mathtt'}


def clean_math(m):
    m = re.sub(r'\\(label|tag)\{[^}]*\}', '', m)
    m = re.sub(r'\\(nonumber|notag|displaystyle|textstyle)\b', '', m)
    m = old_font_switches(m)
    return ' '.join(m.split())


def old_font_switches(m):
    """plain TeX font switches at the start of a group: {\\rm world} -> {\\mathrm{world}}"""
    pat = re.compile(r'\{\s*\\(rm|bf|it|cal|sf|tt)(?![a-zA-Z])\s*')
    out, i = '', 0
    while True:
        g = pat.search(m, i)
        if not g:
            return out + m[i:]
        inner, j = read_group(m, g.start())
        inner = inner[g.end() - g.start() - 1:]
        out += m[i:g.start()] + '{\\' + OLD_FONTS[g.group(1)] + '{' + old_font_switches(inner) + '}}'
        i = j


# environments whose rows are aligned: a row with nothing left of its first & continues the row above
ALIGN_ENVS = ('align', 'flalign', 'alignat', 'eqnarray', 'split', 'aligned', 'alignedat')


def display_lines(m, env=None):
    """-> [(continuation?, latex)] for the rows of a display"""
    rows = [r for r in split_top(m, '\\\\')]
    out = []
    kind = (env or '').rstrip('*')
    for r in rows:
        r = re.sub(r'^\s*\[[^\]]*\]', '', r)          # \\[2pt]
        cells = split_top(r, '&')
        line = clean_math(' '.join(cells))
        if line:
            cont = bool(out) and ((kind in ALIGN_ENVS and len(cells) > 1 and not clean_math(cells[0]))
                                  or kind == 'multline')
            out.append((cont, line))
    return out


class Converter:
    def __init__(self, figdir_out=None, srcdir='.'):
        self.lines = []
        self.para = ''
        self.counters = [0, 0, 0]
        self.figdir_out = figdir_out
        self.srcdir = srcdir
        self.figures = []
        self.head_colors = {}                # heading level -> [colour of each heading]

    def flush(self, hard=False):
        t = join_cjk(' '.join(self.para.split()))
        if t:
            self.lines.append(t + (' \\\\' if hard else ''))
        self.para = ''

    def block(self, line):
        self.flush()
        self.lines.append(line)

    def gap(self):
        self.flush()
        if self.lines and self.lines[-1] != '':
            self.lines.append('')

    # inline conversion of a fragment (returns markup text; never emits blocks)
    def inline(self, s):
        sub = Converter(self.figdir_out, self.srcdir)
        sub.run(s, inline=True)
        sub.flush()
        return ' '.join(x for x in sub.lines if x)

    def heading(self, lvl, title, color=None):
        self.flush()
        self.head_colors.setdefault(lvl, []).append(color)
        self.block({0: '== ', 1: '-- ', 2: '** '}[lvl] + title.replace('**', '').strip())

    def styled_group(self, body, inline):
        """{\\bfseries\\color{c} ...}: True if handled here (a heading, or bold/coloured text)"""
        bold, color, size, rest = group_style(body)
        if not (bold or color or size):
            return False
        par_end = re.search(r'(\\par\b|\\\\)\s*$', rest)
        if par_end and not inline and not self.para.strip() and (bold or size):
            title = self.inline(rest[:par_end.start()])
            if title.strip():
                self.heading(0 if size else 1 if color else 2, title, color)
                return True
        t = self.inline(rest)
        if not t.strip():
            return True
        if bold:
            t = '**' + t.replace('**', '') + '**'
        if color:
            t = f'[[{color}|{t}]]'
        self.para += t
        if par_end and not inline:
            self.gap()
        return True

    def figure(self, opts, path):
        frac = 0.8
        if opts:
            m = re.search(r'width\s*=\s*([\d.]*)\s*\\(linewidth|columnwidth|textwidth|hsize)', opts)
            if m:
                frac = float(m.group(1) or 1)
            else:
                m = re.search(r'scale\s*=\s*([\d.]+)', opts)
                if m:
                    frac = min(1.0, float(m.group(1)))
        name = path.strip()
        cand = [name] + [name + e for e in ('.png', '.jpg', '.jpeg', '.pdf', '.eps')]
        found = next((c for c in cand if os.path.exists(os.path.join(self.srcdir, c))), None)
        pdf_dpi = None
        if found and found.lower().endswith(('.pdf', '.eps')) and self.figdir_out:
            try:
                import pymupdf as fitz
                doc = fitz.open(os.path.join(self.srcdir, found))
                pix = doc[0].get_pixmap(dpi=300, alpha=False)
                png = os.path.splitext(os.path.basename(found))[0] + '.png'
                os.makedirs(self.figdir_out, exist_ok=True)
                pix.save(os.path.join(self.figdir_out, png))
                found = png
                pdf_dpi = 300
            except Exception as e:
                warn(f'could not render figure {found}: {e}')
        elif found and self.figdir_out:
            import shutil
            os.makedirs(self.figdir_out, exist_ok=True)
            dst = os.path.join(self.figdir_out, os.path.basename(found))
            if os.path.abspath(dst) != os.path.abspath(os.path.join(self.srcdir, found)):
                shutil.copy(os.path.join(self.srcdir, found), dst)
            found = os.path.basename(found)
        crop = ''
        if found and opts and re.search(r'\b(trim|viewport)\s*=', opts):
            crop = self.trim_to_crop(opts, os.path.join(self.figdir_out or self.srcdir, found), pdf_dpi)
        if not found:
            warn(f'figure not found: {name} (put it in the figures folder)')
            found = os.path.basename(name) + ('' if os.path.splitext(name)[1] else '.png')
        self.figures.append(found)
        self.block(f'[fig {found} {frac:g}{crop}]')

    @staticmethod
    def trim_to_crop(opts, img_path, pdf_dpi=None):
        """\\includegraphics[trim=l b r t,clip] or [viewport=llx lly urx ury] -> ' crop=x0,y0,x1,y1' in pixels
        (TeX measures the picture in bp: its own dpi, else 72 dpi; a PDF figure was rendered at pdf_dpi)"""
        try:
            from PIL import Image
            with Image.open(img_path) as im:
                W, H = im.size
                dpi = pdf_dpi or (im.info.get('dpi') or (72, 72))
        except Exception as e:
            warn(f'trim/viewport of {os.path.basename(img_path)} not converted ({e}): add crop= by hand')
            return ''
        dpi = dpi if isinstance(dpi, (tuple, list)) else (dpi, dpi)
        kx, ky = [(float(v) if v and float(v) > 1 else 72.0) / 72.0 for v in dpi[:2]]

        def bp(t):
            mm = dim_mm(t) if re.search(r'[a-z]', t) else (float(t) * 25.4 / 72 if re.fullmatch(r'-?[\d.]+', t) else None)
            return None if mm is None else mm * 72 / 25.4
        m = re.search(r'\b(trim|viewport)\s*=\s*\{?\s*([^,}]+)', opts)
        vals = [bp(v) for v in m.group(2).split()]
        if len(vals) != 4 or any(v is None for v in vals):
            warn(f'trim/viewport "{m.group(2).strip()}" of {os.path.basename(img_path)} not understood: add crop= by hand')
            return ''
        if m.group(1) == 'trim':
            l, b, r, t = vals
            box = (l * kx, t * ky, W - r * kx, H - b * ky)
            if not re.search(r'\bclip\b', opts):
                warn(f'{os.path.basename(img_path)}: trim without clip converted to a crop - check the figure')
        else:
            llx, lly, urx, ury = vals
            box = (llx * kx, H - ury * ky, urx * kx, H - lly * ky)
        x0, y0, x1, y1 = (int(round(v)) for v in box)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            warn(f'trim/viewport of {os.path.basename(img_path)} leaves nothing: add crop= by hand')
            return ''
        return f' crop={x0},{y0},{x1},{y1}'

    def run(self, s, inline=False, list_kind=None, end_flush=True):
        i = 0
        n = len(s)
        enum_no = 0
        while i < n:
            c = s[i]
            if c == '\n':
                # blank line = paragraph break
                j = i + 1
                while j < n and s[j] in ' \t':
                    j += 1
                if j < n and s[j] == '\n' and not inline:
                    self.gap()
                    while j < n and s[j] in ' \t\n':
                        j += 1
                    i = j
                    continue
                self.para += ' '
                i += 1
                continue
            if c == '$':
                if s.startswith('$$', i):
                    k = s.find('$$', i + 2)
                    k = n if k == -1 else k
                    self.display(s[i + 2:k], inline)
                    i = k + 2
                    continue
                k = i + 1
                while k < n and not (s[k] == '$' and s[k - 1] != '\\'):
                    k += 1
                self.para += '$' + clean_math(s[i + 1:k]) + '$'
                i = k + 1
                continue
            if c == '~':
                self.para += ' '
                i += 1
                continue
            if c in '{}':
                if c == '{':
                    body, j = read_group(s, i)
                    if not self.styled_group(body, inline):
                        self.run(body, inline=inline, end_flush=False)
                    i = j
                    continue
                i += 1
                continue
            if c == '`' or c == "'":
                if s.startswith("``", i) or s.startswith("''", i):
                    self.para += '"'
                    i += 2
                    continue
                self.para += "'"
                i += 1
                continue
            if c == '-' and s.startswith('--', i):
                self.para += '-'
                i += 3 if s.startswith('---', i) else 2
                continue
            if c == '*':
                self.para += '\\*'
                i += 1
                continue
            if c == '&':
                self.para += ' | '
                i += 1
                continue
            if c != '\\':
                self.para += c
                i += 1
                continue
            # ---- control sequences
            if s.startswith('\\\\', i):
                j = i + 2
                if j < n and s[j] == '*':
                    j += 1
                _, j = read_opt(s, j)
                if inline:
                    self.para += ' '
                else:
                    self.flush(hard=True)
                i = j
                continue
            if s.startswith('\\[', i):
                k = s.find('\\]', i + 2)
                k = n if k == -1 else k
                self.display(s[i + 2:k], inline)
                i = k + 2
                continue
            if s.startswith('\\(', i):
                k = s.find('\\)', i + 2)
                k = n if k == -1 else k
                self.para += '$' + clean_math(s[i + 2:k]) + '$'
                i = k + 2
                continue
            m = re.match(r'\\([a-zA-Z]+)(\*?)', s[i:])
            if not m:
                sym = s[i + 1] if i + 1 < n else ''
                rep = SYMBOL_TEXT.get(sym, sym)
                self.para += rep or ''
                i += 2
                continue
            name, star = m.group(1), m.group(2)
            j = i + m.end()
            if name == 'begin':
                env, j = read_arg(s, j)
                e0, e1 = find_env_end(s, j, env)
                body = s[j:e0]
                self.env(env, body, inline)
                i = e1
                continue
            if name == 'end':
                _, j = read_arg(s, j)
                i = j
                continue
            if name in ('section', 'subsection', 'subsubsection', 'paragraph', 'subparagraph', 'section_'):
                _, j = read_opt(s, j)
                title, j = read_arg(s, j)
                t = self.inline(title)
                lvl = {'section': 0, 'subsection': 1}.get(name, 2)
                if lvl < 2 and not star:
                    self.counters[lvl] += 1
                    for k in range(lvl + 1, 3):
                        self.counters[k] = 0
                    if lvl == 0:
                        t = f'{self.counters[0]} {t}'
                self.block({0: '== ', 1: '-- ', 2: '** '}[lvl] + t.replace('**', ''))
                i = j
                continue
            if name == 'item':
                lab, j = read_opt(s, j)
                self.flush()
                enum_no += 1
                if list_kind == '1':
                    self.para = f'{enum_no}. '
                else:
                    self.para = '* '
                if lab is not None:
                    self.para += '**' + self.inline(lab) + '** '
                i = j
                continue
            if name in ('textbf', 'mathbf_'):
                body, j = read_arg(s, j)
                self.para += '**' + self.inline(body) + '**'
                i = j
                continue
            if name in ('texttt', 'path', 'url'):
                body, j = read_arg(s, j)
                code = re.sub(r'\\-|\{\}', '', body).replace('\\_', '_').replace('\\', '')
                if self.para.endswith('`') and self.para.count('`') % 2 == 0:
                    self.para = self.para[:-1] + code + '`'      # \\texttt{a}\\allowbreak\\texttt{b}: one span
                else:
                    self.para += '`' + code + '`'
                i = j
                continue
            if name == 'verb':
                d = s[j]
                k = s.find(d, j + 1)
                self.para += '`' + s[j + 1:k] + '`'
                i = k + 1
                continue
            if name == 'textcolor':
                col, j = read_arg(s, j)
                body, j = read_arg(s, j)
                self.para += f'[[{col.strip()}|' + self.inline(body) + ']]'
                i = j
                continue
            if name == 'colorbox' or name == 'fcolorbox':
                _, j = read_arg(s, j)
                if name == 'fcolorbox':
                    _, j = read_arg(s, j)
                body, j = read_arg(s, j)
                self.para += self.inline(body)
                i = j
                continue
            if name == 'color':
                _, j = read_opt(s, j)
                _, j = read_arg(s, j)
                warn('\\color outside a {group} ignored')
                i = j
                continue
            if name == 'includegraphics':
                opts, j = read_opt(s, j)
                path, j = read_arg(s, j)
                self.figure(opts, path)
                i = j
                continue
            if name in ('caption', 'footnote'):
                body, j = read_arg(s, j)
                self.para += (' (' + self.inline(body) + ')') if name == 'footnote' else self.inline(body)
                i = j
                continue
            if name in ('columnbreak', 'newcolumn', 'vfill_'):
                self.block('[colbreak]')
                i = j
                continue
            if name in ('input', 'include'):
                _, j = read_arg(s, j)
                i = j
                continue
            if name in ('bfseries', 'bf'):
                i = j
                continue
            if name in TEXT_PASS1:
                body, j = read_arg(s, j)
                self.para += self.inline(body)
                i = j
                continue
            if name in TEXT_DROP1 or name in TEXT_DROP2:
                _, j = read_opt(s, j)
                for _ in range(2 if name in TEXT_DROP2 else 1):
                    _, j = read_arg(s, j)
                if name == 'vspace' and not inline:
                    self.gap()
                i = j
                continue
            if name in ('vskip', 'hskip', 'kern', 'mkern', 'vglue', 'hglue', 'penalty', 'hangindent'):
                mm = re.match(r'\s*=?\s*-?(?:\d+\.?\d*|\.\d+)\s*(?:[a-z]{2}|\\[a-zA-Z]+)?'
                              r'(?:\s*plus' + DIMEN + r')?(?:\s*minus' + DIMEN + r')?', s[j:])
                i = j + (mm.end() if mm else 0)
                if name == 'vskip' and not inline:
                    self.gap()
                continue
            if name in LENGTHS:
                self.para = re.sub(r'-?(?:\d+\.?\d*|\.\d+)\s*$', '', self.para)   # "6\\baselineskip"
                i = j
                continue
            if name in TEXT_DROP0:
                if name == 'par' and not inline:
                    self.gap()
                i = j
                continue
            if name in WORD_TEXT and WORD_TEXT[name] is not None:
                self.para += WORD_TEXT[name]
                i = j
                if j < n and s[j] == '{' and s[j + 1:j + 2] == '}':
                    i = j + 2
                continue
            if name in ('newline', 'linebreak', 'break'):
                self.flush(hard=True) if not inline else None
                i = j
                continue
            # unknown: keep the arguments' text
            warn('\\' + name)
            k = j
            while k < n and s[k] == '{':
                body, k = read_group(s, k)
                self.para += self.inline(body)
            i = k
        if not inline and end_flush:          # (a {group} goes on in its paragraph)
            self.flush()

    def table(self, env, spec, body):
        """a tabular as one display line: the same column spec, rules and \\multicolumn, every text cell converted
        to the sheet's inline markup (an array's cells stay math), drawn as a hand-ruled table (markup.md)"""
        rows = []
        for row in split_top(body, '\\\\'):
            row = re.sub(r'^\s*\[[^\]]*\]', '', row)                    # \\[4pt]
            rules = ''
            while True:
                m = re.match(r'\s*(\\(?:hline|toprule|midrule|bottomrule)\b(?:\[[^\]]*\])?|'
                             r'\\(?:cline|cmidrule)(?:\([^)]*\))?(?:\[[^\]]*\])?\{[^}]*\})', row)
                if not m:
                    break
                rules += m.group(1) + ' '
                row = row[m.end():]
            cells = []
            for c in split_top(row, '&'):
                mc = re.match(r'\s*\\multicolumn\s*', c)
                if mc:
                    n, q = read_arg(c, mc.end())
                    sp, q = read_arg(c, q)
                    content, _ = read_arg(c, q)
                    cells.append('\\multicolumn{%s}{%s}{%s}' % (n, sp, self.cell(content, env)))
                else:
                    cells.append(self.cell(c, env))
            text = ' & '.join(cells)
            if not text.strip(' &') and not rules:
                continue
            rows.append((rules + text).strip())
        src = ' \\\\ '.join(rows)
        if env == 'array':
            return '\\begin{array}{%s} %s \\end{array}' % (spec, src)
        return '\\begin{tabular}{%s} %s \\end{tabular}' % (spec, src)

    def cell(self, c, env):
        if env == 'array':
            return ' '.join(c.split())
        t = self.inline(c.strip()).strip()
        return re.sub(r'(?<!\\)&', r'\\&', t)

    def display(self, m, inline, env=None):
        if inline:
            self.para += '$' + clean_math(m) + '$'
            return
        self.flush()
        for cont, ln in display_lines(m, env):
            self.lines.append(('$$> ' if cont else '$$ ') + ln)

    def env(self, env, body, inline):
        if env in DISPLAY_ENVS:
            if env.startswith('alignat'):
                _, k = read_arg(body, 0)
                body = body[k:]
            self.display(body, inline, env)
        elif env in LIST_ENVS:
            self.flush()
            body2 = re.sub(r'^\s*\[[^\]]*\]', '', body)      # enumitem options
            self.run(body2, inline=False, list_kind=LIST_ENVS[env])
            self.flush()
        elif env in VERB_ENVS:
            self.flush()
            for ln in body.strip('\n').split('\n'):
                if ln.strip():
                    self.lines.append('`' + ln.replace('`', "'") + '`')
        elif env in ('tabular', 'tabular*', 'tabularx', 'tabulary', 'array', 'longtable', 'tabu'):
            k = 0
            if env in ('tabular*', 'tabularx', 'tabulary'):
                _, k = read_arg(body, k)
            _, k = read_opt(body, k)
            spec, k = read_arg(body, k)
            self.flush()
            self.lines.append('$$ ' + self.table(env, spec, body[k:]))
        elif env in BOX_ENVS and not inline:          # a framed box -> [box colour fill=...] ... [/box]
            opts, k = read_opt(body, 0)
            self.block('[box' + box_args(opts or '') + ']')
            self.run(body[k:], inline=False)
            self.block('[/box]')
        elif env in ('multicols', 'multicols*'):
            _, k = read_arg(body, 0)
            _, k2 = read_opt(body, k)
            self.run(body[k2:], inline=inline)
        elif env in ('minipage',):
            _, k = read_opt(body, 0)
            _, k = read_arg(body, k)
            self.run(body[k:], inline=inline)
        elif env in ('figure', 'figure*', 'center', 'flushleft', 'flushright', 'quote', 'quotation', 'small',
                     'footnotesize', 'scriptsize', 'tiny', 'document', 'abstract', 'samepage', 'wrapfigure',
                     'tcolorbox', 'mdframed', 'framed', 'shaded', 'adjustbox', 'spacing', 'singlespace', 'landscape',
                     'theorem', 'definition', 'lemma', 'proof', 'remark', 'example', 'note', 'block'):
            k = 0
            if env == 'wrapfigure':
                _, k = read_opt(body, k)
                _, k = read_arg(body, k)
                _, k = read_arg(body, k)
            _, k = read_opt(body, k)
            self.run(body[k:], inline=inline)
        elif env == 'tikzpicture':
            self.tikz(body)
        else:
            warn('environment ' + env)
            self.run(body, inline=inline)

    def tikz(self, body):
        """a TikZ picture: a .sketch to describe it in (its source kept there as comments), drawn by hand in the
        writer's pen once described (references/figures.md)"""
        n = sum(1 for f in self.figures if f.startswith('tikz')) + 1
        name = f'tikz{n}.sketch'
        if self.figdir_out:
            os.makedirs(self.figdir_out, exist_ok=True)
            path = os.path.join(self.figdir_out, name)
            if not os.path.exists(path):
                src = ['# ' + ln.rstrip() for ln in body.strip('\n').split('\n') if ln.strip()]
                open(path, 'w', encoding='utf-8').write(
                    '# A TikZ picture of the sheet. Describe it below in sketch lines (references/figures.md) so it is\n'
                    '# drawn by hand in the writer\'s pen, then check it with: hwcs.py sketch ' + name + '\n'
                    '# Its TikZ source:\n' + '\n'.join(src) + '\n')
        warn(f'tikzpicture -> figures/{name}: describe it there (references/figures.md)')
        self.figures.append(name)
        self.block(f'[fig {name} 0.8]')


def convert(path, figdir_out=None):
    src = open(path, encoding='utf-8', errors='replace').read()
    srcdir = os.path.dirname(os.path.abspath(path))

    def inline_inputs(s, depth=0):
        def rep(m):
            p = m.group(2).strip()
            for cand in (p, p + '.tex'):
                fp = os.path.join(srcdir, cand)
                if os.path.exists(fp) and depth < 5:
                    return inline_inputs(open(fp, encoding='utf-8', errors='replace').read(), depth + 1)
            warn(f'input file not found: {p}')
            return ''
        return re.sub(r'\\(input|include)\{([^}]*)\}', rep, s)
    src = strip_comments(inline_inputs(src))
    if '\\begin{document}' in src:
        pre, body = src.split('\\begin{document}', 1)
        body = body.split('\\end{document}', 1)[0]
    else:
        pre, body = '', src
    macros = collect_macros(pre + body)
    pal = collect_colors(pre + body)
    cfg = config_hints(pre, body, pal)
    body = strip_definitions(body)
    body = expand_macros(body, macros)
    conv = Converter(figdir_out, srcdir)
    conv.run(body)
    # headings made by the sheet's own macros ({\\large\\bfseries\\color{blue} ..}): their colours
    for lvl, key in ((0, 'section'), (1, 'subsection'), (2, 'bhead')):
        cs = [c for c in conv.head_colors.get(lvl, []) if c]
        if cs and key not in cfg.get('colors', {}):
            c = max(set(cs), key=cs.count)
            c = pal.get(c, c)
            if c.startswith('#'):
                cfg.setdefault('colors', {})[key] = c
    pdf = compiled_pdf(path, src)
    if pdf:
        try:
            import pymupdf as fitz
            cfg['pages'] = len(fitz.open(pdf))
        except Exception:
            pass
    out = []
    for ln in conv.lines:
        if ln == '' and (not out or out[-1] == ''):
            continue
        out.append(ln)
    for ln in out:                       # leftovers of commands that took a number (\\needspace{6\\baselineskip})
        if re.fullmatch(r'[-+]?\d*\.?\d+\s*(\\\\)?', ln.strip()):
            warn(f'paragraph that is only a number: "{ln.strip()}" (left over from a dropped command?)')
    return '\n'.join(out).strip() + '\n', cfg, conv.figures


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tex')
    ap.add_argument('--out', required=True)
    ap.add_argument('--config-out')
    ap.add_argument('--figures-out', help='copy/render figures here (default: figures/ next to --out)')
    a = ap.parse_args()
    figdir = a.figures_out or os.path.join(os.path.dirname(os.path.abspath(a.out)), 'figures')
    md, cfg, figs = convert(a.tex, figdir)
    open(a.out, 'w', encoding='utf-8').write(md)
    print(f'wrote {a.out} ({len(md.splitlines())} lines, {len(figs)} figures)')
    if a.config_out:
        json.dump(cfg, open(a.config_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('config hints ->', a.config_out, json.dumps(cfg, ensure_ascii=False)[:300])
    if WARN:
        print('CHECK these (unknown commands/environments kept as text):')
        for k, v in sorted(WARN.items(), key=lambda kv: -kv[1])[:40]:
            print(f'  {k}  x{v}')


if __name__ == '__main__':
    main()
