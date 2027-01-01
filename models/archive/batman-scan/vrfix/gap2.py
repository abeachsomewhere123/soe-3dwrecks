import sys, numpy as np
from scipy.spatial import cKDTree
exec(open('topo.py').read().split('if __name__')[0])
P,I=load(sys.argv[1])[0]
_,inv=np.unique(P,axis=0,return_inverse=True); inv=inv.ravel(); U=np.zeros((inv.max()+1,3)); U[inv]=P; F=inv[I]
E=np.concatenate([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]); fid=np.tile(np.arange(len(F)),3); Es=np.sort(E,axis=1)
u,ix,c=np.unique(Es,axis=0,return_inverse=True,return_counts=True); ix=ix.ravel()
om=c[ix]==1; oe=E[om]; of=fid[om]
def ptri(p,a,b,c):
    # exact point-triangle distance (Ericson)
    ab,ac,ap=b-a,c-a,p-a; d1,d2=ab@ap,ac@ap
    if d1<=0 and d2<=0: return np.linalg.norm(p-a)
    bp=p-b; d3,d4=ab@bp,ac@bp
    if d3>=0 and d4<=d3: return np.linalg.norm(p-b)
    vc=d1*d4-d3*d2
    if vc<=0 and d1>=0 and d3<=0: v=d1/(d1-d3); return np.linalg.norm(p-(a+v*ab))
    cp=p-c; d5,d6=ab@cp,ac@cp
    if d6>=0 and d5<=d6: return np.linalg.norm(p-c)
    vb=d5*d2-d1*d6
    if vb<=0 and d2>=0 and d6<=0: w=d2/(d2-d6); return np.linalg.norm(p-(a+w*ac))
    va=d3*d6-d5*d4
    if va<=0 and (d4-d3)>=0 and (d5-d6)>=0: w=(d4-d3)/((d4-d3)+(d5-d6)); return np.linalg.norm(p-(b+w*(c-b)))
    den=1/(va+vb+vc); v=vb*den; w=vc*den; return np.linalg.norm(p-(a+ab*v+ac*w))
cent=U[F].mean(1); tr=cKDTree(cent)
rng=np.random.default_rng(1); s=rng.choice(len(oe),3000,replace=False)
D=[]; share=[]
for k in s:
    m=(U[oe[k,0]]+U[oe[k,1]])/2; best=1e9; bf=-1
    for f in tr.query_ball_point(m,0.15):
        if f==of[k]: continue
        d=ptri(m,*U[F[f]])
        if d<best: best,bf=d,f
    D.append(best); share.append(len(set(F[bf])&set(oe[k])) if bf>=0 else -1)
D=np.array(D)*1000; share=np.array(share)
print('gap from open-edge midpoint to nearest OTHER face, mm: p10 %.2f p50 %.2f p90 %.2f p99 %.1f'%tuple(np.percentile(D,[10,50,90,99])))
print('fraction within 0.5 mm %.2f, within 2 mm %.2f, over 10 mm %.2f'%((D<0.5).mean(),(D<2).mean(),(D>10).mean()))
print('nearest other face shares 0/1/2 of the edge vertices:',[(share==i).mean().round(2) for i in (0,1,2)])
