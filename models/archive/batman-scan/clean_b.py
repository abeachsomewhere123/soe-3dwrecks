"""Batman cleanup: trim curled/stretched rim, drop fragments, fill holes, write GLB.
Usage: python3 clean.py in.glb out.glb"""
import sys, json, struct, numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

src, dst = sys.argv[1], sys.argv[2]
RISE = np.sin(np.radians(12))   # rim rising toward the edge by more than this
STEEP_NY = 0.5                  # normal more than 60 degrees from up
STRETCH = 0.35                  # metres: longest edge of a stretched rim triangle
EDGE_BAND = 0.25                # always trim this close to the edge (removes jaggies)
RIM_ZONE = 4.0                  # never trim further than this from the original edge
MIN_PIECE = 5000                # faces: smaller loose pieces are dropped

# ---------- read GLB ----------
b = open(src, 'rb').read()
jl = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+jl])
bin0 = 20 + jl + 8; BIN = b[bin0:]
def acc(i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]
    o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    return np.frombuffer(BIN, dt, a['count'] * nc, o).reshape(a['count'], nc) if nc > 1 else np.frombuffer(BIN, dt, a['count'], o)
chunks = []
for node in J['nodes']:
    if 'mesh' not in node: continue
    assert not any(k in node for k in ('matrix', 'translation', 'rotation', 'scale'))
    for p in J['meshes'][node['mesh']]['primitives']:
        at = p['attributes']
        chunks.append(dict(P=acc(at['POSITION']).astype(np.float64), N=acc(at['NORMAL']).astype(np.float32),
                           T=acc(at['TEXCOORD_0']).astype(np.float32), I=acc(p['indices']).astype(np.int64).reshape(-1, 3),
                           mat=p['material']))
print('chunks', len(chunks), 'faces', sum(len(c['I']) for c in chunks))

# ---------- global arrays + weld ----------
V = np.vstack([c['P'] for c in chunks]); NV = np.vstack([c['N'] for c in chunks]); TV = np.vstack([c['T'] for c in chunks])
vchunk = np.concatenate([np.full(len(c['P']), k) for k, c in enumerate(chunks)])
off = np.cumsum([0] + [len(c['P']) for c in chunks])
F = np.vstack([c['I'] + off[k] for k, c in enumerate(chunks)])
fchunk = np.concatenate([np.full(len(c['I']), k) for k, c in enumerate(chunks)])
_, W = np.unique(np.round(V, 4), axis=0, return_inverse=True); W = W.ravel()
Wv = np.zeros((W.max() + 1, 3)); Wv[W] = V
keep = np.ones(len(F), bool)

def topo(mask):
    WF = W[F[mask]]
    e = np.sort(np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]), axis=1)
    u, inv, cnt = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return WF, u, inv.ravel(), cnt

def face_graph(mask):
    WF, u, inv, cnt = topo(mask)
    nf = len(WF); fid = np.tile(np.arange(nf), 3)
    order = np.argsort(inv, kind='stable'); s_inv = inv[order]; s_f = fid[order]
    same = s_inv[1:] == s_inv[:-1]
    a, c = s_f[:-1][same], s_f[1:][same]
    G = sp.coo_matrix((np.ones(len(a)), (a, c)), shape=(nf, nf)).tocsr()
    return G.maximum(G.T), WF, u, inv, cnt

P = Wv[W[F]]
fn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
el = np.linalg.norm(P - np.roll(P, 1, axis=1), axis=2).max(1)
cent = P.mean(1)

