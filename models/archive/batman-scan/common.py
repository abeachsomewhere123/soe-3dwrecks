import trimesh, numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra, connected_components
def load_welded(path):
    sc = trimesh.load(path, process=False)
    names = list(sc.geometry.keys()); geoms = [sc.geometry[n] for n in names]
    V = np.vstack([g.vertices for g in geoms]); off = np.cumsum([0]+[len(g.vertices) for g in geoms])
    F = np.vstack([g.faces+off[i] for i,g in enumerate(geoms)])
    owner = np.concatenate([np.full(len(g.faces), i) for i,g in enumerate(geoms)])
    # weld by rounded position
    key = np.round(V, 4); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    Wv = np.zeros((inv.max()+1, 3)); Wv[inv] = V
    WF = inv[F]
    return sc, names, geoms, V, F, owner, inv, Wv, WF
def boundary_edges(WF):
    e = np.sort(np.vstack([WF[:,[0,1]], WF[:,[1,2]], WF[:,[2,0]]]), axis=1)
    u, idx, c = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return u, idx.ravel(), c
