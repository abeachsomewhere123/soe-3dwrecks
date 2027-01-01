import numpy as np, xatlas, time
exec(open('../vrfix/topo.py').read().split('if __name__')[0])
P,I=load('low.glb')[0]; t0=time.time()
tri=P[I]; c=tri.mean(1); area=0.5*np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)
# 8 slabs along z by equal area, each split in two along x by equal area
def split(idx, axis, k):
    o=idx[np.argsort(c[idx,axis])]; ca=np.cumsum(area[o]); ca/=ca[-1]
    return [o[(ca>i/k)&(ca<=(i+1)/k)] for i in range(k)]
tiles=[t for s in split(np.arange(len(I)),2,8) for t in split(s,0,2)]
outP,outI,outUV=[],[],[]; base=0
for k,ti in enumerate(tiles):
    sub=I[ti]; u,inv=np.unique(sub.ravel(),return_inverse=True); sp=P[u]; si=inv.reshape(-1,3)
    a=xatlas.Atlas(); a.add_mesh(sp.astype(np.float32),si.astype(np.uint32))
    po=xatlas.PackOptions(); po.resolution=1024; po.padding=4; po.bilinear=True
    a.generate(pack_options=po); vm,ix,uv=a[0]
    ox,oy=(k%4)*0.25,(k//4)*0.25; uv=uv*0.25+[ox,oy]
    outP.append(sp[vm]); outI.append(ix.astype(np.int64)+base); outUV.append(uv); base+=len(vm)
    print(f'tile {k}: {len(ti)} tris, {a.chart_count} charts, {a.width}x{a.height}, use {(a.utilization if isinstance(a.utilization,float) else a.utilization[0]):.2f}, {time.time()-t0:.0f} s',flush=True)
np.savez('low_uv_t.npz',P=np.vstack(outP),I=np.vstack(outI),UV=np.vstack(outUV).astype(np.float32),W=4096,H=4096)
print('done',time.time()-t0)
