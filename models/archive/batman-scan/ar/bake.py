import numpy as np, time
from PIL import Image
from scipy.spatial import cKDTree
from scipy import ndimage
t0=time.time(); rng=np.random.default_rng(0)
H=np.load('hi.npz'); P=H['P']; UV=H['UV']; Fc=H['Fc']; fch=H['fch']
L=np.load('low_uv.npz'); LP=L['P'].astype(np.float64); LI=L['I'].astype(np.int64); LUV=L['UV'].astype(np.float64); W=int(L['W']); HH=int(L['H'])
def bary(n):
    r1=np.sqrt(rng.random(n)); r2=rng.random(n); return np.stack([1-r1, r1*(1-r2), r1*r2],1)
# 1. dense coloured samples on the full-detail surface
tri=P[Fc]; area=0.5*np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
NS=int(float(__import__('os').environ.get('NS','40e6'))); n=np.maximum(1,np.round(area/area.sum()*NS)).astype(np.int64)
fi=np.repeat(np.arange(len(Fc)),n); bc=bary(len(fi)).astype(np.float32)
pts=np.einsum('ij,ijk->ik',bc,tri[fi].astype(np.float32))
col=np.zeros((len(fi),3),np.uint8)
for k in range(fch.max()+1):
    m=fch[fi]==k; uv=np.einsum('ij,ijk->ik',bc[m],UV[Fc[fi[m]]])
    im=np.asarray(Image.open(f'tex{k}.png'),np.float32); h,w=im.shape[:2]
    x=np.mod(uv[:,0],1)*w-0.5; y=np.mod(uv[:,1],1)*h-0.5; x0=np.floor(x).astype(int); y0=np.floor(y).astype(int); fx=(x-x0)[:,None]; fy=(y-y0)[:,None]
    g=lambda yy,xx: im[np.clip(yy,0,h-1),np.clip(xx,0,w-1)]
    col[m]=np.clip(g(y0,x0)*(1-fx)*(1-fy)+g(y0,x0+1)*fx*(1-fy)+g(y0+1,x0)*(1-fx)*fy+g(y0+1,x0+1)*fx*fy,0,255).astype(np.uint8)
print('hi samples',len(pts),'%.0f s'%(time.time()-t0),flush=True)
tree=cKDTree(pts); del pts
print('tree built %.0f s'%(time.time()-t0),flush=True)
# 2. samples on the simplified surface, spread over every texel of the atlas
lt=LUV[LI]*[W,HH]; apx=0.5*np.abs((lt[:,1,0]-lt[:,0,0])*(lt[:,2,1]-lt[:,0,1])-(lt[:,2,0]-lt[:,0,0])*(lt[:,1,1]-lt[:,0,1]))
ln=(np.ceil(apx*6)+3).astype(np.int64); lfi=np.repeat(np.arange(len(LI)),ln)
acc=np.zeros((HH*W,3),np.float64); cnt=np.zeros(HH*W,np.float64)
B=4_000_000
for s in range(0,len(lfi),B):
    f=lfi[s:s+B]; bc=bary(len(f)); p3=np.einsum('ij,ijk->ik',bc,LP[LI[f]]); p2=np.einsum('ij,ijk->ik',bc,lt[f])
    d,ix=tree.query(p3,k=4,workers=-1); w_=1/np.maximum(d,1e-4); c=(col[ix]*w_[...,None]).sum(1)/w_.sum(1)[:,None]
    pix=np.clip(p2[:,1].astype(np.int64),0,HH-1)*W+np.clip(p2[:,0].astype(np.int64),0,W-1)
    np.add.at(cnt,pix,1); [np.add.at(acc[:,j],pix,c[:,j]) for j in range(3)]
    print(f'  {min(s+B,len(lfi))}/{len(lfi)} %.0f s'%(time.time()-t0),flush=True)
img=np.zeros((HH*W,3),np.float32); m=cnt>0; img[m]=acc[m]/cnt[m,None]; img=img.reshape(HH,W,3); m=m.reshape(HH,W)
# 3. fill the gutters from the nearest covered texel, so mip levels don't bleed dark edges
_,(iy,ix)=ndimage.distance_transform_edt(~m,return_indices=True); img=img[iy,ix]
Image.fromarray(np.clip(img,0,255).astype(np.uint8)).save('atlas.png'); print('atlas written, coverage %.2f, %.0f s'%(m.mean(),time.time()-t0))
