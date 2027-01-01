import numpy as np, json
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
P = np.fromfile('scan.pos', dtype=np.float32).reshape(-1, 3).astype(float)
K, F, U, S = (np.array(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
Q = P - K; x, y, z = Q @ F, Q @ U, Q @ S
base = np.array([-13.91, 0.29, -0.18]); top = np.array([-14.08, 4.58, -1.53]); ax = (top - base) / np.linalg.norm(top - base)
V = np.c_[x, y, z] - base; t = V @ ax; rad = np.linalg.norm(V - np.outer(t, ax), axis=1)
boiler = (rad < 1.99) & (t > 0.4) & (t < 4.9)
fig, axs = plt.subplots(3, 1, figsize=(16, 13), dpi=100)
# 1: elevation of a centreline strip, coloured by z
m = (np.abs(z) < 1.0) & (x > -24) & (x < -6); s = np.random.rand(m.sum()) < 0.5
axs[0].scatter(x[m][s], y[m][s], c=np.where(boiler[m][s], 0.5, z[m][s]), s=0.3, cmap='coolwarm', vmin=-1, vmax=1)
axs[0].set_title('Centreline strip |z|<1 m, side elevation (bow right). Boiler points grey-ish'); axs[0].set_aspect('equal'); axs[0].grid(alpha=.3); axs[0].set_xticks(range(-24, -5))
# 2: cross-sections across the ship at stations aft of / forward of the boiler
for i, (x0, col) in enumerate(((-19.0, 'C0'), (-17.5, 'C1'), (-11.0, 'C2'), (-9.0, 'C3'))):
    m = (np.abs(x - x0) < 0.15) & ~boiler
    axs[1].scatter(z[m], y[m] + 0 * i, s=0.6, c=col, label=f'x = {x0}')
axs[1].legend(); axs[1].set_title('Cross-sections (looking forward, starboard right)'); axs[1].set_aspect('equal'); axs[1].grid(alpha=.3); axs[1].set_xlim(-6, 6)
# 3: plan of points higher than 1.4 m, non-boiler
m = (y > 1.4) & ~boiler & (x > -24) & (x < -6) & (np.abs(z) < 6)
axs[2].scatter(x[m], z[m], c=y[m], s=0.3, cmap='turbo', vmin=1.4, vmax=3.2); axs[2].set_aspect('equal'); axs[2].grid(alpha=.3); axs[2].set_xticks(range(-24, -5))
axs[2].add_patch(plt.Circle((base[0], base[2]), 1.84, fill=False, ec='k', ls='--')); axs[2].set_title('Plan: non-boiler structure higher than 1.4 m (colour = height 1.4..3.2)')
plt.tight_layout(); plt.savefig('prof.png')
for name, mm in (('aft centreline block', (x > -20) & (x < -15.6) & (np.abs(z) < 0.7) & ~boiler), ('port arc', (x > -15) & (x < -12) & (z < -1.5) & (z > -3.3) & ~boiler), ('stbd ridge', (x > -15) & (x < -8) & (z > 1.4) & (z < 3.5) & ~boiler)):
    print(name, 'max h', y[mm].max().round(2), 'p95', np.percentile(y[mm], 95).round(2))
