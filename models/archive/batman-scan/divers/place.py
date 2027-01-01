"""Place the three Wareatea technical divers on the Batman (heights as on the Wareatea) and write divers.glb in the Batman's own coordinates."""
import json, struct, numpy as np, pickle, trimesh, math
Vw = np.load('../start/Vw.npy'); F = np.load('../start/F.npy'); mesh = trimesh.Trimesh(Vw, F, process=False)
M = np.array([0.99972,0.02381,0.00057,0,-0.02381,0.99857,0.04785,0,0.00057,-0.04785,0.99885,0,-1.65961,0.06008,-17.63564,1]).reshape(4,4).T
Minv = np.linalg.inv(M)
divers = pickle.load(open('divers.pkl', 'rb'))
# world (viewer) placements: x, z, heading (deg, 0 = towards -z i.e. towards the far end), clearance above what is below
PLACE = {0: (2.0, 11.0, -60, 1.65), 1: (1.5, 1.5, 55, 1.2), 2: (-0.5, -11.0, -60, 2.1)}
out = []
for k, (px, pz, hd, clr) in PLACE.items():
    S = np.vstack([q['V'] for q in divers[k]]); c = S.mean(0)
    P = S[:, [0, 2]] - c[[0, 2]]; w, U = np.linalg.eigh(np.cov(P.T)); ax = U[:, 1]; t = P @ ax
    # +ax = front: the end carrying the scooter (bright orange/yellow parts)
    bright = [q for q in divers[k] if (lambda c: c[0] > 0.4 and c[2] < 0.1)(q['mat']['pbrMetallicRoughness'].get('baseColorFactor', [0, 0, 0]))]
    fb = np.vstack([q['V'] for q in bright]).mean(0)
    if (fb[[0, 2]] - c[[0, 2]]) @ ax < 0: ax = -ax
    h0 = math.atan2(ax[1], ax[0]); hn = math.atan2(-math.cos(math.radians(hd)), math.sin(math.radians(hd)))  # desired head dir in (x,z)
    d = hn - h0; R = np.array([[math.cos(d), 0, -math.sin(d)], [0, 1, 0], [math.sin(d), 0, math.cos(d)]])
    # this R rotates (x,z) vectors by +d in the x-z plane measured as atan2(z, x)
    for q in divers[k]:
        V = (q['V'] - c) @ R.T; N = q['N'] @ R.T
        q['Vt'] = V; q['Nt'] = N
    Vall = np.vstack([q['Vt'] for q in divers[k]]) + [px, 0, pz]
    # highest surface under the diver's footprint
    xs = np.linspace(Vall[:, 0].min(), Vall[:, 0].max(), 6); zs = np.linspace(Vall[:, 2].min(), Vall[:, 2].max(), 6)
    O = np.array([[x, 20, z] for x in xs for z in zs]); hits, ri, _ = mesh.ray.intersects_location(O, np.tile([0, -1, 0], (len(O), 1)), multiple_hits=False)
    top = hits[:, 1].max(); lift = top + clr - Vall[:, 1].min()
    print(f'diver {k}: at x {px} z {pz}, surface below up to {top:.2f}, lowest point {top+clr:.2f}')
    for q in divers[k]:
        Vw_ = q['Vt'] + [px, lift, pz]
        Vn = (Minv[:3, :3] @ Vw_.T).T + Minv[:3, 3]; Nn = (Minv[:3, :3] @ q['Nt'].T).T
        Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
        out.append(dict(V=Vn.astype(np.float32), N=Nn.astype(np.float32), mat=q['mat']))
# write a small GLB: one node per part under 'technical-divers'
blob = bytearray(); J = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'name': 'technical-divers', 'children': []}],
     'meshes': [], 'materials': [], 'accessors': [], 'bufferViews': []}
mats = {}
for q in out:
    key = json.dumps(q['mat'], sort_keys=True)
    if key not in mats: mats[key] = len(J['materials']); J['materials'].append(q['mat'])
    acc = []
    for arr in (q['V'], q['N']):
        while len(blob) % 4: blob.append(0)
        J['bufferViews'].append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': arr.nbytes, 'target': 34962}); blob.extend(arr.tobytes())
        J['accessors'].append({'bufferView': len(J['bufferViews']) - 1, 'componentType': 5126, 'count': len(arr), 'type': 'VEC3', 'min': arr.min(0).tolist(), 'max': arr.max(0).tolist()})
        acc.append(len(J['accessors']) - 1)
    J['meshes'].append({'primitives': [{'attributes': {'POSITION': acc[0], 'NORMAL': acc[1]}, 'material': mats[key]}]})
    J['nodes'].append({'name': 'diver-gear', 'mesh': len(J['meshes']) - 1}); J['nodes'][0]['children'].append(len(J['nodes']) - 1)
while len(blob) % 4: blob.append(0)
J['buffers'] = [{'byteLength': len(blob)}]
js = json.dumps(J, separators=(',', ':')).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
with open('divers.glb', 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(blob))); f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II', len(blob), 0x004E4942)); f.write(blob)
print('parts', len(out), 'materials', len(J['materials']))
