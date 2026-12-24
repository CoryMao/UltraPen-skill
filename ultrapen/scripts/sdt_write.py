#!/usr/bin/env python3
"""Write Chinese characters in a person's hand with SDT (Dai et al., "Disentangling Writer and Character Styles for
Handwriting Generation", CVPR 2023, github.com/dailenson/SDT, code MIT).  Run by han_fill.py; needs torch and
torchvision, nothing else of this folder.

  sdt_write.py REPO CHECKPOINT CONTENT.pkl JOB.json OUT.json [--device cpu|mps|cuda] [--batch 32]

JOB: {"sets": [{"refs": [15 pictures, 64 x 64, 0 = ink, 255 = paper], "chars": "..."}]}
OUT: {"sets": [{"字": [[[x, y], ...] per stroke]}], "seconds": s, "no_content": "..."}

The released weights were trained on CASIA-OLHWDB, which is for academic use: keep them, and what they write, out of
anything published or sold.
"""
import argparse, json, pickle, sys, time
import numpy as np

STEPS = 120                      # pen points per character at most (as SDT's own test script)


class Arrays(pickle.Unpickler):
    """the content table is a third party's pickle: numpy arrays and plain containers only"""
    def find_class(self, module, name):
        if module.split('.')[0] == 'numpy' and name in ('_reconstruct', 'ndarray', 'dtype', 'scalar', '_frombuffer'):
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f'{module}.{name} not allowed')


def strokes(p):
    """(dx, dy, pen down, pen up, end) rows -> the strokes' points"""
    xy = np.cumsum(np.vstack([[0, 0], p[:, :2]]), 0)
    out, cur = [], [xy[0].tolist()]
    for q, s in zip(xy[1:], p[:, 2:]):
        if s[2]:
            break
        cur.append(q.tolist())
        if s[1]:
            out.append(cur)
            cur = []
    return out + ([cur] if len(cur) > 1 else [])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('repo', 'checkpoint', 'content', 'job', 'out'):
        ap.add_argument(name)
    ap.add_argument('--device', default='cpu')
    ap.add_argument('--batch', type=int, default=32)
    a = ap.parse_args()
    import torch
    import torchvision.models as tvm
    sys.path.insert(0, a.repo)
    resnet18 = tvm.resnet18                      # the checkpoint holds the backbone: no ImageNet download
    tvm.resnet18 = lambda pretrained=False, **k: resnet18(weights=None)
    from models.model import SDT_Generator, generate_square_subsequent_mask as causal
    dev = torch.device(a.device)
    model = SDT_Generator(num_encoder_layers=2, num_head_layers=1, wri_dec_layers=2, gly_dec_layers=2)
    model.load_state_dict(torch.load(a.checkpoint, map_location='cpu', weights_only=True))
    model.eval().to(dev)
    content = Arrays(open(a.content, 'rb')).load()
    job = json.load(open(a.job, encoding='utf-8'))

    @torch.no_grad()
    def write(style, chars):
        """the steps of SDT's inference(), each on the points written so far only"""
        B, N = len(chars), len(style)
        f = model.add_position(model.Feat_Encoder(style[:, None]).reshape(N, 512, -1).permute(2, 0, 1))
        m = model.base_encoder(f)
        mw, mg = (h(m).reshape(-1, 1, 512).expand(-1, B, -1) for h in (model.writer_head, model.glyph_head))
        img = np.stack([np.asarray(content[c], np.float32).reshape(64, 64) for c in chars])[:, None] / 255.0
        src = torch.zeros(STEPS + 1, B, 512, device=dev)
        src[0] = model.content_encoder(torch.tensor(img, device=dev)).mean(0)
        out = torch.zeros(STEPS, B, 5, device=dev)
        mask = causal(STEPS + 1).to(dev)
        done = torch.zeros(B, dtype=torch.bool, device=dev)
        rows = torch.arange(B, device=dev)
        for i in range(STEPS):
            src[i] = model.add_position(src[i], step=i)
            h = model.wri_decoder(src[:i + 1], mw, tgt_mask=mask[:i + 1, :i + 1])
            h = model.gly_decoder(h[-1], mg, tgt_mask=mask[:i + 1, :i + 1])
            g = model.EmbtoSeq(h[-1][i])         # 3 pen states, then 20 mixture weights, their means x and y ...
            k = g[:, 3:23].argmax(1)
            state = torch.nn.functional.one_hot(g[:, :3].argmax(1), 3).to(g)
            out[i] = torch.cat([g[:, 23:43][rows, k][:, None], g[:, 43:63][rows, k][:, None], state], 1)
            src[i + 1] = model.SeqtoEmb(out[i])
            done |= state[:, 2] > 0
            if done.all():
                break
        return out.transpose(0, 1).cpu().numpy()

    t0 = time.time()
    res = {'sets': [], 'no_content': ''}
    for s in job['sets']:
        style = torch.tensor(np.array(s['refs'], np.float32) / 255.0, device=dev)
        chars = [c for c in s['chars'] if c in content]
        res['no_content'] += ''.join(c for c in s['chars'] if c not in content and c not in res['no_content'])
        got = {}
        for i in range(0, len(chars), a.batch):
            part = chars[i:i + a.batch]
            for c, p in zip(part, write(style, part)):
                got[c] = [[[round(x, 4), round(y, 4)] for x, y in st] for st in strokes(p)]
            print(f'  {len(got)}/{len(chars)} characters, {time.time() - t0:.0f}s', flush=True)
        res['sets'].append(got)
    res['seconds'] = round(time.time() - t0, 1)
    json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
