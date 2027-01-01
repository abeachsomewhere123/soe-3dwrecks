"""Repair T-junctions: split each triangle at any vertex that lies on one of its open edges.
python3 repair.py raw.glb out_dir   -> out_dir/prim<k>.npz (P, N, T, I) per primitive, plus stats"""
import sys, os, json, struct, numpy as np, time
from scipy.spatial import cKDTree
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True); TOL = float(os.environ.get('TOL', '0.0005'))
b = open(src, 'rb').read(); jl = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+jl]); bin0 = 20 + jl + 8
def acc(i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]; n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}[a['componentType']]; it = np.dtype(dt).itemsize
    o = bin0 + bv.get('byteOffset', 0) + a.get('byteOffset', 0); st = bv.get('byteStride') or n * it
    raw = np.frombuffer(b, np.uint8, (a['count'] - 1) * st + n * it, o)
    return np.lib.stride_tricks.as_strided(raw, (a['count'], n * it), (st, 1)).copy().view(dt).reshape(a['count'], n)
prims = []
for mi, m in enumerate(J['meshes']):
    for pi, p in enumerate(m['primitives']):
        at = p['attributes']
        prims.append(dict(mi=mi, pi=pi, P=acc(at['POSITION']).astype(np.float64), N=acc(at['NORMAL']), T=acc(at['TEXCOORD_0']) if 'TEXCOORD_0' in at else None,
                          I=(acc(p['indices']).ravel() if 'indices' in p else np.arange(J['accessors'][at['POSITION']]['count'])).astype(np.int64).reshape(-1, 3)))
t0 = time.time()
# global corner table: for every face corner, its position id (welded exactly), normal, uv, primitive
P = np.vstack([q['P'] for q in prims]); off = np.cumsum([0] + [len(q['P']) for q in prims])
F = np.vstack([q['I'] + off[k] for k, q in enumerate(prims)]); fprim = np.concatenate([np.full(len(q['I']), k) for k, q in enumerate(prims)])
_, W = np.unique(P, axis=0, return_inverse=True); W = W.ravel(); U = np.zeros((W.max() + 1, 3)); U[W] = P
WF = W[F]
def open_edges(WF):
    E = np.concatenate([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); Es = np.sort(E, axis=1)
    _, ix, c = np.unique(Es, axis=0, return_inverse=True, return_counts=True); return c[ix.ravel()] == 1, E
om, E = open_edges(WF); print(f'faces {len(F)}, open-edge fraction before {om.mean():.4f}', flush=True)
nf = len(F); fid = np.tile(np.arange(nf), 3); slot = np.repeat([0, 1, 2], nf)
oe, of, os_ = E[om], fid[om], slot[om]
B = np.unique(oe.ravel()); tree = cKDTree(U[B])
A0, A1 = U[oe[:, 0]], U[oe[:, 1]]; mid = (A0 + A1) / 2; L = np.linalg.norm(A1 - A0, axis=1)
cand = tree.query_ball_point(mid, L / 2 + TOL)
splits = {}  # face -> list of (slot, t, vertex)
nT = 0
for k, cs in enumerate(cand):
    if len(cs) < 3: continue
    v = B[cs]; v = v[(v != oe[k, 0]) & (v != oe[k, 1])]
    if not len(v): continue
    d = A1[k] - A0[k]; t = ((U[v] - A0[k]) @ d) / (d @ d)
    dist = np.linalg.norm(U[v] - (A0[k] + t[:, None] * d), axis=1)
    ok = (t > 1e-4) & (t < 1 - 1e-4) & (dist < TOL)
    for tt, vv in zip(t[ok], v[ok]): splits.setdefault(of[k], []).append((os_[k], tt, vv)); nT += 1
print(f'T-junction points {nT} on {len(splits)} faces ({time.time()-t0:.0f} s)', flush=True)
# corner attributes: keep per-corner normal + uv from source arrays
CN = np.vstack([q['N'] for q in prims])[F]; CT = np.vstack([q['T'] if q['T'] is not None else np.zeros((len(q['P']), 2), np.float32) for q in prims])[F]
newF, newN, newT, newP = [], [], [], []  # per output face: 3 welded ids + 3 normals + 3 uvs + prim
keepmask = np.ones(nf, bool)
for f, lst in splits.items():
    keepmask[f] = False
    tri = [(WF[f, i], CN[f, i], CT[f, i]) for i in range(3)]
    # insert points edge by edge; each point splits the sub-triangle that holds that edge
    tris = [tri]
    for s, t, v in sorted(lst, key=lambda x: (x[0], x[1])):
        a, bb = tri[s], tri[(s + 1) % 3]
        corner = (v, a[1] * (1 - t) + bb[1] * t, a[2] * (1 - t) + bb[2] * t)
        pa, pb = U[a[0]], U[bb[0]]
        for j, T3 in enumerate(tris):
            found = None
            for e in range(3):
                x, y = T3[e], T3[(e + 1) % 3]
                px, py = U[x[0]], U[y[0]]
                # sub-edge lies on the original edge and contains v strictly inside
                dd = py - px; ll = dd @ dd
                if ll == 0: continue
                tv = ((U[v] - px) @ dd) / ll
                if not (1e-6 < tv < 1 - 1e-6): continue
                if np.linalg.norm(U[v] - (px + tv * dd)) > TOL: continue
                if np.linalg.norm(np.cross(pb - pa, px - pa)) > TOL * np.linalg.norm(pb - pa) * 2: continue
                found = e; break
            if found is not None:
                e = found; x, y, z = T3[e], T3[(e + 1) % 3], T3[(e + 2) % 3]
                tris[j:j + 1] = [(x, corner, z), (corner, y, z)]
                break
    for T3 in tris:
        newF.append([c[0] for c in T3]); newN.append([c[1] for c in T3]); newT.append([c[2] for c in T3]); newP.append(fprim[f])
newF = np.array(newF, np.int64).reshape(-1, 3); newP = np.array(newP)
allWF = np.vstack([WF[keepmask], newF]); allP = np.concatenate([fprim[keepmask], newP])
allN = np.concatenate([CN[keepmask], np.array(newN, np.float32).reshape(-1, 3, 3)]); allT = np.concatenate([CT[keepmask], np.array(newT, np.float32).reshape(-1, 3, 2)])
om2, _ = open_edges(allWF); print(f'faces after {len(allWF)}, open-edge fraction after {om2.mean():.4f} ({time.time()-t0:.0f} s)', flush=True)
# rebuild each primitive: unique (position id, normal, uv) corners
for k, q in enumerate(prims):
    m = allP == k; wf = allWF[m].ravel(); n = allN[m].reshape(-1, 3); t = allT[m].reshape(-1, 2)
    key = np.concatenate([wf[:, None].astype(np.float64), n, t], axis=1)
    uk, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    np.savez(os.path.join(out, f'prim{k}.npz'), P=U[uk[:, 0].astype(np.int64)].astype(np.float32), N=uk[:, 1:4].astype(np.float32), T=uk[:, 4:6].astype(np.float32),
             I=inv.astype(np.uint32), mi=q['mi'], pi=q['pi'], hasT=q['T'] is not None)
print('written', len(prims), 'primitives')
