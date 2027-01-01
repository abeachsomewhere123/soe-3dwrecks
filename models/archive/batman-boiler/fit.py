import numpy as np
from scipy.optimize import least_squares
L = np.load('L.npy')
# candidate boiler points: high above seabed in the boiler area
hi = (L[:, 2] > 2.8) & (L[:, 0] > 25) & (L[:, 0] < 38) & (L[:, 1] > -6) & (L[:, 1] < 1)
c0 = np.median(L[hi], 0); print('top cluster median', c0.round(2), hi.sum())
for top in (2.8, 3.2, 3.6, 4.0): s = L[:, 2] > top; s &= (np.abs(L[:, 0] - c0[0]) < 4) & (np.abs(L[:, 1] - c0[1]) < 4); print('above', top, s.sum(), 'max h', L[s, 2].max().round(2) if s.any() else '-')
# height distribution of points within 2.2 m of the top cluster's centre (horizontal)
d = np.hypot(L[:, 0] - c0[0], L[:, 1] - c0[1])
near = d < 2.4
hist, edges = np.histogram(L[near, 2], bins=np.arange(-0.5, 4.6, 0.25))
for n, e in zip(hist, edges): print(f'h {e:5.2f}  {n:6d} ' + '#' * int(60 * n / hist.max()))
np.save('c0.npy', c0)
