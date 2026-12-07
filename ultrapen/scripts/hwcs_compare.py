"""Before | after crops of edited elements, from two renders' reports (hwcs.py render writes out/qa/compare.png).

  python3 hwcs_compare.py PREV/report.json OUT/report.json ID [ID ...] [--out compare.png]
"""
import argparse, json, os

from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, '..', 'assets', 'DejaVuSans.ttf')
PX_PER_MM = 10.0            # scale of the crops (about 250 dpi), the same for both renders
PAD_MM = 2.0
MAX_H_MM = 70.0


def place(rep, eid):
    for e in rep.get('elements', []):
        if e['id'] == eid and e['places']:
            return e['places'][0], e
    return None, None


def crop(rep, pl, pages):
    if pl['page'] not in pages:
        pages[pl['page']] = Image.open(rep['pages'][pl['page'] - 1]).convert('RGB')
    im = pages[pl['page']]
    k = rep['dpi'] / 25.4
    x0, y0 = pl['x_mm'] - PAD_MM, pl['y_mm'] - PAD_MM
    x1, y1 = pl['x_mm'] + pl['w_mm'] + PAD_MM, min(pl['y_mm'] + pl['h_mm'], pl['y_mm'] + MAX_H_MM) + PAD_MM
    c = im.crop((int(max(0, x0) * k), int(max(0, y0) * k), int(x1 * k), int(y1 * k)))
    f = PX_PER_MM / k
    return c.resize((max(1, int(c.width * f)), max(1, int(c.height * f))), Image.LANCZOS)


def compare(prev_report, new_report, ids, out):
    """one row per element: '#id before' | '#id after'; None when there is nothing to compare"""
    if not ids or not os.path.exists(prev_report) or not os.path.exists(new_report):
        return None
    prev = json.load(open(prev_report, encoding='utf-8'))
    new = json.load(open(new_report, encoding='utf-8'))
    try:
        font = ImageFont.truetype(FONT, 22)
    except OSError:
        font = ImageFont.load_default()
    rows, pp, pn = [], {}, {}
    for eid in ids[:4]:
        a, ea = place(prev, eid)
        b, eb = place(new, eid)
        if a is None and b is None:
            continue
        ca = crop(prev, a, pp) if a else None
        cb = crop(new, b, pn) if b else None
        rows.append((eid, ca, cb, a, b))
    if not rows:
        return None
    colw = max(max(c.width for c in (r[1], r[2]) if c is not None) for r in rows)
    lab = 34
    H = sum(lab + max(c.height for c in (r[1], r[2]) if c is not None) + 16 for r in rows)
    sheet = Image.new('RGB', (2 * colw + 30, H), 'white')
    d = ImageDraw.Draw(sheet)
    y = 0
    for eid, ca, cb, a, b in rows:
        h = max(c.height for c in (ca, cb) if c is not None)
        for k, (c, pl, name) in enumerate(((ca, a, 'before'), (cb, b, 'after'))):
            x = k * (colw + 30)
            where = f"page {pl['page']} col {pl['col']}" if pl else 'not there'
            d.text((x + 4, y + 4), f'#{eid} {name}  ({where})', fill=(200, 30, 30), font=font)
            if c is not None:
                sheet.paste(c, (x, y + lab))
                d.rectangle((x, y + lab, x + c.width - 1, y + lab + c.height - 1), outline=(190, 190, 190))
        d.line((colw + 15, y, colw + 15, y + lab + h), fill=(120, 120, 120), width=2)
        y += lab + h + 16
        d.line((0, y - 8, sheet.width, y - 8), fill=(220, 220, 220), width=1)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('prev')
    ap.add_argument('new')
    ap.add_argument('ids', nargs='+', type=int)
    ap.add_argument('--out', default='compare.png')
    a = ap.parse_args()
    p = compare(a.prev, a.new, a.ids, a.out)
    print(p or 'nothing to compare (no render with these elements)')


if __name__ == '__main__':
    main()
