"""hwcs_engine - handwritten cheat-sheet typesetting engine.

Composites real handwriting glyphs (a glyph *library*: index.json + PNGs) into paragraphs,
LaTeX-style math, headings, bullets and figures, then paginates into columns.

Layout units: 1 unit = the handwriting's x-height.  Inside boxes y points UP and the baseline is y=0.
All tuning lessons from earlier runs are built in (optical spacing, padded rotations, parallel norm bars,
minimum parenthesis height, minimum minus width, script sizes) - see references/pitfalls.md.
"""
import functools, hashlib, json, math, os, re, sys, zlib
import numpy as np
import cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RNG = np.random.default_rng(1)
TRUNC = 2.0      # every rn() draw is clipped at this many standard deviations (docs/how-it-works.md, "Realism")


def rn(sd=1.0, mu=0.0):
    """a normal draw clipped at TRUNC standard deviations.  Clipping, not drawing again: every call takes exactly one
    draw, so the keyed random sequences stay aligned.  A gap or a jump far outside the writer's range is what gives
    generated handwriting away."""
    v = float(RNG.normal(mu, sd))
    t = TRUNC * abs(sd)
    return min(mu + t, max(mu - t, v))


# warnings collected during layout (read by render_sheet / qa)
WARN = {'missing': {}, 'unknown_cmd': {}, 'synth_used': {}, 'sketch': {}}   # sketch: errors in a hand-drawn figure


def warn(kind, key):
    WARN[kind][key] = WARN[kind].get(key, 0) + 1


def reset_warnings():
    for k in WARN:
        WARN[k].clear()


# --------------------------------------------------------------------------- style
def hex2rgb(h):
    if isinstance(h, (list, tuple)):
        return tuple(int(c) for c in h[:3])
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


DEFAULT_STYLE = {
    'colors': {'body': '#000000', 'section': '#000000', 'subsection': '#000000', 'bhead': '#000000',
               'rule': '#000000', 'header': '#000000', 'highlight': '#ffe45c'},
    'palette': {},              # extra named colors usable as [[name|text]]
    'sizes': {'section': 1.32, 'subsection': 1.1, 'bhead': 1.0, 'body': 1.0},
    'leading': 2.78,            # baseline-to-baseline distance in x-heights
    'bold': 'highlight',        # **bold** in text: 'highlight' (a highlighter stroke behind the words, written
                                # normally), 'heavy' (strokes thickened), 'plain'.  Headings stay heavy.
    'pen': 'even',              # 'even': every glyph is drawn with the writer's one pen width, whatever its size
                                # (scripts, headings, resized variants); 'scaled': strokes scale with the glyph
    'pen_mm': None,             # a pen of this width in mm at any handwriting size (else the writer's pen, as
                                # wide relative to the letters as they wrote it): small writing in a normal pen
    # Chinese / Japanese in a line has its own layout: none of the habits measured on Latin letters (spacing, width,
    # slant, wobble) apply to it.  size: relative to the library's glyphs.  Room (x-heights at size 1, ink to ink):
    # gap between two characters, punct more after full-width punctuation.
    # grid (0-1): how far a narrow character is given the room of a normal one.  even (0-1): how far each character is
    # brought to the size and height it has in print, at the writer's own scale.  jit_*: what still differs from
    # character to character (size, height in x-heights, degrees, room)
    'cjk': {'size': 1.0, 'gap': 0.16, 'punct': 0.55, 'grid': 0.5, 'even': 0.85,
            'jit_size': 0.03, 'jit_y': 0.03, 'jit_rot': 0.8, 'jit_space': 0.03},
    # where Chinese meets English and formulas.  Room between a character and English (cjk_latin) or a formula
    # (cjk_math).  The rest are upper limits for English and inline formulas on a sheet written mainly in Chinese
    # (limit: 'auto'; true = always, false = never): the writer's habits come from lines of English alone, and
    # beside evenly set characters their full word space and wobble tear phrases and formulas apart
    # number: the room after a heading's number there
    'mixed': {'cjk_latin': 0.48, 'cjk_math': 0.52, 'number': 1.0, 'limit': 'auto',
              'word_space': 0.5, 'word_size': 0.03, 'word_dy': 0.03, 'word_shear': 0.015,
              'jit_size': 0.03, 'jit_y': 0.03, 'rel_space': 0.45, 'bin_space': 0.3},
}
STYLE = json.loads(json.dumps(DEFAULT_STYLE))


def set_style(cfg):
    global STYLE
    STYLE = json.loads(json.dumps(DEFAULT_STYLE))
    for k in ('colors', 'palette', 'sizes', 'cjk', 'mixed'):
        STYLE[k].update((cfg or {}).get(k, {}))
    if cfg and 'leading' in cfg:
        STYLE['leading'] = float(cfg['leading'])
    for k, ok in (('bold', ('highlight', 'heavy', 'plain')), ('pen', ('even', 'scaled'))):
        if cfg and cfg.get(k) in ok:
            STYLE[k] = cfg[k]
    try:
        pm = float((cfg or {}).get('pen_mm') or 0)
    except (TypeError, ValueError):
        pm = 0.0
    STYLE['pen_mm'] = pm if pm > 0 else None
    set_pen_scale(None)


def set_pen_scale(xh_mm):
    """before drawing pages at this x-height (mm): with "pen_mm", every stroke (glyphs and drawn lines) is drawn
    pen_mm wide on paper - PEN_F times the writer's own pen, which is LIB.pen x-heights wide.  None: the writer's
    pen (drawing at the writer's scale: templates, calibration, previews)"""
    global PEN_F
    pm = STYLE.get('pen_mm')
    p = getattr(LIB, 'pen', None) if LIB is not None else None
    PEN_F = (pm / xh_mm) / p if (pm and xh_mm and p) else 1.0
    return PEN_F


# Handwriting HABITS (spacing, rhythm, math layout) in x-height units.  The defaults below are the
# hand-tuned values; calibrate.py measures the writer's own values from natural sentences/formulas and
# stores them in <library>/style.json, which Lib() loads and set_library() applies.
DEFAULT_HAND = {
    # text
    'letter_space': 0.09,      # extra advance after every letter
    'word_space': 0.58,        # space between words
    'word_space_jitter': 0.07,
    'width_scale': 1.0,        # horizontal scale of every glyph
    'slant': 0.0,              # extra shear (tan of the angle) on every glyph, + leans right
    'jit_size': 0.045, 'jit_width': 0.05, 'jit_y': 0.05,
    'jit_rot': 1.0, 'jit_shear': 0.02,   # per-letter rotation (degrees) and slant; small on purpose
    'jit_space': 0.03,         # per-letter randomness
    'word_dy': 0.05, 'word_shear': 0.035, 'word_size': 0.025,   # per-word randomness
    'line_tilt': 0.004,        # per-line random slope
    # the writer's range of gaps (ink to ink, x-heights) around the engine's median gap: the gaps between letters of
    # a word and between words are clipped to it.  Measured by calibrate.py; 0 = not measured, use +-2 sigma
    'letter_gap_lo': 0.0, 'letter_gap_hi': 0.0, 'word_gap_lo': 0.0, 'word_gap_hi': 0.0,
    'drift_share': 0.5,        # share of the word-level vertical wobble (word_dy^2) that is a smooth baseline drift
    'drift_len': 12.0,         # x-heights over which the drift forgets where it was (correlation length)
    'line_slide': 0.14,        # spread (x-heights) of a drawn line's slide up and down along its length (same memory)
    # math: the glyphs of a formula have their own size, width, slant, room and wobble.  None = not measured: as in
    # the writer's text
    'math_size': 1.0,          # formulas relative to the text around them
    'math_width_scale': None, 'math_slant': None, 'math_letter_space': None,
    'math_jit_size': None, 'math_jit_width': None, 'math_jit_y': None, 'math_jit_rot': None, 'math_jit_shear': None,
    'math_jit_space': None,
    'axis': 0.55,              # height of fraction bars / centre of big operators and delimiters
    'script_scale': 0.74, 'script_scale2': 0.82,   # sub/superscript size (first level, deeper levels)
    'sub_factor': 1.0,         # subscripts relative to superscripts
    'script_digit': 0.84, 'script_star': 1.55,     # extra factor for digits / '*' in scripts
    'limit_scale': 0.74,       # size of limits written above/below sum, max, ...
    'sup_min': 0.62, 'sup_max': 1.0,               # superscript baseline raise (min, cap for short bases)
    'sub_drop': 0.38, 'sub_drop_op': 0.55,         # subscript baseline drop (after letters / operators)
    'supsub_up': 0.72, 'supsub_dn': 0.4,           # both scripts on one base
    'rel_space': 0.42, 'bin_space': 0.32, 'punct_space': 0.3, 'op_space': 0.22,
    'inline_rel_space': None, 'inline_bin_space': None,     # in a line of text; None = as in displays
    'paren_min': 1.9, 'paren_drop': 0.38,          # minimum ( ) height and how far it reaches below the baseline
    'bracket_min': 0.0, 'bracket_drop': 0.38,      # same for [ ] (0 = natural glyph height)
    'norm_top': 1.6, 'norm_bot': 0.36, 'norm_gap': 0.3,
    'frac_scale': 0.72, 'frac_scale2': 0.85, 'frac_gap': 0.16, 'frac_over': 0.25,
    'bigop_display': 2.1, 'bigop_inline': 1.55,
    'limits': 'auto',          # sum/prod limits: 'auto' = below/above in displays, 'below' = always, 'side' = never
    'op_limits': 'auto',       # same for max/min/argmax/lim
    'prime_scale': 0.95,
    'math_play': 0.05,         # relative noise on every use of a math layout value (raise, drop, size, gap); 0 = off
}
HAND = dict(DEFAULT_HAND)

# sane ranges of the habits: calibrate.py clamps what it measures to them, the math play stays inside them
HAND_RANGE = {'letter_space': (-0.05, 0.6), 'word_space': (0.25, 2.6), 'width_scale': (0.85, 1.15),
              'slant': (-0.25, 0.25), 'word_dy': (0.0, 0.2), 'word_size': (0.0, 0.12), 'jit_y': (0.01, 0.15),
              'jit_size': (0.01, 0.12), 'line_tilt': (0.0, 0.006),
              'letter_gap_lo': (-0.6, -0.04), 'letter_gap_hi': (0.04, 1.0),
              'word_gap_lo': (-1.5, -0.08), 'word_gap_hi': (0.08, 2.0), 'drift_share': (0.0, 0.9),
              'line_slide': (0.0, 0.2),
              'script_scale': (0.5, 1.05), 'sub_factor': (0.7, 1.5), 'script_digit': (0.6, 1.35),
              'limit_scale': (0.5, 1.05), 'sup_min': (0.15, 1.3), 'sup_max': (0.5, 1.7), 'supsub_up': (0.3, 1.5),
              'sub_drop': (0.0, 0.95), 'sub_drop_op': (0.1, 1.1), 'supsub_dn': (0.05, 1.0),
              'rel_space': (0.05, 1.6), 'bin_space': (0.0, 1.4), 'paren_min': (1.2, 3.2), 'paren_drop': (0.0, 1.2),
              'bracket_min': (0.0, 3.6), 'bracket_drop': (0.0, 1.3), 'norm_top': (1.0, 2.6), 'norm_bot': (0.0, 1.3),
              'norm_gap': (0.12, 0.9), 'frac_scale': (0.55, 1.05), 'frac_gap': (0.04, 0.7), 'frac_over': (0.0, 1.4),
              'axis': (0.35, 0.85), 'bigop_display': (1.3, 3.4)}
RANGE_OF = {'script_scale2': 'script_scale', 'frac_scale2': 'frac_scale',     # second levels share the first's range
            'inline_rel_space': 'rel_space', 'inline_bin_space': 'bin_space'}
for _k in ('width_scale', 'slant', 'letter_space', 'jit_size', 'jit_y'):
    HAND_RANGE['math_' + _k] = HAND_RANGE[_k]


def set_hand(params=None):
    """reset to the defaults, then apply params (unknown keys are ignored)"""
    HAND.clear()
    HAND.update(DEFAULT_HAND)
    for k, v in (params or {}).items():
        if k in DEFAULT_HAND:
            HAND[k] = hand_value(k, v)


def hand_value(k, v):
    return v if v is None or isinstance(DEFAULT_HAND[k], str) else float(v)


def override_hand(d):
    """habits set by hand (config, edits, editor): they win over what was measured and over limit_mixed()"""
    d = {k: hand_value(k, v) for k, v in (d or {}).items() if k in DEFAULT_HAND}
    for k in ('rel_space', 'bin_space'):                 # set for all formulas: also in a line
        if k in d:
            HAND['inline_' + k] = None
    HAND.update(d)


def mh(key):
    """a habit of formula glyphs: their own where it is set, else the text's"""
    v = HAND['math_' + key]
    return HAND[key] if v is None else v


def math_params(d):
    """config "math" -> habits: a key of the formulas as it is, or without its 'math_' (width_scale, slant, ...)"""
    out = {}
    for k, v in (d or {}).items():
        k = 'math_' + k if 'math_' + k in DEFAULT_HAND else k
        if k in DEFAULT_HAND:
            out[k] = v
    return out


def mainly_chinese(text):
    """more Han characters than Latin words, formulas aside"""
    text = re.sub(r'(?m)^\s*\$\$.*$', ' ', text)
    text = re.sub(r'\$[^$\n]*\$', ' ', text)
    return sum(map(is_han, text)) > len(re.findall(r'[A-Za-z]+', text))


def measured_layout(layout, cfg=None):
    """the writer's own room and sizes between Chinese and English (style.json "cjk" and "mixed", measured on lines
    that mix them) in place of the defaults; what config.json sets stays"""
    for s in ('cjk', 'mixed'):
        new = {k: v for k, v in (layout or {}).get(s, {}).items() if k not in (cfg or {}).get(s, {})}
        STYLE[s].update(new)
        if s == 'mixed':
            STYLE[s]['own'] = sorted(new)


def limit_mixed():
    """English and formulas on a Chinese sheet: STYLE['mixed'] as upper limits of the writer's habits, or as their
    habits there where they were measured (measured_layout)"""
    M, H = STYLE['mixed'], HAND
    M['on'] = True
    own = M.get('own', ())
    for k in ('word_size', 'word_dy', 'word_shear', 'jit_size', 'jit_y'):
        H[k] = M[k] if k in own else min(H[k], M[k])
        if H.get('math_' + k) is not None:
            H['math_' + k] = min(H['math_' + k], M[k])
    if H['word_space'] > M['word_space'] or 'word_space' in own:
        r = M['word_space'] / max(H['word_space'], 0.05)            # the range of the gaps shrinks with the gap
        for k in ('word_space', 'word_gap_lo', 'word_gap_hi', 'word_space_jitter'):
            H[k] *= r
    for k in ('rel_space', 'bin_space'):
        v = H['inline_' + k]
        H['inline_' + k] = min(H[k] if v is None else v, M[k])


def C(role):
    return hex2rgb(STYLE['colors'].get(role, '#000000'))


def color_by_name(name):
    if name.startswith('#'):
        return hex2rgb(name)
    if name in STYLE['palette']:
        return hex2rgb(STYLE['palette'][name])
    if name in STYLE['colors']:
        return hex2rgb(STYLE['colors'][name])
    named = {'black': '#000000', 'red': '#d01c1c', 'blue': '#1f4fd1', 'green': '#1d8a3a', 'purple': '#493878',
             'orange': '#e06c00', 'gray': '#555555', 'grey': '#555555', 'brown': '#7a4a1c', 'magenta': '#b0208f',
             'teal': '#11807a', 'violet': '#6a2fb0', 'darkblue': '#13286b', 'darkred': '#8b0000'}
    return hex2rgb(named.get(name.lower(), '#000000'))


# --------------------------------------------------------------------------- glyph library
CHAR_MAP = {'’': "'", '‘': "'", '“': '"', '”': '"', '−': '-', '–': '-', '—': '-', 'ϵ': 'ε', '∆': 'Δ',
            '∗': '*', '⋆': '*', '∣': '|', 'ʹ': '′', '∑': 'Σ', '\u00a0': ' '}
# fallbacks used when the exact glyph is missing (first hit wins); then synthetic; then a warning
ALIASES = {'∏': ['Π'], 'Π': ['∏'], 'Δ': ['∆'], 'Σ': ['∑'], 'ℝ': ['R'], 'ℕ': ['N'], 'ℤ': ['Z'], 'ℚ': ['Q'],
           'ℂ': ['C'], '𝔼': ['E'], 'ℙ': ['P'], '𝟙': ['1'], '≃': ['≈'], '≅': ['≈'], '⇔': ['⟺'],
           'ϕ': ['φ'], 'ϑ': ['θ'], 'ϱ': ['ρ'], 'ς': ['σ'], '⟨': ['<'], '⟩': ['>'], '•': ['·'],
           '⋅': ['·'], '∼': ['~'], '~': ['∼'], '″': ['"'], 'ε': ['ϵ'], '⊇': ['⊃'], '≽': ['≻'], '≼': ['≺'],
           '，': [','], '：': [':'], '；': [';'], '！': ['!'], '？': ['?'], '（': ['('], '）': [')'], '．': ['.']}


class Var:
    pass


NO_OPTICAL = set(".,;:'′*^\"|()[]{}")


def load_alpha_png(path):
    im = Image.open(path)
    a = np.asarray(im)
    if a.ndim == 3:            # RGBA/RGB -> use darkness (or alpha channel when present)
        if a.shape[2] == 4 and a[..., 3].min() < 250:
            a = a[..., 3]
        else:
            a = 255 - np.asarray(im.convert('L'))
    a = a.astype(np.float32)
    mx = 65535.0 if a.max() > 255 else 255.0
    return a / mx


def save_alpha_png(path, A):
    Image.fromarray(np.clip(A * 255 + 0.5, 0, 255).astype(np.uint8), 'L').save(path, optimize=True)


def optical_extent(A, base, ppu, ch):
    """left/right extents (units) used for spacing: based on all ink ABOVE the baseline
    (descenders ignored), with partial credit for side bearings.  Using only an x-height band
    made 'P(' read as 'R(' - see pitfalls."""
    w = A.shape[1] / ppu
    if ch in NO_OPTICAL:
        return 0.0, w
    r1 = int(min(A.shape[0], base - 0.05 * ppu))
    band = A[:r1] if r1 > 0 else A
    cols = np.where(band.max(0) > 0.25)[0] if band.size else np.array([])
    if len(cols) == 0:
        return 0.0, w
    cl, cr = cols.min() / ppu, (cols.max() + 1) / ppu
    return 0.45 * cl, cr + 0.55 * (w - cr)


def ink_extent(A, base, ppu):
    """left/right edge (units) of the ink above the baseline (all ink when there is none, e.g. a comma): where the
    gaps between letters and words are measured"""
    r1 = int(min(A.shape[0], base - 0.05 * ppu))
    for band in ((A[:r1] if r1 > 0 else A), A):
        cols = np.where(band.max(0) > 0.25)[0] if band.size else np.array([])
        if len(cols):
            return cols.min() / ppu, (cols.max() + 1) / ppu
    return 0.0, A.shape[1] / ppu


def make_var(ch, A, base, ppu, src='?', gid=''):
    v = Var()
    v.ch, v.A, v.base, v.ppu, v.src, v.id = ch, A.astype(np.float32), float(base), float(ppu), src, gid
    v.w = A.shape[1] / v.ppu
    v.top = v.base / v.ppu
    v.dep = (A.shape[0] - v.base) / v.ppu
    v.cl, v.cr = optical_extent(v.A, v.base, v.ppu, ch)
    v.il, v.ir = ink_extent(v.A, v.base, v.ppu)
    v.ppu_src = v.ppu              # px per x-height as the writer wrote it (before alignment rescaled it)
    v.cache = {}
    return v


STAND_IN_RANK = {'G': 1, 'Y': 0}      # of a Han character's glyphs only the best rank present is drawn (own: 2)


class Lib:
    """Glyph library.  index.json: {"glyphs": [{id, ch, file, base, ppu, src, w, mw, on}]}
    base = baseline row (px from top of PNG), ppu = pixels per x-height unit,
    w = selection weight, mw = weight in math mode (defaults to w), on = enabled."""

    def __init__(self, libdir=None, auto_synth=True, skip_src=()):
        self.by, self.w, self.mw, self.last = {}, {}, {}, {}
        self.auto_synth = auto_synth
        self.dir = libdir
        self.meta = {}
        self.hand = {}                # calibrated habits (style.json), applied by set_library()
        self.layout = {}              # measured on lines that mix Chinese and English: see measured_layout()
        if libdir:
            sp = os.path.join(libdir, 'style.json')
            if os.path.exists(sp):
                try:
                    st = json.load(open(sp, encoding='utf-8'))
                    self.hand = st.get('params', {})
                    self.layout = {k: st[k] for k in ('cjk', 'mixed') if st.get(k)}
                except (ValueError, OSError):
                    self.hand = {}
            idx = json.load(open(os.path.join(libdir, 'index.json'), encoding='utf-8'))
            self.meta = {k: v for k, v in idx.items() if k != 'glyphs'}
            for e in idx['glyphs']:
                if not e.get('on', True) or e.get('src') in skip_src:
                    continue
                A = load_alpha_png(os.path.join(libdir, e['file']))
                v = make_var(e['ch'], A, e['base'], e['ppu'], e.get('src', '?'), e.get('id', ''))
                v.ppu_src = float(e.get('ppu0', e['ppu']))
                self._add(v, e.get('w', 1.0), e.get('mw'))
        self._finalize()

    def _add(self, v, w, mw=None):
        self.by.setdefault(v.ch, []).append(v)
        self.w.setdefault(v.ch, []).append(float(w))
        self.mw.setdefault(v.ch, []).append(float(w if mw is None else mw))

    def _finalize(self):
        self.pw, self.pmw = {}, {}
        for ch, vs in self.by.items():
            use = None
            if is_han(ch) and len(vs) > 1:         # the writer's own copy, else a model's (han_fill.py), else a font's
                rank = [STAND_IN_RANK.get(v.src, 2) for v in vs]
                use = np.array([r == max(rank) for r in rank], float)
            for src, dst in ((self.w, self.pw), (self.mw, self.pmw)):
                a = np.array(src[ch], float)
                if use is not None:
                    a = use * np.where(a.dot(use) > 0, a, 1.0)
                if a.sum() <= 0:
                    a[:] = 1.0
                dst[ch] = a / a.sum()

    def has(self, ch):
        return ch in self.by

    def resolve(self, ch):
        if ch in self.by:
            return ch
        for alt in ALIASES.get(ch, ()):
            if alt in self.by:
                return alt
        if self.auto_synth:
            import hwcs_synth
            vs = hwcs_synth.glyph_variants(ch)
            if vs:
                for k, (A, base, ppu) in enumerate(vs):
                    self._add(make_var(ch, A, base, ppu, 'Y', f'synth-{ch}-{k}'), 1.0)
                self._finalize()
                warn('synth_used', ch)
                return ch
        return None

    def pick(self, ch, mathmode=False):
        if len(ch) != 1:              # e.g. "\\lvertAx" from a macro glued to its argument: a command, not a glyph
            warn('unknown_cmd', ch if ch.startswith('\\') else '"%s"' % ch)
            return None
        key = self.resolve(ch)
        if key is None:
            warn('missing', ch)
            return None
        if key in WARN['synth_used']:
            warn('synth_used', key)
        vs = self.by[key]
        w = (self.pmw if mathmode else self.pw)[key].copy()
        if len(vs) > 1 and key in self.last:
            w[self.last[key]] *= 0.25
            w /= w.sum()
        c = np.cumsum(w)              # = RNG.choice(len(vs), p=w) (numpy's own steps, same draw), without its checks
        c /= c[-1]
        i = int(c.searchsorted(RNG.random(), side='right'))
        if FORCE:                     # 'variant' edits: the draw above still happens, so nothing else shifts
            gid = FORCE.get((CUR_BID, ch), FORCE.get((CUR_BID, key), FORCE.get((None, ch), FORCE.get((None, key)))))
            if gid is not None:
                i = next((j for j, v in enumerate(vs) if v.id == gid), i)
        self.last[key] = i
        return vs[i]


