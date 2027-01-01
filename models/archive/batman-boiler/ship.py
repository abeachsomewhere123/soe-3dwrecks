import numpy as np, json
ax = np.load('axes.npy'); along, across, up = ax; c2 = np.load('plane.npy')[2]
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
K, F, U, S = (np.array(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
toP = lambda l: l[0] * along + l[1] * across + (l[2] + c2 * up[1]) * up
toShip = lambda P: np.array([(P - K) @ F, (P - K) @ U, (P - K) @ S])
b = json.load(open('boiler.json')); a, c, r, tt = np.array(b['a']), np.array(b['c']), b['r'], b['t_top']
base, top = toShip(toP(c)), toShip(toP(c + a * tt))
d = top - base; d /= np.linalg.norm(d)
print('ship frame: x forward from midships datum, y up from keel, z to starboard')
print('boiler axis at the seabed', base.round(2), ' top end centre', top.round(2))
print('axis tilt from ship vertical %.1f deg, leaning to %s by %.1f deg, %s by %.1f deg' % (np.degrees(np.arccos(d[1])),
      'port' if d[2] < 0 else 'starboard', np.degrees(np.arctan2(abs(d[2]), d[1])), 'forward' if d[0] > 0 else 'aft', np.degrees(np.arctan2(abs(d[0]), d[1]))))
sea = toShip(toP(np.array([31.3, -1.3, 0.0])))
print('seabed at the boiler is %.2f m above the keel line of the placed hull' % sea[1])
print('stern %.1f bow %.1f; casing %s; funnel at %.1f; boiler centre x %.2f' % (g['stern'], g['bow'], (g['casing']['from'], g['casing']['to']), g['funnel']['at'], (base[0] + top[0]) / 2))
# hull side remains near the boiler: low structure across extents at along 28..35, 0.3..1.5 m high
L = np.load('L.npy'); sel = (L[:, 0] > 27) & (L[:, 0] < 36) & (L[:, 2] > 0.35) & (L[:, 2] < 2.0)
print('raised structure across range (1st, 99th pct):', np.percentile(L[sel, 1], [1, 99]).round(2), 'centre of hull by placement, across:', toShip(toP(np.array([31.4, 0, 1])))[2].round(2))
