"""Opt-in review and full print proof using only printed glyphs."""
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

import hwcs_press as press
import hwcs_review as review
import render_sheet as RS
from PIL import Image
from unittest.mock import patch


def main():
    rgb = np.full((120, 150, 3), 255, np.uint8)
    rgb[10:-20, 30:-40] = (120, 90, 110)
    assert review.margins(rgb, 254) == dict(left=3, top=1, right=4, bottom=2)
    assert review.margins(rgb[:5], 254) is None
    out = press.enhance(rgb, 600, True, 1.25, .1)
    assert out[9, 35, 0] < 255 and np.array_equal(out[:, :, 0], out[:, :, 2])
    with tempfile.TemporaryDirectory() as folder:
        w = Path(folder)
        fixture(w, r'$$< \sqrt{x_i^2}')
        sh = RS.Sheet(str(w/'config.json'), str(w/'lib'), [], str(w/'content.md'))
        with patch.object(review, 'margins', side_effect=AssertionError), \
             patch.object(review, 'line_metrics', side_effect=AssertionError), \
             patch.object(review, 'mark_root', side_effect=AssertionError), \
             patch.object(review, 'mark_scripts', side_effect=AssertionError):
            rep = RS.make(sh, str(w/'out'), 100)
        assert 'review' not in rep
        before = (w/'out/sheet.pdf').read_bytes()
        subprocess.run([sys.executable, str(SCRIPTS/'hwcs.py'), '--work', folder, 'proof',
                        '--mono', '--dpi', '300', '--safe', '25', '--flip', 'long',
                        '--contrast', '1.12', '--stroke', '.03'], check=True)
        d = w/'proof/300'
        assert (d/'proof.pdf').read_bytes().startswith(b'%PDF')
        assert (w/'out/sheet.pdf').read_bytes() == before
        data = json.loads((d/'proof.json').read_text())
        assert data['pages']==1 and data['duplex_edge']=='short' and data['warnings']
        r = json.loads((d/'report.json').read_text())
        assert r['review']['collisions_checked'] and r['items'][0]['script_ratio'] > 0
        with Image.open(r['pages'][0]) as image:
            assert image.size == (3300, 2550)
            assert review.margins(np.asarray(image), 300) == data['margins'][0]
        assert any(i['kind']=='margin' for i in data['issues'])
    print('PASS')


if __name__ == '__main__':
    main()