LIB = None
CUR_XH = 1.0          # px per x-height of the canvas being drawn (set by Canvas.glyph)
PEN_F = 1.0           # every stroke this many times the writer's pen: "pen_mm" at the x-height drawn (set_pen_scale)
PEN_DEFAULT = 0.085   # pen width in x-heights when the library gives no measure (empty library)


def pen_width(lib):
    """the writer's pen: median stroke width of the library's handwritten variants, in x-heights.  Twice the 90th
    percentile of the distance to the edge inside the ink is the width across a stroke (round dots and joins add
    little at that percentile).  Lines the engine draws itself (fraction bars, the root sign, rules) use it, so they
    look like the same pen as the letters."""
    vs = [v for ch, vv in lib.by.items() if latin_alnum(ch) for v in vv if v.src not in ('Y', 'G')]
    if not vs:
        vs = [v for vv in lib.by.values() for v in vv]
    vs = vs[::max(1, len(vs) // 400)]
    ws = []
    for v in vs:
        m = (v.A > 0.5).astype(np.uint8)
        if m.sum() < 12:
            continue
        dt = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)
        ws.append(2.0 * float(np.percentile(dt[dt > 0], 90)) / v.ppu_src)
    if len(ws) < 3:
        return PEN_DEFAULT
    return float(np.clip(np.median(ws), 0.04, 0.22))


def pen(size=1.0):
    """stroke width for a line drawn by the engine at this size (x-heights): the writer's pen, the same at every size
    (STYLE pen 'even'), or scaled with the size ('scaled')"""
    p = getattr(LIB, 'pen', None)
    return (p if p else PEN_DEFAULT) * (1.0 if STYLE.get('pen') == 'even' else size)


BOLD_PEN = 2.0        # heavy bold (headings): this many pen widths
PEN_KEEP = 0.3        # 'even' pen keeps this share (log scale) of a variant's own pen deviation (pressure, a new pen)


def var_pen(v):
    """this variant's stroke width in its own pixels (as pen_width measures it)"""
    if 'pw' not in v.cache:
        m = (v.A > 0.5).astype(np.uint8)
        pw = None
        if m.sum() >= 12:
            dt = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)
            pw = 2.0 * float(np.percentile(dt[dt > 0], 90))
        v.cache['pw'] = pw
    return v.cache['pw']


def gap_stats(lib):
    """(median, robust standard deviation) of the room 0.55 * (right bearing + left bearing) that two neighbouring
    letters of the library leave between their inks at size 1 (see glyph_box: 55% of the side bearings is kept).
    A variant cut with a wide margin sits far out in this distribution: that is the long gap readers notice."""
    R, L = [], []
    for ch, vs in lib.by.items():
        if not latin_alnum(ch):
            continue
        for v, w in zip(vs, lib.w[ch]):
            if w > 0:
                R.append(v.w - v.ir)
                L.append(v.il)
    if len(R) < 4:
        return None
    k = max(1, len(R) // 300)
    R, L = np.array(R[::k]), np.array(L[::k])
    S = 0.55 * (R[:, None] + L[None, :]).ravel()
    m = float(np.median(S))
    return m, 1.4826 * float(np.median(np.abs(S - m)))


def set_library(lib, calibrated=True):
    """make lib the active library and apply its calibrated habits (style.json) unless calibrated=False"""
    global LIB
    LIB = lib
    lib.gapstat = gap_stats(lib)
    lib.pen = pen_width(lib)
    lib.cjk = cjk_frame(lib)
    set_hand(getattr(lib, 'hand', {}) if calibrated else {})


@functools.lru_cache(None)
def _print_font():
    import pymupdf
    return pymupdf.Font('china-s')


@functools.lru_cache(8192)
def printed(ch, size=200):
    """(alpha, left, bottom) of a Chinese / Japanese character in PyMuPDF's own font, the offsets in ems (bottom: up,
    from the baseline); None when the font lacks it"""
    import pymupdf
    f = _print_font()
    if not f.has_glyph(ord(ch)):
        return None
    doc = pymupdf.open()
    pg = doc.new_page(width=2 * size, height=2 * size)
    tw = pymupdf.TextWriter(pg.rect)
    tw.append((size / 2, 1.5 * size), ch, font=f, fontsize=size)
    tw.write_text(pg)
    pm = pg.get_pixmap(colorspace=pymupdf.csGRAY)
    a = 1 - np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.stride)[:, :pm.w].astype(np.float32) / 255
    ys, xs = np.where(a > 0.4)
    if len(ys) == 0:
        return None
    box = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return box, (xs.min() - size / 2) / size, (1.5 * size - ys.max() - 1) / size


def printed_box(ch, size=200):
    """(width, height, bottom) of the printed character's ink in ems"""
    r = printed(ch, size)
    return None if r is None else (r[0].shape[1] / size, r[0].shape[0] / size, r[2])


def cjk_ink(v):
    """(left, right, bottom, top) of all the ink of a variant, in x-heights"""
    if 'ink' not in v.cache:
        m = v.A > 0.25
        xs, ys = np.where(m.any(0))[0], np.where(m.any(1))[0]
        v.cache['ink'] = ((xs[0] / v.ppu, (xs[-1] + 1) / v.ppu, (v.base - ys[-1] - 1) / v.ppu, (v.base - ys[0]) / v.ppu)
                          if len(xs) else (0.0, v.w, -v.dep, v.top))
    return v.cache['ink']


def cjk_scale(v):
    """(x-heights per em, height of the ink's centre above where print has it at that scale) of one variant against
    the printed character, or None.  A character nearly without height or width (\u4e00) is measured by its length"""
    r = printed_box(v.ch)
    if r is None:
        return None
    l, rt, b, t = cjk_ink(v)
    w, h = max(rt - l, 1e-3), max(t - b, 1e-3)
    if min(w, h) / max(w, h) > 0.15 and min(r[:2]) / max(r[:2]) > 0.15:
        k = math.sqrt(w * h / (r[0] * r[1]))
    else:
        k = max(w, h) / max(r[:2])
    return k, (b + t) / 2, r[2] + r[1] / 2


