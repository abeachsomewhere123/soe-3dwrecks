import numpy as np
Vw=np.load('../../start/Vw.npy')
print('bounds', Vw.min(0).round(2), Vw.max(0).round(2))
# seabed: lowest point per 2 m cell, fit plane
x,y,z=Vw.T
gx=np.floor((x-x.min())/2).astype(int); gz=np.floor((z-z.min())/2).astype(int); key=gx*1000+gz
o=np.lexsort((y,key)); k=key[o]; st=np.r_[0,np.nonzero(np.diff(k))[0]+1]; q=Vw[o[st]]
A=np.c_[q[:,0],q[:,2],np.ones(len(q))]
for it in range(4):
    c,*_=np.linalg.lstsq(A,q[:,1],rcond=None); r=q[:,1]-A@c; keep=np.abs(r)<2.5*np.median(np.abs(r))+1e-9; A,q=A[keep],q[keep]
c,*_=np.linalg.lstsq(A,q[:,1],rcond=None); print('seabed y = %.4f x + %.4f z + %.3f'%tuple(c))
h=y-(c[0]*x+c[1]*z+c[2]); np.save('h.npy',h)
W=h>0.6
# principal axis of the structure in x-z
P=Vw[W][:,[0,2]]; m=P.mean(0); w,U=np.linalg.eigh(np.cov((P-m).T)); ax=U[:,1]; 
if ax[1]>0: ax=-ax
print('structure centre', m.round(2), 'long axis (x,z)', ax.round(4), 'deg from -z', np.degrees(np.arctan2(ax[0],-ax[1])).round(2))
for zz in np.arange(np.floor(z[W].min()), z[W].max()+1, 2):
    s=W&(z>=zz)&(z<zz+2)
    if s.sum()<50: continue
    hs=h[s]; xs=x[s]
    xx=xs[hs>0.8]
    print('z %6.1f  n %6d  h p90 %.2f max %.2f   x(h>0.8) %6.2f..%6.2f  w %.2f'%(zz, s.sum(), np.percentile(hs,90), hs.max(), np.percentile(xx,2) if len(xx) else 0, np.percentile(xx,98) if len(xx) else 0, (np.percentile(xx,98)-np.percentile(xx,2)) if len(xx) else 0))
