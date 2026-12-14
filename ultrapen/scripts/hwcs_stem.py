"""Delimiters for the opt-in STEM style."""


def delimiters(atoms, size):
    """Grow matched single-glyph fences without changing the inside or crossing groups."""
    stack = []
    for j, (box, _) in enumerate(atoms):
        if len(box.items) != 1 or box.items[0]['k'] != 'g':
            continue
        ch = box.items[0]['v'].ch
        if ch in '([':
            stack.append((ch, j))
        elif ch in ')]' and stack:
            left, start = stack.pop()
            if left+ch not in ('()', '[]') or start+1 == j:
                continue
            inside = [a for a,_ in atoms[start+1:j]]
            top, depth = max(a.h for a in inside), max(a.d for a in inside)
            if top+depth < 2.1*size:
                continue
            for fence in (atoms[start][0], box):
                g = fence.items[0]
                h, d = max(fence.h,top+.09*size), max(fence.d,depth+.09*size)
                span = (g['v'].top+g['v'].dep)*g['s']
                if span <= 0:
                    continue
                g['sy'] = (h+d)/span
                g['y'] = g['v'].dep*g['s']*g['sy']-d
                fence.h, fence.d = h,d
