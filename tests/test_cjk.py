"""Offline CJK layout and collection tests. Run with python tests/test_cjk.py."""
import io, json, subprocess, sys, tempfile
from pathlib import Path

import cv2
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ultrapen' / 'scripts'))
import hwcs_charset as CS
import hwcs_engine as E
import hwcs_align as AL
import hwcs_lib as HL
import make_template as MT
import plan_template as PT

LONG = '这是一个用于测试中文长段落换行能力的例子。' * 3


def test_wrap():
    assert all(map(CS.is_han, '汉漢㐀𠀀𰀀'))
    assert not any(map(CS.is_han, 'Ａあ。🙂'))
    assert CS.is_cjk_punct('。')
    E.set_library(PT.font_library(LONG + 'onetwhr'))
    chunks = E.para_chunks(LONG)
    assert all(g == 0 for _, g in chunks)
    lines = E.break_lines(chunks, 10)
    assert len(lines) > 1
    assert ''.join(it['v'].ch for line in lines for _, b in line.items for it in b.items) == LONG
    assert [b for line in lines for _, b in line.items] == [b for b, _ in chunks]
    assert all(x + b.w <= 10 for line in lines for x, b in line.items)
    pair = E.para_chunks('中文')
    assert len(E.break_lines(pair, sum(b.w for b, g in pair))) == 1
    assert len(E.para_chunks('one two three')) == 3
    assert len(E.para_chunks('中\ufe0f文')) == 2
    assert len(E.para_chunks('中e\u0301文')) == 3
    assert len(E.para_chunks('`中文`')) == 1


def test_mixed():
    opening, closing = '（《【「『“‘', '，。！？；：、）》】」』”’'
    cases = ('他说：“用 Python 计算，准确率为 95.8%。”', '甲《「乙」》丙！！丁', '中**（**文[[red|。）]]测试')
    E.set_library(PT.font_library(''.join(cases) + "don't f(x)=2 的值求函数"))
    for s in cases:
        plain = ''.join(t for _, t, _, _ in E.parse_inline(s))
        chunks = E.para_chunks(s)
        for width in (0.5, 2, 3, 5, 7, 10, 12):
            rows = [''.join(it['v'].ch for x, b in line.items for it in b.items)
                    for line in E.break_lines(chunks, width)]
            assert ''.join(rows) == plain.replace(' ', '')
            assert all(row[0] not in closing and row[-1] not in opening for row in rows), rows
            for token in ('Python', '95.8%'):
                if token in s:
                    assert any(token in row for row in rows)
    assert all(g == 0 for _, g in E.para_chunks('中Python文'))
    assert sum(g > 0 for _, g in E.para_chunks('中 Python 文')) == 2
    assert len(E.para_chunks('中don’t文')) == 3
    math = E.para_chunks('$f(x)=x^2$')
    mixed = E.para_chunks('求函数 $f(x)=x^2$ 的值。')
    assert len(mixed) == 5 + len(math)
    assert sum(g > 0 for _, g in mixed) == 2 + sum(g > 0 for _, g in math)


SAMPLE = '一、二川小口国森赢，。繁體'
MIX = '他说：“用 Python 计算，准确率为 95.8%。” 求函数 $f(x)=x^2$ 的值。'
SCRIPTS = Path(E.__file__).parent


def plan(root, paper, text):
    out = root / paper
    source = root / 'sheet.md'
    source.write_text(text, encoding='utf8')
    subprocess.run([sys.executable, SCRIPTS / 'plan_template.py', '--content', source, '--paper', paper,
                    '--title', '中文', '--out', out, '--effort', 'quick', '--preview', '--sentences', '1'],
                   check=True, stdout=subprocess.DEVNULL)
    data = json.loads((out / 'plan.json').read_text('utf8'))
    layout = json.loads((out / 'template_layout.json').read_text('utf8'))
    if '“' in text:
        assert set('“”') <= set(data['inventory']['characters'])
    assert set(SAMPLE) <= set(data['inventory']['characters'])
    assert not data['dry_run']['no_glyph']
    assert layout['tid'] and layout['markers_mm']

    def pixels(page, rect):
        clip = fitz.Rect(*(v * 72 / 25.4 for v in rect))
        return page.get_pixmap(clip=clip, dpi=300, colorspace=fitz.csGRAY).samples

    with fitz.open(out / 'template.pdf') as doc:
        labels = {}
        for pg in layout['pages']:
            page = doc[pg['page'] - 1]
            seen = set()
            for cell in pg.get('cells', []):
                x, y, w, h = cell['area_mm']
                assert (x, y) not in seen
                seen.add((x, y))
                assert x > 10 and y > 20 and x + w < layout['page_mm'][0] - 10 and y + h < layout['page_mm'][1] - 10
                ch = cell['ch']
                if not CS.is_cjk(ch):
                    assert h > w
                    continue
                assert w == h
                label = pixels(page, (x, y - 4, x + 6, y))
                assert min(label) < 160, ch
                labels[ch] = label
                assert min(pixels(page, (x + 1, y + 1, x + w - 1, y + h - 1))) == 255
        assert len(set(labels.values())) == len(labels)


