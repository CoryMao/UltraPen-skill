#!/usr/bin/env python3
"""Plan the handwriting template FOR one cheat sheet: boxes only for the characters the sheet uses,
natural sentences and formulas copied from the sheet itself, and a dry run that finds problems in the
markup before anyone writes.

  python3 plan_template.py --content hwcs/content.md --config hwcs/config.json [--library hwcs/lib]
                           [--out hwcs/template] [--effort quick|standard|thorough] [--extra "chars"]
                           [--sentences N] [--formulas N] [--natural-only] [--figures DIR] [--preview]
                           [--paper A4|Letter]

First template (no --library): a box for every character the sheet uses, 2-4 copies by how often it
appears (standard effort), plus a small base set (letters, digits, common punctuation) so a later edit
of the sheet rarely needs another session; 10 sentences and up to 8 formulas from the sheet, written
naturally: they show the writer's spacing, slant and math habits (calibrate.py).
With --library (a returning writer): only what that library lacks - characters with too few real
variants, and formulas for math habits this sheet uses but LIB/style.json has not measured yet.  When
nothing is missing, no template is written: render straight away.

The template is laid out for the sheet's paper (config.json "paper": Letter/Legal -> Letter, else A4;
--paper overrides it).
Writes OUT/template.pdf + OUT/template_layout.json (extract_template.py --layout needs the layout),
OUT/plan.json (inventory, allocation, chosen lines, dry run) and, with --preview, OUT/preview*.png (the
sheet typeset with the library or printed glyphs - a layout check, not the final look).
Lines under "FIX BEFORE WRITING" in the summary are problems in the markup (or LaTeX the engine does not
support): fix them first - the template is generated from the markup as it is now.
"""
import argparse, io, json, math, os, re, sys, tempfile, zipfile, zlib
from collections import Counter
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS
import hwcs_engine as E
import hwcs_lib as HL
import hwcs_mixed as MX
import make_template as MT
import render_sheet as RS

# copies per character (rare / common / frequent on the sheet) for each effort level
EFFORT = {'quick': (1, 2, 3), 'standard': (2, 3, 4), 'thorough': (3, 4, 5)}
COMMON, FREQUENT = 25, 200             # occurrences on the sheet for the 2nd / 3rd copy level
NOT_HANDWRITTEN = set('YGO')            # synthetic, image-generated, font glyphs
# characters the engine draws with the same handwritten glyph (only one of them is asked for)
SAME_GLYPH = {'∏': 'Π', '∑': 'Σ', '∆': 'Δ', '•': '·', '⋅': '·', 'ϵ': 'ε', '⇔': '⟺', 'ϕ': 'φ'}
# with --sdt, simplified Chinese characters asked for, the most frequent ones first; SDT writes the others
HAN_REFS = {'quick': 20, 'standard': 60, 'thorough': 120}
SECONDS = {'box': 4, 'sentence': 15, 'mixed': 22, 'formula': 25}
JITTER = ('word_space_jitter', 'jit_size', 'jit_width', 'jit_y', 'jit_rot', 'jit_shear', 'jit_space', 'word_dy',
          'word_shear', 'word_size', 'line_tilt', 'math_play')
NEUTRAL = {k: 0.0 for k in JITTER}     # printed prompts: no handwriting wobble, no play in the math layout
NEUTRAL.update({k: None for k in E.DEFAULT_HAND if k.startswith('math_jit_')})

# math constructs calibrate.py measures: (key, description, style.json evidence keys, formulas target)
CONSTRUCTS = [('sup', 'superscripts', ('script_scale', 'sup_raise'), 4),
              ('sub', 'subscripts', ('script_scale', 'sub_drop'), 4),
              ('script_digit', 'digits in scripts', ('script_digit',), 2),
              ('frac', 'fractions', ('frac',), 2),
              ('bigop', 'sum/product/integral signs', ('bigop',), 2),
              ('lim_bigop', 'limits of sums/products', ('limits',), 2),
              ('lim_op', 'limits under max/min/argmax', ('op_limits',), 2),
              ('paren', 'parentheses', ('paren',), 3),
              ('bracket', 'square brackets', ('bracket',), 2),
              ('norm', 'norm bars', ('norm',), 4),
              ('rel', 'spacing around = < ≤ →', ('rel_space',), 3),
              ('bin', 'spacing around + - ×', ('bin_space',), 3)]
