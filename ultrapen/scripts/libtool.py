#!/usr/bin/env python3
"""Glyph-library maintenance.

  libtool.py list    LIB [--chars "abc"]            counts per character (enabled/disabled, sources)
  libtool.py contact LIB [--chars ...] [--out F]    review sheet(s): every variant with id, weight, baseline
  libtool.py disable LIB ID [ID ...]                stop using variants (bad/misread glyphs)
  libtool.py enable  LIB ID [ID ...]
  libtool.py ok      LIB ID [ID ...]                variants the library check (qa.py glyphs) flagged but that are
                                                    fine: they are not reported again
  libtool.py weight  LIB W ID [ID ...] [--math]     pick weight (0 = never; --math sets the math-mode weight)
  libtool.py outliers LIB                           variants whose size/position disagrees with their siblings
  libtool.py align   LIB [--off]                    bring every variant's baseline and size in line with its kind
                                                    (also done by the library check); writes LIB/review/align.png;
                                                    --off puts back where the boxes had them
  libtool.py adjust  LIB ID [ID ...] [--up U] [--scale F] [--reset]
                                                    correct variants the alignment review shows off: up in
                                                    x-heights (+ higher, - lower), scale a size factor; kept
  libtool.py add-synth LIB --chars "..." | --missing CHARS_FILE   synthetic brush fallback glyphs
  libtool.py add-font LIB FONT.ttf [--chars ...] [--variants 3]    import a handwriting font (e.g. Calligraphr)
             [--chars-from content.md] [--missing] [--standin]      ... the characters of a text (those the
                                                    library lacks), as stand-ins: not the writer's hand, listed
                                                    by the checks (e.g. Chinese from an open handwriting font)
  libtool.py merge   OUT LIB1 LIB2 ...              combine libraries
  libtool.py zip     LIB OUT.zip                    package for reuse in a later session
"""
import argparse, json, os, shutil, sys, zipfile
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_lib as HL
import hwcs_charset as CS


def cmd_list(a):
    idx = HL.load_index(a.lib)
    by = {}
    for g in idx['glyphs']:
        if a.chars and g['ch'] not in a.chars:
            continue
        d = by.setdefault(g['ch'], {'on': 0, 'off': 0, 'src': {}})
        d['on' if g.get('on', True) else 'off'] += 1
        if g.get('on', True):
            d['src'][g['src']] = d['src'].get(g['src'], 0) + 1
    print(f"{idx.get('name', '')}: {sum(v['on'] for v in by.values())} enabled variants, {len(by)} characters")
    for ch in sorted(by, key=lambda c: (not c.islower(), not c.isupper(), not c.isdigit(), c)):
        d = by[ch]
        src = ' '.join(f'{k}:{v}' for k, v in sorted(d['src'].items()))
        only_synth = set(d['src']) <= {'Y'}
        print(f"  {ch!r:6} on {d['on']:2d} off {d['off']:2d}  {src}{'   <- synthetic only' if only_synth and d['on'] else ''}")
    missing = [c for c in CS.ALL_CHARS if c not in by or by[c]['on'] == 0]
    if missing and not a.chars:
        print('characters of the generic template with no glyph (they matter only if a sheet uses them):',
              ''.join(missing))
    sp = os.path.join(a.lib, 'style.json')
    if os.path.exists(sp):
        st = json.load(open(sp, encoding='utf-8'))
        print(f"habits: calibrated from {st.get('source', '?')} ({len(st.get('params', {}))} measured values, "
              f"{st.get('created', '')}) - see style.json")
    else:
        print('habits: defaults (no style.json yet - fill the sentence/formula pages of a template, '
              'see plan_template.py, or run calibrate.py)')


def cmd_contact(a):
    flags = HL.outliers(a.lib)
    out = a.out or os.path.join(a.lib, 'review', 'contact.png')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    paths = HL.contact_sheet(a.lib, out, chars=a.chars, include_synth=not a.no_synth, flags=flags)
    print('\n'.join(paths))