def test_templates(root):
    for paper, text in [('A4', SAMPLE + LONG), ('Letter', SAMPLE + MIX + LONG)]:
        plan(root, paper, text)
    try:
        PT.font_library('中𠀀㐀', cjk_path=MT.default_font())
    except SystemExit as e:
        assert all(s in str(e) for s in ('𠀀', 'U+20000', '㐀', 'U+3400'))
    else:
        raise AssertionError('Missing glyphs accepted')


def test_collection(root):
    out = root / 'Letter'
    layout = out / 'template_layout.json'
    lib = root / 'lib'
    px = 300 / 25.4
    font_data = fitz.Font('china-s').buffer
    latin = ImageFont.truetype(MT.default_font(), 97)
    truth, files = {}, []
    with fitz.open(out / 'template.pdf') as doc:
        for pg in json.loads(layout.read_text('utf8'))['pages']:
            if pg['kind'] != 'cells':
                continue
            pix = doc[pg['page'] - 1].get_pixmap(dpi=300, colorspace=fitz.csGRAY)
            page = Image.frombytes('L', (pix.width, pix.height), pix.samples)
            for cell in pg['cells']:
                ch = cell['ch']
                x, y, w, h = [round(v * px) for v in cell['area_mm']]
                if not CS.is_cjk(ch):
                    ImageDraw.Draw(page).text((x + w // 2, y + 124), ch, font=latin, fill=0, anchor='ms')
                    continue
                size = round(w * (0.52 if ch == '小' else 0.74))
                font = ImageFont.truetype(io.BytesIO(font_data), size)
                ink = Image.new('L', (w, h))
                dx, dy = (7, -6) if ch == '小' else (-3, 2)
                ImageDraw.Draw(ink).text((w // 2 + dx, h // 2 + dy), ch, font=font, fill=255, anchor='mm')
                page.paste(0, (x, y, x + w, y + h), ink)
                truth[ch] = np.asarray(ink) > 127
            files.append(root / f"filled{pg['page']}.png")
            page.save(files[-1])
    subprocess.run([sys.executable, SCRIPTS / 'extract_template.py', *files, '--layout', layout,
                    '--library', lib, '--fresh'], check=True, stdout=subprocess.DEVNULL)
    original = HL.load_index(lib)
    AL.normalize(lib)
    assert original == HL.load_index(lib)
    gid = next(g['id'] for g in original['glyphs'] if g['ch'] == '小')
    AL.adjust(lib, [gid], up=0.1, scale=1.1)
    adjusted = next(g for g in HL.load_index(lib)['glyphs'] if g['id'] == gid)
    assert adjusted['base'] > adjusted['base0'] and adjusted['ppu'] < adjusted['ppu0']
    AL.adjust(lib, [gid], reset=True)
    assert original == HL.load_index(lib)

    def bounds(mask):
        y, x = np.where(mask)
        return np.array([x.min(), y.min(), x.max(), y.max()])

    E.set_library(E.Lib(lib))
    E.set_hand({'width_scale': 0.8})
    assert set(truth) <= E.LIB.by.keys()
    errors = []
    for ch, mask in truth.items():
        b = E.glyph_box(ch, jit=0, exact=True)
        v = b.items[0]['v']
        assert v.A.shape == mask.shape, ch
        # One pixel each for PDF rasterization, registration and resampling.
        extraction = np.max(abs(bounds(v.A > 0.5) - bounds(mask)))
        assert extraction <= 3, ch
        near = cv2.dilate(mask.astype('uint8'), np.ones((7, 7), 'uint8'))
        assert not np.any((v.A > 0.25) & (near == 0)), ch
        assert abs(v.w - 1.8) < 0.01 and abs(v.top - 1.6) < 0.01
        cv = E.Canvas(220, 220, v.ppu)
        cv.draw_box(b, 15, 15 + v.base)
        rendered = cv.compose().mean(2) < 128
        rendering = np.max(abs(bounds(rendered) - 15 - bounds(mask)))
        assert rendering <= 3, ch
        errors.append((extraction, rendering))
    print(f'{len(errors)} square glyphs, max edge errors (extracted, rendered) in px: {np.max(errors, axis=0)}')
    E.reset_warnings()
    lines = E.break_lines(E.para_chunks(MIX), 20)
    assert len(lines) > 1 and not E.WARN['missing']
    assert all('squeezed' not in it.get('marks', ()) for line in lines for _, b in line.items for it in b.items)


if __name__ == '__main__':
    test_wrap()
    test_mixed()
    with tempfile.TemporaryDirectory() as tmp:
        test_templates(Path(tmp))
        test_collection(Path(tmp))
    print('PASS')
