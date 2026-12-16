"""Offline CJK layout and collection tests. Run with python tests/test_cjk.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ultrapen' / 'scripts'))
import hwcs_charset as CS
import hwcs_engine as E

LONG = '这是一个用于测试中文长段落换行能力的例子。' * 3


def test_wrap():
    assert all(map(CS.is_han, '汉漢㐀𠀀𰀀'))
    assert not any(map(CS.is_han, 'Ａあ。🙂'))
    assert CS.is_cjk_punct('。')
    E.set_library(E.Lib(None, auto_synth=False))
    # Missing glyphs have a fixed advance of 0.6. Track the source of each box.
    from unittest.mock import patch
    with patch.object(E, 'word_box', wraps=E.word_box) as draw:
        chunks = E.para_chunks(LONG)
        assert ''.join(c.args[0] for c in draw.call_args_list) == LONG
    assert all(g == 0 for _, g in chunks)
    lines = E.break_lines(chunks, 3.1)
    assert len(lines) > 1
    assert [b for line in lines for x, b in line.items] == [b for b, g in chunks]
    assert all(x + b.w <= 3.1 for line in lines for x, b in line.items)
    pair = E.para_chunks('中文')
    assert len(E.break_lines(pair, sum(b.w for b, g in pair))) == 1
    assert len(E.para_chunks('one two three')) == 3
    assert len(E.para_chunks('中️文')) == 2
    assert len(E.para_chunks('中é文')) == 3
    assert len(E.para_chunks('`中文`')) == 1


def test_mixed():
    opening, closing = '（《【「『“‘', '，。！？；：、）》】」』”’'
    for s in ('他说：“用 Python 计算，准确率为 95.8%。”', '甲《「乙」》丙！！丁', '中**（**文[[red|。）]]测试'):
        plain = ''.join(t for _, t, _, _ in E.parse_inline(s))
        from unittest.mock import patch
        def box(word, *args, exact=False):
            b = E.Box(len(word))
            b.items = [dict(k='s', pts=[], x=0, y=0, text=word)]
            return b
        with patch.object(E, 'word_box', box):
            chunks = E.para_chunks(s)
        for width in (0.5, 2, 3, 5, 7, 10, 12):
            rows = [''.join(it['text'] for x, b in line.items for it in b.items)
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
    import json
    import subprocess
    import pymupdf as fitz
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
    with fitz.open(out / 'template.pdf') as doc:
        labels = {}
        for pg in layout['pages']:
            page = doc[pg['page'] - 1]
            seen = set()
            for cell in pg.get('cells', []):
                x, y, w, h = cell['area_mm']
                assert (x, y) not in seen
                seen.add((x, y))
                assert x > 10 and y > 20 and x+w < layout['page_mm'][0]-10 and y+h < layout['page_mm'][1]-10
                ch = cell['ch']
                if not CS.is_cjk(ch):
                    assert h > w
                    continue
                assert w == h
                def pixels(rect):
                    clip = fitz.Rect(*(v * 72 / 25.4 for v in rect))
                    return page.get_pixmap(clip=clip, dpi=300, colorspace=fitz.csGRAY).samples
                label = pixels((x, y-4, x+6, y))
                assert min(label) < 160, ch
                labels[ch] = label
                assert min(pixels((x+1, y+1, x+w-1, y+h-1))) == 255
        assert len(set(labels.values())) == len(labels)
    return layout


def test_templates(root):
    import plan_template as PT
    for paper, text in [('A4', SAMPLE + LONG), ('Letter', SAMPLE + MIX)]:
        plan(root, paper, text)
    try:
        PT.font_library('中𠀀㐀')
    except SystemExit as e:
        assert all(s in str(e) for s in ('𠀀', 'U+20000', '㐀', 'U+3400'))
    else:
        raise AssertionError('Missing glyphs accepted')



if __name__ == '__main__':
    test_wrap()
    test_mixed()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        test_templates(Path(tmp))
    print('PASS')