def _set(a, field, value, ids):
    idx = HL.load_index(a.lib)
    ids = set(ids)
    n = 0
    for g in idx['glyphs']:
        if g['id'] in ids:
            g[field] = value
            n += 1
    HL.save_index(a.lib, idx)
    print(f'{n} variants updated')
    if n < len(ids):
        print('unknown ids:', ids - {g['id'] for g in idx['glyphs']})


def cmd_outliers(a):
    flags = HL.outliers(a.lib)
    idx = {g['id']: g for g in HL.load_index(a.lib)['glyphs']}
    for k, v in flags.items():
        print(f"{k}  {idx[k]['ch']!r}  {v}")
    print(f'{len(flags)} flagged')


def cmd_add_synth(a):
    import hwcs_synth
    chars = a.chars or ''
    if a.missing:
        chars += open(a.missing, encoding='utf-8').read().strip()
    W = HL.LibraryWriter(a.lib)
    n = 0
    for ch in dict.fromkeys(chars):
        if ch.isspace():
            continue
        vs = hwcs_synth.glyph_variants(ch, nvar=a.variants)
        if not vs:
            print('no synthetic design for', repr(ch))
            continue
        for A, base, ppu in vs:
            W.add(ch, A, base, ppu, 'Y', note='synthetic brush fallback')
            n += 1
    W.save()
    print(f'added {n} synthetic variants')


def render_font_glyph(font, ch, size):
    W, H = int(size * 3), int(size * 3)
    im = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(im)
    base = int(size * 2)
    d.text((int(size * 0.5), base), ch, fill=255, font=font, anchor='ls')
    return np.asarray(im).astype(np.float32) / 255.0, base


def cmd_add_font(a):
    font = ImageFont.truetype(a.font, a.size)
    A, base = render_font_glyph(font, 'x', a.size)
    ys = np.where(A.max(1) > 0.3)[0]
    ppu = float(ys.max() + 1 - ys.min()) if len(ys) else a.size / 2.1      # a font without Latin: Han ~1.7 x-heights
    chars = a.chars or ''.join(CS.ALL_CHARS)
    if a.chars_from:
        chars = ''.join(ch for ch in open(a.chars_from, encoding='utf-8').read() if not ch.isspace())
    if a.missing and os.path.exists(os.path.join(a.lib, 'index.json')):
        have = {g['ch'] for g in HL.load_index(a.lib)['glyphs'] if g.get('on', True)}
        chars = ''.join(ch for ch in chars if ch not in have)
    src, note = ('Y', 'stand-in font') if a.standin else ('O', 'font')
    W = HL.LibraryWriter(a.lib)
    n = 0
    try:
        from fontTools.ttLib import TTFont
        cmap = TTFont(a.font).getBestCmap()
    except Exception:
        cmap = None
    for ch in dict.fromkeys(chars):
        if ch.isspace() or (cmap is not None and ord(ch) not in cmap):
            continue
        A, base = render_font_glyph(font, ch, a.size)
        if A.max() < 0.3:
            continue
        for v in range(a.variants):
            B = A
            if v:          # copies differ in stroke weight only: glyph shapes are never warped
                B = cv2.dilate(B, np.ones((2, 2), np.uint8)) if v % 2 else cv2.erode(B, np.ones((2, 2), np.uint8))
            W.add(ch, B, base, ppu, src, note=f'{note} {os.path.basename(a.font)}')
            n += 1
    W.save()
    print(f'added {n} {note} glyphs (x-height {ppu:.0f}px)')


def cmd_merge(a):
    W = HL.LibraryWriter(a.out, name=os.path.basename(a.out))
    n = 0
    for lib in a.libs:
        idx = HL.load_index(lib)
        for g in idx['glyphs']:
            A = np.asarray(Image.open(os.path.join(lib, g['file'])).convert('L')).astype(np.float32) / 255
            gid = W.add(g['ch'], A, g['base'], g['ppu'], g['src'], w=g.get('w'), note=g.get('note', ''),
                        mw=g.get('mw'), gid=g['id'], on=g.get('on', True))
            n += gid is not None
    W.save()
    print(f'merged {n} variants into {a.out}')


