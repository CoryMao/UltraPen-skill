"""hwcs_edit - stable element ids and the edit record of a sheet (see references/edits.md).

  ids.json    {"next": N, "blocks": [[id, kind, text], ...]}   the element number of every content block
  edits.json  {"xh_mm": 1.08, "edits": [{"op": ...}, ...]}       presentation edits, and the locked size

Every render is "content.md + config.json + edits.json": the same three files give the same pages.
Presentation ops are applied by the layout (hwcs_engine.Look); content ops rewrite content.md and keep the ids.
"""
import difflib, json, os, re, shutil

import hwcs_engine as E

# op -> (required fields, optional fields)
PRESENTATION = {
    'paper': (('format','margin'), ()),
    'legibility': (('enabled',), ()),
    'color': ((), ('id', 'kind', 'color')),
    'size': (('id', 'scale'), ()),
    'space': (('id',), ('before', 'after')),
    'break': (('id',), ('before',)),
    'figure': (('id', 'width'), ()),
    'reroll': (('id',), ('word', 'nth', 'line')),
    'variant': (('char', 'glyph'), ('id',)),
    'hand': (('set',), ()),
}
CONTENT = {
    'text': (('id',), ('find', 'replace', 'all', 'set')),
    'insert': (('after', 'markup'), ()),
    'delete': (('id',), ()),
    'move': (('id', 'after'), ()),
}
KINDS = set(E.CONTENT_KINDS) | set(E.KIND_ALIAS)


# --------------------------------------------------------------------------- element ids
def block_sig(b):
    """(kind, text) of a content block, None for structural blocks; a figure's text is its file name"""
    k = b[0]
    if k in ('section', 'subsec', 'bhead', 'para', 'bullet'):
        return (k, b[1])
    if k == 'num':
        return (k, f'{b[1]}. {b[2]}')
    if k == 'display':
        return (k, '\n'.join(src for _, src in b[1]))
    if k == 'fig':
        return (k, b[1])
    return None


def block_words(b):
    """the words of an element as a reroll op names them ("word"), in order, without repeats: the same split the
    engine makes (markup and backslash escapes resolved, an inline formula is one word); a formula's words are
    its lines' sources"""
    k = b[0]
    if k == 'fig':
        return []
    if k == 'display':
        out = []
        for _, src in b[1]:
            w = E.norm_word(src)
            if w not in out:
                out.append(w)
        return out
    text = b[2] if k == 'num' else (b[1] if len(b) > 1 and isinstance(b[1], str) else '')
    out = []
    for kind, content, _, _ in E.parse_inline(text):
        parts = [content] if kind == 'math' else [p for p in re.split(r' +', content) if p]
        for p in parts:
            w = E.norm_word(p)
            if w and w not in out:
                out.append(w)
    return out


def ordinal_ids(blocks):
    return E.ordinal_ids(blocks)


def load_registry(path):
    if path and os.path.exists(path):
        return json.load(open(path, encoding='utf-8'))
    return {'next': 1, 'blocks': []}


