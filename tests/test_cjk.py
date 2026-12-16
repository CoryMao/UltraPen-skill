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


if __name__ == '__main__':
    test_wrap()
    print('PASS')