def cmd_zip(a):
    with zipfile.ZipFile(a.out, 'w', zipfile.ZIP_DEFLATED) as z:
        root = os.path.basename(os.path.abspath(a.lib))
        for dp, dn, fn in os.walk(a.lib):
            if os.path.basename(dp) == 'review':
                continue
            for f in fn:
                p = os.path.join(dp, f)
                z.write(p, os.path.join(root, os.path.relpath(p, a.lib)))
    print('wrote', a.out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('list'); p.add_argument('lib'); p.add_argument('--chars')
    p = sp.add_parser('contact'); p.add_argument('lib'); p.add_argument('--chars'); p.add_argument('--out')
    p.add_argument('--no-synth', action='store_true')
    for name in ('disable', 'enable', 'ok'):
        p = sp.add_parser(name); p.add_argument('lib'); p.add_argument('ids', nargs='+')
    p = sp.add_parser('weight'); p.add_argument('lib'); p.add_argument('w', type=float); p.add_argument('ids', nargs='+')
    p.add_argument('--math', action='store_true')
    p = sp.add_parser('outliers'); p.add_argument('lib')
    p = sp.add_parser('align'); p.add_argument('lib'); p.add_argument('--off', action='store_true')
    p = sp.add_parser('adjust'); p.add_argument('lib'); p.add_argument('ids', nargs='+')
    p.add_argument('--up', type=float); p.add_argument('--scale', type=float)
    p.add_argument('--reset', action='store_true', help='drop earlier manual corrections of these variants')
    p = sp.add_parser('add-synth'); p.add_argument('lib'); p.add_argument('--chars'); p.add_argument('--missing')
    p.add_argument('--variants', type=int, default=3)
    p = sp.add_parser('add-font'); p.add_argument('lib'); p.add_argument('font'); p.add_argument('--chars')
    p.add_argument('--variants', type=int, default=3); p.add_argument('--size', type=int, default=160)
    p.add_argument('--chars-from'); p.add_argument('--missing', action='store_true')
    p.add_argument('--standin', action='store_true')
    p = sp.add_parser('merge'); p.add_argument('out'); p.add_argument('libs', nargs='+')
    p = sp.add_parser('zip'); p.add_argument('lib'); p.add_argument('out')
    a = ap.parse_args()
    if a.cmd == 'list':
        cmd_list(a)
    elif a.cmd == 'contact':
        cmd_contact(a)
    elif a.cmd == 'disable':
        _set(a, 'on', False, a.ids)
    elif a.cmd == 'enable':
        _set(a, 'on', True, a.ids)
    elif a.cmd == 'ok':
        _set(a, 'ok', True, a.ids)
    elif a.cmd == 'align':
        import hwcs_align as AL
        AL.normalize(a.lib, off=a.off, log=print)
        if a.off:
            print('alignment off: every variant is back where its box put it (manual corrections kept)')
        os.makedirs(os.path.join(a.lib, 'review'), exist_ok=True)
        print('view:', ', '.join(AL.align_sheet(a.lib, os.path.join(a.lib, 'review', 'align.png'))))
    elif a.cmd == 'adjust':
        import hwcs_align as AL
        got = AL.adjust(a.lib, a.ids, up=a.up, scale=a.scale, reset=a.reset)
        for gid, adj in zip(a.ids, got):
            print(f'{gid}: {adj or "no manual correction"}')
        print('view:', ', '.join(AL.align_sheet(a.lib, os.path.join(a.lib, 'review', 'align.png'))))
    elif a.cmd == 'weight':
        _set(a, 'mw' if a.math else 'w', a.w, a.ids)
    elif a.cmd == 'outliers':
        cmd_outliers(a)
    elif a.cmd == 'add-synth':
        cmd_add_synth(a)
    elif a.cmd == 'add-font':
        cmd_add_font(a)
    elif a.cmd == 'merge':
        cmd_merge(a)
    elif a.cmd == 'zip':
        cmd_zip(a)


if __name__ == '__main__':
    main()
