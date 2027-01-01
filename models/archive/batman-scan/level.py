import sys, numpy as np, trimesh, io
from PIL import Image
W = sys.argv[1]
s = trimesh.load(sys.argv[2], force='scene')
g = list(s.geometry.values())[0]
V = np.asarray(g.vertices, dtype=np.float64); F = np.asarray(g.faces)
uv = np.asarray(g.visual.uv)
img = g.visual.material.baseColorTexture
print('verts', V.shape, 'tex', img.size)
c = V.mean(0); X = V - c
w, vec = np.linalg.eigh(np.cov(X.T))      # ascending
up, mid, long_ = vec[:, 0], vec[:, 1], vec[:, 2]
print('spread (sd) along long/mid/up:', np.sqrt(w[::-1]).round(2))
# seabed: points near the outer edge of the footprint in the long/mid plane
P = np.stack([X @ long_, X @ mid, X @ up], 1)
# robust plane: fit to the lowest 40% of points in a grid over the footprint
from scipy.spatial import cKDTree
gx = np.floor((P[:,0]-P[:,0].min())/4).astype(int); gy = np.floor((P[:,1]-P[:,1].min())/4).astype(int)
key = gx*10000+gy
order = np.lexsort((P[:,2], key)); k = key[order]
starts = np.r_[0, np.nonzero(np.diff(k))[0]+1]
low = order[starts]       # lowest point in each 4x4 cell
q = P[low]
A = np.c_[q[:,0], q[:,1], np.ones(len(q))]
for it in range(4):
    coef, *_ = np.linalg.lstsq(A, q[:,2], rcond=None)
    r = q[:,2] - A @ coef
    keep = np.abs(r) < 2.5*np.median(np.abs(r))+1e-9
    A, q = A[keep], q[keep]
coef, *_ = np.linalg.lstsq(A, q[:,2], rcond=None)
print('plane z = %.4f x + %.4f y + %.3f' % tuple(coef))
h = P[:,2] - (coef[0]*P[:,0] + coef[1]*P[:,1] + coef[2])
print('height above seabed: p1 %.2f  p50 %.2f  p99 %.2f  p99.9 %.2f  min %.2f max %.2f' % (np.percentile(h,1), np.percentile(h,50), np.percentile(h,99), np.percentile(h,99.9), h.min(), h.max()))
np.save(W+'/P.npy', P); np.save(W+'/h.npy', h); np.save(W+'/frame.npy', np.vstack([c, long_, mid, up, coef]))
# top view coloured from the texture
tex = np.asarray(img.convert('RGB'))
th, tw = tex.shape[:2]
col = tex[np.clip(((1-uv[:,1])*th).astype(int),0,th-1), np.clip((uv[:,0]*tw).astype(int),0,tw-1)]
res = 0.25
xi = ((P[:,0]-P[:,0].min())/res).astype(int); yi = ((P[:,1]-P[:,1].min())/res).astype(int)
Wd, Ht = xi.max()+1, yi.max()+1
o = np.argsort(h)          # higher points drawn last
canvas = np.zeros((Ht, Wd, 3), np.uint8); hm = np.full((Ht, Wd), np.nan)
canvas[yi[o], xi[o]] = col[o]; hm[yi[o], xi[o]] = h[o]
Image.fromarray(canvas).save(W+'/top.png')
hv = np.nan_to_num(hm, nan=np.nanmin(hm)); lo, hi = np.percentile(hv, [5, 99.5])
Image.fromarray((np.clip((hv-lo)/(hi-lo),0,1)*255).astype(np.uint8)).save(W+'/height.png')
print('footprint', round(np.ptp(P[:,0]),1), 'x', round(np.ptp(P[:,1]),1), 'image', Wd, Ht)
