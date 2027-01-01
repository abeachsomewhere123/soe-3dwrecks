import json, struct, sys, numpy as np
from scipy.spatial import cKDTree
def load(fn):
    b=open(fn,'rb').read(); jl=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+jl]); bin0=20+jl+8
    def acc(i):
        a=J['accessors'][i]; bv=J['bufferViews'][a['bufferView']]; n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
        dt={5126:np.float32,5123:np.uint16,5125:np.uint32}[a['componentType']]; it=np.dtype(dt).itemsize
        o=bin0+bv.get('byteOffset',0)+a.get('byteOffset',0); st=bv.get('byteStride') or n*it
        raw=np.frombuffer(b,np.uint8,(a['count']-1)*st+n*it,o)
        return np.lib.stride_tricks.as_strided(raw,(a['count'],n*it),(st,1)).copy().view(dt).reshape(a['count'],n).squeeze()
    out=[]
    for m in J['meshes']:
        for p in m['primitives']:
            if 'indices' not in p: continue
            out.append((acc(p['attributes']['POSITION']).astype(np.float64), acc(p['indices']).reshape(-1,3).astype(np.int64)))
    return out
def openfrac(P,I,tol):
    if tol==0: _,inv=np.unique(P,axis=0,return_inverse=True)
    else:
        q=np.round(P/tol); _,inv=np.unique(q,axis=0,return_inverse=True)
    Iw=inv.ravel()[I]; E=np.sort(np.concatenate([Iw[:,[0,1]],Iw[:,[1,2]],Iw[:,[2,0]]]),axis=1); E=E[E[:,0]!=E[:,1]]
    _,c=np.unique(E,axis=0,return_counts=True); return np.mean(c==1)
if __name__!="__main__": raise SystemExit
fn=sys.argv[1]; ms=load(fn)
P,I=ms[0]
print(fn, 'meshes',len(ms),'first mesh tris',len(I))
for tol in (0,1e-5,1e-4,1e-3,3e-3,1e-2):
    print(f'  weld tol {tol*1000:g} mm: open edges {openfrac(P,I,tol):.3f}')
# gap size: for each vertex, distance to nearest *other* distinct position
u=np.unique(P,axis=0); d,_=cKDTree(u).query(u,k=2); d=d[:,1]
print('  nearest distinct vertex distance mm: p5 %.3f p25 %.3f median %.2f' % tuple(np.percentile(d,[5,25,50])*1000))