# distance from the ORIGINAL outer edge (limits the trim to the rim zone)
WF0, u0, inv0, cnt0 = topo(keep)
bnd0 = u0[cnt0 == 1]
E = np.vstack([WF0[:, [0, 1]], WF0[:, [1, 2]], WF0[:, [2, 0]]]); w = np.linalg.norm(Wv[E[:, 0]] - Wv[E[:, 1]], axis=1)
Gv = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(Wv),) * 2).tocsr(); Gv = Gv.maximum(Gv.T)
nlab, lab = connected_components(sp.coo_matrix((np.ones(len(bnd0)), (bnd0[:, 0], bnd0[:, 1])), shape=(len(Wv),) * 2), directed=False)
bv0 = np.unique(bnd0); big = np.bincount(lab[bv0]).argmax(); outer0 = bv0[lab[bv0] == big]
d0 = dijkstra(Gv, indices=outer0, min_only=True, limit=RIM_ZONE + 1)[W[F]].min(1)

# ---------- trim the rim, iterating as the edge moves in ----------
for it in range(12):
    G, WF, u, inv, cnt = face_graph(keep)
    idx = np.where(keep)[0]
    bverts = np.unique(u[cnt == 1])
    # current outer edge only (largest boundary loop)
    bl = u[cnt == 1]
    nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
    big = np.bincount(lb[bverts]).argmax(); outer = bverts[lb[bverts] == big]
    tree = cKDTree(Wv[outer][:, [0, 2]])
    dist, j = tree.query(cent[idx][:, [0, 2]])
    inward = cent[idx][:, [0, 2]] - Wv[outer][j][:, [0, 2]]
    inward /= np.linalg.norm(inward, axis=1, keepdims=True) + 1e-9
    rise = (fn[idx][:, [0, 2]] * inward).sum(1)          # >0: surface climbs toward the edge
    bad = (((fn[idx, 1] < 0.25) & (el[idx] > 0.15)) | (fn[idx, 1] < 0.0)) & (d0[idx] < RIM_ZONE)
    # seeds: bad faces on the outer edge
    on_edge = np.isin(WF, outer).any(1) & bad
    if not on_edge.any(): break
    Gb = G[bad][:, bad]
    bi = np.where(bad)[0]; seeds = np.where(on_edge[bi])[0]
    nc, cl = connected_components(Gb, directed=False)
    hit = np.isin(cl, np.unique(cl[seeds]))
    remove = idx[bi[hit]]
    keep[remove] = False
    print(f'pass {it}: removed {len(remove)} faces')
    if len(remove) < 50: break

# ---------- smooth the outline: shave fringes narrower than ~2*OPEN_R (seen from above) ----------
from scipy import ndimage
OPEN_R = float(__import__('os').environ.get('OPEN_R', '0'))
GRID = 0.05
if OPEN_R > 0:
    kc = cent[keep][:, [0, 2]]
    lo = kc.min(0) - 2; ij = np.floor((kc - lo) / GRID).astype(int)
    shape = ij.max(0) + int(4 / GRID)
    mask = np.zeros(shape, bool)
    # rasterise each kept face by its three corners and centroid
    Pk = Wv[W[F[keep]]][:, :, [0, 2]]
    for pts in (Pk[:, 0], Pk[:, 1], Pk[:, 2], Pk.mean(1)):
        q = np.floor((pts - lo) / GRID).astype(int); mask[q[:, 0], q[:, 1]] = True
    mask = ndimage.binary_closing(mask, iterations=2)
    mask = ndimage.binary_fill_holes(mask)
    r = int(round(OPEN_R / GRID)); yy, xx = np.mgrid[-r:r+1, -r:r+1]; disk = xx**2 + yy**2 <= r*r
    opened = ndimage.binary_opening(mask, structure=disk)
    inside = opened[ij[:, 0], ij[:, 1]]
    # only shave near the original edge
    shave = np.where(keep)[0][(~inside) & (d0[keep] < RIM_ZONE)]
    keep[shave] = False
    print('outline smoothing removed', len(shave), 'faces')

# ---------- loose pieces ----------
G, WF, u, inv, cnt = face_graph(keep)
nc, cl = connected_components(G, directed=False)
sizes = np.bincount(cl); idx = np.where(keep)[0]
drop = idx[sizes[cl] < MIN_PIECE]; keep[drop] = False
print('pieces', nc, 'dropped faces', len(drop))

