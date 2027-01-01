import numpy as np
from PIL import Image
P = np.fromfile('scan.pos', np.float32).reshape(-1, 3)
print('verts', len(P), 'min', P.min(0).round(2), 'max', P.max(0).round(2))
# height maps: top view (x across, z along), colour = max y
def hmap(a, b, h, res=0.05, name='top.png', lo=None, hi=None):
    amin, bmin = a.min(), b.min()
    W, H = int((a.max() - amin) / res) + 1, int((b.max() - bmin) / res) + 1
    img = np.full((H, W), -99.0)
    ia, ib = ((a - amin) / res).astype(int), ((b - bmin) / res).astype(int)
    np.maximum.at(img, (ib, ia), h)
    m = img > -99; lo = h.min() if lo is None else lo; hi = h.max() if hi is None else hi
    g = np.zeros((H, W, 3), np.uint8)
    t = np.clip((img - lo) / (hi - lo), 0, 1)
    g[..., 0] = (t * 255); g[..., 1] = (np.sqrt(t) * 200); g[..., 2] = ((1 - t) * 160)
    g[~m] = 255
    Image.fromarray(g).save(name); return amin, bmin
print(hmap(P[:, 0], P[:, 2], P[:, 1], name='top.png'))
print(hmap(P[:, 2], -P[:, 1], P[:, 0], name='side.png'))
