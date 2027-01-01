import json, struct, sys, numpy as np
def positions(path, mesh=0):
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + jl]); bin0 = 20 + jl + 8
    out = []
    for prim in j['meshes'][mesh]['primitives']:
        a = j['accessors'][prim['attributes']['POSITION']]; bv = j['bufferViews'][a['bufferView']]
        off = bin0 + bv.get('byteOffset', 0) + a.get('byteOffset', 0); n = a['count']; stride = bv.get('byteStride', 12)
        arr = np.frombuffer(b, dtype=np.float32, count=n * stride // 4, offset=off).reshape(n, stride // 4)[:, :3]
        out.append(arr.copy())
    return np.vstack(out), j
P, j = positions(sys.argv[1])
np.save(sys.argv[2], P)
print(P.shape, P.min(0).round(2), P.max(0).round(2), [m.get('name') for m in j['meshes']][:3], [n.get('name') for n in j['nodes']][:3])
