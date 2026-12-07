"""Enleve les petits points noirs isoles d'une carte (personnes qui marchaient
pendant la cartographie, bruit du lidar). Les murs (longs) sont gardes.
Cree une NOUVELLE carte, l'originale n'est pas modifiee :
    python3 nettoyer_carte.py ~/maps/etage.yaml ~/maps/etage_propre [taille_min_cellules=8]
"""
import os
import sys
from collections import deque

import numpy as np
import yaml


def read_pgm(path):
    with open(path, 'rb') as f:
        data = f.read()
    tok, i = [], 0
    while len(tok) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b'#':
            while data[i:i + 1] not in (b'\n', b''):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tok.append(data[i:j])
        i = j
    w, h = int(tok[1]), int(tok[2])
    return np.frombuffer(data[i + 1:i + 1 + w * h], dtype=np.uint8).reshape(h, w).copy()


def main():
    src, dst = sys.argv[1], sys.argv[2]
    min_size = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    meta = yaml.safe_load(open(src))
    pgm = os.path.join(os.path.dirname(os.path.abspath(src)), meta['image'])
    img = read_pgm(pgm)
    neg = meta.get('negate', 0)
    occ_lim = (1 - meta['occupied_thresh']) * 255
    occ = (img <= occ_lim) if not neg else (img >= meta['occupied_thresh'] * 255)
    h, w = occ.shape
    seen = np.zeros_like(occ)
    removed_cells = removed_blobs = 0
    for y0, x0 in zip(*np.nonzero(occ)):
        if seen[y0, x0]:
            continue
        comp, dq = [], deque([(y0, x0)])
        seen[y0, x0] = True
        while dq:
            y, x = dq.popleft()
            comp.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and occ[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True
                        dq.append((yy, xx))
        if len(comp) < min_size:
            removed_blobs += 1
            removed_cells += len(comp)
            for y, x in comp:
                img[y, x] = 254 if not neg else 0
    out_pgm = dst + '.pgm'
    with open(out_pgm, 'wb') as f:
        f.write(b'P5\n%d %d\n255\n' % (w, h) + img.tobytes())
    meta['image'] = os.path.basename(out_pgm)
    with open(dst + '.yaml', 'w') as f:
        yaml.safe_dump(meta, f, sort_keys=False)
    print(f'{removed_blobs} amas de moins de {min_size} cellules enleves ({removed_cells} cellules), '
          f'{int(occ.sum()) - removed_cells} cellules de mur gardees')
    print('Nouvelle carte :', dst + '.yaml')


if __name__ == '__main__':
    main()
