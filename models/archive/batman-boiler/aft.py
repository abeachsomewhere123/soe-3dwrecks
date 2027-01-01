import numpy as np, json
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
P = np.fromfile('scan.pos', dtype=np.float32).reshape(-1, 3).astype(float)
K, F, U, S = (np.array(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
Q = P - K; x, y, z = Q @ F, Q @ U, Q @ S
base = np.array([-13.91, 0.29, -0.18]); top = np.array([-14.08, 4.58, -1.53]); ax = (top - base) / np.linalg.norm(top - base)
V = np.c_[x, y, z] - base; t = V @ ax; rad = np.linalg.norm(V - np.outer(t, ax), axis=1)
boiler = ((rad < 1.99) & (t > 0.4) & (t < 4.9)) | ((y > 3.19) & (t > 2.7) & (rad < 3.74))
m = ~boiler
# aft extent of wreck structure (above 0.55 m, i.e. above the sand) along the centreline band
for zb in ((-1, 1), (-3, 3)):
    sel = m & (z > zb[0]) & (z < zb[1]) & (y > 0.6)
    print('aftmost structure above 0.6 m, z in', zb, ':', np.percentile(x[sel], 0.05).round(2))
fig, axs = plt.subplots(2, 3, figsize=(16, 7), dpi=100)
for a, x0 in zip(axs.flat, (-21.0, -20.0, -19.0, -18.0, -17.0, -16.4)):
    s = m & (np.abs(x - x0) < 0.12) & (np.abs(z) < 5)
    a.scatter(z[s], y[s], s=0.5, c='k'); a.set_title(f'x = {x0} (looking forward)'); a.set_aspect('equal'); a.set_xlim(-5, 5); a.set_ylim(0, 3.6); a.grid(alpha=.3)
plt.tight_layout(); plt.savefig('aft-sections.png')