def cjk_frame(lib):
    """(em, lift, width) of the writer's Chinese: x-heights per em, how much higher than in print it sits (x-heights),
    the ink width of a normal character.  From their own characters when the library has enough, else from all"""
    vs = [v for ch, vv in lib.by.items() if is_ideo(ch) for v in vv]
    own = [v for v in vs if v.src not in STAND_IN_RANK]
    vs = own if len(own) >= 8 else vs
    ms = [(m, v) for m, v in ((cjk_scale(v), v) for v in vs[::max(1, len(vs) // 300)]) if m]
    if not ms:
        return None
    em = float(np.median([m[0] for m, _ in ms]))
    lift = float(np.median([m[1] - em * m[2] for m, _ in ms]))
    return em, lift, float(np.median([(cjk_ink(v)[1] - cjk_ink(v)[0]) * em / m[0] for m, v in ms]))


def cjk_level(v):
    """(size factor, rise) that bring one variant to the writer's usual size and height for this character: somebody
    who wrote one large and the next one small, or high in its box, does not write a line that way"""
    fr, k = getattr(LIB, 'cjk', None), min(1.0, max(0.0, STYLE['cjk']['even']))
    m = cjk_scale(v) if fr and k else None
    if m is None:
        return 1.0, 0.0
    f = min(1.8, max(0.55, fr[0] / m[0])) ** k
    mid = fr[1] + fr[0] * m[2]
    return f, mid + (1 - k) * (m[1] - mid) - m[1] * f


def cjk_box(v, size, bold, color, jit=1.0):
    """one Chinese / Japanese character.  Its box ends with its ink (a narrow character's with part of the room a
    normal one takes); the room to the next one is the line's (cjk_gap)"""
    cj = STYLE['cjk']
    f, rise = cjk_level(v)
    s = size * f * (1 + rn(cj['jit_size'] * jit))
    rn(0.0)                                       # (as many draws as a Latin letter)
    l, r, b, t = cjk_ink(v)
    w = (r - l) * s
    fr = getattr(LIB, 'cjk', None)
    slot = w + min(1.0, max(0.0, cj['grid'])) * max(0.0, (fr[2] if fr else 0.0) * size - w)
    y = rise * size + rn(cj['jit_y'] * jit) * size
    it = dict(k='g', v=v, x=(slot - w) / 2 - l * s, y=y, s=s, sx=1.0, sy=1.0, rot=rn(cj['jit_rot'] * jit),
              sh=rn(0.01 * jit), bold=bold, color=color)
    box = Box(slot + rn(cj['jit_space'] * jit) * size, t * s + y, -b * s - y)
    box.items.append(it)
    return box


def gap_bounds(kind, size=1.0):
    """(lo, hi) of the ink gap between two letters of a word (kind 'letter') or two words ('word'), in x-heights at
    this size: the engine's median gap plus the writer's measured range (HAND letter_gap_lo/hi, word_gap_lo/hi), or
    +-TRUNC standard deviations of the engine's own gaps where the range was not measured.  None: no letters."""
    gs = getattr(LIB, 'gapstat', None)
    if not gs:
        return None
    H = HAND
    m, sd = gs
    c = m * H['width_scale'] + H['letter_space'] + 0.02
    var = (sd * H['width_scale']) ** 2 + H['jit_space'] ** 2
    if kind == 'word':
        c += H['word_space']
        var += H['word_space_jitter'] ** 2
    lo, hi = H[kind + '_gap_lo'], H[kind + '_gap_hi']
    s = TRUNC * math.sqrt(var)
    return (c + (lo or -s)) * size, (c + (hi or s)) * size


def ink_left(it):
    return it['x'] + it['v'].il * it['s'] * it['sx']


def ink_right(it):
    return it['x'] + it['v'].ir * it['s'] * it['sx']


# construct tags (used by calibrate.py to align a render with the writer's own formula)
_CID = [0]


def new_cid(kind):
    _CID[0] += 1
    return f'{kind}{_CID[0]}'


def tag_box(box, tag):
    for it in box.items:
        it['tags'] = (tag,) + tuple(it.get('tags', ()))
    return box


# --------------------------------------------------------------------------- boxes
class Box:
    __slots__ = ('w', 'h', 'd', 'items', 'tall')

    def __init__(self, w=0.0, h=0.0, d=0.0):
        self.w, self.h, self.d = w, h, d
        self.items = []
        self.tall = False

    def add(self, other, dx, dy):
        for it in other.items:
            it2 = dict(it)
            it2['x'] = it['x'] + dx
            it2['y'] = it['y'] + dy
            if 'pts' in it:
                it2['pts'] = [(px + dx, py + dy) for (px, py) in it['pts']]
            if 'hl_y' in it:
                it2['hl_y'] = it['hl_y'] + dy
            self.items.append(it2)
        self.tall = self.tall or other.tall


def glyph_box(ch, size=1.0, bold=False, mathmode=False, color=(0, 0, 0), ls=None, jit=1.0):
    ch = CHAR_MAP.get(ch, ch)
    if ch == ' ':
        return Box(0.55 * size)
    hab = mh if mathmode else HAND.__getitem__          # a formula's glyphs have habits of their own
    if ls is None:
        ls = hab('letter_space')
    v = LIB.pick(ch, mathmode)
    if v is None:
        return Box(0.6 * size, 1.0 * size, 0)
    if is_ideo(ch):
        return cjk_box(v, size, bold, color, jit)
    s = size * (1 + rn(hab('jit_size') * jit))
    sx = hab('width_scale') * (1 + rn(hab('jit_width') * jit))
    it = dict(k='g', v=v, x=0.02 * size - v.cl * s * sx, y=rn(hab('jit_y') * jit) * size, s=s, sx=sx, sy=1.0,
              rot=rn(hab('jit_rot') * jit), sh=hab('slant') + rn(hab('jit_shear') * jit), bold=bold, color=color)
    b = Box((v.cr - v.cl) * s * sx + (ls + rn(hab('jit_space') * jit)) * size + 0.02 * size, v.top * s, v.dep * s)
    b.items.append(it)
    return b


def stroke_item(pts, thick, thin, color=(0, 0, 0), wobble=0.0):
    pts = [(float(x), float(y)) for x, y in pts]
    if wobble:
        pts = [(x + rn(wobble), y + rn(wobble)) for x, y in pts]
    return dict(k='s', pts=pts, x=0.0, y=0.0, thick=thick, thin=thin, color=color)


def ar1(xs, sd, ell):
    """an AR(1) series (Ornstein-Uhlenbeck process) at positions xs: values with spread sd whose memory fades over
    the distance ell, each clipped at TRUNC sigma.  One rn() draw per position."""
    if sd <= 0:
        return [0.0] * len(xs)
    out, d, px = [], 0.0, None
    for x in xs:
        if px is None:
            d = rn(sd)
        else:
            r = math.exp(-abs(x - px) / max(ell, 1e-3))
            d = r * d + math.sqrt(1 - r * r) * rn(sd)
        d = min(TRUNC * sd, max(-TRUNC * sd, d))
        out.append(d)
        px = x
    return out


def slide(L, sd, ell):
    """a drawn line's slow slide off its course (Haines et al.: arcs form as the hand pivots): knots about one ell apart
    along its length L (at least three), with offsets from ar1(sd, ell) taken relative to the first, since the pen
    lands where it aims and the slide builds up from there.  Few knots, so the stroke's spline turns them into long
    smooth arcs, not a wobble.  Returns (positions, offsets), both in x-heights."""
    n = max(3, int(math.ceil(L / max(0.5, ell))) + 1)
    ts = np.linspace(0.0, L, n)
    d = np.array(ar1(ts, sd, ell))
    return ts, d - d[0]


def hrule(x0, x1, y, size=1.0, color=(0, 0, 0), thin=None, freehand=True, room=None):
    """a horizontal line in the writer's pen (thin: width in x-heights at size 1, default the measured pen).  Like a
    line of writing it slides up and down along its length and comes back: slide() with spread line_slide and the
    writer's drift_len.  room (x-heights at size 1): the clear space between the line's course and the nearest ink
    above or below it; the slide then keeps to half of what the pen leaves of it, so a fraction bar never runs into
    its numerator.  freehand (fraction bars, over- and underlines): the ends also land a little apart in length and
    the line bows slightly; rules (freehand=False) keep their ends where they are."""
    w = (thin if thin is not None else pen()) * size
    if freehand:
        x0 += rn(0.03) * size
        x1 += rn(0.04) * size
        bow = rn(0.015) * size
    else:
        bow = 0.0
    ts, d = slide((x1 - x0) / size, HAND['line_slide'], HAND['drift_len'])
    if room is not None:
        lim, m = 0.5 * max(0.0, room - 0.5 * w / size), float(np.abs(d).max())
        if m > lim:
            d = d * (lim / m)
    xs = x0 + ts * size
    u = np.linspace(-1, 1, len(ts))
    ys = y + d * size + bow * (1 - u * u)
    return stroke_item(list(zip(xs, ys)), thick=w, thin=w, color=color)


# --------------------------------------------------------------------------- math
GREEK = {'alpha': 'α', 'beta': 'β', 'gamma': 'γ', 'delta': 'δ', 'epsilon': 'ε', 'varepsilon': 'ε', 'zeta': 'ζ',
         'eta': 'η', 'theta': 'θ', 'vartheta': 'θ', 'iota': 'ι', 'kappa': 'κ', 'lambda': 'λ', 'mu': 'μ', 'nu': 'ν',
         'xi': 'ξ', 'pi': 'π', 'varpi': 'π', 'rho': 'ρ', 'varrho': 'ρ', 'sigma': 'σ', 'varsigma': 'σ', 'tau': 'τ',
         'upsilon': 'υ', 'phi': 'φ', 'varphi': 'φ', 'chi': 'χ', 'psi': 'ψ', 'omega': 'ω', 'omicron': 'ο',
         'Gamma': 'Γ', 'Delta': 'Δ', 'Theta': 'Θ', 'Lambda': 'Λ', 'Xi': 'Ξ', 'Pi': 'Π', 'Sigma': 'Σ',
         'Upsilon': 'Υ', 'Phi': 'Φ', 'Psi': 'Ψ', 'Omega': 'Ω'}
SYMS = {'le': ('≤', 'rel'), 'leq': ('≤', 'rel'), 'leqslant': ('≤', 'rel'), 'ge': ('≥', 'rel'), 'geq': ('≥', 'rel'),
        'geqslant': ('≥', 'rel'), 'ne': ('≠', 'rel'), 'neq': ('≠', 'rel'), 'approx': ('≈', 'rel'),
        'equiv': ('≡', 'rel'), 'simeq': ('≃', 'rel'), 'cong': ('≅', 'rel'), 'sim': ('∼', 'rel'),
        'propto': ('∝', 'rel'), 'll': ('≪', 'rel'), 'gg': ('≫', 'rel'),
        'to': ('→', 'rel'), 'rightarrow': ('→', 'rel'), 'longrightarrow': ('→', 'rel'), 'leftarrow': ('←', 'rel'),
        'gets': ('←', 'rel'), 'longleftarrow': ('←', 'rel'), 'leftrightarrow': ('↔', 'rel'),
        'Rightarrow': ('⇒', 'rel'), 'implies': ('⇒', 'rel'), 'Longrightarrow': ('⇒', 'rel'),
        'Leftarrow': ('⇐', 'rel'), 'impliedby': ('⇐', 'rel'), 'iff': ('⟺', 'rel'), 'Leftrightarrow': ('⟺', 'rel'),
        'Longleftrightarrow': ('⟺', 'rel'), 'mapsto': ('↦', 'rel'), 'uparrow': ('↑', 'ord'),
        'downarrow': ('↓', 'ord'),
        'in': ('∈', 'rel'), 'notin': ('∉', 'rel'), 'ni': ('∋', 'rel'), 'subset': ('⊂', 'rel'),
        'subseteq': ('⊆', 'rel'), 'supset': ('⊃', 'rel'), 'supseteq': ('⊇', 'rel'), 'cup': ('∪', 'bin'),
        'cap': ('∩', 'bin'), 'setminus': ('\\', 'bin'), 'emptyset': ('∅', 'ord'), 'varnothing': ('∅', 'ord'),
        'forall': ('∀', 'ord'), 'exists': ('∃', 'ord'), 'neg': ('¬', 'ord'), 'lnot': ('¬', 'ord'),
        'land': ('∧', 'bin'), 'wedge': ('∧', 'bin'), 'lor': ('∨', 'bin'), 'vee': ('∨', 'bin'),
        'perp': ('⊥', 'rel'), 'bot': ('⊥', 'ord'), 'top': ('⊤', 'ord'), 'mid': ('|', 'rel'),
        'times': ('×', 'bin'), 'div': ('÷', 'bin'), 'cdot': ('·', 'bin'), 'pm': ('±', 'bin'), 'mp': ('∓', 'bin'),
        'ast': ('*', 'bin'), 'star': ('*', 'bin'), 'circ': ('∘', 'bin'), 'bullet': ('·', 'bin'),
        'oplus': ('⊕', 'bin'), 'otimes': ('⊗', 'bin'),
        'infty': ('∞', 'ord'), 'partial': ('∂', 'ord'), 'nabla': ('∇', 'ord'), 'ell': ('ℓ', 'ord'),
        'prime': ('′', 'ord'), 'degree': ('°', 'ord'), 'circledast': ('*', 'ord'), 'dagger': ('†', 'ord'),
        'succ': ('≻', 'rel'), 'prec': ('≺', 'rel'), 'succeq': ('≽', 'rel'), 'preceq': ('≼', 'rel'),
        'langle': ('⟨', 'open'), 'rangle': ('⟩', 'close'), 'lfloor': ('⌊', 'open'), 'rfloor': ('⌋', 'close'),
        'lceil': ('⌈', 'open'), 'rceil': ('⌉', 'close'), 'lvert': ('|', 'open'), 'rvert': ('|', 'close'),
        '{': ('{', 'open'), '}': ('}', 'close'), '#': ('#', 'ord'), '%': ('%', 'ord'), '&': ('&', 'ord'),
        '$': ('$', 'ord'), '_': ('_', 'ord'), 'colon': (':', 'punct'), 'backslash': ('\\', 'ord'),
        'lbrace': ('{', 'open'), 'rbrace': ('}', 'close'), 'vert': ('|', 'ord')}
CHAR_CLS = {'+': 'bin', '-': 'bin', '=': 'rel', '<': 'rel', '>': 'rel', ':': 'rel', ',': 'punct', ';': 'punct',
            '(': 'open', '[': 'open', ')': 'close', ']': 'close', '!': 'close', '≤': 'rel', '≥': 'rel',
            '≠': 'rel', '→': 'rel', '←': 'rel', '⇒': 'rel', '∈': 'rel', '×': 'bin', '·': 'bin', '±': 'bin'}
# operator names: value = takes limits in display style
OPNAMES = {'max': True, 'min': True, 'argmax': True, 'argmin': True, 'lim': True, 'sup': True, 'inf': True,
           'limsup': True, 'liminf': True, 'det': True, 'gcd': True, 'Pr': True, 'arg': False, 'log': False,
           'ln': False, 'exp': False, 'sin': False, 'cos': False, 'tan': False, 'sec': False, 'csc': False,
           'cot': False, 'sinh': False, 'cosh': False, 'tanh': False, 'deg': False, 'dim': False, 'ker': False,
           'mod': False, 'bmod': False, 'Var': False, 'Cov': False, 'tr': False, 'rank': False, 'sgn': False}
SPACES = {'quad': 2.0, 'qquad': 4.0, ',': 0.3, ';': 0.5, ' ': 0.55, '!': -0.25, ':': 0.4, '>': 0.4,
          'thinspace': 0.3, 'enspace': 1.0, 'medspace': 0.4, 'thickspace': 0.5}
IGNORE_CMDS = {'displaystyle', 'textstyle', 'scriptstyle', 'limits', 'nolimits', 'nonumber', 'notag', 'left.',
               'big.', 'relax', 'strut', 'mathstrut', 'allowbreak', 'noindent', 'nobreak', 'qedhere'}
SKIP_ARG_CMDS = {'label', 'tag', 'vphantom', 'ref', 'eqref', 'hyperref', 'index'}
ROOT_STOP = ('}', ')', ']', '&', '\\\\', '\\right', '\\middle', '\\end')   # a root followed by these covers nothing
TEXT_CMDS = {'text', 'mathrm', 'operatorname', 'textrm', 'textnormal', 'mbox', 'textsf', 'mathsf', 'textup',
             'mathit', 'textit', 'emph', 'mathtt', 'texttt', 'textsl', 'mathnormal'}
BOLD_CMDS = {'mathbf', 'boldsymbol', 'bm', 'textbf', 'pmb'}
PASS_CMDS = {'mathcal', 'mathscr', 'mathfrak', 'boxed', 'underbrace', 'overbrace', 'phantom', 'hphantom',
             'smash', 'cancel', 'bcancel', 'xcancel', 'cancelto', 'textcolor_', 'fbox', 'ensuremath'}
BB = {'R': 'ℝ', 'N': 'ℕ', 'Z': 'ℤ', 'Q': 'ℚ', 'C': 'ℂ', 'E': '𝔼', 'P': 'ℙ', '1': '𝟙'}
BIG_CMDS = {'big': 0.75, 'Big': 0.95, 'bigg': 1.15, 'Bigg': 1.35, 'bigl': 0.75, 'bigr': 0.75, 'Bigl': 0.95,
            'Bigr': 0.95, 'biggl': 1.15, 'biggr': 1.15, 'Biggl': 1.35, 'Biggr': 1.35, 'bigm': 0.75, 'Bigm': 0.95}
MATRIX_ENVS = {'matrix': ('.', '.'), 'pmatrix': ('(', ')'), 'bmatrix': ('[', ']'), 'Bmatrix': ('\\{', '\\}'),
               'vmatrix': ('|', '|'), 'Vmatrix': ('\\|', '\\|'), 'smallmatrix': ('.', '.'), 'array': ('.', '.')}
STACK_ENVS = {'aligned', 'align', 'align*', 'gathered', 'gather', 'gather*', 'split', 'eqnarray', 'eqnarray*',
              'alignat', 'alignat*', 'multline', 'multline*', 'subarray'}


def play(v, name=None):
    """a math layout value with a little play: relative normal noise of HAND['math_play'] (about 5%), clipped at TRUNC
    sigma and kept inside the habit's sane range (HAND_RANGE, widened to the value itself if that lies outside).  One
    draw per use, from the block's own key; none when math_play is 0 (calibrate.py measures with it off)."""
    p = HAND['math_play']
    if p <= 0 or not v:
        return v
    w = v * (1.0 + rn(p))
    r = HAND_RANGE.get(RANGE_OF.get(name, name)) if name else None
    if r:
        w = min(max(r[1], v), max(min(r[0], v), w))
    return w


def hp(name):
    """HAND[name] with the math layout's play"""
    return play(HAND[name], name)


def mark_box(box, m):
    """note a construct (matrix, cases, sqrt, squeezed) on every item of a box: it['marks'], read by the render report
    (what to look at first); calibrate.py's alignment reads it['tags'] only"""
    for it in box.items:
        it['marks'] = it.get('marks', ()) + (m,)
    return box


class St:
    def __init__(self, size=1.0, display=False, bold=False, level=0, color=(0, 0, 0)):
        self.size, self.display, self.bold, self.level, self.color = size, display, bold, level, color

    def script(self, sub=False):
        f = hp('script_scale') if self.level == 0 else hp('script_scale2')
        if sub:
            f *= HAND['sub_factor']
        return St(max(self.size * f, 0.42), False, self.bold, self.level + 1, self.color)

    def limit(self):
        f = hp('limit_scale') if self.level == 0 else hp('script_scale2')
        return St(max(self.size * f, 0.42), False, self.bold, self.level + 1, self.color)

    def frac(self):
        f = HAND['frac_scale'] if self.level == 0 else HAND['frac_scale2']
        return St(self.size * f, False, self.bold, self.level + 1, self.color)

    def with_bold(self):
        return St(self.size, self.display, True, self.level, self.color)

    def with_color(self, color):
        return St(self.size, self.display, self.bold, self.level, color)


def line_space(name, st):
    """(value, name) of rel_space or bin_space: a formula in a line of text may have its own"""
    v = None if st.display else HAND['inline_' + name]
    return (HAND[name], name) if v is None else (v, 'inline_' + name)


def mspace(a, b, st):
    small = st.level > 0
    s, name = 0.0, None
    if a is None:
        return 0.0
    if a == 'rel' or b == 'rel':
        s, name = (0.12, None) if small else line_space('rel_space', st)
    elif a == 'bin' or b == 'bin':
        s, name = (0.06, None) if small else line_space('bin_space', st)
    elif a == 'punct':
        s, name = (0.08, None) if small else (HAND['punct_space'], 'punct_space')
    elif (a == 'op' and b in ('ord', 'open', 'op')) or (b == 'op' and a in ('ord', 'close')):
        s, name = (0.12, None) if small else (HAND['op_space'], 'op_space')
    return play(s, name) * st.size


TOK = re.compile(r"\\[a-zA-Z]+\*?|\\.|[{}^_]|\s+|.")


OLD_FONTS = {'rm': 'mathrm', 'bf': 'mathbf', 'it': 'mathit', 'cal': 'mathcal', 'sf': 'mathsf', 'tt': 'mathtt'}
OLD_FONT_RE = re.compile(r'\{\s*\\(rm|bf|it|cal|sf|tt)(?![a-zA-Z])\s*')


def old_font_switches(src):
    """plain TeX font switches at the start of a group: {\\rm world} -> {\\mathrm{world}}"""
    out, i = '', 0
    while True:
        g = OLD_FONT_RE.search(src, i)
        if not g:
            return out + src[i:]
        depth, j = 0, g.start()
        while j < len(src):                     # the group's closing brace
            if src[j] == '\\':
                j += 2
                continue
            depth += (src[j] == '{') - (src[j] == '}')
            j += 1
            if depth == 0:
                break
        inner = src[g.end():j - 1] if depth == 0 else src[g.end():]
        out += src[i:g.start()] + '{\\' + OLD_FONTS[g.group(1)] + '{' + old_font_switches(inner) + '}}'
        i = j


class MathParser:
    def __init__(self, src):
        if '\\' in src:
            src = old_font_switches(src)
        self.t = [x for x in TOK.findall(src)]
        self.p = 0

    def peek(self, skipws=True):
        while skipws and self.p < len(self.t) and self.t[self.p].isspace():
            self.p += 1
        return self.t[self.p] if self.p < len(self.t) else None

    def next(self):
        tok = self.peek()
        self.p += 1
        return tok

    def group_raw(self):
        if self.peek() != '{':           # single token argument
            tok = self.next()
            return tok if tok is not None else ''
        self.next()
        depth = 1
        out = ''
        while self.p < len(self.t):
            tok = self.t[self.p]
            self.p += 1
            if tok == '{':
                depth += 1
            elif tok == '}':
                depth -= 1
                if depth == 0:
                    return out
            out += tok
        return out

    def opt_raw(self):
        """optional [..] argument (returns None if absent)"""
        if self.peek() != '[':
            return None
        self.next()
        out = ''
        depth = 0
        while self.p < len(self.t):
            tok = self.t[self.p]
            self.p += 1
            if tok == '{':
                depth += 1
            elif tok == '}':
                depth -= 1
            elif tok == ']' and depth == 0:
                return out
            out += tok
        return out

    def radicand(self, st):
        """what a root covers: {..} as in TeX; without braces what a reader of the printed root sees under its bar
        (a PDF gives `√(I/A)` and `√10`, converted to `\\sqrt (I/A)` and `\\sqrt 10`): a whole (..) group, a whole
        number, a minus sign with what follows it; otherwise one atom, as in TeX"""
        nx = self.peek()
        if nx is None or nx in ROOT_STOP:
            return Box(0.0)                   # a bare root sign
        end = self.radicand_end(self.p)
        if end is None:
            return self.parse_group(st)
        sub = MathParser('')
        sub.t = self.t[self.p:end]
        self.p = end
        return hlist(sub.parse_list(st), st)

    def radicand_end(self, i):
        """index just past an unbraced radicand of several tokens starting at token i, else None"""
        t = self.t
        if t[i] in ('-', '−'):
            j = i + 1
            while j < len(t) and t[j].isspace():
                j += 1
            if j == len(t) or t[j] in ROOT_STOP:
                return None
            end = self.radicand_end(j)
            if end is not None:
                return end
            if t[j] == '{':
                depth = 0
                for k in range(j, len(t)):
                    depth += {'{': 1, '}': -1}.get(t[k], 0)
                    if depth == 0:
                        return k + 1
                return None
            if not t[j].startswith('\\') or t[j][1:] in GREEK or t[j][1:] in SYMS:
                return j + 1                      # -1, -x, -\pi
            return None
        if t[i] == '(':
            depth = braces = 0
            for k in range(i, len(t)):
                if t[k] == '{':
                    braces += 1
                elif t[k] == '}':
                    if not braces:
                        return None               # the group is cut by a closing brace: leave it
                    braces -= 1
                elif not braces and t[k] == '(':
                    depth += 1
                elif not braces and t[k] == ')':
                    depth -= 1
                    if not depth:
                        return k + 1
            return None                           # never closed
        if t[i].isdigit():
            k = i
            while k < len(t) and (t[k].isdigit() or (t[k] == '.' and k + 1 < len(t) and t[k + 1].isdigit())):
                k += 1
            return k if k > i + 1 else None
        return None

    def parse_list(self, st, stop=()):
        atoms = []
        while True:
            tok = self.peek()
            if tok is None or tok in stop:
                break
            if tok == '&' or tok == '\\\\':
                if '&' in stop or '\\\\' in stop:
                    break
                self.next()        # stray alignment / line break in inline math: ignore
                continue
            if tok == '}':        # unbalanced brace: skip
                self.next()
                continue
            a = self.parse_atom(st)
            if a is not None:
                atoms.append(a)
        return atoms

    def parse_atom(self, st):
        tok = self.next()
        if tok is None:          # the formula ended early (e.g. \frac{a): nothing more to draw
            return None
        cls = 'ord'
        base = None
        limits = False
        if tok == '√':           # a root typed as a character: drawn like \sqrt, so it needs no glyph of its own
            tok = r'\sqrt'
        if tok == '{':
            atoms = self.parse_list(st, stop=('}',))
            self.next()
            base = hlist(atoms, st)
            cls = 'ord'
        elif tok.startswith('\\') and len(tok) > 1:
            name = tok[1:]
            star = name.endswith('*')
            if star:
                name = name[:-1]
            if name in GREEK:
                base = glyph_box(GREEK[name], st.size, st.bold, True, st.color)
            elif name in ('|', 'Vert', 'lVert', 'rVert', 'parallel'):
                base = norm_bar(st)
                cls = 'rel' if name == 'parallel' else 'ord'
            elif name in SYMS:
                ch, cls = SYMS[name]
                base = glyph_box(ch, st.size, st.bold, True, st.color)
            elif name in SPACES:
                return (Box(SPACES[name] * st.size), 'space')
            elif name in ('hspace', 'hskip', 'kern', 'mkern', 'mskip'):
                self.group_raw()
                return (Box(0.5 * st.size), 'space')
            elif name in IGNORE_CMDS:
                return None
            elif name in SKIP_ARG_CMDS:
                self.group_raw()
                return None
            elif name in ('frac', 'dfrac', 'tfrac', 'cfrac'):
                n = self.parse_group(st.frac())
                d = self.parse_group(st.frac())
                base = frac(n, d, st)
            elif name in ('binom', 'dbinom', 'tbinom', 'choose'):
                n = self.parse_group(st.frac())
                d = self.parse_group(st.frac())
                base = binom(n, d, st)
            elif name == 'sqrt':
                idx = self.opt_raw()
                c = self.radicand(st)
                base = sqrt_box(c, st)
                if idx:
                    ib = math_box(idx, st.script().script())
                    nb = Box(base.w + 0.0, base.h, base.d)
                    nb.add(ib, 0.0, 0.55 * base.h)
                    nb.add(base, 0.0, 0)
                    nb.tall = True
                    base = nb
            elif name in ('hat', 'widehat'):
                base = accent_box(self.parse_group(st), st, 'hat')
            elif name in ('bar', 'overline'):
                base = accent_box(self.parse_group(st), st, 'bar')
            elif name in ('tilde', 'widetilde'):
                base = accent_box(self.parse_group(st), st, 'tilde')
            elif name in ('vec', 'overrightarrow'):
                base = accent_box(self.parse_group(st), st, 'vec')
            elif name in ('dot', 'ddot'):
                base = accent_box(self.parse_group(st), st, name)
            elif name == 'underline':
                base = accent_box(self.parse_group(st), st, 'underline')
            elif name in TEXT_CMDS:
                raw = self.group_raw()
                base = text_box(raw, st)
                if name == 'operatorname':
                    cls = 'op'
                    limits = st.display and star
            elif name in BOLD_CMDS:
                base = self.parse_group(st.with_bold())
            elif name in ('mathbb', 'mathds', 'mathbbm'):
                raw = self.group_raw()
                base = Box(0.0)
                for ch in raw:
                    if ch.isspace():
                        continue
                    base = hcat(base, glyph_box(BB.get(ch, ch), st.size, True, True, st.color))
            elif name in ('textcolor', 'color'):
                cname = self.group_raw()
                if name == 'textcolor':
                    base = self.parse_group(st.with_color(color_by_name(cname)))
                else:   # \color{c} switches the rest of the current group
                    atoms = self.parse_list(st.with_color(color_by_name(cname)), stop=('}',))
                    base = hlist(atoms, st)
            elif name in PASS_CMDS:
                base = self.parse_group(st)
            elif name in ('overset', 'stackrel'):
                top = self.parse_group(st.script())
                b = self.parse_group(st)
                base = stack_over(b, top, None, st)
                cls = 'rel' if b.w < 1.3 * st.size else 'ord'
            elif name == 'underset':
                bot = self.parse_group(st.script())
                b = self.parse_group(st)
                base = stack_over(b, None, bot, st)
            elif name == 'substack':
                raw = self.group_raw()
                rows = [math_box(r, st) for r in raw.split('\\\\')]
                base = vstack(rows, st, gap=0.15)
            elif name == 'not':
                nxt = self.peek()
                if nxt in ('=', '\\in', '\\equiv', '\\subset', '\\mid'):
                    self.next()
                    m = {'=': '≠', '\\in': '∉', '\\equiv': '≢', '\\subset': '⊄', '\\mid': '∤'}[nxt]
                    base = glyph_box(m, st.size, st.bold, True, st.color)
                    cls = 'rel'
                else:
                    return None
            elif name in BIG_CMDS:
                dl = self.next()
                if dl == '\\':
                    dl = self.next()
                ch = {'\\{': '{', '\\}': '}', '\\lbrace': '{', '\\rbrace': '}', '\\langle': '⟨', '\\rangle': '⟩',
                      '\\lvert': '|', '\\rvert': '|', '\\vert': '|', '\\lfloor': '⌊', '\\rfloor': '⌋',
                      '\\lceil': '⌈', '\\rceil': '⌉'}.get(dl, dl)
                if ch in ('.', None):
                    return None
                if ch in ('\\|', '\\Vert'):
                    base = norm_bar(st)
                else:
                    ext = BIG_CMDS[name] * st.size
                    ax = HAND['axis'] * st.size
                    base = scaled_glyph(ch, ax + ext, ax - ext, st)
                cls = 'open' if ch in '([{⟨⌊⌈' else ('close' if ch in ')]}⟩⌋⌉' else 'ord')
            elif name == 'middle':
                dl = self.next()
                ch = {'\\|': '‖'}.get(dl, dl.lstrip('\\') if dl else '|')
                base = glyph_box('|' if ch in ('|', 'vert', 'mid') else ch, st.size, st.bold, True, st.color)
                cls = 'rel'
            elif name == 'left':
                dl = self.next()
                if dl == '\\':
                    dl = self.next()
                inner = self.parse_list(st, stop=('\\right',))
                self.next()
                dr = self.next()
                base = left_right(dl, hlist(inner, st), dr, st)
                cls = 'ord'
            elif name == 'right':
                self.next()
                return None
            elif name in ('sum', 'prod', 'coprod', 'bigcup', 'bigcap', 'int', 'oint', 'iint', 'bigoplus', 'bigotimes'):
                ch = {'sum': 'Σ', 'prod': 'Π', 'coprod': 'Π', 'bigcup': '∪', 'bigcap': '∩', 'int': '∫',
                      'oint': '∫', 'iint': '∫', 'bigoplus': '⊕', 'bigotimes': '⊗'}[name]
                base = bigop(ch, st, integral=name in ('int', 'oint', 'iint'))
                cls = 'op'
                limits = name not in ('int', 'oint', 'iint') and want_limits(HAND['limits'], st)
            elif name in OPNAMES:
                txt = {'argmax': 'argmax', 'argmin': 'argmin', 'limsup': 'lim sup', 'liminf': 'lim inf'}.get(name, name)
                base = text_box(txt, st)
                cls = 'op'
                limits = OPNAMES[name] and want_limits(HAND['op_limits'], st)
            elif name in ('ldots', 'dots', 'dotsc', 'dotsb', 'dotso', 'dotsm', 'hdots'):
                base = text_box('...', st, tight=True)
                cls = 'ord'
            elif name == 'cdots':
                base = Box(0.0)
                for _ in range(3):
                    g = glyph_box('·', st.size, st.bold, True, st.color, ls=0.12)
                    base = hcat(base, g)
                cls = 'ord'
            elif name in ('vdots', 'ddots'):
                base = text_box(':', st)
            elif name == 'begin':
                env = self.group_raw()
                if env in TABLE_ENVS:
                    if env in ('tabular*', 'tabularx', 'tabulary'):
                        self.group_raw()   # total width
                    self.opt_raw()         # [t] / [b]
                    spec = self.group_raw()
                    base = table_box(self.table_body(), spec, st, text=env != 'array')
                    return (base, 'ord')
                if env.startswith('alignat'):
                    self.group_raw()       # column count
                if env in ('cases', 'dcases', 'rcases', 'cases*'):
                    base = cases_box(self.parse_rows(st), st)
                elif env in MATRIX_ENVS:
                    dl, dr = MATRIX_ENVS[env]
                    sst = st if env != 'smallmatrix' else st.frac()
                    base = matrix_box(self.parse_rows(sst), sst, dl, dr, st)
                else:
                    base = stack_box(self.parse_rows(st), st)
                cls = 'ord'
            elif name == 'end':
                self.group_raw()
                return None
            elif name == 'prime':
                base = glyph_box('′', st.size, st.bold, True, st.color)
            else:
                warn('unknown_cmd', '\\' + name)
                if self.peek() == '{':
                    base = self.parse_group(st)
                else:
                    return None
        else:
            ch = tok
            if ch == "'":
                base = glyph_box('′', st.size, st.bold, True, st.color)
            elif ch == '~':
                return (Box(0.55 * st.size), 'space')
            else:
                cls = CHAR_CLS.get(ch, 'ord')
                if ch == '|':
                    cls = 'ord'
                if ch in '()' or (ch in '[]' and HAND['bracket_min'] > 0):
                    paren = ch in '()'
                    base = glyph_box(ch, st.size, st.bold, True, st.color,
                                     ls={'(': 0.24, '[': 0.16}.get(ch, 0.07))
                    hmin = HAND['paren_min'] if paren else HAND['bracket_min']
                    drop = HAND['paren_drop'] if paren else HAND['bracket_drop']
                    for it in base.items:      # enforce a minimum delimiter height (short ( ) read as 'l')
                        hh = (it['v'].top + it['v'].dep) * it['s']
                        if hh < hmin * st.size:
                            f = hmin * st.size / hh
                            it['sy'] = f
                            it['y'] = -drop * st.size + it['v'].dep * it['s'] * f
                            base.h = max(base.h, it['y'] + it['v'].top * it['s'] * f)
                            base.d = max(base.d, -(it['y'] - it['v'].dep * it['s'] * f))
                elif ch == '-':
                    base = glyph_box('-', st.size, st.bold, True, st.color)
                    for it in base.items:      # a math minus must not be a tiny stub
                        need = 0.55 / max(it['v'].w * it['s'], 0.05)
                        if need > it['sx']:
                            base.w += (need - it['sx']) * it['v'].w * it['s']
                            it['sx'] = need
                else:
                    base = glyph_box(ch, st.size, st.bold, True, st.color,
                                     ls={'(': 0.24, '[': 0.16}.get(ch, 0.07 if ch in ')]' else 0.09))
        # scripts
        sup = sub = None
        primes = 0
        raised = False
        while True:
            nx = self.peek()
            if nx == "'":
                self.next()
                primes += 1
            elif nx == '^':
                self.next()
                rs = None if limits else self.raised_script()
                if rs:                                   # ^* ^\prime ^\dagger: a mark at the top-right corner
                    sup, raised = raised_box(rs, st), True
                else:
                    sup = self.parse_script(st.limit() if limits else st.script())
            elif nx == '_':
                self.next()
                sub = self.parse_script(st.limit() if limits else st.script(sub=True))
            elif nx in ('\\limits', '\\nolimits'):
                self.next()
                if nx == '\\limits':
                    limits = True
                else:
                    limits = False
            else:
                break
        if primes or sup or sub:
            base = attach(base, sup, sub, primes, st, limits, cls, raised=raised and sup is not None)
        return (base, cls)

    def raised_script(self):
        """the superscript coming next is one raised mark (*, \\ast, \\star, \\prime, \\dagger, \\circ, \\degree,
        braced or not)?  -> that character (the tokens are consumed), else None"""
        p, toks = self.p, []
        while p < len(self.t) and self.t[p].isspace():
            p += 1
        if p < len(self.t) and self.t[p] == '{':
            q = p + 1
            while q < len(self.t) and self.t[q] != '}':
                if not self.t[q].isspace():
                    toks.append(self.t[q])
                q += 1
            end = q + 1
        elif p < len(self.t):
            toks, end = [self.t[p]], p + 1
        else:
            return None
        ch = RAISED_TOKENS.get(toks[0]) if len(toks) == 1 else None
        if ch:
            self.p = end
        return ch

    def parse_group(self, st):
        if self.peek() == '{':
            self.next()
            atoms = self.parse_list(st, stop=('}',))
            self.next()
            return hlist(atoms, st)
        a = self.parse_atom(st)
        return a[0] if a else Box(0.0)

    def parse_script(self, st):
        if self.peek() == '{':
            self.next()
            atoms = self.parse_list(st, stop=('}',))
            self.next()
            return hlist(atoms, st)
        tok = self.peek()
        if tok is None:
            return Box(0.0)
        if tok.startswith('\\') and len(tok) > 1:
            name = tok[1:]
            if name in GREEK:
                self.next()
                return glyph_box(GREEK[name], st.size, st.bold, True, st.color)
            if name in SYMS:
                self.next()
                return glyph_box(SYMS[name][0], st.size, st.bold, True, st.color)
            if name == 'prime':
                self.next()
                return glyph_box('′', st.size, st.bold, True, st.color)
            a = self.parse_atom(st)       # e.g. ^\frac{1}{2}, _\text{max}
            return a[0] if a else Box(0.0)
        self.next()
        if tok.isdigit():
            return glyph_box(tok, st.size * HAND['script_digit'], st.bold, True, st.color)
        if tok == '*':
            return glyph_box('*', st.size * HAND['script_star'], st.bold, True, st.color)
        return glyph_box(tok, st.size, st.bold, True, st.color)

    def table_body(self):
        """the raw source of a table environment up to its matching \\end{..} (consumed), nested environments
        included"""
        out, depth = [], 0
        while self.p < len(self.t):
            tok = self.t[self.p]
            self.p += 1
            if tok == '\\begin':
                depth += 1
            elif tok == '\\end':
                if depth == 0:
                    self.group_raw()
                    break
                depth -= 1
            out.append(tok)
        return ''.join(out)

    def parse_rows(self, st):
        rows = []
        while True:
            cells = [hlist(self.parse_list(st, stop=('&', '\\\\', '\\end')), st)]
            while self.peek() == '&':
                self.next()
                cells.append(hlist(self.parse_list(st, stop=('&', '\\\\', '\\end')), st))
            rows.append(cells)
            tok = self.next()
            if tok == '\\\\':
                self.opt_raw()               # \\[4pt]
                if self.peek() == '\\end':
                    self.next()
                    self.group_raw()
                    break
                continue
            if tok == '\\end' or tok is None:
                if tok == '\\end':
                    self.group_raw()
                break
        return [r for r in rows if any(c.w > 0 for c in r)] or rows[:1]


def hcat(a, b, gap=0.0):
    out = Box(a.w + gap + b.w, max(a.h, b.h), max(a.d, b.d))
    out.add(a, 0, 0)
    out.add(b, a.w + gap, 0)
    return out


def hlist(atoms, st):
    box = Box(0.0, 0.0, 0.0)
    prev = None
    for i, a in enumerate(atoms):
        if a is None:
            continue
        b, cls = a
        if cls == 'bin' and (prev is None or prev in ('bin', 'rel', 'open', 'punct', 'op')):
            cls = 'ord'
        if cls == 'space':
            box.w += b.w
            continue
        gap = mspace(prev, cls, st) if prev else 0.0
        box.add(b, box.w + gap, 0)
        box.w += gap + b.w
        box.h = max(box.h, b.h)
        box.d = max(box.d, b.d)
        box.tall = box.tall or b.tall
        prev = cls
    return box


def hchunks(atoms, st):
    """split a top-level math list into breakable chunks: [(box, pre_gap)]"""
    prev = None
    fixed = []
    for a in atoms:
        if a is None:
            continue
        b, cls = a
        if cls == 'bin' and (prev is None or prev in ('bin', 'rel', 'open', 'punct', 'op')):
            cls = 'ord'
        fixed.append((b, cls))
        if cls != 'space':
            prev = cls
    groups = [[]]
    for i, (b, cls) in enumerate(fixed):
        groups[-1].append((b, cls))
        nxt = fixed[i + 1][1] if i + 1 < len(fixed) else None
        if cls in ('rel', 'bin', 'punct') and nxt is not None and nxt not in ('rel', 'punct', 'close'):
            groups.append([])
    out = []
    prevcls = None
    for g in groups:
        if not g:
            continue
        gap = mspace(prevcls, g[0][1], st) if prevcls else 0.0
        bx = hlist(g, st)
        out.append((bx, gap))
        for b, c in g:
            if c != 'space':
                prevcls = c
    return out


def norm_bar(st):
    """'‖' drawn as two parallel brush strokes (two separate '|' glyphs splay into Λ or read as 1/)."""
    s = st.size
    top, bot = HAND['norm_top'] * s, -HAND['norm_bot'] * s
    slant = rn(0.04) * s + mh('slant') * (top - bot)
    gap = HAND['norm_gap'] * s
    b = Box(gap + 0.52 * s, top, -bot)
    for k, x in enumerate((0.16 * s, 0.16 * s + gap)):
        jt, jb = rn(0.04) * s, rn(0.04) * s
        x2 = x + rn(0.015) * s
        it = stroke_item([(x2 + slant + 0.01, top + jt), (x2 + slant * 0.5, (top + bot) / 2), (x2, bot + jb)],
                         thick=pen(s), thin=pen(s), color=st.color)
        it['tags'] = ('norm',)
        b.items.append(it)
    return b


def text_box(raw, st, tight=False):
    box = Box(0.0, 0.0, 0.0)
    raw = raw.replace('\\,', ' ').replace('\\ ', ' ').replace('~', ' ').replace('\\_', '_').replace('\\%', '%')
    raw = raw.replace('\\&', '&').replace('\\#', '#').replace('\\$', '$')
    raw = re.sub(r'\\[a-zA-Z]+', '', raw).replace('{', '').replace('}', '')
    for ch in raw:
        if ch == ' ':
            box.w += 0.5 * st.size
            continue
        g = glyph_box(ch, st.size, st.bold, False, st.color, ls=0.05 if tight else HAND['letter_space'])
        box.add(g, box.w, 0)
        box.w += g.w
        box.h = max(box.h, g.h)
        box.d = max(box.d, g.d)
    return box


AXIS = 0.55          # default; the live value is HAND['axis']


def frac(n, d, st):
    s = st.size
    gap = hp('frac_gap') * s
    W = max(n.w, d.w) + hp('frac_over') * s
    ax = HAND['axis'] * s
    ny = ax + gap + max(n.d, 0.12 * s)
    dy = ax - gap - max(d.h, 0.9 * d.h if d.h > 0 else 0.7 * s)
    box = Box(W + 0.2 * s, ny + n.h, -(dy - d.d))
    cid = new_cid('frac')
    box.add(tag_box(n, cid + ':num'), 0.1 * s + (W - n.w) / 2, ny)
    box.add(tag_box(d, cid + ':den'), 0.1 * s + (W - d.w) / 2, dy)
    bar = hrule(0.12 * s, 0.08 * s + W, ax, size=s, color=st.color, room=gap / s)
    bar['tags'] = (cid + ':bar',)
    box.items.append(bar)
    box.tall = True
    return box


def binom(n, d, st):
    s = st.size
    W = max(n.w, d.w)
    ax = HAND['axis'] * s
    ny = ax + 0.05 * s + max(n.d, 0.1)
    dy = ax - 0.05 * s - d.h
    inner = Box(W, ny + n.h, -(dy - d.d))
    inner.add(n, (W - n.w) / 2, ny)
    inner.add(d, (W - d.w) / 2, dy)
    return left_right('(', inner, ')', st)


def scaled_glyph(ch, top, bot, st, wmax=None):
    """glyph stretched vertically to span from bot to top (y-up units)."""
    v = LIB.pick(ch, True)
    if v is None:
        return Box(0.4 * st.size, top, -bot)
    H = top - bot
    sy_total = H / (v.top + v.dep)
    s = min(sy_total, st.size * 1.15)
    sx = 1.0 + rn(0.04)
    it = dict(k='g', v=v, x=0.03 * st.size, y=0.0, s=s, sx=sx, sy=sy_total / s, rot=rn(0.4 * mh('jit_rot')),
              sh=mh('slant') + rn(0.55 * mh('jit_shear')), bold=st.bold, color=st.color)
    it['y'] = bot + v.dep * sy_total
    b = Box(v.w * s * sx + 0.1 * st.size, top, -bot)
    b.items.append(it)
    return b


def left_right(dl, inner, dr, st):
    s = st.size
    top = max(inner.h + 0.12 * s, 1.55 * s)
    bot = -max(inner.d + 0.12 * s, 0.45 * s)
    ax = HAND['axis'] * s
    ext = max(top - ax, ax - bot)
    top, bot = ax + ext, ax - ext
    box = Box(0.0, 0.0, 0.0)
    dmap = {'\\{': '{', '\\}': '}', '\\lbrace': '{', '\\rbrace': '}', '\\langle': '⟨', '\\rangle': '⟩',
            '\\lvert': '|', '\\rvert': '|', '\\vert': '|', '\\lfloor': '⌊', '\\rfloor': '⌋', '\\lceil': '⌈',
            '\\rceil': '⌉'}

    def delim(d):
        if d in ('\\|', '\\Vert', '\\lVert', '\\rVert'):
            return norm_bar(st)
        ch = dmap.get(d, d)
        if top - bot < 2.4 * s:
            return tag_box(glyph_box(ch, s, st.bold, True, st.color, ls=0.06), 'lr')
        return tag_box(scaled_glyph(ch, top, bot, st), 'lr')

    if dl not in ('.', None):
        box = hcat(box, delim(dl))
    box = hcat(box, inner, 0.05 * s)
    if dr not in ('.', None):
        box = hcat(box, delim(dr), 0.06 * s)
    box.h = max(box.h, top)
    box.d = max(box.d, -bot)
    return box


def sqrt_box(c, st):
    s = st.size
    H = c.h + 0.25 * s
    D = c.d + 0.12 * s
    rw = 0.62 * s
    pad = 0.1 * s
    pts1 = [(0.0, 0.32 * H), (0.16 * s, 0.4 * H)]
    pts2 = [(0.16 * s, 0.4 * H), (0.34 * s, -D)]
    pts3 = [(0.34 * s, -D), (0.5 * s, 0.4 * H), (rw, H)]
    # the bar reaches past the last ink, not only past the advance: a ) leaning right can end later
    right = max([c.w] + [ink_right(it) + max(0.0, it['sh']) * (it['y'] + it['v'].top * it['s'])
                         for it in c.items if it['k'] == 'g'])
    box = Box(rw + pad + right + 0.25 * s, H + 0.1 * s, D)
    pw = pen(s)
    box.items.append(stroke_item(pts1, pw, pw, st.color))
    box.items.append(stroke_item(pts2, pw, pw, st.color))
    box.items.append(stroke_item(pts3, pw, pw, st.color))
    bar = hrule(rw, rw + pad + right + 0.15 * s, H, s, st.color, room=(H - c.h) / s)
    bar['pts'][0] = (rw, H)                     # the bar starts where the root sign ends
    box.items.append(bar)
    box.add(mark_box(c, 'sqrt'), rw + pad, 0)
    box.tall = True
    return box


def accent_box(c, st, kind):
    s = st.size
    box = Box(c.w, c.h, c.d)
    box.add(c, 0, 0)
    box.tall = c.tall
    top = max(c.h, 1.0 * s) + 0.12 * s
    if kind == 'hat':
        v = LIB.pick('^', True)
        if v is None:
            return box
        width = max(0.5 * s, min(c.w * 0.75, 1.4 * s))
        sc = width / v.w
        sc_y = min(sc, 0.75 * s / max(v.top + v.dep, 0.1))
        it = dict(k='g', v=v, x=(c.w - width) / 2 + 0.05 * s, y=c.h + 0.12 * s + v.dep * sc_y, s=sc_y,
                  sx=sc / sc_y, sy=1.0, rot=rn(0.8 * mh('jit_rot')), sh=0.0, bold=st.bold, color=st.color)
        box.items.append(it)
        box.h = c.h + 0.12 * s + (v.top + v.dep) * sc_y
    elif kind in ('bar', 'underline'):
        y = top + 0.05 * s if kind == 'bar' else -max(c.d, 0.25 * s) - 0.12 * s
        room = (y - c.h) / s if kind == 'bar' else (-c.d - y) / s
        box.items.append(hrule(0.05 * s, max(c.w - 0.05 * s, 0.4 * s), y, s, st.color, room=room))
        if kind == 'bar':
            box.h = y + 0.1 * s
        else:
            box.d = -y + 0.1 * s
    elif kind == 'tilde':
        w = max(0.45 * s, min(c.w * 0.8, 1.4 * s))
        x0 = (c.w - w) / 2
        pts = [(x0, top + 0.05 * s), (x0 + w * 0.25, top + 0.2 * s), (x0 + w * 0.5, top + 0.1 * s),
               (x0 + w * 0.75, top + 0.0 * s), (x0 + w, top + 0.15 * s)]
        box.items.append(stroke_item(pts, pen(s), pen(s), st.color))
        box.h = top + 0.3 * s
    elif kind == 'vec':
        w = max(0.5 * s, min(c.w * 0.9, 1.6 * s))
        x0 = (c.w - w) / 2
        y = top + 0.1 * s
        pw = pen(s)
        box.items.append(stroke_item([(x0, y), (x0 + w, y)], pw, pw, st.color))
        box.items.append(stroke_item([(x0 + w - 0.2 * s, y + 0.14 * s), (x0 + w, y)], pw, pw, st.color))
        box.items.append(stroke_item([(x0 + w, y), (x0 + w - 0.2 * s, y - 0.12 * s)], pw, pw, st.color))
        box.h = y + 0.25 * s
    elif kind in ('dot', 'ddot'):
        n = 1 if kind == 'dot' else 2
        for k in range(n):
            g = glyph_box('.', s, st.bold, True, st.color, ls=0.0)
            box.add(g, c.w / 2 - 0.12 * s + (k - (n - 1) / 2) * 0.3 * s, top)
        box.h = top + 0.3 * s
    return box


def stack_over(b, top, bot, st):
    s = st.size
    W = max(b.w, top.w if top else 0, bot.w if bot else 0)
    nb = Box(W, b.h, b.d)
    nb.add(b, (W - b.w) / 2, 0)
    if top is not None:
        y = b.h + 0.1 * s + top.d
        nb.add(top, (W - top.w) / 2, y)
        nb.h = y + top.h
    if bot is not None:
        y = -b.d - 0.12 * s - bot.h
        nb.add(bot, (W - bot.w) / 2, y)
        nb.d = -(y - bot.d)
    nb.tall = True
    return nb


def vstack(rows, st, gap=0.25, align='center'):
    s = st.size
    W = max(r.w for r in rows) if rows else 0
    ys = []
    y = 0.0
    for i, r in enumerate(rows):
        if i:
            y -= rows[i - 1].d + gap * s + r.h
        ys.append(y)
    top = rows[0].h if rows else 0
    bot = ys[-1] - rows[-1].d if rows else 0
    shift = HAND['axis'] * s - (top + bot) / 2
    box = Box(W, top + shift, -(bot + shift))
    for r, yy in zip(rows, ys):
        x = (W - r.w) / 2 if align == 'center' else 0.0
        box.add(r, x, yy + shift)
    box.tall = len(rows) > 1
    return box


def bigop(ch, st, integral=False):
    s = st.size
    v = LIB.pick(ch, True)
    if v is None:
        return Box(1.0 * s, 1.2 * s, 0.3 * s)
    hgt = (HAND['bigop_display'] if st.display else HAND['bigop_inline']) * s
    if integral:
        hgt *= 1.25
    sc = hgt / (v.top + v.dep)
    cy = HAND['axis'] * s
    ybase = cy - hgt / 2 + v.dep * sc
    it = dict(k='g', v=v, x=0.03 * s, y=ybase, s=sc, sx=1 + rn(0.04), sy=1.0, rot=rn(0.6 * mh('jit_rot')),
              sh=mh('slant') + rn(0.55 * mh('jit_shear')), bold=st.bold, color=st.color, tags=('bigop',))
    b = Box(v.w * sc * it['sx'] + 0.12 * s, cy + hgt / 2, -(cy - hgt / 2))
    b.items.append(it)
    b.tall = st.display
    return b


def want_limits(mode, st):
    """limits above/below the operator?  mode: 'auto' (displays only), 'below' (always), 'side' (never)"""
    if mode == 'below':
        return True
    if mode == 'side':
        return False
    return bool(st.display)


# superscripts that are one small mark written high: placed by their ink at the base's top-right corner, at a
# size of their own (they do not follow sup_min/sup_max, which come from letters and digits)
RAISED_TOKENS = {'*': '*', '\\ast': '*', '\\star': '*', '\\prime': '′', '\\dagger': '†', '\\ddagger': '‡',
                 '\\circ': '°', '\\degree': '°', '°': '°', '†': '†', '‡': '‡'}
RAISED_INK = {'*': 0.7, '′': 0.6, '†': 0.85, '‡': 0.85, '°': 0.4}       # ink height, x-heights of the base


def scale_box(b, k):
    for it in b.items:
        it['x'] *= k
        it['y'] *= k
        if 's' in it:
            it['s'] *= k
    b.w, b.h, b.d = b.w * k, b.h * k, b.d * k
    return b


def raised_box(ch, st):
    """the mark at RAISED_INK x-heights of ink, whatever size it was written in its box"""
    b = glyph_box(ch, 1.0, st.bold, True, st.color, ls=0.04)
    ink = b.h + b.d
    if ink < 0.05:
        return b
    return scale_box(b, RAISED_INK.get(ch, 0.6) * st.size * (1 + rn(mh('jit_size'))) / ink)


def attach(base, sup, sub, primes, st, limits, cls, raised=False):
    s = st.size
    H = HAND
    out = Box(0.0, base.h, base.d)
    out.add(base, 0, 0)
    out.w = base.w
    out.tall = base.tall
    x = base.w
    if primes:
        for i in range(primes):
            g = tag_box(glyph_box('′', s * H['prime_scale'], st.bold, True, st.color, ls=0.03), 'prime')
            dy = (base.h - 1.45 * s) if base.h > 1.25 * s else -0.05 * s
            out.add(g, x - 0.05 * s, dy)
            x += g.w - 0.05 * s
            out.h = max(out.h, g.h + dy)
        out.w = x
    if limits:
        cid = new_cid('lim')
        W = max(base.w, (sup.w if sup else 0), (sub.w if sub else 0))
        nb = Box(W, base.h, base.d)
        nb.add(tag_box(base, cid + ':base'), (W - base.w) / 2, 0)
        if sub is not None:
            y = -base.d - 0.12 * s - sub.h
            nb.add(tag_box(sub, cid + ':sub'), (W - sub.w) / 2, y)
            nb.d = max(nb.d, -(y - sub.d))
        if sup is not None:
            y = base.h + 0.1 * s + sup.d
            nb.add(tag_box(sup, cid + ':sup'), (W - sup.w) / 2, y)
            nb.h = max(nb.h, y + sup.h)
        nb.tall = True
        return nb
    is_op = cls == 'op'
    if sup is not None:
        tag_box(sup, 'sup')
    if sub is not None:
        tag_box(sub, 'sub')
    if raised:      # ink centre a little below the top of the base (x-height at least, a tall base: its top)
        top = min(max(base.h, 1.0 * s), 1.75 * s) if not base.tall else base.h
        up = top - 0.08 * s - 0.5 * (sup.h - sup.d) + rn(0.04) * s
    if sup is not None and sub is not None:
        up = up if raised else max(hp('supsub_up') * s, base.h - 0.55 * sup.h - (0.1 * s))
        if primes:
            up = max(up, 0.95 * s)
        sdn = hp('supsub_dn') * s
        dn = max(sdn, base.d + 0.1 * s if is_op else sdn)
        if up - sup.d - (sub.h - dn) < 0.2 * s:
            dn = sup.d - up + sub.h + 0.2 * s
        out.add(sup, out.w + 0.02 * s, up)
        out.add(sub, base.w + 0.02 * s, -dn)
        out.w = max(out.w + sup.w, base.w + sub.w) + 0.06 * s
        out.h = max(out.h, up + sup.h)
        out.d = max(out.d, dn + sub.d)
    elif sup is not None:
        if not raised:
            up = max(hp('sup_min') * s, base.h - 0.6 * sup.h)
            if not base.tall:
                up = min(up, hp('sup_max') * s)
        if primes:
            up = max(up, 1.0 * s)
        out.add(sup, out.w + 0.02 * s, up)
        out.w += sup.w + 0.06 * s
        out.h = max(out.h, up + sup.h)
    elif sub is not None:
        dn = hp('sub_drop_op' if is_op else 'sub_drop') * s
        out.add(sub, out.w + 0.0 * s, -dn)
        out.w += sub.w + 0.06 * s
        out.d = max(out.d, dn + sub.d)
    return out


def cases_box(rows, st):
    s = st.size
    rows = [(r[0], (hlist([(c, 'ord') for c in r[1:]], st) if len(r) > 1 else None)) for r in rows]
    lw = max(r[0].w for r in rows)
    colx = lw + 1.3 * s
    ys = []
    y = 0.0
    prev = None
    for l, r in rows:
        hh = max(l.h, r.h if r else 0, 1.1 * s)
        dd = max(l.d, r.d if r else 0, 0.4 * s)
        if prev is None:
            y = 0.0
        else:
            y -= max(1.85 * s, prev + hh + 0.3 * s)
        ys.append(y)
        prev = dd
    top = ys[0] + max(rows[0][0].h, 1.2 * s)
    bot = ys[-1] - max(rows[-1][0].d, 0.45 * s)
    mid = (top + bot) / 2
    shift = HAND['axis'] * s - mid
    inner = Box(colx + max((r[1].w if r[1] else 0) for r in rows), top + shift, -(bot + shift))
    for (l, r), yy in zip(rows, ys):
        inner.add(l, 0, yy + shift)
        if r is not None:
            inner.add(r, colx, yy + shift)
    br = scaled_glyph('{', top + shift + 0.1 * s, bot + shift - 0.1 * s, st)
    box = hcat(br, inner, 0.2 * s)
    box.tall = True
    return mark_box(box, 'cases')


def matrix_box(rows, sst, dl, dr, st):
    s = sst.size
    ncol = max(len(r) for r in rows)
    colw = [max((r[j].w if j < len(r) else 0) for r in rows) for j in range(ncol)]
    gapx = 0.9 * s
    W = sum(colw) + gapx * (ncol - 1)
    ys = []
    y = 0.0
    for i, r in enumerate(rows):
        hh = max([c.h for c in r] + [1.0 * s])
        if i:
            pd = max([c.d for c in rows[i - 1]] + [0.3 * s])
            y -= max(1.7 * s, pd + hh + 0.25 * s)
        ys.append(y)
    top = ys[0] + max([c.h for c in rows[0]] + [1.1 * s])
    bot = ys[-1] - max([c.d for c in rows[-1]] + [0.4 * s])
    shift = HAND['axis'] * st.size - (top + bot) / 2
    inner = Box(W, top + shift, -(bot + shift))
    for r, yy in zip(rows, ys):
        x = 0.0
        for j in range(ncol):
            if j < len(r):
                inner.add(r[j], x + (colw[j] - r[j].w) / 2, yy + shift)
            x += colw[j] + gapx
    inner.tall = True
    return mark_box(left_right(dl, inner, dr, st), 'matrix')


def stack_box(rows, st):
    lines = [hlist([(c, 'ord') for c in r], st) if len(r) > 1 else r[0] for r in rows]
    if len(lines) == 1:
        return lines[0]
    return vstack(lines, st, gap=0.35, align='left')


# --------------------------------------------------------------------------- tables
TABLE_ENVS = ('array', 'tabular', 'tabular*', 'tabularx', 'tabulary', 'longtable', 'tabu')
# lengths in a column spec, in x-heights (a 10 pt font: x-height about 1.5 mm, em about 2.2 x-heights)
LEN_XH = {'em': 2.2, 'ex': 1.0, 'cm': 6.6, 'mm': 0.66, 'in': 16.7, 'pt': 0.23, 'bp': 0.23, 'pc': 2.8}
TEXTWIDTH_XH = 40.0        # \textwidth, \linewidth ... in a p{} column: about one cheat-sheet column
FULL_RULES = {'hline': 1.0, 'toprule': 1.5, 'midrule': 1.0, 'bottomrule': 1.5, 'Xhline': 1.5, 'specialrule': 1.0}
PART_RULES = ('cline', 'cmidrule')


def length_xh(src):
    """a TeX length (3cm, 0.3\\textwidth, 12em) in x-heights, or None"""
    t = src.strip()
    m = re.match(r'^([\d.]*)\s*\\(textwidth|linewidth|columnwidth|hsize)$', t)
    if m:
        return (float(m.group(1)) if m.group(1) not in ('', '.') else 1.0) * TEXTWIDTH_XH
    m = re.match(r'^([\d.]+)\s*([a-z]{2})$', t)
    if m and m.group(2) in LEN_XH:
        return float(m.group(1)) * LEN_XH[m.group(2)]
    return None


def _group(src, i):
    """({...} content, index after it) of the brace group at or after i; ('', i) when there is none"""
    n = len(src)
    while i < n and src[i].isspace():
        i += 1
    if i >= n or src[i] != '{':
        return '', i
    depth = 0
    for j in range(i, n):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return src[i + 1:j], j + 1
    return src[i + 1:], n


def parse_colspec(spec):
    """a tabular/array column spec -> (cols, rules): cols [(align 'l'|'c'|'r', wrap width in x-heights or None)];
    rules[k]: how many vertical rules stand before column k (k = len(cols): after the last).  p/m/b{w} and X wrap
    their text; @{..} !{..} >{..} <{..} are dropped; *{n}{..} repeats."""
    cols, rules = [], [0]
    s, i = spec, 0
    while i < len(s):
        c = s[i]
        i += 1
        if c.isspace():
            continue
        if c == '|':
            rules[-1] += 1
        elif c in 'lcrS':
            cols.append(('c' if c == 'S' else c, None))
            rules.append(0)
        elif c in 'LCRJ':                   # tabulary
            cols.append(({'L': 'l', 'C': 'c', 'R': 'r', 'J': 'l'}[c], 12.0))
            rules.append(0)
        elif c in 'pmb':
            w, i = _group(s, i)
            cols.append(('l', length_xh(w) or 12.0))
            rules.append(0)
        elif c == 'X':
            cols.append(('l', 14.0))
            rules.append(0)
        elif c in '@!><':
            _, i = _group(s, i)
        elif c == '*':
            cnt, i = _group(s, i)
            sub, i = _group(s, i)
            try:
                k = int(cnt)
            except ValueError:
                k = 1
            s, i = sub * k + s[i:], 0
    if not cols:
        cols, rules = [('l', None)], [0, 0]
    return cols, rules


def split_top(src, sep):
    """src split at sep where it stands outside braces, $...$ and nested environments (a backslash-escaped sep
    is not a split: '\\\\&'; for sep '\\\\\\\\' only that pair is)"""
    out, cur, depth, env, inmath, i, n = [], [], 0, 0, False, 0, len(src)
    while i < n:
        if src.startswith('\\begin', i):
            env += 1
        elif src.startswith('\\end', i):
            env -= 1
        c = src[i]
        if c == '\\' and i + 1 < n:
            two = src[i:i + 2]
            if two == sep and depth == 0 and env == 0 and not inmath:
                out.append(''.join(cur))
                cur = []
                i += 2
                continue
            cur.append(two)
            i += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        elif c == '$':
            inmath = not inmath
        if src.startswith(sep, i) and depth == 0 and env == 0 and not inmath:
            out.append(''.join(cur))
            cur = []
            i += len(sep)
            continue
        cur.append(c)
        i += 1
    out.append(''.join(cur))
    return out


def take_rules(row):
    """the rule commands at the start of a row's source -> (full rules [weight, ...], partial [(c0, c1, weight)],
    rest of the row)"""
    full, part = [], []
    while True:
        r = row.lstrip()
        m = re.match(r'\\([A-Za-z]+)\*?', r)
        if not m:
            return full, part, r
        name = m.group(1)
        k = m.end()
        if name in FULL_RULES:
            if name in ('specialrule', 'Xhline'):
                for _ in range(1 if name == 'Xhline' else 3):
                    _, k = _group(r, k)
            else:
                k2 = k
                while k2 < len(r) and r[k2].isspace():
                    k2 += 1
                if k2 < len(r) and r[k2] == '[':        # \midrule[1pt]
                    k = r.find(']', k2) + 1 or k
            full.append(FULL_RULES[name])
        elif name in PART_RULES:
            k2 = k
            while k2 < len(r) and r[k2].isspace():
                k2 += 1
            if k2 < len(r) and r[k2] in '[(':           # \cmidrule(lr){2-3}, \cmidrule[1pt]
                close = ']' if r[k2] == '[' else ')'
                k = r.find(close, k2) + 1 or k
            arg, k = _group(r, k)
            mm = re.match(r'\s*(\d+)\s*-\s*(\d+)', arg)
            if mm:
                part.append((int(mm.group(1)) - 1, int(mm.group(2)) - 1, 1.0))
        elif name in ('rowcolor', 'noalign', 'addlinespace', 'arraystretch', 'rule', 'cellcolor', 'vspace'):
            if r[k:k + 1] == '[':
                k = r.find(']', k) + 1 or k
            _, k = _group(r, k)
            if name == 'rowcolor':
                pass
        else:
            return full, part, r
        row = r[k:]


def unescape_cell(src):
    """a hand-written LaTeX text cell -> inline markup: \\textbf{..} -> **..**, \\textit/\\emph/\\text{..} -> ..,
    \\& \\% \\_ \\# -> the character (math in $...$ is kept)"""
    parts = re.split(r'(\$[^$]*\$)', src)
    out = []
    for k, t in enumerate(parts):
        if k % 2 == 0:
            t = re.sub(r'\\textbf\s*\{([^{}]*)\}', r'**\1**', t)
            t = re.sub(r'\\(?:textit|emph|textrm|text|textsf|texttt|textup|mbox)\s*\{([^{}]*)\}', r'\1', t)
            t = re.sub(r'\\([&%_#{}])', r'\1', t).replace('~', ' ')
        out.append(t)
    return ''.join(out)


def text_cell(raw, st, wrap=None):
    """a table cell of text with inline markup ($math$, **bold**, [[colour|text]]) at the table's size, on one line
    or broken into lines of at most wrap x-heights"""
    chunks = para_chunks(unescape_cell(raw).strip(), size=st.size, color=st.color)
    if not chunks:
        return Box(0.0)
    lines = break_lines(chunks, wrap * st.size if wrap else 1e9)
    rows = []
    for ln in lines:
        b = Box(0.0, 0.0, 0.0)
        for x, bx in ln.items:
            b.add(bx, x, 0.0)
            b.w = max(b.w, x + bx.w)
            b.h = max(b.h, bx.h)
            b.d = max(b.d, bx.d)
        b.tall = any(bx.tall for _, bx in ln.items)
        rows.append(b)
    if len(rows) == 1:
        return rows[0]
    out = Box(max(r.w for r in rows), rows[0].h, 0.0)
    y = 0.0
    for i, r in enumerate(rows):
        if i:
            y -= max(rows[i - 1].d + r.h + 0.25 * st.size, STYLE['leading'] * 0.8 * st.size)
        out.add(r, 0.0, y)
    out.d = -(y - rows[-1].d)
    out.tall = True
    return out


def vrule(x, y0, y1, size=1.0, color=(0, 0, 0), thin=None):
    """a vertical line in the writer's pen from y0 up to y1, sliding a little sideways like hrule()"""
    w = (thin if thin is not None else pen()) * size
    L = abs(y1 - y0)
    ts, d = slide(L / size, HAND['line_slide'], HAND['drift_len'])
    ys = y0 + np.sign(y1 - y0 or 1) * ts * size
    xs = x + d * size
    return stroke_item(list(zip(xs, ys)), thick=w, thin=w, color=color)


def table_box(body, spec, st, text=True):
    """a tabular (text cells, text=True) or array (math cells) with its column alignments, vertical rules (| in the
    spec), \\hline / booktabs rules and \\cline / \\cmidrule, \\multicolumn, p{} columns wrapping their text; each
    row as high as its tallest cell.  The rules are drawn in the writer's pen, overshooting the corners a little."""
    s = st.size
    cols, vr = parse_colspec(spec)
    ncol = len(cols)
    rows_src = split_top(body, '\\\\')
    rows, above, partial = [], [], []
    for k, rsrc in enumerate(rows_src):
        rsrc = re.sub(r'^\s*\[[^\]]*\]', '', rsrc) if k else rsrc           # \\[4pt]
        full, part, rest = take_rules(rsrc)
        if not rest.strip() and k == len(rows_src) - 1:
            above.append(full)
            partial.append(part)
            break
        cells, j = [], 0
        for csrc in split_top(rest, '&'):
            span, al, wrap, edge = 1, None, None, None
            m = re.match(r'\s*\\multicolumn\s*', csrc)
            if m:
                ns, q = _group(csrc, m.end())
                sp, q = _group(csrc, q)
                csrc, _ = _group(csrc, q)
                try:
                    span = max(1, int(ns))
                except ValueError:
                    span = 1
                mc, mr = parse_colspec(sp)
                al, wrap, edge = mc[0][0], mc[0][1], (mr[0], mr[-1])
            elif j < ncol:
                al, wrap = cols[j]
            if text:
                bx = text_cell(csrc, st, wrap)
            else:
                bx = hlist(MathParser(csrc).parse_list(st), st) if csrc.strip() else Box(0.0)
            cells.append((bx, j, span, al or 'c', edge))
            j += span
        ncol = max(ncol, j)
        rows.append(cells)
        above.append(full)
        partial.append(part)
    if not rows:
        return Box(0.0)
    while len(above) < len(rows) + 1:
        above.append([])
        partial.append([])
    cols = cols + [('c', None)] * (ncol - len(cols))
    vr = vr + [0] * (ncol + 1 - len(vr))
    ruled = any(vr) or any(above)
    padx = 0.7 * s
    gap_plain = (1.0 if text else 0.9) * s
    # column widths, then multicolumn cells that need more room widen the columns they span
    cw = [0.0] * ncol
    for cells in rows:
        for bx, j, span, al, edge in cells:
            if span == 1:
                cw[j] = max(cw[j], bx.w)

    def inner_gap(k):            # room between column k-1 and k (k = 1..ncol-1)
        return 2 * padx + 0.22 * s * max(0, vr[k] - 1) if vr[k] else gap_plain
    for cells in rows:
        for bx, j, span, al, edge in cells:
            if span > 1:
                have = sum(cw[j:j + span]) + sum(inner_gap(k) for k in range(j + 1, j + span))
                if bx.w > have:                    # spread the extra room over the columns it spans
                    for q in range(j, j + span):
                        cw[q] += (bx.w - have) / span
    left = padx + 0.22 * s * max(0, vr[0] - 1) if vr[0] else 0.0
    right = padx + 0.22 * s * max(0, vr[ncol] - 1) if vr[ncol] else 0.0
    xs = [left]
    for k in range(1, ncol):
        xs.append(xs[-1] + cw[k - 1] + inner_gap(k))
    W = xs[-1] + cw[-1] + right
    # rule positions between columns (x of each of the rules at boundary k)
    def vx(k):
        if k == 0:
            base = 0.0
        elif k == ncol:
            base = W - 0.22 * s * max(0, vr[k] - 1)
        else:
            base = xs[k] - inner_gap(k) / 2 - 0.11 * s * max(0, vr[k] - 1)
        return [base + 0.22 * s * q for q in range(vr[k])]
    # rows: baseline of each, with room for the rules between them
    pady = 0.38 * s if ruled else 0.0
    rh = [max([bx.h for bx, *_ in cells] + [1.3 * s]) for cells in rows]
    rd = [max([bx.d for bx, *_ in cells] + [0.4 * s]) for cells in rows]
    ys, hy = [], []          # baselines; y of the boundary above each row (and below the last)
    y = 0.0
    for i in range(len(rows)):
        nr = len(above[i])
        if i == 0:
            top = 0.0
            y = top - pady - 0.2 * s * max(0, nr - 1) - rh[0]
            hy.append(top)
        else:
            gap = (2 * pady + 0.2 * s * max(0, nr - 1)) if (ruled and (nr or partial[i])) else (0.3 * s if not ruled else 0.12 * s)
            bot_prev = ys[-1] - rd[i - 1]
            y = bot_prev - gap - rh[i]
            hy.append(bot_prev - gap / 2)
        ys.append(y)
    nr = len(above[len(rows)])
    bottom = ys[-1] - rd[-1] - pady - 0.2 * s * max(0, nr - 1)
    hy.append(bottom)
    top0 = 0.0
    shift = HAND['axis'] * s - (top0 + bottom) / 2
    box = Box(W, top0 + shift, -(bottom + shift))
    for cells, yy in zip(rows, ys):
        for bx, j, span, al, edge in cells:
            x0 = xs[j]
            wspan = sum(cw[j:j + span]) + sum(inner_gap(k) for k in range(j + 1, j + span))
            x = x0 + {'l': 0.0, 'c': (wspan - bx.w) / 2, 'r': wspan - bx.w}.get(al, 0.0)
            box.add(bx, x, yy + shift)
    over = 0.12 * s
    col = st.color
    # horizontal rules (full ones overshoot the outer vertical rules a little, as a hand draws a table)
    for i, ws in enumerate(above):
        for q, wgt in enumerate(ws):
            yq = hy[i] + shift - (0.2 * s * q if i < len(rows) else -0.2 * s * q)
            x0 = -over * (1 if vr[0] else 0.3) + rn(0.03) * s
            x1 = W + over * (1 if vr[ncol] else 0.3) + rn(0.03) * s
            box.items.append(hrule(x0, x1, yq, size=s, color=col, thin=pen() * wgt, freehand=False))
        for c0, c1, wgt in partial[i]:
            if 0 <= c0 <= c1 < ncol:
                x0 = xs[c0] - 0.15 * s
                x1 = xs[c1] + cw[c1] + 0.15 * s
                box.items.append(hrule(x0, x1, hy[i] + shift, size=s, color=col, thin=pen() * wgt, freehand=False))
    # vertical rules, broken where a multicolumn cell covers them
    for k in range(ncol + 1):
        if not vr[k]:
            continue
        covered = []
        for i, cells in enumerate(rows):
            covered.append(any(j < k < j + span for _, j, span, _, _ in cells))
        i = 0
        while i < len(rows):
            if covered[i]:
                i += 1
                continue
            i0 = i
            while i < len(rows) and not covered[i]:
                i += 1
            ya = hy[i0] + shift + (over if i0 == 0 else 0.0)
            yb = hy[i] + shift - (over if i == len(rows) else 0.0)
            for xq in vx(k):
                box.items.append(vrule(xq + rn(0.02) * s, yb + rn(0.03) * s, ya + rn(0.03) * s, size=s, color=col))
    box.tall = True
    return mark_box(box, 'table')


def math_atoms(src, st):
    return MathParser(src).parse_list(st)


def math_box(src, st):
    return hlist(math_atoms(src, st), st)


# --------------------------------------------------------------------------- text / paragraphs
def parse_inline(s, bold=False, color=None):
    """-> list of segments (kind, content, bold, color); kind in text/math/code.
    Markup: **bold**, $math$, `code`, [[color|text]], backslash escapes \\$ \\* \\` \\[ \\] \\\\"""
    segs = []
    i = 0
    buf = ''

    def flush():
        nonlocal buf
        if buf:
            segs.append(('text', buf, bold, color))
            buf = ''
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s) and s[i + 1] in '$*`[]\\':
            buf += s[i + 1]
            i += 2
            continue
        if s.startswith('**', i):
            flush()
            bold = not bold
            i += 2
            continue
        if s.startswith('[[', i):
            j = s.find('|', i + 2)
            k = find_close(s, i + 2)
            if j != -1 and k != -1 and j < k:
                flush()
                cname = s[i + 2:j].strip()
                segs.extend(parse_inline(s[j + 1:k], bold, color_by_name(cname)))
                i = k + 2
                continue
        if c == '$':
            j = i + 1
            while j < len(s) and not (s[j] == '$' and s[j - 1] != '\\'):
                j += 1
            flush()
            segs.append(('math', s[i + 1:j], bold, color))
            i = j + 1
            continue
        if c == '`':
            j = s.find('`', i + 1)
            if j == -1:
                j = len(s)
            flush()
            segs.append(('code', s[i + 1:j], bold, color))
            i = j + 1
            continue
        buf += c
        i += 1
    flush()
    return segs


def find_close(s, start):
    depth = 1
    i = start
    while i < len(s) - 1:
        if s.startswith('[[', i):
            depth += 1
            i += 2
            continue
        if s.startswith(']]', i):
            depth -= 1
            if depth == 0:
                return i
            i += 2
            continue
        i += 1
    return -1


def is_cjk(ch):
    """a Han character, kana, or full-width punctuation / form: written one by one, a line may break between them"""
    o = ord(ch)
    return (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x20000 <= o <= 0x2FFFF or 0xF900 <= o <= 0xFAFF or
            0x3000 <= o <= 0x30FF or 0xFF00 <= o <= 0xFFEF or 0x3100 <= o <= 0x312F)


def is_han(ch):
    """a Han character (no kana, no punctuation)"""
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x20000 <= o <= 0x2FFFF or 0xF900 <= o <= 0xFAFF


def is_ideo(ch):
    """a Han character or kana: written in a square of its own (no punctuation)"""
    o = ord(ch) if len(ch) == 1 else 0
    return o > 0 and (is_han(ch) or 0x3041 <= o <= 0x3096 or 0x30A1 <= o <= 0x30FA or 0x3105 <= o <= 0x312F)


def latin_alnum(ch):
    """a letter or digit of an alphabet (Han characters count as alphanumeric to Python, not here)"""
    return ch.isalnum() and not is_cjk(ch)


# a line does not start with these (they stay with the character before) nor end with the openers (W3C clreq)
CJK_NO_START = set('，。、；：？！）」』】》〉〕｝］”’…‥—·・％‰°℃～ー々〻ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮ'
                   ',.;:!?)]}%')
CJK_NO_END = set('（「『【《〈〔｛［“‘([{')
CJK_FULL_PUNCT = set('，。、；：？！')        # written in a corner of their cell: room after them


def cjk_tokens(part):
    """a run of text without spaces that holds CJK -> [(text, has CJK)]: each Han character / kana its own token, a
    Latin run one token; closing punctuation joins the token before it, opening punctuation the token after it"""
    out = []
    for ch in part:
        c = is_cjk(ch)
        end = out[-1][0][-1] if out else ''
        if out and (ch in CJK_NO_START or end in CJK_NO_END or
                    (not c and not out[-1][1] and end not in CJK_FULL_PUNCT)):
            out[-1] = [out[-1][0] + ch, out[-1][1] or (c and ch not in CJK_NO_START)]
            continue
        out.append([ch, c and ch not in CJK_NO_START and ch not in CJK_NO_END])
    return [(t, c or any(is_cjk(x) and x not in CJK_NO_START and x not in CJK_NO_END for x in t)) for t, c in out]


def cjk_gap(a_cjk, b_cjk, a_text, size, math=False):
    """the room before a token after another: between two CJK tokens, between CJK and Latin (math: a formula), plus
    room after full-width punctuation"""
    cj, mx = STYLE['cjk'], STYLE['mixed']
    g = cj['gap'] if (a_cjk and b_cjk) else mx['cjk_math' if math else 'cjk_latin']
    if a_text and a_text[-1] in CJK_FULL_PUNCT:
        g = cj['gap'] + cj['punct']
    return (g + rn(cj['jit_space'])) * size


def word_box(word, size, bold, color):
    """a word: its letters share an offset, a shear and a size.  The offset is the word's own share of the word-level
    wobble; the rest is the line's smooth drift (line_drift), so the two together keep word_dy"""
    box = Box(0.0, 0.0, 0.0)
    play = 0.0 if any(is_ideo(ch) for ch in word) else 1.0     # one Chinese character is no word: cjk_box varies it
    wdy = rn(play * HAND['word_dy'] * math.sqrt(1.0 - min(1.0, max(0.0, HAND['drift_share'])))) * size
    wsh = rn(play * HAND['word_shear'])
    wsize = 1 + rn(play * HAND['word_size'])
    cs = STYLE['cjk']['size']
    prev = ''
    for ch in word:
        if prev and (is_cjk(prev) or is_cjk(ch)):      # a character and the punctuation written with it
            box.w += STYLE['cjk']['gap'] * size
        prev = ch
        g = glyph_box(ch, size * wsize * (cs if is_cjk(ch) else 1.0), bold, False, color)
        for it in g.items:
            it['sh'] += wsh
        box.add(g, box.w, wdy)
        box.w += g.w
        box.h = max(box.h, g.h + wdy)
        box.d = max(box.d, g.d - wdy)
    clip_letter_gaps(box, size * wsize)
    return box


def clip_letter_gaps(box, size):
    """move letters so that the ink gap between two neighbouring letters (or digits) stays inside gap_bounds"""
    b = gap_bounds('letter', size)
    if b is None:
        return
    shift, prev = 0.0, None
    for it in box.items:
        it['x'] += shift
        if it['k'] != 'g':
            prev = None
            continue
        if prev is not None and latin_alnum(prev['v'].ch) and latin_alnum(it['v'].ch):
            g = ink_left(it) - ink_right(prev)
            d = min(b[1], max(b[0], g)) - g
            if d:
                it['x'] += d
                shift += d
        prev = it
    box.w += shift


def clip_word_gap(a, b, gap, size):
    """the gap before box b (after box a) so that the ink gap between the two words stays inside gap_bounds"""
    bd = gap_bounds('word', size)
    ga = [it for it in a.items if it['k'] == 'g']
    gb = [it for it in b.items if it['k'] == 'g']
    if bd is None or not ga or not gb:
        return gap
    ink = a.w - max(ink_right(it) for it in ga) + gap + min(ink_left(it) for it in gb)
    return gap + min(bd[1], max(bd[0], ink)) - ink


def mark_hl(box):
    """mark a box's strokes as highlighted (Canvas draws a highlighter stroke behind each run of them)"""
    for it in box.items:
        it['hl'] = True
    return box


def para_chunks(text, size=1.0, color=None, bold_all=False, key=None, wsalt=None):
    """break text into unbreakable chunks with pre-gaps.
    key (seed, block id, salt): reseed for every part (space, word, inline formula) from key + (part index, word
    salt), so drawing one word anew changes only that word; wsalt(word, nth) -> that word's salt"""
    if color is None:
        color = C('body')
    segs = parse_inline(text)
    chunks = []
    pending_gap = 0.0
    glue = False
    words = False          # the last chunk ends with a word of text (its gap to the next word is clipped)
    last = [False, '']     # the last chunk ends with CJK (and with this text; '' = a formula)
    pidx, occ = [0], {}

    def part_key(word=None):
        if key is None:
            return
        salt = 0
        if word is not None and wsalt is not None:
            occ[word] = occ.get(word, 0) + 1
            salt = wsalt(word, occ[word])
        keyed(*key, pidx[0], salt)
        pidx[0] += 1

    def space_w():
        part_key()
        return (HAND['word_space'] + rn(HAND['word_space_jitter'])) * size
    mode = STYLE.get('bold', 'highlight')
    for kind, content, bold, scol in segs:
        hl = bold and not bold_all and mode == 'highlight'      # written normally, a highlighter stroke behind it
        bold = bold_all or (bold and mode == 'heavy')          # headings stay heavy
        col = scol if scol is not None else color
        if kind in ('text', 'code'):
            parts = re.split(r'( +)', content)
            for part in parts:
                if part == '':
                    continue
                if part.startswith(' '):
                    pending_gap = space_w()
                    glue = False
                    continue
                toks = cjk_tokens(part) if any(is_cjk(ch) for ch in part) else [(part, False)]
                for ti, (tok, cj) in enumerate(toks):
                    part_key(norm_word(tok))
                    wb = word_box(tok, size, bold, col)
                    if hl:
                        mark_hl(wb)
                    after = last[0] or last[1][-1:] in CJK_FULL_PUNCT      # room, and a line may break, after these
                    if glue and chunks and not ti and tok[0] in CJK_NO_START and is_cjk(tok[0]):
                        # punctuation after bold or coloured text or math: it stays with what it follows
                        chunks[-1][0] = hcat(chunks[-1][0], wb, STYLE['cjk']['gap'] * size)
                    elif ti and chunks:                    # a CJK token: a line may break before it
                        chunks.append([wb, cjk_gap(last[0], cj, last[1], size, last[1] == '')])
                    elif glue and chunks and (cj or after):
                        chunks.append([wb, cjk_gap(last[0], cj, last[1], size, last[1] == '')])
                    elif glue and chunks:
                        chunks[-1][0] = hcat(chunks[-1][0], wb, 0.0)
                    elif chunks:
                        g = pending_gap
                        number = len(chunks) == 1 and re.fullmatch(r'\d+(\.\d+)*[.)]?', last[1])
                        if number and bold_all and STYLE['mixed'].get('on'):     # a heading's number
                            g = STYLE['mixed']['number'] * size
                        elif words and not cj and not after:
                            g = clip_word_gap(chunks[-1][0], wb, pending_gap, size)
                        elif cj != last[0] and not (number and bold_all):
                            # a space typed between Chinese and Latin / math (after a heading's number: as typed)
                            g = cjk_gap(last[0], cj, last[1], size, last[1] == '')
                        chunks.append([wb, g])
                    else:
                        chunks.append([wb, 0.0])
                    last[:] = [cj, tok]
                    glue = True
                    words = True
                    pending_gap = 0.0
        else:
            part_key(norm_word(content))
            st = St(size * HAND['math_size'], False, bold, 0, col)
            mc = hchunks(math_atoms(content, st), st)
            if hl:
                for bx, _ in mc:
                    mark_hl(bx)
            for k, (bx, g) in enumerate(mc):
                if k == 0:
                    if chunks and (last[0] or last[1][-1:] in CJK_FULL_PUNCT):     # math after CJK, a space typed
                        chunks.append([bx, cjk_gap(last[0], False, last[1], size, True)])  # or not: its own chunk
                    elif glue and chunks:
                        chunks[-1][0] = hcat(chunks[-1][0], bx, 0.03 * size)
                    else:
                        chunks.append([bx, pending_gap if chunks else 0.0])
                else:
                    chunks.append([bx, g])
            glue = True
            words = False
            last[:] = [False, '']
            pending_gap = 0.0
    return chunks


def line_drift(xs):
    """smooth vertical offsets (x-heights, + = up) of the words of one line at positions xs (x-heights): an AR(1)
    series in x (an Ornstein-Uhlenbeck process) whose memory fades over drift_len, so the line wanders off the
    rule and comes back.  Its spread is the drift's share of word_dy; each value is clipped at TRUNC sigma.
    One draw per word, from the line's own key (render_sheet.draw_item, after the line tilt)."""
    return ar1(xs, HAND['word_dy'] * math.sqrt(min(1.0, max(0.0, HAND['drift_share']))), HAND['drift_len'])


NOM_ASC = 1.75
NOM_DEP = 0.75


class Line:
    def __init__(self, items, indent, asc, dep, nc=None):
        self.items, self.indent, self.asc, self.dep = items, indent, asc, dep
        self.nc = len(items) if nc is None else nc        # how many of the paragraph's chunks it holds


def break_lines(chunks, width, indent_first=0.0, indent=0.0):
    lines = []
    cur = []
    x = 0.0
    ind = indent_first
    avail = width - ind

    def flush():
        nonlocal cur
        asc = NOM_ASC
        dep = NOM_DEP
        for (xx, b) in cur:
            if b.tall:
                asc = max(asc, b.h + 0.1)
                dep = max(dep, b.d + 0.05)
            else:
                asc = max(asc, b.h - 0.2)
                dep = max(dep, b.d - 0.55)
        lines.append(Line(cur, ind, asc, dep, len(cur)))
        cur = []
    for b, gap in chunks:
        if cur and x + gap + b.w > avail:
            flush()
            x = 0.0
            ind = indent
            avail = width - ind
            gap = 0.0
        if not cur:
            gap = 0.0
        if b.w > avail and not cur:       # squeeze an over-wide chunk
            f = avail / b.w
            nb = Box(avail, b.h, b.d)
            nb.tall = b.tall
            for it in b.items:
                it2 = dict(it)
                it2['x'] = it['x'] * f
                it2['marks'] = it.get('marks', ()) + ('squeezed',)
                if it['k'] == 'g':
                    it2['sx'] = it['sx'] * f
                else:
                    it2['pts'] = [(px * f, py) for px, py in it['pts']]
                nb.items.append(it2)
            b = nb
        cur.append((x + gap, b))
        x += gap + b.w
    if cur:
        flush()
    return lines


# --------------------------------------------------------------------------- document model (markup)
def box_opts(src):
    """[box red fill=lightblue] -> {'color': 'red', 'fill': 'lightblue'} (both optional)"""
    o = {}
    for t in src.split():
        if t.startswith('fill='):
            o['fill'] = t[5:]
        elif '=' not in t:
            o['color'] = t
    return o


def row_ratios(src):
    """[row 2:1] / [row 2 1] -> [2.0, 1.0]; [row] / [row 3] -> [] / three equal cells"""
    t = src.replace(':', ' ').split()
    try:
        v = [float(x) for x in t]
    except ValueError:
        warn('unknown_cmd', f'[row {src}]')
        return []
    if len(v) == 1 and ':' not in src:
        return [1.0] * max(1, int(v[0]))
    return [x for x in v if x > 0]


def is_pipe_row(s):
    """a line of a Markdown table: starts and ends with | and has a cell"""
    return len(s) > 2 and s.startswith('|') and s.endswith('|') and not s.startswith('||')


def pipe_cells(row):
    """the cells of a Markdown table row; | inside $...$ or escaped (\\|) stays in the cell"""
    out, cur, inmath, i = [], '', False, 0
    body = row.strip()[1:-1]
    while i < len(body):
        c = body[i]
        if c == '\\' and body[i + 1:i + 2] == '|':
            cur += '|'
            i += 2
            continue
        if c == '$':
            inmath = not inmath
        if c == '|' and not inmath:
            out.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    out.append(cur.strip())
    return out


def pipe_table(rows):
    """Markdown table rows -> the source of a ruled tabular (every cell boxed, a rule under the header when a
    |---| line follows it); alignment from :--, :-:, --: (default left)"""
    cells = [pipe_cells(r) for r in rows]
    sep = [k for k, c in enumerate(cells) if c and all(re.fullmatch(r':?-{1,}:?', x.replace(' ', '')) for x in c)]
    aligns = []
    if sep:
        for x in cells[sep[0]]:
            x = x.replace(' ', '')
            aligns.append('c' if x.startswith(':') and x.endswith(':') else 'r' if x.endswith(':') else 'l')
    body = [c for k, c in enumerate(cells) if k not in sep]
    n = max(len(c) for c in body) if body else 1
    aligns = (aligns + ['l'] * n)[:n]
    src = '\\begin{tabular}{|' + '|'.join(aligns) + '|}\\hline '
    for k, c in enumerate(body):
        c = [x.replace('&', '\\&') for x in c] + [''] * (n - len(c))
        src += ' & '.join(c) + ' \\\\ '
        if k == 0 and sep or k == len(body) - 1:
            src += '\\hline '
    return src + '\\end{tabular}'


def load_blocks(path_or_text, spans=None):
    """Parse the content markup (see references/markup.md) from a file, or from text.
    spans: a list that receives each block's source line range (first, last + 1), 0-based, parallel to the blocks"""
    if os.path.exists(path_or_text):
        text = open(path_or_text, encoding='utf-8').read()
    else:
        text = path_or_text
    return parse_blocks(text, spans)


def ordinal_ids(blocks):
    """element ids 1, 2, 3, ... for the content blocks, None for structural ones (pgap, space, colbreak)"""
    ids, n = [], 0
    for b in blocks:
        if b[0] in CONTENT_KINDS:
            n += 1
            ids.append(n)
        else:
            ids.append(None)
    return ids


def parse_blocks(text, spans=None):
    """the blocks of markup text (load_blocks); spans as there"""
    para = []
    lines = text.split('\n')
    if spans is None:
        spans = []
    spans.clear()
    pstart = [0]

    class _Blocks(list):          # records the source lines of every block as it is appended
        def append(self, b):
            if b[0] == 'para':
                spans.append((pstart[0], i + 1 if hard[0] else i))
            elif b[0] == 'display':
                spans.append((dstart[0], i))
            else:
                spans.append((i, i + 1))
            list.append(self, b)
    blocks = _Blocks()
    hard, dstart = [False], [0]

    def endpara():
        nonlocal para
        if para:
            t = para[0]
            for nx in para[1:]:        # lines join with a space, but not between two CJK characters
                t += ('' if t and nx and is_cjk(t[-1]) and is_cjk(nx[0]) else ' ') + nx
            blocks.append(('para', t))
            para = []
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        s = ln.strip()
        if s.startswith('%%'):           # markup comment
            i += 1
            continue
        if s == '':
            endpara()
            blocks.append(('pgap',))
            i += 1
            continue
        if s in ('[colbreak]', '[columnbreak]'):
            endpara()
            blocks.append(('colbreak',))
            i += 1
            continue
        m = re.match(r'^\[space\s+([\d.]+)\]$', s)
        if m:
            endpara()
            blocks.append(('space', float(m.group(1))))
            i += 1
            continue
        m = re.match(r'^\[(box|row)(\s[^\]]*)?\]$', s)
        if m:                            # [box red fill=yellow] ... [/box]; [row 2:1] ... [next] ... [/row]
            endpara()
            arg = (m.group(2) or '').strip()
            blocks.append(('boxstart', box_opts(arg)) if m.group(1) == 'box' else ('rowstart', row_ratios(arg)))
            i += 1
            continue
        if s in ('[/box]', '[endbox]', '[/row]', '[endrow]', '[next]'):
            endpara()
            blocks.append(({'[next]': 'rownext'}.get(s) or ('boxend' if 'box' in s else 'rowend'),))
            i += 1
            continue
        if ln.startswith('== '):
            endpara()
            blocks.append(('section', ln[3:]))
            i += 1
            continue
        if ln.startswith('-- '):
            endpara()
            blocks.append(('subsec', ln[3:]))
            i += 1
            continue
        if ln.startswith('** '):
            endpara()
            blocks.append(('bhead', ln[3:]))
            i += 1
            continue
        if ln.startswith('* ') or ln.startswith('- '):
            endpara()
            blocks.append(('bullet', ln[2:]))
            i += 1
            continue
        m = re.match(r'^(\d+|[a-z])[.)] (.*)$', ln)
        if m:
            endpara()
            blocks.append(('num', m.group(1), m.group(2)))
            i += 1
            continue
        if is_pipe_row(s):               # a Markdown table: | a | b | rows (a |---|:-:| line sets alignment)
            endpara()
            dstart[0] = i
            rows = []
            while i < len(lines) and is_pipe_row(lines[i].strip()):
                rows.append(lines[i].strip())
                i += 1
            blocks.append(('display', [('center', pipe_table(rows))]))
            continue
        if ln.startswith('$$'):
            endpara()
            dstart[0] = i
            disp = []
            while i < len(lines) and lines[i].startswith('$$'):
                l2 = lines[i]
                if l2.startswith('$$>'):
                    disp.append(('right', l2[3:].strip()))
                elif l2.startswith('$$<'):
                    disp.append(('left', l2[3:].strip()))
                else:
                    disp.append(('center', l2[2:].strip()))
                i += 1
            blocks.append(('display', disp))
            continue
        if s.startswith('[fig '):
            endpara()
            parts = s[1:-1].split()
            opts = {'crop': None, 'trim': True}
            fn = parts[1]
            fracw = 0.8
            for p in parts[2:]:
                if p == 'hand':                 # traced and drawn again in the writer's pen (hwcs_sketch)
                    opts['hand'] = True
                elif p == 'notext':             # ... without the picture's lettering
                    opts['notext'] = True
                elif p.startswith('crop='):
                    opts['crop'] = tuple(int(float(v)) for v in p[5:].split(','))
                elif p.startswith('trim='):
                    opts['trim'] = p[5:] not in ('0', 'false', 'no')
                else:
                    try:
                        fracw = float(p)
                    except ValueError:
                        pass
            blocks.append(('fig', fn, fracw, opts))
            i += 1
            continue
        if s.endswith('\\\\'):            # hard line break: 'text \\' ends the paragraph without a gap
            if not para:
                pstart[0] = i
            para.append(s[:-2].rstrip())
            hard[0] = True
            endpara()
            hard[0] = False
            i += 1
            continue
        if not para:
            pstart[0] = i
        para.append(s)
        i += 1
    endpara()
    return list(blocks)


class Item:
    def __init__(self, kind, **kw):
        self.kind = kind
        self.bid = self.li = self.ck = None
        self.__dict__.update(kw)


FIG_DIRS = ['.']
FIGS = {}


def fig_image(fn, opts=None):
    opts = opts or {}
    key = (fn, opts.get('crop'), opts.get('trim', True))
    if key in FIGS:
        return FIGS[key]
    path = None
    for d in FIG_DIRS:
        p = os.path.join(d, fn)
        if os.path.exists(p):
            path = p
            break
    if path is None:
        raise FileNotFoundError(f'figure {fn!r} not found in {FIG_DIRS}')
    im = Image.open(path)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGBA', im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    im = im.convert('RGB')
    a = np.asarray(im)
    if (a.min(2) >= 248).any():          # near-white (JPEG / generated-image noise) prints as a faint grey box
        a = a.copy()
        a[a.min(2) >= 248] = 255
        im = Image.fromarray(a)
    if opts.get('crop'):
        im = im.crop(opts['crop'])
    elif opts.get('trim', True):
        a = np.asarray(im.convert('L'))
        ys, xs = np.where(a < 245)
        if len(xs):
            p = 4
            im = im.crop((max(0, xs.min() - p), max(0, ys.min() - p), min(a.shape[1], xs.max() + p + 1),
                          min(a.shape[0], ys.max() + p + 1)))
    FIGS[key] = im
    return im


def habit_room(colw):
    """extra line spacing for a writer whose lines wobble/tilt more than the defaults assume.  The word-level wobble
    is two clipped parts, the word's own and the line's drift: together they reach (sqrt(1-s) + sqrt(s)) * word_dy
    (s = drift_share), up to 1.41 times what one part alone reached.  Small for the default habits."""
    D, H = DEFAULT_HAND, HAND
    s = min(1.0, max(0.0, H['drift_share']))
    reach = H['word_dy'] * (math.sqrt(1.0 - s) + math.sqrt(s))
    return (max(0.0, H['line_tilt'] - D['line_tilt']) * colw * 0.7 + 1.5 * max(0.0, reach - D['word_dy'])
            + 1.0 * max(0.0, H['jit_y'] - D['jit_y']) + 2.0 * max(0.0, H['word_size'] - D['word_size']))


# --------------------------------------------------------------------------- edits and keyed randomness
# With block ids (render_sheet.py), every content block, every part of a paragraph (word, space, inline formula) and
# every display line draws from its own generator, keyed by (seed, block id, salt, ...).  Editing one place then
# leaves the draws everywhere else unchanged.  Without ids, one generator runs through the sheet in order (the old
# behaviour, relied on by calibrate.py, plan_template.py, qa.py math, imagegen.py and selftest.py).
CUR_BID = None          # id of the block being shaped ('variant' edits for one block)
FORCE = {}              # {(block id or None, ch): glyph id} from 'variant' edits
KIND_ALIAS = {'subsection': 'subsec', 'heading': 'bhead', 'paragraph': 'para', 'formula': 'display',
              'figure': 'fig', 'numbered': 'num'}
CONTENT_KINDS = ('section', 'subsec', 'bhead', 'para', 'bullet', 'num', 'display', 'fig')


def keyed(*key):
    """reseed the generator from a key and forget the last variant choices (repeat avoidance)"""
    global RNG
    RNG = np.random.default_rng([int(k) % (1 << 32) for k in key])
    if LIB is not None:
        LIB.last = {}


def norm_word(w):
    """a word as edits name it: without surrounding punctuation"""
    return w.strip('.,;:!?()[]"\'$ ') or w


class Look:
    """presentation edits (hwcs/edits.json, see references/edits.md), compiled for the layout.
    Ops whose block id is not in ids are listed in .orphans (index into ops) and not applied."""

    def __init__(self, ops=(), ids=None):
        self.color, self.kcolor, self.scale, self.before, self.after = {}, {}, {}, {}, {}
        self.brk, self.figw, self.salt, self.wsalt, self.force = {}, {}, {}, {}, {}
        self.orphans = []
        known = None if ids is None else set(i for i in ids if i is not None)
        for n, op in enumerate(ops or ()):
            o, i = op.get('op'), op.get('id')
            if i is not None and known is not None and i not in known:
                self.orphans.append(n)
                continue
            if o == 'color':
                if i is not None:
                    self.color[i] = op['color']
                elif op.get('kind'):
                    self.kcolor[KIND_ALIAS.get(op['kind'], op['kind'])] = op['color']
            elif o == 'size':
                self.scale[i] = float(op['scale'])
            elif o == 'space':
                if op.get('before') is not None:
                    self.before[i] = float(op['before'])
                if op.get('after') is not None:
                    self.after[i] = float(op['after'])
            elif o == 'break':
                self.brk[i] = op.get('before', 'column')
            elif o == 'figure':
                self.figw[i] = float(op['width'])
            elif o == 'reroll':
                if op.get('line'):
                    k = (i, '#line', int(op['line']))
                    self.wsalt[k] = self.wsalt.get(k, 0) + 1
                elif op.get('word'):
                    k = (i, norm_word(op['word']), op.get('nth'))
                    self.wsalt[k] = self.wsalt.get(k, 0) + 1
                else:
                    self.salt[i] = self.salt.get(i, 0) + 1
            elif o == 'variant':
                self.force[(i, CHAR_MAP.get(op['char'], op['char']))] = op['glyph']

    def word_salt(self, bid):
        def f(word, nth):
            return self.wsalt.get((bid, word, nth), 0) + self.wsalt.get((bid, word, None), 0)
        return f if any(k[0] == bid for k in self.wsalt) else None

    def line_salt(self, bid, src, j):
        """salt of display line j (0-based): rerolled by its LaTeX source or by {"line": j + 1}"""
        return self.wsalt.get((bid, norm_word(src), None), 0) + self.wsalt.get((bid, '#line', j + 1), 0)


def block_color(look, bid, kind, role):
    c = look.color.get(bid) if bid is not None else None
    c = c or look.kcolor.get(kind)
    return color_by_name(c) if c else C(role)


class Memo:
    """results kept between passes in one process (the editor's live server, render_sheet.Session): an entry
    lives while it was used in one of the last two passes, so undoing a change finds the earlier results too"""

    def __init__(self):
        self.d, self.used, self.prev = {}, set(), set()
        self.hits = self.misses = 0

    def get(self, k):
        v = self.d.get(k)
        if v is None:
            self.misses += 1
        else:
            self.hits += 1
            self.used.add(k)
        return v

    def put(self, k, v):
        self.d[k] = v
        self.used.add(k)

    def done(self):
        keep = self.used | self.prev
        self.d = {k: v for k, v in self.d.items() if k in keep}
        self.prev, self.used = self.used, set()


def shape_key(seed, look):
    """what every block's shape depends on besides the block itself: the seed, the habits, the style, the library
    and the glyph variants chosen for everywhere"""
    lib = (id(LIB), getattr(LIB, 'stamp', None))
    return repr((seed, sorted(HAND.items()), json.dumps(STYLE, sort_keys=True, default=str), lib,
                 sorted((k, v) for k, v in look.force.items() if k[0] is None)))


def block_key(gkey, b, bid, look):
    """a digest of everything one block's shape depends on (shape_blocks with a cache)"""
    k = repr((gkey, b, bid, look.salt.get(bid, 0), look.color.get(bid), look.kcolor.get(b[0]), look.scale.get(bid),
              sorted((kk, v) for kk, v in look.wsalt.items() if kk[0] == bid),
              sorted((kk, v) for kk, v in look.force.items() if kk[0] == bid), look.figw.get(bid)))
    return hashlib.sha1(k.encode('utf-8')).hexdigest()


def shape_blocks(blocks, seed, ids=None, look=None, cache=None):
    """everything about the blocks that does not depend on the column width: words, formulas, marks, figures.
    ids: block ids parallel to blocks (None for structural blocks) - turns on keyed randomness; look: Look();
    cache: a Memo - a block whose shape key (block_key) is in it is not shaped again (its warnings are counted
    again).  Each shape of a numbered block carries its key as 'ck' (render_sheet keeps drawn lines by it)."""
    global RNG, CUR_BID, FORCE
    RNG = np.random.default_rng(seed)
    LIB.last = {}
    look = look or Look()
    FORCE = look.force
    sz = STYLE['sizes']
    shapes = []
    gkey = shape_key(seed, look) if cache is not None else None
    for bi, b in enumerate(blocks):
        k = b[0]
        if k not in CONTENT_KINDS:
            shapes.append({'k': k, 'b': b, 'bi': bi})
            continue
        bid = ids[bi] if ids is not None else None
        ck = None
        if cache is not None and bid is not None:
            ck = block_key(gkey, b, bid, look)
            hit = cache.get(ck)
            if hit is not None:
                sh = dict(hit[0], brk=look.brk.get(bid), before=look.before.get(bid), after=look.after.get(bid))
                for kind, key, n in hit[1]:
                    WARN[kind][key] = WARN[kind].get(key, 0) + n
                shapes.append(sh)
                continue
            w0 = {kind: dict(v) for kind, v in WARN.items()}
        CUR_BID = bid
        salt = look.salt.get(bid, 0)
        key = None
        if bid is not None:
            key = (seed, bid, salt)
            keyed(*key)
        sc = look.scale.get(bid, 1.0) if bid is not None else 1.0
        sh = {'k': k, 'bid': bid, 'sc': sc, 'brk': look.brk.get(bid), 'before': look.before.get(bid),
              'after': look.after.get(bid)}
        ws = look.word_salt(bid) if bid is not None else None
        if k in ('section', 'subsec', 'bhead'):
            role = {'section': 'section', 'subsec': 'subsection', 'bhead': 'bhead'}[k]
            sh['chunks'] = para_chunks(b[1], size=sz[role] * sc, color=block_color(look, bid, k, role),
                                       bold_all=True, key=key, wsalt=ws)
        elif k == 'para':
            sh['chunks'] = para_chunks(b[1], size=sc, color=block_color(look, bid, k, 'body'), key=key, wsalt=ws)
        elif k in ('bullet', 'num'):
            col = block_color(look, bid, k, 'body')
            if k == 'bullet':
                sh['mark'] = glyph_box('•', 1.25 * sc, False, False, col)
                sh['ind'] = 1.15 * sc
                text = b[1]
            else:
                sh['mark'] = word_box(b[1] + '.', sc, False, col)
                sh['ind'] = 1.45 * sc
                text = b[2]
            sh['chunks'] = para_chunks(text, size=sc, color=col, key=key, wsalt=ws)
        elif k == 'display':
            st = St(sc * HAND['math_size'], True, False, 0, block_color(look, bid, k, 'body'))
            boxes = []
            for j, (al, src) in enumerate(b[1]):
                if key:
                    keyed(*key, j, look.line_salt(bid, src, j))
                boxes.append((al, math_box(src, st)))
            sh['boxes'] = boxes
        elif k == 'fig':
            import hwcs_sketch as SK
            if SK.is_sketch(b):                 # drawn by hand: labels written now, strokes at the column width
                sh['sketch'] = SK.shape(b, block_color(look, bid, k, 'body'), sc, key)
            else:
                sh['im'] = fig_image(b[1], b[3])
            sh['frac'] = look.figw.get(bid, b[2]) if bid is not None else b[2]
            sh['file'] = b[1]
        if ck is not None:
            sh['ck'] = ck
            delta = [(kind, key, n - w0[kind].get(key, 0)) for kind, v in WARN.items() for key, n in v.items()
                     if n != w0[kind].get(key, 0)]
            cache.put(ck, (sh, delta))
        shapes.append(sh)
    CUR_BID = None
    if cache is not None:
        cache.done()
    return shapes


def squeeze(bx, width):
    """a box squeezed horizontally to width"""
    f = width / bx.w
    nb = Box(width, bx.h, bx.d)
    nb.tall = bx.tall
    for it in bx.items:
        it2 = dict(it)
        it2['x'] = it['x'] * f
        it2['marks'] = it.get('marks', ()) + ('squeezed',)
        if it['k'] == 'g':
            it2['sx'] = it['sx'] * f
        else:
            it2['pts'] = [(px * f, py) for px, py in it['pts']]
        nb.items.append(it2)
    return nb


SAFE = 0.3              # lines break this far (x-heights) short of the room they are drawn in
BOX_LINE = 0.3          # a [box]'s frame stands this far inside the room around it ...
BOX_INSET = 0.9         # ... and its content this far (on each side, per box it stands in)
BOX_PAD_TOP = 0.5       # room above the first line in a box (its frame's top edge in it)
BOX_PAD_BOT = 0.45      # room below its last line (the bottom edge in it)
ROW_GAP = 1.2           # between the cells of a [row]
MIN_ROOM = 3.0          # the narrowest room lines are broken in (boxes in boxes in a narrow cell)
# where a block's items come from, in order (items' .start: flow() goes on from there in a column of another width)
ST_BRK, ST_BEFORE, ST_HEAD, ST_BODY, ST_RULE, ST_AFTER = range(6)


def items_from_shapes(shapes, colw, warn_squeeze=True, start=None):
    """line breaking, squeezing, figure sizes and gaps for a column width (in x-heights: the lines break at colw, the
    room they are drawn in is colw + SAFE).  Items of content blocks carry .bid (block id or None) and .li (line
    index within the block).  Every item carries .boxes (the [box]es it stands in: (block index, options)) and .start
    (si, (stage, n), li, boxes): where its shape's items start again from it - shape si, from that stage of the
    block (ST_*: n is the chunk / display line it starts at), its line index li, inside those boxes.  start: go on
    from such a point instead of from the first shape."""
    items = []
    si0, sub0, li0, stack0 = start if start is not None else (0, None, 0, ())
    stack = list(stack0)
    si = si0
    n = len(shapes)
    while si < n:
        sh = shapes[si]
        k = sh['k']
        st, c0 = (sub0 if si == si0 and sub0 is not None else (ST_BRK, 0))
        li = li0 if si == si0 else 0
        enter = (si, tuple(stack))
        w = colw - 2 * BOX_INSET * len(stack)
        if w < MIN_ROOM:
            warn('unknown_cmd', '[box or row cell too narrow]')
            w = MIN_ROOM
        LEAD = STYLE['leading'] + habit_room(w)

        def add(it, stage=ST_BRK, at=0, line=None):
            it.start = (enter[0], (stage, at), li if line is None else line, enter[1])
            it.boxes = tuple(stack)
            items.append(it)
            return it
        si += 1
        if k == 'pgap':
            add(Item('gap', h=0.22))
            continue
        if k == 'space':
            add(Item('gap', h=sh['b'][1]))
            continue
        if k == 'colbreak':
            add(Item('colbreak'))
            continue
        if k == 'boxstart':
            stack.append((sh['bi'], tuple(sorted(sh['b'][1].items()))))
            add(Item('gap', h=BOX_PAD_TOP, sticky=True, keep=1, box_start=sh['bi']))
            continue
        if k == 'boxend':
            if stack:
                add(Item('gap', h=BOX_PAD_BOT, box_end=stack[-1][0]))
                stack.pop()
            continue
        if k == 'rowstart':
            j, d, cells, cur = si, 0, [], []
            while j < n:
                kj = shapes[j]['k']
                if kj == 'rowend' and d == 0:
                    break
                if kj == 'rownext' and d == 0:
                    cells.append(cur)
                    cur = []
                else:
                    d += (kj == 'rowstart') - (kj == 'rowend')
                    cur.append(shapes[j])
                j += 1
            cells.append(cur)
            add(row_item(cells, sh['b'][1], w + SAFE, warn_squeeze))
            si = j + 1
            continue
        if k not in CONTENT_KINDS:
            continue
        bid, sc = sh['bid'], sh['sc']
        if sh['brk'] and st <= ST_BRK:
            add(Item('pagebreak' if sh['brk'] == 'page' else 'colbreak'), ST_BRK)
        if sh['before'] and st <= ST_BEFORE:
            add(Item('gap', h=sh['before']), ST_BEFORE)
        new = []                         # (item, stage, n)
        body = c0 if st == ST_BODY else 0
        if st <= ST_BODY:
            if k in ('section', 'subsec', 'bhead', 'para', 'bullet', 'num'):
                chunks = sh['chunks'][body:]
                if k in ('bullet', 'num'):
                    ind = sh['ind']
                    lines = break_lines(chunks, w, indent_first=ind, indent=ind)
                    if body == 0 and lines:
                        lines[0].items.insert(0, (-ind + 0.15 * sc, sh['mark']))
                else:
                    lines = break_lines(chunks, w)
                if st <= ST_HEAD and k in ('section', 'subsec', 'bhead'):
                    new.append((Item('gap', h={'section': 0.55, 'subsec': 0.38, 'bhead': 0.12}[k] * sc), ST_HEAD, 0))
                keep, lead = {'section': (3, 1.18), 'subsec': (2, 1.03), 'bhead': (2, 1.0)}.get(k, (0, 1.0))
                c = body
                for ln in lines:
                    new.append((Item('line', line=ln, keep=keep, lead=LEAD * lead * sc), ST_BODY, c))
                    c += ln.nc
            elif k == 'display':
                boxes = sh['boxes']
                multi = any(al == 'right' for al, _ in boxes)
                for j in range(body, len(boxes)):
                    al, bx = boxes[j]
                    if multi and al == 'center':
                        al = 'left'
                    sq = False
                    if bx.w > w:       # too wide: squeeze horizontally (QA should flag; better to split it)
                        bx = squeeze(bx, w)
                        sq = True
                        if warn_squeeze:
                            warn('unknown_cmd', '[display squeezed to fit column]')
                    new.append((Item('display', box=bx, align=al, pad_top=(0.35 if j == 0 else 0.3) * sc,
                                     pad_bot=(0.35 if j == len(boxes) - 1 else 0.05) * sc, squeezed=sq), ST_BODY, j))
            elif k == 'fig':
                if 'sketch' in sh:
                    import hwcs_sketch as SK
                    bx, _ = SK.build_fit(sh['sketch'], w * sh['frac'])
                    new.append((Item('fig', box=bx, w=bx.w, h=bx.h, file=sh['file']), ST_BODY, 0))
                else:
                    im = sh['im']
                    fw = w * sh['frac']
                    new.append((Item('fig', im=im, w=fw, h=fw * im.size[1] / im.size[0], file=sh['file']), ST_BODY, 0))
        if k == 'section' and st <= ST_RULE:
            new.append((Item('rule', h=0.3, keep=3), ST_RULE, 0))
        for it, stage, at in new:
            it.bid = bid
            it.ck = sh.get('ck')
            if it.kind != 'gap':
                it.li = li
            add(it, stage, at, li)
            if it.kind != 'gap':
                li += 1
        if sh['after'] and st <= ST_AFTER:
            add(Item('gap', h=sh['after']), ST_AFTER)
    return items


def row_item(cells, ratios, room, warn_squeeze=True):
    """a [row]: its cells side by side, each laid out at its own width and stacked from the top; as high as the
    tallest.  Item('row', h, cells=[(x, width, [(y, item)])]) - flow() puts its cells' items in the column"""
    m = max(1, len(cells))
    r = (list(ratios) + [1.0] * m)[:m] if ratios else [1.0] * m
    tot = sum(r)
    avail = max(room - ROW_GAP * (m - 1), (MIN_ROOM + SAFE) * m)
    out, x, H = [], 0.0, 0.0
    for cell, ri in zip(cells, r):
        cw = avail * ri / tot
        placed, y = [], 0.0
        for it in items_from_shapes(cell, cw - SAFE, warn_squeeze):
            if it.kind in ('colbreak', 'pagebreak') or (it.kind == 'gap' and not placed and not
                                                       getattr(it, 'sticky', False)):
                continue
            placed.append((y, it))
            y += item_height(it)
        out.append((x, cw, placed))
        H = max(H, y)
        x += cw + ROW_GAP
    return Item('row', h=H, cells=out)


def settle(it, x, room, frames=()):
    """the items to draw for an item put at x in a room of that width (x-heights): with .dx and .cw (where it is drawn
    and how wide its own room is, inside its boxes) and .frames ([(box, x0, x1, options)]: where the frames of the boxes
    it stands in go).  A [row] gives its cells' items: [(dy, item)]"""
    fr = list(frames)
    for lvl, (b, opts) in enumerate(it.boxes):
        fr.append((b, x + BOX_INSET * lvl + BOX_LINE, x + room - BOX_INSET * lvl - BOX_LINE, dict(opts)))
    d = BOX_INSET * len(it.boxes)
    if it.kind != 'row':
        it.dx, it.cw, it.frames = x + d, max(room - 2 * d, MIN_ROOM + SAFE), tuple(fr)
        return [(0.0, it)]
    out = []
    for cx, cw, placed in it.cells:
        for y, sub in placed:
            out += [(y + dy, s2) for dy, s2 in settle(sub, x + d + cx, cw, fr)]
    return out


def flow(shapes, room, warn_squeeze=True):
    """the items of the shapes put in columns: [[(y, item), ...], ...].  room(ci) -> (width, height, first) of
    column ci in x-heights (first: it starts a page).  Where the next column has another width (regions), the rest
    is laid out again at that width from the item that did not fit (a paragraph breaks into lines again from
    there).  Drawn items get .dx, .cw and .frames (settle())."""
    cols = [[]]
    ends = []                    # (y, width) where each finished column ended
    ci = 0
    W, colh, _ = room(0)
    items = items_from_shapes(shapes, W - SAFE, False)
    y = 0.0
    i = 0

    def nextcol():
        nonlocal ci, W, colh, y
        ends.append((y, W))
        cols.append([])
        ci += 1
        y = 0.0
        w2, colh, _ = room(ci)
        if abs(w2 - W) > 1e-9:
            W = w2
            if i < len(items):
                items[i:] = items_from_shapes(shapes, W - SAFE, False, start=items[i].start)

    def put(it, prev=False):
        """put an item in the column (prev: at the end of the column before)"""
        nonlocal y
        y0, w0 = ends[-1] if prev else (y, W)
        for dy, sub in settle(it, 0.0, w0):
            cols[-2 if prev else -1].append((y0 + dy, sub))
            if warn_squeeze and sub.kind == 'display' and getattr(sub, 'squeezed', False):
                warn('unknown_cmd', '[display squeezed to fit column]')
        if prev:
            ends[-1] = (y0 + item_height(it), w0)
        else:
            y += item_height(it)

    def need_of(i):
        """the room item i needs to stay with what it keeps; a box's top keeps what its first item keeps too"""
        it = items[i]
        need = item_height(it)
        keep = getattr(it, 'keep', 0)
        sticky = getattr(it, 'sticky', False)
        j = i + 1
        c = 0
        while j < len(items) and c < keep:
            nx = items[j]
            if nx.kind in ('colbreak', 'pagebreak'):
                break
            need += item_height(nx)
            if nx.kind in ('line', 'display', 'fig', 'row'):
                c += 1
                if sticky:
                    keep = max(keep, c + getattr(nx, 'keep', 0))
            j += 1
        return need

    while i < len(items):
        it = items[i]
        if it.kind in ('colbreak', 'pagebreak'):
            i += 1
            if cols[-1]:
                nextcol()
            if it.kind == 'pagebreak':
                while not room(ci)[2]:
                    nextcol()
            continue
        sticky = getattr(it, 'sticky', False)
        if getattr(it, 'box_end', None) is not None:      # a box's bottom room stays with its last piece
            if cols[-1]:
                put(it)
            elif len(cols) > 1:
                put(it, prev=True)                         # (a [colbreak] just before the [/box])
            i += 1
            continue
        if it.kind == 'gap' and not cols[-1] and not sticky:
            i += 1
            continue
        if y + need_of(i) > colh and cols[-1]:
            nextcol()
            if it.kind == 'gap' and not sticky:
                i += 1
                continue
            it = items[i]
        put(it)
        i += 1
    while len(cols) > 1 and not cols[-1]:        # room left over (a gap that did not fit) is not a column
        cols.pop()
    return cols


def box_frames(col):
    """the frames to draw in one column of placed items [(y, item)]: [(box, level, x0, x1, y0, y1, top, bottom,
    opts)] in x-heights from the column's corner; a box broken over columns gets a frame in each, open where it goes
    on"""
    seen = {}
    for y, it in col:
        for lvl, (b, x0, x1, opts) in enumerate(getattr(it, 'frames', ())):
            f = seen.setdefault(b, {'lvl': lvl, 'x0': x0, 'x1': x1, 'y0': y, 'y1': y, 'top': False, 'bot': False,
                                    'opts': opts})
            f['y0'] = min(f['y0'], y)
            f['y1'] = max(f['y1'], y + item_height(it))
            if getattr(it, 'box_start', None) == b:
                f['top'] = True
            if getattr(it, 'box_end', None) == b:
                f['bot'] = True
    return [(b, f['lvl'], f['x0'], f['x1'], f['y0'], f['y1'], f['top'], f['bot'], f['opts']) for b, f in seen.items()]


def frame_box(x0, x1, y0, y1, top, bot, color, fill=None):
    """a hand-drawn frame (x-heights, y up; y0 the top), its corners crossing a little like a hand's; open at the
    top / bottom where the box goes on in another column.  fill: a highlighter wash inside"""
    b = Box()
    over = 0.16
    if fill:
        import hwcs_sketch as SK
        B = SK.Builder(pen())
        poly = np.array([(x0, y1), (x1, y1), (x1, y0), (x0, y0)], float)
        SK.wash(B, [('base', poly)], SK.colour(fill))
        b.items += B.box.items
    if top:
        b.items.append(hrule(x0 - over + rn(0.05), x1 + over + rn(0.05), y0 + rn(0.03), 1.0, color, freehand=False))
    if bot:
        b.items.append(hrule(x0 - over + rn(0.05), x1 + over + rn(0.05), y1 + rn(0.03), 1.0, color, freehand=False))
    ya, yb = y0 + (over if top else 0.0), y1 - (over if bot else 0.0)
    for x in (x0, x1):
        b.items.append(vrule(x + rn(0.03), yb, ya, 1.0, color))
    return b


def build_items(blocks, colw, seed, ids=None, look=None):
    return items_from_shapes(shape_blocks(blocks, seed, ids, look), colw)


def line_base(it):
    """a text line's baseline below the top of its space.  Lines set closer than usual ("leading") share what is
    missing between the room above and below, so the first line under a heading's rule or a table keeps clear of it"""
    tight = max(0.0, NOM_ASC + NOM_DEP + 0.25 - it.lead)
    return item_height(it) - max(NOM_DEP, it.line.dep) - 0.12 + 0.6 * tight


def item_height(it):
    if it.kind in ('gap', 'rule'):
        return it.h
    if it.kind == 'line':
        ln = it.line
        # lines closer than NOM_ASC + NOM_DEP + 0.25 only when "leading" asks for it; a tall formula keeps its room
        return max(it.lead, min(it.lead, NOM_ASC + NOM_DEP + 0.25) + ln.asc - NOM_ASC + ln.dep - NOM_DEP)
    if it.kind == 'display':
        return it.pad_top + it.box.h + it.box.d + it.pad_bot
    if it.kind == 'fig':
        return it.h + 0.7
    if it.kind == 'row':
        return it.h
    return 0


# --------------------------------------------------------------------------- rendering
def _morph(A, r, grow):
    if r <= 0:
        return A
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.dilate(A, k) if grow else cv2.erode(A, k)


def src_alpha(v, dw=0.0):
    """Glyph alpha, padded BEFORE rotation / shear (unpadded glyphs lose crossbars and edges), with its strokes
    made dw source pixels wider (negative: narrower; whole and fractional pixels: a blend of two radii)."""
    key = ('w', dw)
    if key not in v.cache:
        r = abs(dw) / 2.0
        grow = dw > 0
        pad = (int(math.ceil(r)) if grow else 0) + 1 + max(4, int(0.1 * v.ppu))
        A = cv2.copyMakeBorder(v.A, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
        if r > 0:
            r0 = int(math.floor(r))
            f = r - r0
            A0 = _morph(A, r0, grow)
            A = A0 if f < 1e-3 else A0 * (1 - f) + _morph(A, r0 + 1, grow) * f
            if grow and r >= 1:
                A = cv2.GaussianBlur(A, (3, 3), 0.6)
        v.cache[('pad', dw)] = pad
        v.cache[key] = A
    return v.cache[key], v.cache[('pad', dw)]


def stroke_change(v, k, bold):
    """source-pixel width change for a glyph drawn at k output px per source px: 'even' pen keeps the writer's one
    pen width (LIB.pen x-heights at the body size) whatever the glyph's own size or how large the writer wrote this
    variant; heavy bold is BOLD_PEN pens"""
    if (STYLE.get('pen') != 'even' and not STYLE.get('pen_mm')) or not getattr(LIB, 'pen', None):
        return round(0.09 * v.ppu) if bold else 0.0        # the old fixed dilation (radius 0.045 x-heights)
    w = var_pen(v)
    if not w:
        return round(0.09 * v.ppu) if bold else 0.0
    q = (w / v.ppu_src) / LIB.pen                          # this variant's pen against the writer's usual one
    f = BOLD_PEN if bold else 1.0
    target = LIB.pen * PEN_F * CUR_XH * f * q ** PEN_KEEP / k
    hi = max((2.0 if bold else 1.0) * w, (PEN_F * f - 1.0) * 1.15 * w) + 1.0     # "pen_mm" may ask for much more
    lo = -(0.65 if PEN_F < 1.0 else 0.45) * w
    dw = min(max(target - w, lo), hi)
    if abs(dw) < 0.06 * w:
        return 0.0
    return round(dw * 4) / 4


class Canvas:
    def __init__(self, W, H, XH):
        self.W, self.H, self.XH = W, H, XH
        self.layers = {}
        self.dirty = {}               # per layer: [x0, y0, x1, y1] of everything drawn into it
        self.rgb = np.full((H, W, 3), 255, np.uint8)
        self.marks = {}               # highlighter layers (colour -> (alpha, box)): under the ink, multiplied
        self.hl = []                  # highlighted strokes drawn and not yet highlighted: (x0, x1, Y, size) page px

    def layer(self, color):
        color = tuple(color) if color is not None else (0, 0, 0)
        if color not in self.layers:
            self.layers[color] = np.zeros((self.H, self.W), np.uint8)
            self.dirty[color] = [self.W, self.H, 0, 0]
        return self.layers[color]

    def blend(self, color, x0, y0, patch):
        ph, pw = patch.shape
        x1, y1 = x0 + pw, y0 + ph
        cx0, cy0 = max(0, x0), max(0, y0)
        cx1, cy1 = min(self.W, x1), min(self.H, y1)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        L = self.layer(color)
        d = self.dirty[tuple(color) if color is not None else (0, 0, 0)]
        d[0], d[1], d[2], d[3] = min(d[0], cx0), min(d[1], cy0), max(d[2], cx1), max(d[3], cy1)
        sub = patch[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        np.maximum(L[cy0:cy1, cx0:cx1], sub, out=L[cy0:cy1, cx0:cx1])

    def glyph(self, it, X, Y):
        """X,Y: page px of the box origin (baseline).  The placement is plain float arithmetic: numpy's overhead
        on 2x2 matrices was a third of the drawing time."""
        v = it['v']
        XH = self.XH
        k = XH * it['s'] / v.ppu
        global CUR_XH
        CUR_XH = XH
        A, pad = src_alpha(v, stroke_change(v, k, it['bold']))
        kx, ky = k * it['sx'], k * it['sy']
        h0, w0 = A.shape
        tw, th = max(1, int(round(w0 * kx))), max(1, int(round(h0 * ky)))
        Ar = cv2.resize(A, (tw, th), interpolation=cv2.INTER_AREA if kx < 1 else cv2.INTER_LINEAR)
        fx, fy = tw / w0, th / h0
        vb = (v.base + pad) * fy
        cx = tw / 2.0
        ax = X + (it['x']) * XH + cx - pad * fx
        ay = Y - it['y'] * XH
        th_r = math.radians(it['rot'])
        c, s = math.cos(th_r), math.sin(th_r)
        shv = it['sh']
        m00, m01, m10, m11 = c, -c * shv - s, s, -s * shv + c          # rotation @ shear [[1, -sh], [0, 1]]
        xs, ys = [], []
        for qx, qy in ((0.0, 0.0), (tw, 0.0), (0.0, th), (tw, th)):     # the corners, about the anchor (cx, vb)
            dx, dy = qx - cx, qy - vb
            xs.append(m00 * dx + m01 * dy + ax)
            ys.append(m10 * dx + m11 * dy + ay)
        px0, py0 = int(math.floor(min(xs))) - 1, int(math.floor(min(ys))) - 1
        px1, py1 = int(math.ceil(max(xs))) + 1, int(math.ceil(max(ys))) + 1
        Mf = np.array([[m00, m01, ax - px0 - (m00 * cx + m01 * vb)],
                       [m10, m11, ay - py0 - (m10 * cx + m11 * vb)]], np.float32)
        patch = cv2.warpAffine(Ar, Mf, (px1 - px0, py1 - py0), flags=cv2.INTER_LINEAR, borderValue=0)
        np.clip(patch, 0, 1, out=patch)
        patch *= 255
        self.blend(it['color'], px0, py0, patch.astype(np.uint8))

    def stroke(self, it, X, Y):
        from hwcs_synth import catmull, resample
        XH = self.XH
        pts = np.array([(X + px * XH, Y - py * XH) for px, py in it['pts']], float)
        if it.get('wash'):                    # colouring in with a highlighter (a figure's filled shape)
            self.wash(it['color'], pts, it['thick'] * XH)
            return
        P = resample(catmull(pts, 16), 0.7) if len(pts) >= 2 else pts
        SSf = 3
        thick, thin = it['thick'] * XH * PEN_F, it['thin'] * XH * PEN_F
        x0, y0 = int(P[:, 0].min() - thick * 2 - 3), int(P[:, 1].min() - thick * 2 - 3)
        x1, y1 = int(P[:, 0].max() + thick * 2 + 3), int(P[:, 1].max() + thick * 2 + 3)
        can = np.zeros(((y1 - y0) * SSf, (x1 - x0) * SSf), np.uint8)
        d = np.diff(P, axis=0)
        L = np.linalg.norm(d, axis=1) + 1e-9
        dirs = np.vstack([d / L[:, None], (d / L[:, None])[-1:]])
        down = np.clip(dirs[:, 1], 0, 1)
        w = thin + (thick - thin) * down ** 0.8
        cum = np.r_[0, np.cumsum(L)]
        tot = cum[-1] + 1e-9
        ta = np.clip(cum / max(2.0, 0.1 * tot), 0, 1)
        tb = np.clip((tot - cum) / max(2.0, 0.15 * tot), 0, 1)
        w = w * (0.85 + 0.15 * ta) * (0.8 + 0.2 * tb)     # a pen: the ends stay round, a little lighter
        F = 16                                            # sub-pixel centres and radii (cv2 shift=4)
        for (px, py), ww in zip(P, w):
            cv2.circle(can, (int(round((px - x0) * SSf * F)), int(round((py - y0) * SSf * F))),
                       max(F, int(round(ww * SSf / 2 * F))), 255, -1, cv2.LINE_AA, 4)
        patch = cv2.resize(can, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        self.blend(it['color'], x0, y0, patch)

    def draw_box(self, box, X, Y):
        run = None
        for it in box.items:
            if it['k'] == 'g':
                self.glyph(it, X, Y)
            else:
                self.stroke(it, X, Y)
            if it.get('hl'):
                yb = it.get('hl_y')                  # a figure's label: its own baseline in the box
                if it['k'] == 'g':
                    a, b, sz = ink_left(it), ink_right(it), it['s']
                else:
                    xs = [px for px, _ in it['pts']]
                    a, b, sz = min(xs), max(xs), None
                if run is not None and yb is not None and run[3] and abs(yb - run[3][-1]) > 0.3:
                    self._hl_add(run, X, Y)          # another of the figure's labels
                    run = None
                if run is None:
                    run = [a, b, [], []]
                run[0], run[1] = min(run[0], a), max(run[1], b)
                if sz:
                    run[2].append(sz)
                if yb is not None:
                    run[3].append(yb)
            elif it['k'] == 'g':
                if run is not None:
                    self._hl_add(run, X, Y)
                    run = None
                if self.hl and self.hl[-1] is not None:
                    self.hl.append(None)              # words not highlighted end the run
        if run is not None:
            self._hl_add(run, X, Y)

    def _hl_add(self, run, X, Y):
        a, b, ss, ys = run
        yb = float(np.median(ys)) if ys else 0.0
        self.hl.append((X + a * self.XH, X + b * self.XH, Y - yb * self.XH, float(np.median(ss)) if ss else 1.0))

    def highlight(self):
        """draw a highlighter stroke behind each run of highlighted words drawn since the last call (one stroke for
        neighbouring words on one baseline).  render_sheet calls it after every line; compose() after the rest."""
        hl, self.hl = self.hl, []
        runs, brk = [], True
        for e in hl:
            if e is None:
                brk = True
                continue
            r = runs[-1] if runs else None
            if (not brk and 0 <= e[0] - r[-1][1] < 4.0 * self.XH * e[3]
                    and abs(e[2] - r[-1][2]) < 0.6 * self.XH * e[3]):
                r.append(e)
            else:
                runs.append([e])
            brk = False
        col = C('highlight')
        for r in runs:
            self.band(col, r[0][0], r[-1][1], r[0][2], r[-1][2], max(e[3] for e in r))

    def band(self, col, xa, xb, ya, yb, size):
        """one highlighter stroke from page x xa to xb along the baselines ya (at xa) .. yb (at xb): a chisel tip,
        a little tilted and wavy, a little streaky, ink pooled at its edges and where it starts and stops"""
        XH = self.XH
        rng = np.random.default_rng([int(xa) & 0xffffffff, int(ya) & 0xffffffff, int(xb - xa) & 0xffff])
        top, bot = (1.2 + rng.normal(0, 0.04)) * size * XH, (0.3 + rng.normal(0, 0.03)) * size * XH
        hgt = top + bot
        x0 = xa - (0.16 + rng.normal(0, 0.05)) * XH
        x1 = xb + (0.14 + rng.normal(0, 0.06)) * XH
        L = max(x1 - x0, 0.5 * XH)
        slope = (yb - ya) / max(xb - xa, 1.0) + math.tan(math.radians(rng.normal(0, 0.5)))
        cy0 = ya - (top - bot) / 2 + rng.normal(0, 0.04) * XH       # the stroke's centre at x0
        lean = 0.22 * hgt                                             # chisel ends lean like '/'
        pad = int(lean + 0.2 * hgt + 3)
        gx0, gx1 = int(math.floor(x0)) - pad, int(math.ceil(x0 + L)) + pad
        ylo, yhi = cy0 + min(0.0, slope * L), cy0 + max(0.0, slope * L)
        gy0, gy1 = int(math.floor(ylo - hgt / 2)) - pad, int(math.ceil(yhi + hgt / 2)) + pad
        w, h = gx1 - gx0, gy1 - gy0
        if w <= 2 or h <= 2:
            return
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        xx += gx0
        yy += gy0
        t = xx - x0                                           # along the stroke
        v = yy - (cy0 + slope * t)                            # across it (+ = down)

        def wave(amp, per):                                   # smooth noise along the stroke
            k = max(2, int(L / (per * XH)) + 3)
            knots = rng.normal(0, amp, k)
            return np.interp(np.clip(t, 0, L) / L * (k - 1), np.arange(k), knots).astype(np.float32)
        half = hgt / 2 + wave(0.035 * XH, 1.6)
        v = v - wave(0.03 * XH, 2.4)
        u = t + lean * v / (hgt / 2) * 0.5                   # chisel ends: lines leaning like '/'
        soft = max(0.6, 0.012 * XH)
        inside = (np.clip((half - np.abs(v)) / soft + 0.5, 0, 1) * np.clip(u / soft + 0.5, 0, 1)
                  * np.clip((L - u) / soft + 0.5, 0, 1))
        k_s = max(4, int(hgt / max(1.0, 0.06 * XH)))          # streaks along the stroke (the felt's fibres)
        streak = np.interp((v + hgt / 2) / hgt * (k_s - 1), np.arange(k_s), rng.normal(0, 0.06, k_s)).astype(np.float32)
        edge = np.clip(1 - (half - np.abs(v)) / (0.12 * hgt), 0, 1)
        ends = np.exp(-np.clip(u, 0, None) / (0.25 * hgt)) * 0.35 + np.exp(-np.clip(L - u, 0, None) / (0.25 * hgt)) * 0.2
        a = (0.72 + rng.normal(0, 0.03)) * (1 + streak + 0.12 * edge + ends * 0.35)
        A = np.clip(a * inside, 0, 1)
        self._mark(col, gx0, gy0, (A * 255 + 0.5).astype(np.uint8))

    def wash(self, col, P, width):
        """a highlighter run along the page points P (back and forth over a shape), width px wide: its own layer
        under the ink, like a highlighted word"""
        if len(P) < 2:
            return
        r = width / 2
        x0, y0 = int(P[:, 0].min() - r - 2), int(P[:, 1].min() - r - 2)
        x1, y1 = int(P[:, 0].max() + r + 3), int(P[:, 1].max() + r + 3)
        F = 2
        q = np.round((P - [x0, y0]) * F).astype(np.int32)
        acc = np.zeros(((y1 - y0) * F, (x1 - x0) * F), np.float32)
        th = max(1, int(round(width * F)))
        for i in range(len(q) - 1):                  # each pass on its own: where two overlap it is darker
            can = np.zeros_like(acc, dtype=np.uint8)
            cv2.line(can, tuple(int(v) for v in q[i]), tuple(int(v) for v in q[i + 1]), 255, th, cv2.LINE_AA)
            a = can.astype(np.float32) * (0.45 / 255)
            acc = 1 - (1 - acc) * (1 - a)
        patch = cv2.resize((acc * 255 + 0.5).astype(np.uint8), (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        self._mark(col, x0, y0, patch)

    def _mark(self, col, x0, y0, patch):
        ph, pw = patch.shape
        cx0, cy0 = max(0, x0), max(0, y0)
        cx1, cy1 = min(self.W, x0 + pw), min(self.H, y0 + ph)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        col = tuple(col)
        if col not in self.marks:
            self.marks[col] = (np.zeros((self.H, self.W), np.uint8), [self.W, self.H, 0, 0])
        M, d = self.marks[col]
        d[0], d[1], d[2], d[3] = min(d[0], cx0), min(d[1], cy0), max(d[2], cx1), max(d[3], cy1)
        np.maximum(M[cy0:cy1, cx0:cx1], patch[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0], out=M[cy0:cy1, cx0:cx1])

    def _marked(self, out):
        """the highlighter layers multiplied into out (a highlighter darkens what is under it; ink stays on top)"""
        for col, (M, (x0, y0, x1, y1)) in self.marks.items():
            if x1 <= x0 or y1 <= y0:
                continue
            m = M[y0:y1, x0:x1]
            on = m > 0                    # only where there is highlighter: elsewhere f = 1 changes nothing
            a = m[on].astype(np.float32)[:, None] / 255.0
            f = 1.0 - a * (1.0 - np.array(col, np.float32) / 255.0)
            o = out[y0:y1, x0:x1]
            o[on] = np.clip(o[on] * f + 0.5, 0, 255).astype(out.dtype)
        return out

    def image(self, im, x, y, w, h):
        im2 = im.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
        a = np.asarray(im2)
        y0, x0 = int(y), int(x)
        hh, ww = a.shape[:2]
        hh, ww = min(hh, self.H - y0), min(ww, self.W - x0)
        self.rgb[y0:y0 + hh, x0:x0 + ww] = np.minimum(self.rgb[y0:y0 + hh, x0:x0 + ww], a[:hh, :ww])

    def paste(self, r, ox, oy):
        """draw a Raster (what a Recorder recorded) with its origin at whole pixels (ox, oy): exactly what drawing
        the item here would have done (max-blending is order-free; highlighter strokes go to their layers under
        the ink; figures as in image())"""
        for col, (x0, y0, A) in r.layers.items():
            self.blend(col, x0 + ox, y0 + oy, A)
        for col, (x0, y0, A) in r.marks.items():
            self._mark(col, x0 + ox, y0 + oy, A)
        for x0, y0, a in r.figs:
            x0, y0 = x0 + ox, y0 + oy
            hh, ww = a.shape[:2]
            hh, ww = min(hh, self.H - y0), min(ww, self.W - x0)
            self.rgb[y0:y0 + hh, x0:x0 + ww] = np.minimum(self.rgb[y0:y0 + hh, x0:x0 + ww], a[:hh, :ww])

    def compose(self):
        """the page: every colour layer blended over the white page and the figures, in integers and only inside
        the box each layer was drawn in.  For one layer this is exactly round(out * (1 - a) + colour * a), as the
        float blend (compose_float) gives; where two colours overlap a value can differ by 1 from it.
        Highlighter strokes go under all the ink."""
        self.highlight()
        out = self._marked(self.rgb.copy())
        for col, L in self.layers.items():
            x0, y0, x1, y1 = self.dirty[col]
            if x1 <= x0 or y1 <= y0:
                continue
            a = L[y0:y1, x0:x1]
            o = out[y0:y1, x0:x1]
            X = cv2.multiply(o, cv2.merge([255 - a] * 3), dtype=cv2.CV_16U)        # out * (255 - a)
            if any(col):
                X = cv2.add(X, cv2.multiply(cv2.merge([a] * 3), tuple(float(c) for c in col) + (0.0,),
                                            dtype=cv2.CV_16U))                  # + colour * a
            o[...] = cv2.multiply(X, 1, scale=1 / 255.0, dtype=cv2.CV_8U)           # / 255, rounded
        return out

    def compose_float(self):
        """the earlier float blend of compose() (for tests)"""
        self.highlight()
        out = self._marked(self.rgb.copy()).astype(np.float32)
        for col, L in self.layers.items():
            a = L.astype(np.float32)[..., None] / 255.0
            out = out * (1 - a) + np.array(col, np.float32) * a
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)


class Raster:
    """what one layout item draws, relative to its origin: per colour (x0, y0, alpha), the same for its highlighter
    strokes (marks), and the figures' pixels"""

    def __init__(self, layers, figs, marks=None):
        self.layers, self.figs, self.marks = layers, figs, marks or {}

    def ink(self, thr=60):
        """(x0, y0, mask): where the item's ink is darker than thr (qa.find_collisions' test), or None"""
        if not self.layers:
            return None
        bx = [(x0, y0, x0 + A.shape[1], y0 + A.shape[0]) for x0, y0, A in self.layers.values()]
        X0, Y0 = min(b[0] for b in bx), min(b[1] for b in bx)
        X1, Y1 = max(b[2] for b in bx), max(b[3] for b in bx)
        m = np.zeros((Y1 - Y0, X1 - X0), bool)
        for x0, y0, A in self.layers.values():
            m[y0 - Y0:y0 - Y0 + A.shape[0], x0 - X0:x0 - X0 + A.shape[1]] |= A > thr
        return X0, Y0, m


class Recorder(Canvas):
    """a canvas without edges that keeps what is drawn on it, for drawing it again elsewhere (Canvas.paste)"""

    def __init__(self, XH):
        self.XH = XH
        self.ops, self.figs, self.mops = [], [], []
        self.hl = []

    def blend(self, color, x0, y0, patch):
        self.ops.append((tuple(color) if color is not None else (0, 0, 0), x0, y0, patch))

    def _mark(self, col, x0, y0, patch):
        self.mops.append((tuple(col), x0, y0, patch))

    def image(self, im, x, y, w, h):
        im2 = im.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
        self.figs.append((int(x), int(y), np.asarray(im2)))

    def raster(self):
        """what was drawn (highlighter strokes still pending are drawn first), each colour flattened into one patch"""
        self.highlight()
        return Raster(self.flat(self.ops), self.figs, self.flat(self.mops))

    @staticmethod
    def flat(ops):
        boxes = {}
        for col, x0, y0, p in ops:
            b = boxes.get(col)
            x1, y1 = x0 + p.shape[1], y0 + p.shape[0]
            boxes[col] = (x0, y0, x1, y1) if b is None else (min(b[0], x0), min(b[1], y0), max(b[2], x1),
                                                              max(b[3], y1))
        layers = {col: (b[0], b[1], np.zeros((b[3] - b[1], b[2] - b[0]), np.uint8)) for col, b in boxes.items()}
        for col, x0, y0, p in ops:
            X0, Y0, A = layers[col]
            sub = A[y0 - Y0:y0 - Y0 + p.shape[0], x0 - X0:x0 - X0 + p.shape[1]]
            np.maximum(sub, p, out=sub)
        return layers