CWEIGHT = {'frac': 2.0, 'bigop': 1.5, 'lim_bigop': 1.5, 'lim_op': 1.5, 'norm': 1.2}
REL = set('=<>≤≥≠≈→←⇒⟺∈∼≡⊂⊆∝')         # as in calibrate.py
BIN = set('+-−×·±∓∪∩')
FORMULA_MAX_W, FORMULA_MAX_H, FORMULA_MAX_D = 34.0, 2.7, 2.2      # x-heights; the ruled line is ~45 long
REJECT_TEX = ('\\begin', '\\\\', '&', 'brace', '\\boxed', 'phantom', 'cancel', '\\color', '\\textcolor')
SAFE_TEXT = set(CS.LOWER + CS.UPPER + CS.DIGITS + " .,;:'()-?!/&%")
PROMPT_XH_MM = 2.0                      # x-height of the printed formula prompts


def canon(ch):
    return SAME_GLYPH.get(ch, ch)


# --------------------------------------------------------------------------- inputs
def load_library(path):
    """a library folder, or a zip with one inside (extracted to a temporary folder)"""
    if not path:
        return None
    if os.path.isdir(path) and os.path.exists(os.path.join(path, 'index.json')):
        return path
    if os.path.isfile(path) and zipfile.is_zipfile(path):
        tmp = tempfile.mkdtemp(prefix='hwcs_lib_')
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp)
        for dp, dn, fn in os.walk(tmp):
            if 'index.json' in fn:
                return dp
    raise SystemExit(f'--library {path}: not a glyph library (a folder with index.json, or a zip of one)')


def library_state(libdir):
    """(real handwritten variants per character, style.json evidence, style.json params)"""
    real = Counter()
    ev, params = {}, {}
    if libdir:
        for g in HL.load_index(libdir)['glyphs']:
            if g.get('on', True) and g.get('src') not in NOT_HANDWRITTEN:
                real[canon(g['ch'])] += 1
        sp = os.path.join(libdir, 'style.json')
        if os.path.exists(sp):
            try:
                st = json.load(open(sp, encoding='utf-8'))
                ev, params = st.get('evidence', {}), st.get('params', {})
            except (ValueError, OSError):
                pass
    return real, ev, params


def block_text(b):
    if b[0] in ('para', 'bullet', 'bhead', 'section', 'subsec'):
        return b[1]
    if b[0] == 'num':
        return b[2]
    return None


