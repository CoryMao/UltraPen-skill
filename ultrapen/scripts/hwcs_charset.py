"""Character set of the handwriting template + per-character metric classes.

The template asks for every glyph the engine can typeset.  Frequent glyphs get several copies
(spread over different pages so the copies come out naturally different, not traced)."""


def is_han(ch):
    """Unified ideographs, extensions A through I and compatibility ideographs."""
    n = ord(ch)
    return (0x3400 <= n <= 0x4DBF or 0x4E00 <= n <= 0x9FFF or 0xF900 <= n <= 0xFAFF
            or 0x20000 <= n <= 0x2A6DF or 0x2A700 <= n <= 0x2EE5F
            or 0x2F800 <= n <= 0x2FA1F or 0x30000 <= n <= 0x323AF)


# Square body in x-heights, slightly taller than a capital, with room below the baseline.
CELL_SIZE, CELL_TOP = 1.8, 1.6
OPEN = '（《【「『“‘'
CLOSE = '，。！？；：、）》】」』”’'
CJK_PUNCT = OPEN + CLOSE


def is_cjk_punct(ch):
    return ch in CJK_PUNCT


def is_cjk(ch):
    return is_han(ch) or is_cjk_punct(ch)


LOWER = 'abcdefghijklmnopqrstuvwxyz'
UPPER = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
DIGITS = '0123456789'
PUNCT_FREQ = ".,;:()[]{}-=+|'*/<>"
PUNCT_RARE = '!?"\\_&%#@~^$'
MATH_FREQ = '≤≥≠≈→←⇒⟺∈∀∃×·∞∂∇∫Σ′±∼∝⊥∪∩'
MATH_RARE = '≡↔⇐↦∉⊂⊆∅¬∧∨÷≻≺⊕⊗∘⟨⟩⌊⌋⌈⌉ℓℝℕℤ𝔼ℙ°'
GREEK_LOWER = 'αβγδεζηθκλμνξπρστφχψω'
GREEK_UPPER = 'ΓΔΘΛΞΠΦΨΩ'
EXTRA_LOWER = 'etaoinsrhl'          # most frequent letters get a 4th copy


def template_sequence():
    r1 = LOWER + DIGITS + UPPER + PUNCT_FREQ + GREEK_LOWER + MATH_FREQ
    r3 = LOWER + DIGITS + PUNCT_RARE + MATH_RARE + GREEK_UPPER + EXTRA_LOWER
    return list(r1) + list(r1) + list(r3)


ALL_CHARS = sorted(set(template_sequence()))

# Sheet-driven templates (plan_template.py) always include this base set: it is cheap, and with it later
# edits of the sheet or the next course rarely need another writing session.
BASE_SET = LOWER + UPPER + DIGITS + ".,;:()-=+'/"
_ORDER = LOWER + DIGITS + UPPER + PUNCT_FREQ + PUNCT_RARE + GREEK_LOWER + GREEK_UPPER + MATH_FREQ + MATH_RARE


def sort_key(ch):
    """template order: lower case, digits, upper case, punctuation, Greek, math, then anything else"""
    i = _ORDER.find(ch)
    return (0, i, '') if i >= 0 else (1, 0, ch)


def group(ch):
    if ch in LOWER:
        return 'lower case'
    if ch in UPPER:
        return 'upper case'
    if ch in DIGITS:
        return 'digits'
    if is_han(ch):
        return 'Han'
    if ch in PUNCT_FREQ or ch in PUNCT_RARE or is_cjk_punct(ch):
        return 'punctuation'
    if ch in GREEK_LOWER or ch in GREEK_UPPER:
        return 'Greek'
    if ch in MATH_FREQ or ch in MATH_RARE:
        return 'math symbols'
    return 'other'

