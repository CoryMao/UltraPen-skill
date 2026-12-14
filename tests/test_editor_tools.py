"""Live editor, undo and snapshot boundary tests with font glyphs."""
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

from queue import Queue
from threading import Thread
from http.client import HTTPConnection
from unittest.mock import patch
import editor
import hwcs_edit as HE


def exercise(w, server, live):
    def post(endpoint, body, authorized=True):
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=30)
        try:
            conn.request('POST', '/api/'+endpoint, json.dumps(body),
                         {'X-HWCS-Token': live.token} if authorized else {})
            res = conn.getresponse()
            assert res.status == (200 if authorized else 403)
            return json.loads(res.read())
        finally:
            conn.close()

    for endpoint in ('balance','restore','preview'):
        assert not post(endpoint, {}, False)['ok']
    display = next(e['id'] for e in live.data['elements'] if e['kind']=='display')
    assert not post('restore', {'n': -1})['ok']
    preview = post('preview', dict(id=display, text='$$< x^2'))
    assert len(preview['images']) == 2
    assert preview['images'][0]['src'] != preview['images'][1]['src']
    old = live.data['rev']
    plan = post('balance', {})
    assert plan['ok'] and plan['ops'] and live.data['rev']==old
    assert all(not HE.check_op(o, {display:'display'}) for o in plan['ops'])
    result = post('apply', dict(ops=plan['ops'], size='lock'))
    assert result['ok'] and result['data']['columns_used']==1
    assert post('undo', {})['ok']
    paper = dict(op='paper', format='A4', margin=9)
    assert HE.check_op(dict(paper, margin=-1), {})
    result = post('apply', dict(ops=[paper], size='unlock'))
    assert result['ok'] and result['data']['paper']=='A4'
    n = result['data']['history'][0]
    live.writer.join()
    before = (w/'edits.json').read_bytes()
    count = len(list((w/'history').iterdir()))
    # Fail after validating the first destination. No partial writes or new snapshots.
    (w/'edits.json').rename(w/'original')
    (w/'edits.json').symlink_to(w/'original')
    assert not post('restore', dict(n=n))['ok']
    assert (w/'original').read_bytes()==before
    (w/'edits.json').unlink()
    (w/'original').rename(w/'edits.json')
    (w/'history').rename(w/'saved')
    (w/'history').symlink_to(w/'saved', target_is_directory=True)
    assert not post('restore', dict(n=n))['ok']
    (w/'history').unlink()
    (w/'saved').rename(w/'history')
    assert count == len(list((w/'history').iterdir()))
    with patch.object(live, 'render', side_effect=[ValueError('forced failure'), None]):
        assert not post('restore', dict(n=n))['ok']
    assert before == (w/'edits.json').read_bytes()
    assert count == len(list((w/'history').iterdir()))
    live.changed = False
    result = post('restore', dict(n=n))
    assert result['ok'] and result['data']['paper']=='Letter' and live.changed
    assert post('undo', {})['data']['paper']=='A4'
    live.writer.join()
    for path in [w/'config.json', w/'ids.json', w/'lib/index.json']:
        old = editor.revision(w, live.rep, live.sh.ids)
        path.write_bytes((path.read_bytes() if path.exists() else b'{}')+b'\n')
        assert editor.revision(w, live.rep, live.sh.ids)!=old


def main():
    with tempfile.TemporaryDirectory() as folder:
        w = Path(folder)
        fixture(w, '$$< x_i')
        ready = Queue()
        thread = Thread(target=editor.serve, args=(folder, 0, False, lambda *a: ready.put(a)), daemon=True)
        thread.start()
        server, live = ready.get(timeout=30)
        try:
            exercise(w, server, live)
        finally:
            server.shutdown()
            thread.join(30)
    print('PASS')


if __name__ == '__main__':
    main()