# ---------- ears: faces with 2+ boundary edges, a few passes ----------
for it in range(4):
    WF, u, inv, cnt = topo(keep)
    be = (cnt[inv] == 1).reshape(3, -1).sum(0)
    ears = np.where(keep)[0][be >= 2]
    if not len(ears): break
    keep[ears] = False
print('after ears faces', keep.sum())

# ---------- pinch points: boundary vertices shared by two edge runs ----------
for it in range(20):
    WF, u, inv, cnt = topo(keep)
    bl = u[cnt == 1]
    deg = np.bincount(bl.ravel(), minlength=len(Wv))
    pinch = np.where(deg > 2)[0]
    if not len(pinch): break
    hit = np.isin(WF, pinch).any(1)
    keep[np.where(keep)[0][hit]] = False
    # and any ears that leaves
    WF, u, inv, cnt = topo(keep)
    be = (cnt[inv] == 1).reshape(3, -1).sum(0)
    keep[np.where(keep)[0][be >= 2]] = False
print('pinch passes', it, 'faces', keep.sum())

# ---------- holes: every boundary loop except the outer edge ----------
WF, u, inv, cnt = topo(keep)
bl = u[cnt == 1]
# orient boundary edges as they appear in faces, so the fill faces the same way
fe = np.stack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]], 0).reshape(-1, 2)   # edge order matches inv layout
isb = cnt[inv] == 1
de = fe[isb]                                   # directed boundary edges a->b (face on the left)
fidx = np.tile(np.where(keep)[0], 3)[isb]      # owning original face
nxt = {}
for (a, c), f in zip(de, fidx): nxt[a] = (c, f)
seen = set(); loops = []
for a0 in list(nxt):
    if a0 in seen: continue
    loop = []; a = a0
    while a not in seen and a in nxt:
        seen.add(a); c, f = nxt[a]; loop.append((a, f)); a = c
    if len(loop) >= 3: loops.append(loop)
spans = [np.ptp(Wv[[a for a, _ in L]][:, [0, 2]], axis=0).max() for L in loops]
outer_i = int(np.argmax(spans))
print('spans', sorted([round(s,2) for s in spans])[::-1][:20]); print('boundary loops', len(loops), 'outer span', round(spans[outer_i], 1), 'holes', len(loops) - 1,
      'largest hole span', round(max([s for i, s in enumerate(spans) if i != outer_i] or [0]), 2))

# map welded vertex -> a representative original vertex per chunk
newF = []; newV = []; newN = []; newT = []; newC = []; nextv = len(V)
rep = {}
for orig in range(len(V)):
    pass
fv = F[keep]; fc = fchunk[keep]
from collections import defaultdict
wv_chunk = defaultdict(dict)
for k in range(len(chunks)):
    sel = vchunk == k
    for o, wi in zip(np.where(sel)[0], W[sel]): wv_chunk[wi].setdefault(k, o)
filled = 0
for i, L in enumerate(loops):
    if i == outer_i: continue
    ws = [a for a, _ in L]; fs = [f for _, f in L]
    k = np.bincount(fchunk[fs]).argmax()
    # vertex ids in chunk k (nearest same-chunk vertex on the loop for UVs if missing)
    ids = []
    have = [wv_chunk[a].get(k) for a in ws]
    for a, o in zip(ws, have):
        if o is None:
            cand = [h for h in have if h is not None]
            near = min(cand, key=lambda h: np.linalg.norm(V[h] - Wv[a]))
            o = nextv; nextv += 1
            newV.append(Wv[a]); newN.append(NV[near]); newT.append(TV[near]); newC.append(k)
        ids.append(o)
    pts = np.array([V[o] if o < len(V) else newV[o - len(V)] for o in ids])
    c = nextv; nextv += 1
    uvs = np.array([TV[o] if o < len(V) else newT[o - len(V)] for o in ids])
    nrm = np.array([NV[o] if o < len(V) else newN[o - len(V)] for o in ids]).mean(0)
    newV.append(pts.mean(0)); newN.append(nrm / (np.linalg.norm(nrm) + 1e-9)); newT.append(uvs.mean(0)); newC.append(k)
    for j in range(len(ids)):
        # boundary edge a->b has the mesh on its left, so the fill runs b->a
        newF.append((ids[(j + 1) % len(ids)], ids[j], c)); 
    filled += 1