# names shown under ambiguous labels so the writer knows which glyph is meant
HINTS = {'l': 'el', 'I': 'cap i', '1': 'one', '|': 'bar', '0': 'zero', 'O': 'cap o', 'o': 'small o',
         "'": 'apostrophe', '′': 'prime', '-': 'minus', '_': 'underscore', '·': 'centre dot', '.': 'period',
         ',': 'comma', '×': 'times', 'ε': 'epsilon', '∈': 'element of', 'Σ': 'Sigma / sum', 'Π': 'Pi / prod',
         '∼': 'similar', '~': 'tilde', 'ν': 'nu', 'κ': 'kappa', 'ρ': 'rho', 'ω': 'omega', '∅': 'empty set',
         '∂': 'partial', '∇': 'nabla', '∝': 'propto', '⊥': 'perp', '≻': 'succ', '≺': 'prec', 'ℓ': 'script l',
         '°': 'degree', '^': 'caret / hat', '"': 'double quote', '\\': 'backslash', '/': 'slash',
         '⟨': 'langle', '⟩': 'rangle', '<': 'less', '>': 'greater', '¬': 'not', '∧': 'and', '∨': 'or',
         'Δ': 'Delta', 'δ': 'delta', 'Γ': 'Gamma', 'γ': 'gamma', 'Θ': 'Theta', 'θ': 'theta', 'Λ': 'Lambda',
         'λ': 'lambda', 'Ξ': 'Xi', 'ξ': 'xi', 'Φ': 'Phi', 'φ': 'phi', 'Ψ': 'Psi', 'ψ': 'psi', 'Ω': 'Omega',
         'ζ': 'zeta', 'η': 'eta', 'μ': 'mu', 'π': 'pi', 'σ': 'sigma', 'τ': 'tau', 'χ': 'chi', 'β': 'beta',
         'α': 'alpha', 'ℝ': 'reals', 'ℕ': 'naturals', 'ℤ': 'integers', '𝔼': 'expectation', 'ℙ': 'probability',
         '⌊': 'floor L', '⌋': 'floor R', '⌈': 'ceil L', '⌉': 'ceil R', '∘': 'compose', '⊕': 'xor', '⊗': 'tensor',
         '∫': 'integral', '∞': 'infinity', '⟺': 'iff', '⇒': 'implies', '⇐': 'implied by', '↦': 'maps to',
         '÷': 'divide', '±': 'plus-minus', '≡': 'equiv', '≈': 'approx', 'ι': 'iota', 'S': 'cap s', 's': 'small s', 'C': 'cap c', 'c': 'small c',
         'P': 'cap p', 'p': 'small p', 'X': 'cap x', 'V': 'cap v', 'W': 'cap w', 'Z': 'cap z', 'z': 'small z',
         'K': 'cap k', 'k': 'small k', 'U': 'cap u', 'Y': 'cap y', 'y': 'small y', 'J': 'cap j', 'j': 'small j',
         '*': 'asterisk', '&': 'ampersand', '#': 'hash', '@': 'at', '$': 'dollar', '%': 'percent'}

# ---------------------------------------------------------------- metric classes (units = x-height)
XH_LATIN = set('acemnorsuvwxz')                 # used to measure the writer's x-height
SNAP_BASELINE = set('abcdehiklmnorstuvwxz') | set(UPPER) - set('JQ') | set(DIGITS) | set('αδεθικλνοστυω') \
    | set('!?.:') | set('ΓΔΘΛΞΠΦΨΩΣ') | set('∀∃∂∇ℝℕℤ𝔼ℙℓ&%#@')
# rough ink box (bottom, top) in x-height units, used to place glyphs whose baseline is not obvious
# (image-generated glyphs, free-form samples).  Real library statistics override these when present.
_ASC = (0.0, 1.62)
_XH = (0.0, 1.0)
_DESC = (-0.55, 1.0)
_DESC_ASC = (-0.55, 1.62)
_BRACKET = (-0.42, 1.68)
_OP = (0.1, 0.95)


def default_box(ch):
    if ch in 'gpqy' or ch in 'γημρχ':
        return _DESC
    if ch in 'j':
        return (-0.55, 1.45)
    if ch in 'fβζξφψ' or ch == 'Q':
        return _DESC_ASC
    if ch in 'acemnorsuvwxz' or ch in 'αεικνοστυω':
        return _XH
    if ch in 'bdhklt' or ch in 'δθλ' or ch.isupper() or ch.isdigit() or ch in 'ΓΔΘΛΞΠΦΨΩΣℝℕℤ𝔼ℙ∀∃∂∇ℓ&%#@$?!':
        return (0.0, 1.5) if (ch.isupper() or ch.isdigit()) else _ASC
    if ch == 'i':
        return (0.0, 1.45)
    if ch in '()[]{}|⟨⟩⌊⌋⌈⌉/\\':
        return _BRACKET
    if ch == '∫':
        return (-0.6, 1.75)
    if ch in '.':
        return (0.0, 0.16)
    if ch in ',':
        return (-0.25, 0.14)
    if ch in ':':
        return (0.0, 0.88)
    if ch in ';':
        return (-0.25, 0.88)
    if ch in "'′\"`":
        return (1.05, 1.7)
    if ch in '^°':
        return (1.15, 1.65)
    if ch in '*':
        return (0.5, 1.15)
    if ch in '-·∘':
        return (0.42, 0.62) if ch != '-' else (0.46, 0.6)
    if ch in '_':
        return (-0.22, -0.1)
    if ch in '=≈∼~≡':
        return (0.2, 0.86) if ch != '≡' else (0.15, 0.92)
    return _OP
