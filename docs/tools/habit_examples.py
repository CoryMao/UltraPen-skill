#!/usr/bin/env python3
"""Draw the example pictures of handwriting habits for ultrapen/references/habits.md.

  python3 docs/tools/habit_examples.py [--out ultrapen/references/images/habits] [--lib DIR]

For every slider of the graphical editor (editor.py HAND_KEYS) one picture with three rows: the same text written
with the habit low, at its default (hwcs_engine.DEFAULT_HAND) and high.  The random draws are keyed exactly as in a
real sheet, so between the rows only the habit changes.  Glyphs come from the DejaVu Sans font (libtool.py add-font),
never from a writer's own library.
"""
import argparse, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILL = os.path.join(ROOT, 'ultrapen')
sys.path.insert(0, os.path.join(SKILL, 'scripts'))
import hwcs_engine as E          # noqa: E402
import render_sheet as R         # noqa: E402

FONT = os.path.join(SKILL, 'assets', 'DejaVuSans.ttf')
TEXT = 'Merge sort splits the list into halves, sorts each half and merges the two sorted runs back together.'
MATH = r'Loss $L = \sum_{i=1}^{n} (y_i - x_i^2)^2$, so $a_{k+1} \le e^{-t}$ and $f: A \to B$.'

# key: (low, high, text) - the middle row is DEFAULT_HAND[key]
SAMPLES = {
    'word_space': (0.3, 1.1, TEXT),
    'letter_space': (0.0, 0.25, TEXT),
    'slant': (-0.2, 0.2, TEXT),
    'line_tilt': (0.0, 0.02, TEXT),
    'jit_rot': (0.0, 3.0, TEXT),
    'jit_size': (0.0, 0.12, TEXT),
    'word_dy': (0.0, 0.15, TEXT),
    'script_scale': (0.55, 0.95, MATH),
    'rel_space': (0.15, 0.9, MATH),
}
XH = 22           # pixels per x-height
COLW = 30.0       # column width in x-heights
LABEL_W = 150     # pixels for the value on the left
PAD = 14


def library(tmp):
    lib = os.path.join(tmp, 'lib')
    subprocess.run([sys.executable, os.path.join(SKILL, 'scripts', 'libtool.py'), 'add-font', lib, FONT,
                    '--variants', '1'], check=True, capture_output=True)
    return lib


def row(text, key, value):
    """the text drawn with HAND[key] = value: an RGB array"""
    E.set_hand({key: value})
    blocks = E.parse_blocks(text)
    shapes = E.shape_blocks(blocks, 7, E.ordinal_ids(blocks))
    items = E.items_from_shapes(shapes, COLW - 0.3)
    h = sum(E.item_height(it) for it in items) + 1.0
    W, H = int((COLW + 1.0) * XH), int(h * XH)
    cv = E.Canvas(W, H, XH)
    y = 0.5
    for it in items:
        if it.kind in ('line', 'rule') and it.bid is not None:
            E.keyed(3, it.bid, it.li)
        R.draw_item(cv, it, 0.5 * XH, y * XH, XH, COLW)
        y += E.item_height(it)
    return cv.compose()


def picture(key, out):
    lo, hi, text = SAMPLES[key]
    mid = E.DEFAULT_HAND[key]
    rows = [(lo, ''), (mid, '  (default)'), (hi, '')]
    arrs = [row(text, key, v) for v, _ in rows]
    font = ImageFont.truetype(FONT, 17)
    small = ImageFont.truetype(FONT, 13)
    W = LABEL_W + max(a.shape[1] for a in arrs) + PAD
    H = sum(a.shape[0] for a in arrs) + PAD * (len(arrs) + 1)
    img = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(img)
    y = PAD
    for (v, note), a in zip(rows, arrs):
        if y > PAD:
            d.line([(PAD, y - PAD // 2), (W - PAD, y - PAD // 2)], fill=(225, 225, 225), width=1)
        img.paste(Image.fromarray(a), (LABEL_W, y))
        d.text((PAD, y + 6), f'{key}', font=small, fill=(120, 120, 120))
        d.text((PAD, y + 24), f'{v:g}{note}', font=font, fill=(30, 30, 30) if note else (90, 90, 90))
        y += a.shape[0] + PAD
    img = img.convert('L').quantize(16)          # gray ink on white: 16 levels are plenty and keep the file small
    img.save(os.path.join(out, f'{key}.png'), optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=os.path.join(SKILL, 'references', 'images', 'habits'))
    ap.add_argument('--lib', help='a font library made by libtool.py add-font (default: made from DejaVu Sans)')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp()
    E.set_style(R.load_cfg(None))
    E.set_library(E.Lib(a.lib or library(tmp)), calibrated=False)
    for key in SAMPLES:
        picture(key, a.out)
        print('wrote', os.path.join(a.out, f'{key}.png'))


if __name__ == '__main__':
    main()
