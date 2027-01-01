import numpy as np
L = np.load('L.npy'); I = np.fromfile('scan.idx', np.uint32).reshape(-1, 3)
inb = (L[:, 0] > 18) & (L[:, 0] < 44) & (L[:, 1] > -9) & (L[:, 1] < 7) & (L[:, 2] < 7)
f = I[inb[I].all(1)]
used = np.unique(f); remap = -np.ones(len(L), np.int64); remap[used] = np.arange(len(used))
V = L[used]; F = remap[f]
with open('crop.ply', 'wb') as o:
    o.write(f'ply\nformat binary_little_endian 1.0\nelement vertex {len(V)}\nproperty float x\nproperty float y\nproperty float z\nelement face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n'.encode())
    o.write(V.astype('<f4').tobytes())
    rec = np.zeros(len(F), dtype=[('n', 'u1'), ('i', '<i4', 3)]); rec['n'] = 3; rec['i'] = F; o.write(rec.tobytes())
print(len(V), len(F))
