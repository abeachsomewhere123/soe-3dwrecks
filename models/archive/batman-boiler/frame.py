import numpy as np
from PIL import Image, ImageDraw
P = np.fromfile('scan.pos', np.float32).reshape(-1, 3).astype(np.float64)
h = np.load('h.npy'); up = np.load('up.npy')
# horizontal axes: along = principal axis of the wreck (points 0.3 m+ above the seabed), level
W = P[h > 0.3]; Wc = W - W.mean(0); Wc -= np.outer(Wc @ up, up)
w, v = np.linalg.eigh(Wc.T @ Wc); along = v[:, 2]; along -= up * (along @ up); along /= np.linalg.norm(along)
if along[2] < 0: along = -along          # along points to +z (towards the stern end where the boiler is)
across = np.cross(up, along)
print('along', along.round(4), 'across', across.round(4))
L = np.c_[P @ along, P @ across, h]
np.save('L.npy', L); np.save('axes.npy', np.array([along, across, up]))
hi = L[:, 2] > 2.0
print('above 2 m: along %.2f..%.2f across %.2f..%.2f' % (*np.percentile(L[hi, 0], [1, 99]), *np.percentile(L[hi, 1], [1, 99])))
# height map image in level frame
res = 0.04
a0, a1 = L[:, 0].min(), L[:, 0].max(); b0, b1 = L[:, 1].min(), L[:, 1].max()
Wd, Hd = int((b1 - b0) / res) + 1, int((a1 - a0) / res) + 1
img = np.full((Hd, Wd), -9.0)
np.maximum.at(img, (((L[:, 0] - a0) / res).astype(int), ((L[:, 1] - b0) / res).astype(int)), L[:, 2])
np.save('hmap.npy', img); np.save('hmap_origin.npy', np.array([a0, b0, res]))
t = np.clip(img / 4.0, 0, 1); g = np.zeros((Hd, Wd, 3), np.uint8)
g[..., 0] = t * 255; g[..., 1] = np.sqrt(t) * 210; g[..., 2] = (1 - t) * 170; g[img < -8] = 255
im = Image.fromarray(g); d = ImageDraw.Draw(im)
for m in range(int(a0) // 5 * 5, int(a1) + 1, 5):
    y = (m - a0) / res; d.line([(0, y), (12, y)], fill=(0, 0, 0)); d.text((14, y - 5), str(m), fill=(0, 0, 0))
im.save('level-top.png'); print(im.size)