newF = np.array(newF, np.int64).reshape(-1, 3)
print('filled holes', filled, 'new faces', len(newF))

# ---------- flatten the upturned rim onto the local seabed ----------
FLAT_D = 3.0     # metres from the edge over which the rim is eased down
WF, u, inv, cnt = topo(keep)
used = np.unique(WF)
WE = np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); ww = np.linalg.norm(Wv[WE[:, 0]] - Wv[WE[:, 1]], axis=1)
Gk = sp.coo_matrix((ww, (WE[:, 0], WE[:, 1])), shape=(len(Wv),) * 2).tocsr(); Gk = Gk.maximum(Gk.T)
bl = u[cnt == 1]; bvs = np.unique(bl)
nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
outer = bvs[lb[bvs] == np.bincount(lb[bvs]).argmax()]
dv = dijkstra(Gk, indices=outer, min_only=True, limit=8.0)
rim = used[dv[used] < FLAT_D]
inner = used[(dv[used] >= FLAT_D) & (dv[used] < FLAT_D + 3.0)]
tin = cKDTree(Wv[inner][:, [0, 2]])
# seabed plane per 0.5 m cell from the inner band within 5 m, refit without points standing >0.25 m proud
cells = np.unique(np.floor(Wv[rim][:, [0, 2]] / 0.5).astype(int), axis=0)
cc = (cells + 0.5) * 0.5
target = np.full(len(cells), np.nan)
for i, c in enumerate(cc):
    nb = tin.query_ball_point(c, 5.0)
    if len(nb) < 30: continue
    p = Wv[inner[nb]]
    A = np.c_[p[:, 0] - c[0], p[:, 2] - c[1], np.ones(len(p))]
    co = np.linalg.lstsq(A, p[:, 1], rcond=None)[0]
    for _ in range(3):
        res = p[:, 1] - A @ co; ok = res < 0.25
        if ok.sum() < 20: break
        co = np.linalg.lstsq(A[ok], p[ok, 1], rcond=None)[0]
    target[i] = co[2]
okc = ~np.isnan(target)
tc = cKDTree(cc[okc])
# interpolate cell targets to rim vertices (inverse distance, 4 nearest)
dd, jj = tc.query(Wv[rim][:, [0, 2]], k=4)
wgt = 1 / (dd + 0.05); ty = (target[okc][jj] * wgt).sum(1) / wgt.sum(1)
t = np.clip(1 - dv[rim] / FLAT_D, 0, 1); t = t * t * (3 - 2 * t)     # 1 at the edge, 0 at FLAT_D
before = Wv[rim, 1].copy()
Wv[rim, 1] = before + t * (ty - before)
print('flattened', len(rim), 'rim vertices; mean |shift| %.2f m, max %.2f m' % (np.abs(Wv[rim,1]-before).mean(), np.abs(Wv[rim,1]-before).max()))

# ---------- smooth the outline in plan (edge vertices only) ----------
nbr = {}
for a, c in bl: nbr.setdefault(a, []).append(c); nbr.setdefault(c, []).append(a)
ring = np.array([a for a in outer if len(nbr.get(a, [])) == 2])
na = np.array([nbr[a][0] for a in ring]); nc_ = np.array([nbr[a][1] for a in ring])
for _ in range(int(__import__('os').environ.get('SMOOTH_IT', '15'))):
    mid = (Wv[na] + Wv[nc_]) / 2
    Wv[ring, 0] += 0.5 * (mid[:, 0] - Wv[ring, 0]); Wv[ring, 2] += 0.5 * (mid[:, 2] - Wv[ring, 2])
