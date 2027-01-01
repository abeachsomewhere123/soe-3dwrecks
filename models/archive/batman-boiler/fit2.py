import numpy as np
from scipy.optimize import least_squares
L = np.load('L.npy'); c0 = np.load('c0.npy')
d = np.hypot(L[:, 0] - c0[0], L[:, 1] - c0[1])
top = L[(d < 1.9) & (L[:, 2] > 2.6)]
# robust plane fit
keep = np.ones(len(top), bool)
for it in range(6):
    m = top[keep].mean(0); w, v = np.linalg.eigh(np.cov((top[keep] - m).T)); n = v[:, 0]
    r = (top - m) @ n; s = np.median(np.abs(r[keep])) * 1.4826; keep = np.abs(r) < 2.5 * s
if n[2] < 0: n = -n
print('top face: centre', m.round(2), 'normal', n.round(3), 'tilt from vertical %.1f deg' % np.degrees(np.arccos(n[2])),
      'dips towards along/across', (-n[:2] / np.linalg.norm(n[:2])).round(2), 'flatness rms %.3f m' % s, 'pts', keep.sum())
# cylinder fit: axis dir (2 angles), a point on the axis (2 params in the plane through m), radius
def unpack(p):
    th, ph, u, v, r = p
    a = np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])
    e1 = np.cross(a, [0, 1, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(a, e1)
    return a, m + u * e1 + v * e2, r
def res(p, X):
    a, c, r = unpack(p); q = X - c; q -= np.outer(q @ a, a); return np.linalg.norm(q, axis=1) - r
th0 = np.arccos(n[2]); ph0 = np.arctan2(n[1], n[0])
best = None
for rr in (1.5, 1.7, 1.9):
    shell = L[(d < 3.2) & (L[:, 2] > 0.4) & (L[:, 2] < 4.7)]
    fit = least_squares(res, [th0, ph0, 0, 0, rr], args=(shell,), loss='soft_l1', f_scale=0.05)
    for it in range(3):
        r_ = np.abs(res(fit.x, shell)); shell = shell[r_ < 0.15]
        fit = least_squares(res, fit.x, args=(shell,), loss='soft_l1', f_scale=0.04)
    if best is None or fit.cost / len(shell) < best[0]: best = (fit.cost / len(shell), fit, shell)
_, fit, shell = best
a, c, r = unpack(fit.x)
if a[2] < 0: a = -a
t = (shell - c) @ a
print('cylinder: radius %.2f m (diameter %.2f), axis' % (r, 2 * r), a.round(3), 'tilt from vertical %.1f deg' % np.degrees(np.arccos(abs(a[2]))),
      'axis-normal angle %.1f deg' % np.degrees(np.arccos(abs(a @ n))))
print('shell points', len(shell), 'rms %.3f' % np.sqrt(np.mean(res(fit.x, shell) ** 2)), 'extent along axis %.2f..%.2f (length %.2f)' % (t.min(), t.max(), t.max() - t.min()))
p_top = c + a * ((m - c) @ a)
print('axis meets top face at', p_top.round(2))
# lowest end: where the axis meets the seabed (h = 0)
k = -c[2] / a[2]; base = c + a * k
print('axis meets seabed at', base.round(2), '; length along axis from seabed to top face %.2f m' % ((p_top - base) @ a))
np.savez('boiler.npz', a=a, c=c, r=r, n=n, m=m)
