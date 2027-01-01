import sys, numpy as np
exec(open('topo.py').read().split('if __name__')[0])
ms=load(sys.argv[1]); ms=[m for m in ms if len(m[1])>20000]  # wreck chunks only (divers are small)
P=np.vstack([m[0] for m in ms]); off=np.cumsum([0]+[len(m[0]) for m in ms]); I=np.vstack([m[1]+off[k] for k,m in enumerate(ms)])
ch=np.concatenate([np.full(len(m[1]),k) for k,m in enumerate(ms)])
for tol in (0,1e-5,1e-4,1e-3):
    print(f'all {len(ms)} chunks, {len(I)} faces, weld {tol*1000:g} mm: open edges {openfrac(P,I,tol):.4f}')
# open edges that sit on a chunk border vs inside a chunk
q=np.round(P/1e-5); _,inv=np.unique(q,axis=0,return_inverse=True); Iw=inv.ravel()[I]
E=np.concatenate([Iw[:,[0,1]],Iw[:,[1,2]],Iw[:,[2,0]]]); fc=np.tile(ch,3); Es=np.sort(E,axis=1)
u,ix,c=np.unique(Es,axis=0,return_inverse=True,return_counts=True); ix=ix.ravel()
nch=np.zeros(len(u),int); 
import collections
first=np.full(len(u),-1); multi=np.zeros(len(u),bool)
for e,cc in zip(ix,fc):
    if first[e]<0: first[e]=cc
    elif first[e]!=cc: multi[e]=True
print('shared edges crossing a chunk border: %.3f of all edges'%(multi.mean()))
