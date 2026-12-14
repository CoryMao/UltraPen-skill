"""Exercise full-source ranking and the supplement command with font glyphs."""
import sys
from pathlib import Path
import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / 'ultrapen' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import json
import subprocess
import tempfile
from plan_template import font_library
from hwcs_lib import LibraryWriter


def fixture(work, text):
    lib = LibraryWriter(str(work/'lib'))
    for ch, variants in font_library('abxyi012D()').by.items():
        v = variants[0]
        lib.add(ch, v.A, v.base, v.ppu, 'O')
    lib.save()
    (work/'content.md').write_text(text, encoding='utf-8')
    (work/'config.json').write_text(json.dumps(dict(paper='Letter', pages=1, columns=1)))
    (work/'hwcs.json').write_text(json.dumps(dict(content=str(work/'content.md'),
        config=str(work/'config.json'), library=str(work/'lib'), paper='Letter')))

import hwcs
import hwcs_confusable as C


def main():
    with tempfile.TemporaryDirectory() as folder:
        w = Path(folder)
        fixture(w, '$$< ' + 'x+'*80 + '0D')
        lib = LibraryWriter(str(w/'lib'))
        v = font_library('D').by['D'][0]
        lib.add('0', v.A, v.base, v.ppu, 'O', gid='ambiguous')
        lib.save()
        chars = C.used_chars(hwcs.State(folder))
        assert 'D' in chars and '0' in chars
        ranked = C.rank_glyphs(str(w/'lib'), chars, .99)
        assert any(i['pair']=='0D' for i in ranked['pairs'])
        assert ranked['best']['0'] != 'ambiguous'
        subprocess.run([sys.executable, str(SCRIPTS/'hwcs.py'), '--work', folder, 'supplement',
                        '--confusable', '--copies', '3'], check=True)
        assert (w/'supplement1/template.pdf').read_bytes().startswith(b'%PDF')
        assert len(hwcs.State(folder)['layouts']) == 1
    print('PASS')


if __name__ == '__main__':
    main()
