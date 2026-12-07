#!/usr/bin/env python3
"""Free-form handwriting samples (sentences, notes, an alphabet written on a page) -> glyph library.
Slower than the template (each glyph must be labelled), but uses whatever the user already has.

1) segment:  label_freeform.py segment sample.jpg --out ff1
      writes ff1/tiles*.png (every ink blob, numbered), ff1/overlay*.png (numbers on the page),
      ff1/components.json and an empty ff1/labels.txt
2) label:    look at the tiles/overlay and fill ff1/labels.txt, one glyph per line:
      12 a          blob 12 is an 'a'
      46+33 i       an 'i' made of blobs 46 (stem) and 33 (dot)
      7 skip        (or just leave a blob out) - unlabelled blobs are ignored
3) build:    label_freeform.py build ff1 --library my_lib
      lines, baselines and the x-height are estimated automatically (robust line fits).
"""
import argparse, json, os, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwcs_charset as CS
import hwcs_lib as HL
from extract_template import load_pages, normalize


def components(n, thr):
    ink = (n < thr).astype(np.uint8)
    cnt, lab, st, cen = cv2.connectedComponentsWithStats(ink, 8)
    out = []
    for i in range(1, cnt):
        x, y, w, h, area = st[i]
        if area < 15:
            continue
        out.append({'k': len(out), 'label': int(i), 'bbox': [int(x), int(y), int(w), int(h)], 'area': int(area)})
    return lab, out


def cmd_segment(a):
    name, gray = load_pages(a.image)[0]
    n = normalize(gray)
    lab, comps = components(n, a.thr)
    os.makedirs(a.out, exist_ok=True)
    json.dump({'image': os.path.abspath(a.image), 'thr': a.thr, 'components': comps},
              open(os.path.join(a.out, 'components.json'), 'w'), indent=0)
    # numbered tiles (16 per row)
    T = 84
    per = 16 * 12
    for part, s in enumerate(range(0, len(comps), per)):
        chunk = comps[s:s + per]
        rows = (len(chunk) + 15) // 16
        sheet = Image.new('RGB', (16 * T, rows * (T + 18)), 'white')
        dr = ImageDraw.Draw(sheet)
        f = HL.font(14)
        for j, c in enumerate(chunk):
            x, y, w, h = c['bbox']
            m = (lab[y:y + h, x:x + w] == c['label'])
            img = np.where(m, 0, 255).astype(np.uint8)
            sc = min((T - 6) / max(w, h), 1.0)
            im = Image.fromarray(img).resize((max(1, int(w * sc)), max(1, int(h * sc))))
            r, cc = divmod(j, 16)
            sheet.paste(im, (cc * T + 3, r * (T + 18) + 18))
            dr.text((cc * T + 2, r * (T + 18) + 1), str(c['k']), fill=(200, 0, 0), font=f)
        sheet.save(os.path.join(a.out, f'tiles{part + 1}.png'))
    # overlay
    ov = Image.fromarray((n * 255).astype(np.uint8)).convert('RGB')
    dr = ImageDraw.Draw(ov)
    f = HL.font(max(12, int(min(ov.size) / 90)))
    for c in comps:
        x, y, w, h = c['bbox']
        dr.rectangle([x, y, x + w, y + h], outline=(255, 0, 0))
        dr.text((x, max(0, y - f.size)), str(c['k']), fill=(0, 0, 255), font=f)
    W, H = ov.size
    step = 1400
    for part, y in enumerate(range(0, H, step)):
        ov.crop((0, y, W, min(H, y + step))).save(os.path.join(a.out, f'overlay{part + 1}.png'))
    lp = os.path.join(a.out, 'labels.txt')
    if not os.path.exists(lp):
        open(lp, 'w', encoding='utf-8').write('# "<blob ids joined by +> <character>" per line, e.g. "46+33 i"\n')
    print(f'{len(comps)} blobs; label them in {lp} using {a.out}/tiles*.png and overlay*.png')


def parse_labels(path):
    groups = []
    for ln in open(path, encoding='utf-8'):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.lstrip().startswith('#'):
            continue
        ids, _, ch = ln.strip().partition(' ')
        ch = ch.strip()
        if not ch or ch.lower() == 'skip':
            continue
        if len(ch) != 1:
            print('ignoring (need exactly one character):', ln)
            continue
        groups.append(([int(t) for t in ids.split('+')], ch))
    return groups


