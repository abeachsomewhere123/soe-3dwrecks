import numpy as np, json
from scipy.optimize import least_squares
L = np.load('L.npy'); B = np.load('boiler.npz'); n = B['n']; m = B['m']
def unpack(p):
    th, ph, u, v, r = p
    a = np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])
    return a, np.array([u, v, 0.0]), r
def dist(p, X):
    a, c, r = unpack(p); q = X - c; q -= np.outer(q @ a, a); return np.linalg.norm(q, axis=1)
p = [np.arccos(n[2]), np.arctan2(n[1], n[0]), *(m[:2] - n[:2] / n[2] * m[2]), 1.7]   # axis through the top face centre, down to h = 0
X0 = L[(np.hypot(L[:, 0] - m[0], L[:, 1] - m[1]) < 3.5) & (L[:, 2] > 0.6) & (L[:, 2] < 3.4)]
for win in (0.7, 0.4, 0.25, 0.15, 0.1):
    dd = dist(p, X0); S = X0[np.abs(dd - p[4]) < win]
    p = least_squares(lambda q: dist(q, S) - q[4], p, loss='soft_l1', f_scale=0.03).x
a, c, r = unpack(p); a = a if a[2] > 0 else -a
res = dist(p, S) - r
# angular coverage of the shell points round the axis (how much of the shell was scanned)
e1 = np.cross(a, [0, 0, 1.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(a, e1)
q = S - c; ang = np.degrees(np.arctan2(q @ e2, q @ e1)); cov = len(np.unique((ang // 10).astype(int))) * 10
tilt = np.degrees(np.arccos(a[2]))
lean = a[:2] / np.linalg.norm(a[:2])
print(f'shell: diameter {2*r:.2f} m, rms {np.sqrt(np.mean(res**2)):.3f} m, points {len(S)}, coverage {cov} deg')
print(f'axis tilt from vertical {tilt:.1f} deg; top leans towards (along, across) {lean.round(2)}  [+along = stern, +across = starboard]')
# top rim: highest shell-adjacent points; base: where the axis meets the seabed
top = L[(dist(p, L) < r + 0.1) & (L[:, 2] > 2.0)]
t_top = np.percentile((top - c) @ a, 99)
print(f'top end at {t_top:.2f} m along the axis from the seabed; highest point {top[:,2].max():.2f} m above the seabed')
cen = c + a * (t_top / 2)
print('centre of the visible part (along, across, h):', cen.round(2), ' axis at seabed:', c.round(2))
json.dump({'a': a.tolist(), 'c': c.tolist(), 'r': float(r), 't_top': float(t_top)}, open('boiler.json', 'w'))
