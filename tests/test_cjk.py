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
        def box(word, *args):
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
    math = E.para_chunks('$f(x)=x^2$')
    mixed = E.para_chunks('求函数 $f(x)=x^2$ 的值。')
    assert len(mixed) == 5 + len(math)
    assert sum(g > 0 for _, g in mixed) == 2 + sum(g > 0 for _, g in math)



if __name__ == '__main__':
    test_wrap()
    test_mixed()
    print('PASS')
