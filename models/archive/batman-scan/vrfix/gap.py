import sys, numpy as np, trimesh
sys.path.insert(0,'.'); from topo import load
P,I=load(sys.argv[1])[0]
_,inv=np.unique(P,axis=0,return_inverse=True); inv=inv.ravel(); U=np.zeros((inv.max()+1,3)); U[inv]=P; F=inv[I]
E=np.concatenate([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]); fid=np.tile(np.arange(len(F)),3); Es=np.sort(E,axis=1)
u,ix,c=np.unique(Es,axis=0,return_inverse=True,return_counts=True); ix=ix.ravel()
openm=c[ix]==1; oe=E[openm]; of=fid[openm]
rng=np.random.default_rng(0); s=rng.choice(len(oe),min(4000,len(oe)),replace=False)
m=trimesh.Trimesh(U,F,process=False)
# points a quarter and half way along each open edge; distance to the mesh excluding the edge's own face
res=[]
for t in (0.25,0.5):
    pts=U[oe[s,0]]*(1-t)+U[oe[s,1]]*t
    # nudge outward from own face toward the edge's outside, measure distance to closest surface of OTHER faces
    cp,d,tri=trimesh.proximity.closest_point(m,pts)
    own=tri==of[s]
    # for points whose closest face is their own, query again with own face removed (approx: shift slightly outward)
    fc=U[F[of[s]]].mean(1); out=pts+(pts-fc)*0.02
    cp2,d2,tri2=trimesh.proximity.closest_point(m,out)
    res.append(d2)
d=np.minimum(*res)
el=np.linalg.norm(U[oe[s,0]]-U[oe[s,1]],axis=1)
print('open-edge length median mm %.1f'%(np.median(el)*1000))
print('gap across open edges, mm: p50 %.3f p90 %.3f p99 %.3f max %.2f'%tuple(np.r_[np.percentile(d,[50,90,99])*1000,d.max()*1000]))
# boundary loops: real holes vs T-junctions. Count open vertices that lie on another face's edge interior