def cmd_build(a):
    meta = json.load(open(os.path.join(a.dir, 'components.json')))
    name, gray = load_pages(meta['image'])[0]
    n = normalize(gray)
    lab, comps = components(n, meta['thr'])
    byk = {c['k']: c for c in comps}
    groups = []
    for ids, ch in parse_labels(a.labels or os.path.join(a.dir, 'labels.txt')):
        if any(i not in byk for i in ids):
            print('unknown blob id in', ids)
            continue
        xs = [byk[i]['bbox'][0] for i in ids]; ys = [byk[i]['bbox'][1] for i in ids]
        x2 = [byk[i]['bbox'][0] + byk[i]['bbox'][2] for i in ids]; y2 = [byk[i]['bbox'][1] + byk[i]['bbox'][3] for i in ids]
        groups.append({'ids': ids, 'ch': ch, 'x0': min(xs), 'y0': min(ys), 'x1': max(x2), 'y1': max(y2)})
    if not groups:
        sys.exit('no labels')
    xh_h = [g['y1'] - g['y0'] for g in groups if g['ch'] in CS.XH_LATIN]
    xh = a.xh or (float(np.median(xh_h)) if len(xh_h) >= 3 else None)
    if not xh:
        sys.exit('need >=3 labelled x-height letters (a c e m n o r s u v w x z) or pass --xh PIXELS')
    # cluster into text lines by the vertical centre of x-height-ish glyphs
    for g in groups:
        g['cy'] = (g['y0'] + g['y1']) / 2
        g['cx'] = (g['x0'] + g['x1']) / 2
    order = sorted(groups, key=lambda g: g['cy'])
    lines = []
    for g in order:
        if lines and abs(g['cy'] - np.median([q['cy'] for q in lines[-1]])) < 0.9 * xh:
            lines[-1].append(g)
        else:
            lines.append([g])
    W = HL.LibraryWriter(a.library)
    added = 0
    for L in lines:
        pts = [(g['cx'], g['y1']) for g in L if g['ch'] in CS.XH_LATIN]
        if len(pts) < 2:
            pts = [(g['cx'], g['y1']) for g in L if g['ch'] in CS.SNAP_BASELINE]
        if len(pts) >= 2 and np.ptp([p[0] for p in pts]) > 2 * xh:
            p = np.polyfit([q[0] for q in pts], [q[1] for q in pts], 1)
            base_at = lambda x, p=p: float(np.polyval(p, x))
        elif pts:
            m = float(np.median([q[1] for q in pts]))
            base_at = lambda x, m=m: m
        else:
            box_b = [CS.default_box(g['ch']) for g in L]
            est = [g['y1'] + b[0] * xh for g, b in zip(L, box_b)]
            m = float(np.median(est))
            base_at = lambda x, m=m: m
        for g in L:
            lb = base_at(g['cx'])
            base = float(g['y1']) if (g['ch'] in CS.SNAP_BASELINE and abs(g['y1'] - lb) < 0.4 * xh) else lb
            pad = 4
            x0, y0 = max(0, g['x0'] - pad), max(0, g['y0'] - pad)
            x1, y1 = g['x1'] + pad, g['y1'] + pad
            m = np.isin(lab[y0:y1, x0:x1], [byk[i]['label'] for i in g['ids']]).astype(np.uint8)
            m = cv2.dilate(m, np.ones((5, 5), np.uint8))
            alpha = np.clip((0.96 - n[y0:y1, x0:x1]) / 0.84, 0, 1) * m
            if W.add(g['ch'], alpha, base - y0, xh, 'F', note=f"{os.path.basename(meta['image'])} blobs {'+'.join(map(str, g['ids']))}"):
                added += 1
    W.save()
    os.makedirs(os.path.join(a.library, 'review'), exist_ok=True)
    sheets = HL.contact_sheet(a.library, os.path.join(a.library, 'review', 'contact.png'), flags=HL.outliers(a.library))
    print(f'added {added} glyphs ({len(lines)} text lines, x-height {xh:.1f}px); review: {", ".join(sheets)}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('segment'); p.add_argument('image'); p.add_argument('--out', required=True)
    p.add_argument('--thr', type=float, default=0.55, help='ink threshold on normalized brightness (0-1)')
    p = sp.add_parser('build'); p.add_argument('dir'); p.add_argument('--library', required=True)
    p.add_argument('--labels'); p.add_argument('--xh', type=float, help='x-height in px if it cannot be measured')
    a = ap.parse_args()
    cmd_segment(a) if a.cmd == 'segment' else cmd_build(a)


if __name__ == '__main__':
    main()