def font_library(chars, font=None, size=120):
    """in-memory library of printed glyphs: the formula prompts, and the dry run of a first template"""
    font = font or MT.default_font()
    F = ImageFont.truetype(font, size)

    def draw(ch):
        im = Image.new('L', (size * 3, size * 3), 0)
        ImageDraw.Draw(im).text((size // 2, size * 2), ch, fill=255, font=F, anchor='ls')
        return np.asarray(im).astype(np.float32) / 255.0
    x = draw('x')
    rows = np.where(x.max(1) > 0.3)[0]
    ppu = float(rows.max() + 1 - rows.min())
    tofu = draw('')                        # what the font draws for a character it does not have
    lib = E.Lib(None, auto_synth=True)
    for ch in dict.fromkeys(chars):
        if len(ch) != 1 or ch.isspace():          # (only single characters are glyphs)
            continue
        A = draw(ch)
        if A.max() < 0.3 or np.array_equal(A, tofu):
            continue
        A2, base = HL.crop_ink(A, size * 2.0)
        if A2 is not None:
            lib._add(E.make_var(ch, A2, base, ppu, 'O', f'font-{ord(ch):x}'), 1.0)
    lib._finalize()
    return lib


# --------------------------------------------------------------------------- inventory
def inventory(blocks, cfg, geo):
    """every glyph the sheet needs, with counts (layout with an empty library: each request is 'missing')"""
    E.set_library(E.Lib(None, auto_synth=False), calibrated=False)
    E.reset_warnings()
    import hwcs_sketch as SK
    E.build_items([b for b in blocks if b[0] != 'fig' or (SK.is_sketch(b) and b[1].lower().endswith(SK.SKETCH_EXT)
                                                          and not SK.missing_files(b))],
                  geo.cols(1.2)[0] - 0.3, cfg['seed'])        # a sketch's labels are written in the hand too
    raw = Counter(E.WARN['missing'])
    unknown = {k: v for k, v in E.WARN['unknown_cmd'].items() if not k.startswith('[')}
    for k in [k for k in raw if len(k) != 1]:      # not a character: report it, never ask for a box
        unknown[k] = unknown.get(k, 0) + raw.pop(k)
    hd = cfg.get('header') or {}
    for ch in hd.get('text') or '':
        if not ch.isspace():
            raw[E.CHAR_MAP.get(ch, ch)] += 1
    if geo.header and hd.get('page_numbers', True):
        for p in range(1, int(cfg['pages']) + 1):
            for ch in str(p):
                raw[ch] += 1
    freq = Counter()
    for ch, n in raw.items():
        freq[canon(ch)] += n
    return freq, unknown


def left_to_sdt(freq, real, libdir, effort, sdt):
    """the Chinese characters nobody has to write (han_fill.py): those SDT wrote before and, with sdt, those of its
    table beyond the writer's HAN_REFS most frequent ones.  Never one outside its table or one it got wrong."""
    import han_fill as HF
    counts = {ch: n for ch, n in freq.items() if E.is_han(ch)}
    todo, _, filled = HF.split_missing(counts, HL.load_index(libdir) if libdir else {'glyphs': []})
    own = sum(1 for ch in real if E.is_han(ch))
    return set(filled) | (set(todo[max(0, HAN_REFS[effort] - own):]) if sdt else set())


def allocate(freq, real, effort, returning, extra=''):
    """-> (wanted copies, copies to write now, box sequence, anchor letters)"""
    lo, mid, hi = EFFORT[effort]
    want = {ch: (hi if f >= FREQUENT else mid if f >= COMMON else lo) for ch, f in freq.items()}
    for ch in CS.BASE_SET:                          # cheap insurance for later edits
        want.setdefault(ch, 1 if returning else min(2, lo))
    for ch in extra or '':
        if not ch.isspace():
            want[canon(ch)] = max(want.get(canon(ch), 0), lo)
    need = {ch: w - real.get(ch, 0) for ch, w in want.items() if w > real.get(ch, 0)}
    order = sorted(need, key=CS.sort_key)
    seq = []
    for k in range(max(need.values(), default=0)):  # round robin: copies of a character land far apart
        seq += [ch for ch in order if need[ch] > k]
    anchors = MT.anchor_letters(seq) if seq else []
    return want, need, seq + anchors, anchors


# --------------------------------------------------------------------------- natural sentences
def text_candidates(blocks):
    """plain body-text fragments of 4+ words, 22-36 characters, from paragraphs and list items:
    (block, text, starts a clause?, ends one?) - a formula next to the text does not count as a boundary"""
    out = []
    for bi, b in enumerate(blocks):
        if b[0] not in ('para', 'bullet', 'num'):
            continue
        segs = E.parse_inline(block_text(b))
        for si, (kind, content, bold, color) in enumerate(segs):
            if kind != 'text' or bold or color is not None:
                continue
            prev = segs[si - 1][1].rstrip() if si else ''
            seg_start = si == 0 or (segs[si - 1][0] == 'text' and prev[-1:] in tuple('.;:!?'))
            seg_end = si == len(segs) - 1
            words = content.split()
            for i in range(len(words)):
                if not words[i][0].isalnum():
                    continue
                s = ''
                for j in range(i, len(words)):
                    s = f'{s} {words[j]}' if s else words[j]
                    if len(s) > 36:
                        break
                    if j - i < 3 or len(s) < 22 or not set(s) <= SAFE_TEXT or s.count('(') != s.count(')'):
                        continue
                    if sum(c.isalpha() for c in s) >= 0.7 * len(s.replace(' ', '')):
                        st = (seg_start if i == 0 else words[i - 1][-1] in '.;:!?') and words[i][0].isupper()
                        en = words[j][-1] in '.;:!?' or (j == len(words) - 1 and seg_end)
                        out.append((bi, s, st, en))
    return out


def pick_sentences(cands, n, freq):
    """greedy: cover the sheet's letters (frequent ones first), one fragment per block; fragments that
    start and end at a clause boundary read naturally and win most ties"""
    def w(c):
        cls = 1.0 if c.islower() else 0.6 if c.isupper() else 0.4 if c.isdigit() else 0.15
        return cls * (0.5 + math.log10(1 + freq.get(c, 0)))
    chosen, used, cover = [], set(), Counter()
    for _ in range(n):
        best, bs = None, 0.0
        for bi, s, st, en in cands:
            if bi in used:
                continue
            g = (sum(w(c) / (1 + cover[c]) for c in set(s) if c != ' ') + 0.3 * s.count(' ')) * \
                (1.4 if st else 1.0) * (1.4 if en else 1.0)
            if g > bs:
                best, bs = (bi, s), g
        if best is None:
            break
        chosen.append(best[1])
        used.add(best[0])
        cover.update(set(best[1]))
    filler = [s for s in MT.SENTENCES if s not in chosen]     # very little prose on the sheet: generic lines
    return chosen + filler[:max(0, n - len(chosen))], len(chosen)


# --------------------------------------------------------------------------- formulas
def math_occurrences(blocks):
    """(latex, display?, block index) for every formula of the sheet, in order"""
    out = []
    for bi, b in enumerate(blocks):
        if b[0] == 'display':
            out += [(src.strip(), True, bi) for al, src in b[1] if src.strip()]
            continue
        t = block_text(b)
        if t:
            out += [(c.strip(), False, bi) for k, c, _, _ in E.parse_inline(t) if k == 'math' and c.strip()]
    return out


def constructs(box):
    """count what calibrate.math_observations can measure in a rendered formula (same tag rules)"""
    c = Counter()
    fr, lim = {}, {}
    for it in box.items:
        tags = tuple(it.get('tags', ()))
        if it['k'] == 'g':
            ch = it['v'].ch
            if tags in (('sup',), ('sub',)) and ch.isalnum():
                c[tags[0]] += 1
                if ch.isdigit():
                    c['script_digit'] += 1
            elif not tags and ch in '()':
                c['paren'] += 1
            elif not tags and ch in '[]':
                c['bracket'] += 1
            elif 'bigop' in tags:
                c['bigop'] += 1
            if not tags and ch in REL:
                c['rel'] += 1
            if not tags and ch in BIN:
                c['bin'] += 1
        elif tags == ('norm',):
            c['norm'] += 1
        for t in tags:
            if t.startswith('frac'):
                cid, part = t.split(':')
                fr.setdefault(cid, set()).add(part)
                break
        for t in tags:
            if t.startswith('lim'):
                cid, part = t.split(':')
                d = lim.setdefault(cid, {'parts': set(), 'op': False})
                d['parts'].add(part)
                d['op'] = d['op'] or (part == 'base' and 'bigop' in tags)
                break
    c['frac'] = sum(1 for p in fr.values() if {'bar', 'num', 'den'} <= p)
    for d in lim.values():
        if 'base' in d['parts'] and d['parts'] & {'sub', 'sup'}:
            c['lim_bigop' if d['op'] else 'lim_op'] += 1
    return +c


def typeset(latex, lib, display=True, hand=None, color=(0, 0, 0), seed=0):
    """-> (box, unknown commands, missing glyphs) with the given library and printed (wobble-free) habits"""
    E.set_library(lib, calibrated=False)
    E.set_hand({**(hand or {}), **NEUTRAL})
    E.reset_warnings()
    E.RNG = np.random.default_rng(seed)
    box = E.math_box(latex, E.St(1.0, display, False, 0, color))
    return box, dict(E.WARN['unknown_cmd']), dict(E.WARN['missing'])


def sheet_constructs(occ, flib):
    """constructs as the sheet itself typesets them (inline formulas in text style)"""
    total = Counter()
    for latex, disp, _ in occ:
        box, _, _ = typeset(latex, flib, display=disp)
        total.update(constructs(box))
    return total


def formula_candidates(occ, flib, hand):
    out, seen = [], set()
    for latex, disp, bi in occ:
        key = ' '.join(latex.split())
        if key in seen:
            continue
        seen.add(key)
        if any(t in key for t in REJECT_TEX):
            continue
        box, unknown, missing = typeset(key, flib, hand=hand)
        n = sum(1 for it in box.items if it['k'] == 'g')
        if unknown or missing or n < 3 or box.w > FORMULA_MAX_W or box.h > FORMULA_MAX_H or box.d > FORMULA_MAX_D:
            continue
        out.append({'latex': key, 'block': bi, 'display': disp, 'glyphs': n, 'width': round(box.w, 1),
                    'counts': constructs(box),
                    'chars': ''.join(sorted(it['v'].ch for it in box.items if it['k'] == 'g'))})
    return out


def pick_formulas(cands, needed, nmax):
    """greedy: the formulas that measure the needed constructs, short ones preferred"""
    rem = {k: t for k, _, _, t in CONSTRUCTS if k in needed}
    chosen = []
    pool = list(cands)
    while len(chosen) < nmax and pool and any(v > 0 for v in rem.values()):
        def score(c):
            g = sum(CWEIGHT.get(k, 1.0) * min(rem[k], c['counts'].get(k, 0)) for k in rem)
            return g / (1 + 0.025 * c['glyphs']) + (0.05 if c['display'] and g else 0.0)
        best = max(pool, key=score)
        if score(best) <= 0:
            break
        chosen.append(best)
        pool = [c for c in pool if c['chars'] != best['chars']]     # no reordered copy of the same formula
        for k in rem:
            rem[k] = max(0, rem[k] - best['counts'].get(k, 0))
    return chosen, rem


def prompt_png(latex, flib, xh_px=36):
    """the formula typeset with printed glyphs, gray, for the template (PNG bytes, mm per pixel)"""
    box, _, _ = typeset(latex, flib, color=(95, 95, 95))
    pad = 0.3
    W = int((box.w + 2 * pad) * xh_px) + 2
    H = int((box.h + box.d + 2 * pad) * xh_px) + 2
    cv = E.Canvas(W, H, xh_px)
    cv.draw_box(box, pad * xh_px, (pad + box.h) * xh_px)
    buf = io.BytesIO()
    Image.fromarray(cv.compose()).save(buf, 'PNG')
    return buf.getvalue(), PROMPT_XH_MM / xh_px


# --------------------------------------------------------------------------- dry run
def find_lines(content_path, needle):
    out = []
    for k, ln in enumerate(open(content_path, encoding='utf-8'), 1):
        if re.search(re.escape(needle) + r'(?![A-Za-z])', ln):
            out.append(k)
    return out


def dry_run(blocks, cfg, geo, lib, calibrated, preview_dir=None):
    """fit the sheet like render_sheet.py does and collect what would go wrong"""
    RS.apply_habits(cfg, lib, '\n'.join(block_text(b) or '' for b in blocks), calibrated)
    msgs = []
    E.reset_warnings()
    xh = RS.fit(blocks, geo, cfg, log=msgs.append)
    E.reset_warnings()
    cols, used = RS.layout(blocks, geo, xh, cfg['seed'])
    target = geo.nslots(int(cfg['pages']))
    res = {'xh_mm': round(xh, 3), 'columns': len(cols), 'columns_target': target, 'last_column_fill': round(used, 3),
           'fits': len(cols) <= target and not any('does not fit' in m for m in msgs),
           'squeezed_displays': E.WARN['unknown_cmd'].get('[display squeezed to fit column]', 0),
           'synthetic': ''.join(sorted(E.WARN['synth_used'])), 'no_glyph': ''.join(sorted(E.WARN['missing']))}
    colw = geo.cols(xh)[0] - 0.3
    wide = []
    for b in blocks:
        t = block_text(b)
        if not t or b[0] in ('section', 'subsec', 'bhead'):
            continue
        for k, c, bold, _ in E.parse_inline(t):
            if k != 'math':
                continue
            st = E.St(1.0, False, bold, 0, (0, 0, 0))
            if any(bx.w > colw - 1.5 for bx, _ in E.hchunks(E.math_atoms(c, st), st)):
                wide.append(c)
    res['wide_inline'] = wide
    if preview_dir:
        res['preview'] = RS.render(cols, geo, cfg, xh, 100, preview_dir, prefix='preview')
    return res


# --------------------------------------------------------------------------- main
def slug(s):
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return s[:28].strip('-') or 'sheet'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--content', required=True, help='the sheet as markup (tex_to_markup.py / pdf_to_markup.py)')
    ap.add_argument('--config', help='config.json of the sheet (paper, columns, header)')
    ap.add_argument('--library', help="the writer's glyph library (folder or zip), if they already have one")
    ap.add_argument('--out', default='hwcs/template')
    ap.add_argument('--effort', choices=sorted(EFFORT), default='standard',
                    help='copies per character: quick 1-3, standard 2-4, thorough 3-5')
    ap.add_argument('--extra', default='', help='characters to add although the sheet does not use them (yet)')
    ap.add_argument('--sentences', type=int, help='sentences to copy (default: 10, or 0 when style.json '
                                                  'already has the text habits)')
    ap.add_argument('--mixed', type=int, help='lines that mix Chinese and English to copy (default: 6 when the sheet '
                    'mixes them a lot and style.json does not have the room between them yet)')
    ap.add_argument('--formulas', type=int, help='maximum formulas to copy (default 8)')
    ap.add_argument('--natural-only', action='store_true',
                    help='no boxes, only the sentences and formulas (e.g. the glyphs come from a handwriting font)')
    ap.add_argument('--figures', action='append', default=[])
    ap.add_argument('--preview', action='store_true', help='also write OUT/preview*.png (dry-run layout)')
    ap.add_argument('--sdt', action='store_true', help='simplified Chinese beyond the most frequent characters is '
                    'written by SDT afterwards (han_fill.py): ask only for those and for what SDT does not know')
    ap.add_argument('--title', help='title printed on the template pages')
    ap.add_argument('--paper', help="paper the template is printed on, A4 or Letter (default: from the sheet's paper)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cfg = RS.load_cfg(a.config)
    paper = MT.set_paper(a.paper or cfg.get('paper'))
    geo = RS.Geometry(cfg)
    E.set_style(cfg)
    content_dir = os.path.dirname(os.path.abspath(a.content))
    E.FIG_DIRS[:] = list(a.figures) + [content_dir, os.path.join(content_dir, 'figures')]
    blocks = E.load_blocks(a.content)
    libdir = load_library(a.library)
    returning = libdir is not None
    real, ev, params = library_state(libdir)
    fix = []                                        # FIX BEFORE WRITING
    notes = []

    # 1. inventory and boxes
    freq, unknown = inventory(blocks, cfg, geo)
    for cmd, n in sorted(unknown.items()):
        fix.append(f'unknown LaTeX command {cmd} ({n}x; content lines {find_lines(a.content, cmd)[:8]}): '
                   f'rewrite it in supported LaTeX (references/markup.md) or add it to the engine')
    by_sdt = left_to_sdt(freq, real, libdir, a.effort, a.sdt)
    want, need, seq, anchors = allocate({ch: n for ch, n in freq.items() if ch not in by_sdt}, real, a.effort,
                                        returning, a.extra)
    if a.natural_only:
        need, seq, anchors = {}, [], []

    # 2. natural writing: sentences
    text_known = ev.get('word_space', {}).get('lines', 0) >= 3 and 'letter_space' in ev
    flib = font_library(sorted(set(freq) | set(CS.BASE_SET) | set(a.extra) | set(''.join(MT.SENTENCES))))
    occ = math_occurrences(blocks)
    in_sheet = sheet_constructs(occ, flib)
    measured = {k for k, _, keys, _ in CONSTRUCTS if all(x in ev for x in keys)}
    relevant = {k for k, _, _, _ in CONSTRUCTS if in_sheet.get(k, 0) >= 2}
    needed = relevant - measured
    cands = formula_candidates(occ, flib, params)
    nform = 8 if a.formulas is None else a.formulas
    formulas, rem = pick_formulas(cands, needed, nform)
    body = [block_text(b) for b in blocks if b[0] in ('para', 'bullet', 'num')]
    places = MX.places(body)
    mixed_known = ev.get('mixed_room', {}).get('places', 0) >= MX.NEED['cjk_latin']
    nmix = a.mixed if a.mixed is not None else MX.LINES if places >= MX.MIN_PLACES and not mixed_known else 0
    mixed = MX.pick(body, nmix)[0] if nmix else []
    if a.sentences is not None:
        nsent = a.sentences
    elif not text_known:
        nsent = 6 if mixed else 10                  # one page of lines in all
    else:
        nsent = 3 if formulas else 0                # a few lines give the formulas their size reference
    sentences, from_sheet = pick_sentences(text_candidates(blocks), nsent, freq) if nsent else ([], 0)
    if nsent and from_sheet < nsent:
        notes.append(f'{from_sheet or "no"} English sentences found on the sheet; {nsent - from_sheet} generic ones added')

    # 3. dry run (the writer's library when there is one, else printed glyphs)
    import hwcs_sketch as SK
    figs_missing = []
    for b in blocks:
        if b[0] == 'fig':
            gone = SK.missing_files(b)
            if gone:
                figs_missing.append(b[1])
                for g in gone:
                    fix.append(f'figure {g}' + (f' (drawn in {b[1]})' if g != b[1] else '') +
                               f' not found (looked in {", ".join(E.FIG_DIRS)}): add it or pass --figures DIR')
    run_blocks = [b for b in blocks if not (b[0] == 'fig' and b[1] in figs_missing)]
    dlib = E.Lib(libdir) if libdir else flib
    dr = dry_run(run_blocks, cfg, geo, dlib, calibrated=returning, preview_dir=a.out if a.preview else None)
    dr['glyphs'] = 'your library' if returning else 'printed glyphs (layout estimate)'
    if not dr['fits']:
        fix.append(f'the sheet does not fit {cfg["pages"]} page(s) x {geo.NCOL} columns even at the smallest '
                   f'x-height ({cfg["xh_range_mm"][0]} mm): shorten it, or add pages/columns in config.json')
    elif dr['xh_mm'] < 0.9:
        notes.append(f'tight: small letters only {dr["xh_mm"]:.2f} mm tall - fine pens only; consider cutting content')
    if dr['squeezed_displays']:
        fix.append(f'{dr["squeezed_displays"]} display formula(s) wider than a column (squeezed): split them with '
                   f'$$> continuation lines (references/markup.md)')
    for c in dr['wide_inline']:
        fix.append(f'inline formula wider than a column (squeezed): ${c}$ - make it a $$ display or split it')

    # 4. the template
    title = a.title or (cfg.get('header') or {}).get('text') or os.path.basename(content_dir) or 'Cheat sheet'
    fdicts = []
    for f in formulas:
        png, mmpx = prompt_png(f['latex'], flib)
        fdicts.append({'latex': f['latex'], 'png': png, 'mm_per_px': mmpx})
    sig = zlib.crc32(json.dumps([seq, sentences, [f['latex'] for f in formulas]] + ([paper] if paper != 'A4' else []) +
                                ([mixed] if mixed else []), ensure_ascii=False).encode('utf-8'))
    template_id = f'sheet-{slug(title)}-{sig & 0xFFFF:04x}'
    pdf = os.path.join(a.out, 'template.pdf')
    npages, lay = 0, None
    lines = [{'mixed': m, 'prompt': MX.join(MX.tokens(m), plain=True)} for m in mixed] + sentences
    if seq or lines or formulas:
        lay, npages = MT.build(seq, pdf, template_id, f'{title} - handwriting template', natural=True,
                               sentences=lines, formulas=fdicts, tid=True)
    minutes = (len(seq) * SECONDS['box'] + len(sentences) * SECONDS['sentence'] +
               len(mixed) * SECONDS['mixed'] + len(formulas) * SECONDS['formula']) / 60
    groups = Counter(CS.group(ch) for ch in freq)
    plan = {'content': os.path.abspath(a.content), 'config': os.path.abspath(a.config) if a.config else None,
            'library': os.path.abspath(libdir) if libdir else None, 'effort': a.effort,
            'template_id': template_id if npages else None, 'template': pdf if npages else None,
            'layout': lay, 'pages': npages, 'paper': paper, 'minutes': round(minutes, 1),
            'inventory': {'characters': ''.join(sorted(freq, key=CS.sort_key)), 'counts': dict(freq),
                          'groups': dict(groups)},
            'boxes': {'total': len(seq), 'copies': need, 'wanted': want, 'anchors': ''.join(anchors),
                      'have': {ch: real.get(ch, 0) for ch in want}},
            'by_sdt': ''.join(sorted(by_sdt, key=lambda ch: (-freq[ch], ch))),
            'mixed': mixed, 'mixed_places': places, 'sentences': sentences, 'sentences_from_sheet': from_sheet,
            'formulas': [{k: v for k, v in f.items()} for f in formulas],
            'constructs': {'in_sheet': dict(in_sheet), 'measured_before': sorted(measured),
                           'needed': sorted(needed), 'not_covered': sorted(k for k, v in rem.items() if v > 0)},
            'unknown_commands': unknown, 'dry_run': dr, 'fix_before_writing': fix, 'notes': notes}
    json.dump(plan, open(os.path.join(a.out, 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # 5. summary
    desc = {k: d for k, d, _, _ in CONSTRUCTS}
    print(f'sheet: {a.content}  ({cfg["pages"]} page(s) x {geo.NCOL} columns)')
    print(f'characters on the sheet: {len(freq)} different, {sum(freq.values())} in total  (' +
          ', '.join(f'{g} {n}' for g, n in groups.most_common()) + ')')
    if returning:
        new = [ch for ch in sorted(freq, key=CS.sort_key) if real.get(ch, 0) == 0]
        print(f'library {libdir}: {len(real)} characters in your handwriting; new for this sheet: '
              f'{"".join(new) if new else "none"}')
        print('habits (style.json): text ' + ('measured' if text_known else 'NOT measured yet') + '; math ' +
              (', '.join(desc[k] for k in sorted(measured & relevant)) or 'nothing') + ' measured')
    if by_sdt:
        print(f'left to SDT (han_fill.py), not on the template: {len(by_sdt)} Chinese characters')
    if npages:
        print(f'TEMPLATE: {pdf}  ({npages} {paper} page{"s" if npages > 1 else ""}, about {max(1, round(minutes))} '
              f'min of writing)')
        cells_pages = math.ceil(len(seq) / (MT.NCOL * MT.NROW)) if seq else 0
        if seq:
            span = f'{min(need.values())}-{max(need.values())}' if need else '0'
            print(f'  boxes: {len(seq)} on {cells_pages} page(s) - {len(need)} characters, {span} copies each'
                  + (f', + anchor letters {"".join(anchors)} (size reference)' if anchors else ''))
        if mixed:
            print(f'  Chinese with English: {len(mixed)} lines from the sheet (the two meet {places} times on it)')
        if sentences:
            print(f'  sentences: {len(sentences)} ({from_sheet} from the sheet)')
        if formulas:
            cov = Counter()
            for f in formulas:
                cov.update({k: v for k, v in f['counts'].items() if k in needed})
            print(f'  formulas: {len(formulas)} - ' + ', '.join(f'{desc[k]} {cov[k]}' for k, _, _, _ in CONSTRUCTS
                                                                 if cov.get(k)))
        print(f'  layout: {lay}  (pass it to extract_template.py --layout)')
    else:
        print('NOTHING TO WRITE: the library has every character of this sheet and the habits it needs - render now')
    left = sorted(needed - {k for f in formulas for k in f['counts']})
    if left:
        print('  not measurable from this sheet (defaults are used): ' + ', '.join(desc[k] for k in left))
    print(f'dry run ({dr["glyphs"]}): x-height {dr["xh_mm"]:.2f} mm, {dr["columns"]}/{dr["columns_target"]} columns, '
          f'last column {dr["last_column_fill"]:.0%} full' + (f'; preview: {", ".join(dr["preview"])}'
                                                                 if dr.get('preview') else ''))
    for n in notes:
        print('note:', n)
    if fix:
        print('FIX BEFORE WRITING (then run this again):')
        for f in fix:
            print('  -', f)
    print('plan:', os.path.join(a.out, 'plan.json'))


if __name__ == '__main__':
    main()