# push welded positions back to every original copy, drop faces that flipped
V = Wv[W].copy()
P2 = Wv[W[F]]; n2 = np.cross(P2[:, 1] - P2[:, 0], P2[:, 2] - P2[:, 0])
flip = keep & (n2[:, 1] < 0) & (fn[:, 1] > 0.2)
keep[flip] = False; fv = F[keep]; fc = fchunk[keep]
print('outline smoothed; dropped', flip.sum(), 'flipped faces')

# ---------- assemble per chunk and write ----------
allV = np.vstack([V] + ([np.array(newV)] if newV else [])); allN = np.vstack([NV] + ([np.array(newN, np.float32)] if newN else []))
allT = np.vstack([TV] + ([np.array(newT, np.float32)] if newT else []))
allC = np.concatenate([vchunk, np.array(newC, int)])
Fk = np.vstack([fv, newF]); Ck = np.concatenate([fc, allC[newF[:, 2]] if len(newF) else []]).astype(int)

out = {'asset': {'version': '2.0', 'generator': 'SOE Batman cleanup'}, 'scene': 0, 'scenes': [{'nodes': []}],
       'nodes': [], 'meshes': [], 'accessors': [], 'bufferViews': [], 'buffers': [],
       'materials': J['materials'], 'textures': J['textures'], 'images': [], 'samplers': J.get('samplers', [])}
if not out['samplers']: del out['samplers']
blob = bytearray()
def add(data, target=None):
    while len(blob) % 4: blob.append(0)
    o = len(blob); blob.extend(data.tobytes())
    bv = {'buffer': 0, 'byteOffset': o, 'byteLength': data.nbytes}
    if target: bv['target'] = target
    out['bufferViews'].append(bv); return len(out['bufferViews']) - 1
for k, ch in enumerate(chunks):
    fk = Fk[Ck == k]
    if not len(fk): continue
    used, remap = np.unique(fk, return_inverse=True)
    pos = allV[used].astype(np.float32); nor = allN[used]; uv = allT[used]; ind = remap.reshape(-1).astype(np.uint32 if len(used) > 65535 else np.uint16)
    a = []
    for arr, typ, tgt in ((pos, 'VEC3', 34962), (nor, 'VEC3', 34962), (uv, 'VEC2', 34962)):
        acc_ = {'bufferView': add(np.ascontiguousarray(arr), tgt), 'componentType': 5126, 'count': len(arr), 'type': typ}
        if typ == 'VEC3' and arr is pos: acc_['min'] = pos.min(0).tolist(); acc_['max'] = pos.max(0).tolist()
        out['accessors'].append(acc_); a.append(len(out['accessors']) - 1)
    out['accessors'].append({'bufferView': add(ind, 34963), 'componentType': 5125 if ind.dtype == np.uint32 else 5123, 'count': len(ind), 'type': 'SCALAR'})
    out['meshes'].append({'primitives': [{'attributes': {'POSITION': a[0], 'NORMAL': a[1], 'TEXCOORD_0': a[2]}, 'indices': len(out['accessors']) - 1, 'material': ch['mat']}]})
    out['nodes'].append({'mesh': len(out['meshes']) - 1}); out['scenes'][0]['nodes'].append(len(out['nodes']) - 1)
for im in J['images']:
    bv = J['bufferViews'][im['bufferView']]; o = bv.get('byteOffset', 0)
    data = np.frombuffer(BIN, np.uint8, bv['byteLength'], o)
    out['images'].append({'bufferView': add(data), 'mimeType': im['mimeType']})
while len(blob) % 4: blob.append(0)
out['buffers'] = [{'byteLength': len(blob)}]
js = json.dumps(out, separators=(',', ':')).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
with open(dst, 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
    f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II', len(blob), 0x004E4942)); f.write(blob)
print('wrote', dst, 'faces', len(Fk))
