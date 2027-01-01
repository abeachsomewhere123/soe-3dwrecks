import numpy as np
P = np.fromfile('scan.pos', np.float32).reshape(-1, 3).astype(np.float64)
# Robust seabed plane: fit y = a x + b z + c, keep points near/below it, iterate (seabed is most of the area).
A = np.c_[P[:, 0], P[:, 2], np.ones(len(P))]; keep = np.ones(len(P), bool)
for it in range(8):
    c, *_ = np.linalg.lstsq(A[keep], P[keep, 1], rcond=None)
    r = P[:, 1] - A @ c
    s = np.median(np.abs(r[keep])) * 1.4826
    keep = (r < 1.0 * s) & (r > -3 * s)
print('plane y = %.4f x + %.4f z + %.3f' % tuple(c), 'scatter', round(s, 3), 'kept', keep.mean().round(3))
up = np.array([-c[0], 1, -c[1]]); up /= np.linalg.norm(up)
print('seabed up', up.round(4), 'tilt from model y: %.1f deg' % np.degrees(np.arccos(up[1])))
h = P @ up - (c[2] * up[1])   # height above the plane, along its normal
np.save('h.npy', h); np.save('up.npy', up); np.save('plane.npy', c)
for t in (0.3, 0.6, 1.0, 1.5, 2.0, 2.5, 3.0): print('points above %.1f m: %d' % (t, (h > t).sum()))