def save_json(path, d):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + '.tmp'
    json.dump(d, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def similarity(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sm.ratio() if sm.real_quick_ratio() >= 0.3 and sm.quick_ratio() >= 0.3 else 0.0


def align_ids(old, new):
    """ids for the new signatures from the old registry entries [[id, kind, text]]: unchanged blocks keep their
    ids, edited ones keep theirs when they are recognisably the same block, the rest get none (None)"""
    osig = [(e[1], e[2]) for e in old]
    got = [None] * len(new)
    used = set()
    sm = difflib.SequenceMatcher(None, osig, new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for t in range(i2 - i1):
                got[j1 + t] = old[i1 + t][0]
                used.add(i1 + t)
        elif tag == 'replace' and i2 - i1 == j2 - j1:
            for t in range(i2 - i1):          # edited in place: same kind, still recognisably the same text
                if osig[i1 + t][0] == new[j1 + t][0] and similarity(osig[i1 + t][1], new[j1 + t][1]) >= 0.3:
                    got[j1 + t] = old[i1 + t][0]
                    used.add(i1 + t)
    left_old = [i for i in range(len(old)) if i not in used]
    left_new = [j for j in range(len(new)) if got[j] is None]
    cand = []
    for i in left_old:                        # moved or edited blocks: best text similarity, same kind
        for j in left_new:
            if osig[i][0] == new[j][0]:
                r = similarity(osig[i][1], new[j][1])
                if r >= 0.5:
                    cand.append((r, -abs(i - j), i, j))
    for r, _, i, j in sorted(cand, reverse=True):
        if i in used or got[j] is not None:
            continue
        got[j] = old[i][0]
        used.add(i)
    return got


def assign_ids(blocks, path=None):
    """element ids parallel to blocks (None for structural blocks).  Without a registry path: 1, 2, 3, ...
    With one: matched against the registry and the registry updated, so edits to content.md keep the ids."""
    if not path:
        return ordinal_ids(blocks)
    sigs = [block_sig(b) for b in blocks]
    cidx = [i for i, s in enumerate(sigs) if s]
    new = [sigs[i] for i in cidx]
    reg = load_registry(path)
    got = align_ids(reg['blocks'], new)
    nxt = max([int(reg.get('next', 1))] + [e[0] + 1 for e in reg['blocks']])
    for j in range(len(got)):
        if got[j] is None:
            got[j] = nxt
            nxt += 1
    out = {'next': nxt, 'blocks': [[got[j], new[j][0], new[j][1]] for j in range(len(new))]}
    if out != reg:
        save_json(path, out)
    ids = [None] * len(blocks)
    for j, i in enumerate(cidx):
        ids[i] = got[j]
    return ids


def write_registry(path, blocks, ids):
    """record these ids for these blocks (after a content op, whose effect on the ids is known exactly)"""
    reg = load_registry(path)
    nxt = max([int(reg.get('next', 1))] + [i + 1 for i in ids if i is not None])
    save_json(path, {'next': nxt, 'blocks': [[i, *block_sig(b)] for b, i in zip(blocks, ids) if i is not None]})


# --------------------------------------------------------------------------- the edits file
def load_edits(path):
    if path and os.path.exists(path):
        d = json.load(open(path, encoding='utf-8'))
        d.setdefault('edits', [])
        return d
    return {'edits': []}


def locked_xh(doc):
    """the locked x-height of an edits document, or None"""
    if doc.get('lock', True) is False:
        return None
    x = doc.get('xh_mm')
    return float(x) if x else None


def look_for(doc, ids):
    return E.Look([op for op in doc.get('edits', []) if op.get('op') in PRESENTATION], ids)


def hand_set(doc):
    """the global writing habits set by 'hand' ops (later ones win)"""
    out = {}
    for op in doc.get('edits', []):
        if op.get('op') == 'hand':
            out.update(op.get('set', {}))
    return out


def orphans(doc, ids):
    """edits whose target element no longer exists"""
    known = set(i for i in ids if i is not None)
    out = []
    for op in doc.get('edits', []):
        v = op.get('id')            # ("after" of a presentation op is space below, not an element)
        if v is not None and v not in known and op.get('op') in PRESENTATION:
            out.append(op)
    return out


def same_target(a, b):
    """two presentation ops that set the same thing (the newer one replaces the older; for space and hand it takes
    over the older one's other fields or habits, see add_presentation)"""
    if a.get('op') != b.get('op') or a['op'] == 'reroll':
        return False
    if a['op'] == 'hand':
        return True
    if a['op'] == 'variant':
        return a.get('char') == b.get('char') and a.get('id') == b.get('id')
    if a['op'] == 'color':
        return a.get('id') == b.get('id') and a.get('kind') == b.get('kind')
    return a.get('id') == b.get('id')


def add_presentation(doc, op):
    """add a presentation op, replacing the older op that sets the same thing.  Space and hand merge: {"before": 2}
    then {"after": 1} on one element keep both; every hand op is folded into one (later values win)"""
    op = dict(op)
    for e in doc['edits']:
        if op['op'] == 'space' and same_target(e, op):
            for f in ('before', 'after'):
                if f not in op and f in e:
                    op[f] = e[f]
        elif op['op'] == 'hand' and same_target(e, op):
            op['set'] = dict(e.get('set', {}), **op['set'])
    doc['edits'] = [e for e in doc['edits'] if not same_target(e, op)]
    if not (op['op'] == 'break' and op.get('before') == 'none'):
        doc['edits'].append(op)
    return doc


# --------------------------------------------------------------------------- checking ops
NAMED_COLORS = {'black', 'red', 'blue', 'green', 'purple', 'orange', 'gray', 'grey', 'brown', 'magenta', 'teal',
                'violet', 'darkblue', 'darkred'}


def check_op(op, kinds_by_id, library_ids=None, words_by_id=None):
    """None when the op is valid for the current sheet, else what is wrong.  kinds_by_id: {id: kind};
    words_by_id: {id: block_words} (checks that a word to draw anew is in its element)"""
    if not isinstance(op, dict) or 'op' not in op:
        return 'an edit is a JSON object with an "op" field'
    o = op['op']
    spec = PRESENTATION.get(o) or CONTENT.get(o)
    if spec is None:
        return f'unknown op "{o}" (known: {", ".join(list(PRESENTATION) + list(CONTENT))})'
    req, opt = spec
    for f in req:
        if f not in op:
            return f'{o}: missing "{f}"'
    extra = set(op) - set(req) - set(opt) - {'op', 'note'}
    if extra:
        return f'{o}: unknown field(s) {", ".join(sorted(extra))}'
    for f in ('id', 'after') if o in ('insert', 'move') else ('id',):      # space's "after" is a length
        if f in op and op[f] is not None:
            if not isinstance(op[f], int):
                return f'{o}: "{f}" must be an element number'
            if not (f == 'after' and op[f] == 0) and op[f] not in kinds_by_id:
                return f'{o}: there is no element #{op[f]} (hwcs.py elements lists them)'
    k = kinds_by_id.get(op.get('id'))
    if o == 'paper':
        if op['format'] not in ('A4','Letter') or type(op['margin']) not in (int,float) or not 0 <= op['margin'] <= 25:
            return 'paper: use A4 or Letter with a 0 to 25 mm margin'
    if o == 'legibility' and type(op['enabled']) is not bool:
        return 'legibility: enabled must be true or false'
    if o == 'color':
        if ('id' in op) == ('kind' in op):
            return 'color: give either "id" or "kind"'
        if 'kind' in op and op['kind'] not in KINDS:
            return f'color: unknown kind "{op["kind"]}" (section, subsec, bhead, para, bullet, num, display)'
        c = str(op.get('color', ''))
        if not (re.fullmatch(r'#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}', c) or c.lower() in NAMED_COLORS):
            return f'color: "{c}" is not #rrggbb or one of {", ".join(sorted(NAMED_COLORS))}'
    if o == 'size' and not (0.3 <= float(op['scale']) <= 3.0):
        return 'size: scale between 0.3 and 3'
    if o == 'space':
        if 'before' not in op and 'after' not in op:
            return 'space: give "before" and/or "after" (x-heights)'
        for f in ('before', 'after'):
            if f in op and not (-3 <= float(op[f]) <= 30):
                return f'space: {f} between -3 and 30 x-heights'
    if o == 'break' and op.get('before', 'column') not in ('column', 'page', 'none'):
        return 'break: "before" is column, page or none'
    if o == 'figure':
        if k != 'fig':
            return f'figure: #{op["id"]} is not a figure'
        if not (0.05 <= float(op['width']) <= 1.0):
            return 'figure: width is a fraction of the column, 0.05 to 1'
    if o == 'reroll':
        if 'line' in op and k != 'display':
            return 'reroll: "line" is for formulas (display blocks)'
        if 'nth' in op and 'word' not in op:
            return 'reroll: "nth" needs "word"'
        if op.get('word') and words_by_id is not None and E.norm_word(op['word']) not in words_by_id.get(op['id'], ()):
            if k == 'display':
                return 'reroll: in a formula, draw one line anew with "line": N (1-based), not "word"'
            return f'reroll: "{op["word"]}" is not a word of element #{op["id"]}'
    if o == 'variant':
        if len(str(op['char'])) != 1:
            return 'variant: "char" is one character'
        if library_ids is not None and op['glyph'] not in library_ids.get(E.CHAR_MAP.get(op['char'], op['char']), ()):
            have = ', '.join(library_ids.get(op['char'], [])) or 'none'
            return f'variant: the library has no glyph "{op["glyph"]}" for "{op["char"]}" (its variants: {have})'
    if o == 'hand':
        bad = [x for x in op['set'] if x not in E.DEFAULT_HAND]
        if bad:
            return f'hand: unknown habit(s) {", ".join(bad)} (see config.json "hand" in references/markup.md)'
    if o == 'text':
        if 'set' in op:
            if 'find' in op or 'replace' in op:
                return 'text: give "set" (the whole new text) or "find" + "replace", not both'
            if k == 'fig':
                return 'text: a figure has no text (use the figure op for its width)'
            if not str(op['set']).strip():
                return 'text: "set" is empty (use delete to remove the element)'
        elif not op.get('find') or 'replace' not in op:
            return 'text: give "find" and "replace" (or "set" with the whole new text)'
    if o == 'move' and op['after'] == op['id']:
        return 'move: a block cannot move after itself'
    return None


# --------------------------------------------------------------------------- content ops (rewrite content.md)
def _parse(text):
    spans = []
    blocks = E.parse_blocks(text, spans)
    return blocks, spans


def _content_blocks(text):
    blocks, _ = _parse(text)
    return [b for b in blocks if block_sig(b)]


def _insert_lines(lines, at, new_lines):
    """insert new_lines at line index `at`; blank lines around them only where a paragraph would merge"""
    for before, after in ((False, False), (True, False), (False, True), (True, True)):
        ins = ([''] if before else []) + new_lines + ([''] if after else [])
        out = lines[:at] + ins + lines[at:]
        yield out


def apply_content(text, ids, op):
    """content.md text after one content op, and the ids its content blocks will have (in order)"""
    blocks, spans = _parse(text)
    lines = text.split('\n')
    pos = {i: n for n, i in enumerate(ids) if i is not None}
    cids = [i for i in ids if i is not None]
    o = op['op']

    def end_of(after):
        return 0 if after == 0 else spans[pos[after]][1]

    if o == 'text' and 'set' in op:
        a, z = spans[pos[op['id']]]
        out = lines[:a] + set_lines(blocks[pos[op['id']]], lines[a:z], op['set']) + lines[z:]
        want = cids
    elif o == 'text':
        a, z = spans[pos[op['id']]]
        seg = '\n'.join(lines[a:z])
        n = seg.count(op['find'])
        if n == 0:
            raise ValueError(f'text: "{op["find"]}" is not in element #{op["id"]}')
        if n > 1 and not op.get('all'):
            seg = seg.replace(op['find'], op['replace'], 1)
        else:
            seg = seg.replace(op['find'], op['replace'])
        out = lines[:a] + seg.split('\n') + lines[z:]
        want = cids
    elif o == 'delete':
        a, z = spans[pos[op['id']]]
        out = lines[:a] + lines[z:]
        if a < len(out) and a > 0 and out[a - 1].strip() == '' and out[a].strip() == '':
            del out[a]
        want = [i for i in cids if i != op['id']]
    elif o in ('insert', 'move'):
        if o == 'insert':
            new_lines = op['markup'].strip('\n').split('\n')
            k = len(_content_blocks(op['markup'].strip('\n') + '\n'))
            if k == 0:
                raise ValueError('insert: the markup has no content (see references/markup.md)')
            base, at = lines, end_of(op['after'])
            new_ids = ['new'] * k
            rest = cids
        else:
            a, z = spans[pos[op['id']]]
            new_lines = lines[a:z]
            base = lines[:a] + lines[z:]
            at = 0 if op['after'] == 0 else spans[pos[op['after']]][1]
            if op['after'] != 0 and at > a:
                at -= z - a
            new_ids = [op['id']]
            rest = [i for i in cids if i != op['id']]
        ai = 0 if op['after'] == 0 else rest.index(op['after']) + 1
        want = rest[:ai] + new_ids + rest[ai:]
        for cand in _insert_lines(base, at, new_lines):
            if len(_content_blocks('\n'.join(cand))) == len(want):
                out = cand
                break
        else:
            raise ValueError(f'{o}: could not place the block without merging it with its neighbours')
    else:
        raise ValueError(f'not a content op: {o}')
    new_text = '\n'.join(out)
    if len(_content_blocks(new_text)) != len(want):
        want = None              # the change split or merged blocks: the registry matches them by text instead
    return new_text, want


def set_lines(b, old_lines, new):
    """markup lines for a block whose text becomes `new` (without its marker: '== ', '* ', '$$ ' ...)"""
    import re as _re
    new = str(new).strip('\n')
    k = b[0]
    if k == 'display':
        return ['$$ ' + ln.strip() if not ln.startswith('$$') else ln for ln in new.split('\n') if ln.strip()]
    one = ' '.join(ln.strip() for ln in new.split('\n') if ln.strip())
    if k == 'para':
        return [one + (' \\\\' if old_lines and old_lines[-1].rstrip().endswith('\\\\') else '')]
    m = _re.match(r'^(== |-- |\*\* |\* |- |(?:\d+|[a-z])[.)] )', old_lines[0] if old_lines else '')
    prefix = m.group(1) if m else {'section': '== ', 'subsec': '-- ', 'bhead': '** ', 'bullet': '* '}.get(k, '')
    if k == 'num':
        mm = _re.match(r'^((?:\d+|[a-z])[.)] )(.*)$', one)
        return [one if mm else prefix + one]
    return [prefix + one]


# --------------------------------------------------------------------------- history (undo)
def snapshot(work, files):
    """copy the files (those that exist) into work/history/N/ and return N"""
    h = os.path.join(work, 'history')
    os.makedirs(h, exist_ok=True)
    n = 1 + max([int(d) for d in os.listdir(h) if d.isdigit()] or [0])
    d = os.path.join(h, str(n))
    os.makedirs(d)
    for f in files:
        if os.path.exists(f):
            shutil.copy2(f, os.path.join(d, os.path.basename(f)))
        else:
            open(os.path.join(d, os.path.basename(f) + '.absent'), 'w').close()
    return n


def undo(work, files):
    """restore the files from the last snapshot and drop it; returns its number or None"""
    h = os.path.join(work, 'history')
    ns = sorted(int(d) for d in os.listdir(h) if d.isdigit()) if os.path.isdir(h) else []
    if not ns:
        return None
    d = os.path.join(h, str(ns[-1]))
    for f in files:
        src = os.path.join(d, os.path.basename(f))
        if os.path.exists(src):
            shutil.copy2(src, f)
        elif os.path.exists(src + '.absent') and os.path.exists(f):
            os.remove(f)
    shutil.rmtree(d)
    return ns[-1]


# --------------------------------------------------------------------------- elements (for the report)
def element_text(b, n=160):
    s = block_sig(b)
    if not s:
        return ''
    t = s[1]
    if b[0] == 'fig':
        t = f'[fig {b[1]} {b[2]}]'
    return t if len(t) <= n else t[:n - 1] + '…'


def elements(blocks, ids, placed):
    """[{id, kind, text, places: [{page, col, x_mm, y_mm, w_mm, h_mm}]}] in reading order: where every element
    was drawn (one place per column it spans)"""
    by = {}
    for b, i in zip(blocks, ids):
        if i is not None:
            by[i] = {'id': i, 'kind': b[0], 'text': element_text(b), 'places': []}
    for r in placed:
        i = r.get('id')
        if i not in by:
            continue
        pl = by[i]['places']
        if pl and pl[-1]['page'] == r['page'] and pl[-1]['col'] == r['col']:
            p = pl[-1]
            y1 = max(p['y_mm'] + p['h_mm'], r['y_mm'] + r['h_mm'])
            p['y_mm'] = min(p['y_mm'], r['y_mm'])
            p['h_mm'] = round(y1 - p['y_mm'], 3)
        else:
            pl.append({k: r[k] for k in ('page', 'col', 'x_mm', 'y_mm', 'w_mm', 'h_mm')})
    return [by[i] for i in ids if i is not None]
