import numpy as np, json
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
P = np.fromfile('scan.pos', dtype=np.float32).reshape(-1, 3).astype(float)
K, F, U, S = (np.array(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
Q = P - K; x, y, z = Q @ F, Q @ U, Q @ S          # ship frame: x fwd, y up, z starboard
base = np.array([-13.91, 0.29, -0.18]); top = np.array([-14.08, 4.58, -1.53])   # (x, y, z) ship frame
ax = (top - base) / np.linalg.norm(top - base)
V = np.c_[x, y, z] - base; t = V @ ax; rad = np.linalg.norm(V - np.outer(t, ax), axis=1)
boiler = (rad < 1.99) & (t > 0.4) & (t < 4.9)
keep = ~boiler & (x > -24) & (x < -2) & (np.abs(z) < 7)
x, y, z = x[keep], y[keep], z[keep]
res = 0.05; xs = np.arange(-24, -2, res); zs = np.arange(-7, 7, res)
H = np.full((len(zs), len(xs)), np.nan)
ix = ((x + 24) / res).astype(int); iz = ((z + 7) / res).astype(int)
np.fmax.at(H, (iz, ix), y) if False else None
H2 = np.full(H.size, -9.0); np.maximum.at(H2, iz * len(xs) + ix, y); H = H2.reshape(H.shape); H[H < -8] = np.nan
np.save('seat_H.npy', H)
# fill tiny gaps
from scipy.ndimage import generic_filter, gaussian_filter
Hf = np.where(np.isnan(H), np.nanmedian(H), H)
sea = 0.29
fig, a = plt.subplots(figsize=(16, 10), dpi=110)
ls = LightSource(azdeg=315, altdeg=35)
rgb = ls.shade(Hf, cmap=plt.cm.turbo, vmin=sea - 0.3, vmax=sea + 2.2, vert_exag=3, blend_mode='soft', dx=res, dy=res)
a.imshow(rgb, origin='lower', extent=[-24, -2, -7, 7])
cs = a.contour(xs, zs, gaussian_filter(Hf, 2), levels=np.arange(0, 3, 0.25), colors='k', linewidths=0.4)
a.add_patch(plt.Circle((base[0], base[2]), 1.84, fill=False, ec='w', lw=2, ls='--'))
a.set_xlabel('x along ship (m), bow to the right  [stern -22.6]'); a.set_ylabel('z (m), starboard up')
a.set_xticks(range(-24, -1, 1)); a.set_yticks(range(-7, 8, 1)); a.grid(alpha=0.3)
sm = plt.cm.ScalarMappable(cmap=plt.cm.turbo, norm=plt.Normalize(sea - 0.3, sea + 2.2)); fig.colorbar(sm, ax=a, label='height above keel line (m)')
a.set_title('Batman scan, boiler removed: height map of the engine room area (white = boiler footprint now)')
plt.savefig('seat-map.png', bbox_inches='tight')
