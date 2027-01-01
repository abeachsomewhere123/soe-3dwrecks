"""Per-texture masks (1024 px) of faces near the scan's outer edge, for the sand family."""
import json, struct, numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra, connected_components
from scipy import ndimage
from PIL import Image, ImageDraw
b = open('cleanB.glb', 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); B = b[20+n+8:]
def acc(i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]; dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a['componentType']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]; o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    x = np.frombuffer(B, dt, a['count'] * nc, o); return x.reshape(a['count'], nc) if nc > 1 else x
Ps, Ts, Is, Ms = [], [], [], []; off = 0
for m in J['meshes']:
    p = m['primitives'][0]; P = acc(p['attributes']['POSITION']); T = acc(p['attributes']['TEXCOORD_0']); I = acc(p['indices']).astype(np.int64).reshape(-1, 3)
    Ps.append(P); Ts.append(T); Is.append(I + off); Ms.append(np.full(len(I), p['material'])); off += len(P)
V = np.vstack(Ps).astype(np.float64); T = np.vstack(Ts); F = np.vstack(Is); M = np.concatenate(Ms)
_, W = np.unique(np.round(V, 4), axis=0, return_inverse=True); W = W.ravel(); Wv = np.zeros((W.max() + 1, 3)); Wv[W] = V
WF = W[F]; e = np.sort(np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); bl = u[c == 1]
bv = np.unique(bl); nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
outer = bv[lb[bv] == np.bincount(lb[bv]).argmax()]
E = np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); w = np.linalg.norm(Wv[E[:, 0]] - Wv[E[:, 1]], axis=1)
G = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(Wv),) * 2).tocsr(); G = G.maximum(G.T)
d = dijkstra(G, indices=outer, min_only=True, limit=6)[WF].mean(1)
t = np.clip((d - 2.5) / 1.5, 0, 1); wface = 1 - t * t * (3 - 2 * t)          # 1 within 2.5 m, 0 beyond 4 m
mat_img = {i: J['textures'][m_['pbrMetallicRoughness']['baseColorTexture']['index']]['source'] for i, m_ in enumerate(J['materials'])}
R = 1024
for k in range(len(J['images'])):
    sel = np.where((np.vectorize(mat_img.get)(M) == k) & (wface > 0.02))[0]
    im = Image.new('L', (R, R), 0); dr = ImageDraw.Draw(im)
    uv = T[F[sel]] * R
    for f, tri in zip(sel, uv):
        dr.polygon([tuple(x) for x in tri], fill=int(wface[f] * 255))
    a = np.asarray(im, np.float32) / 255
    a = ndimage.grey_dilation(a, size=5); a = ndimage.gaussian_filter(a, 1.5)
    np.save(f'col/rimmask{k:02d}.npy', a.astype(np.float16))
    print(k, 'faces', len(sel), 'coverage %.3f' % (a > 0.5).mean())
