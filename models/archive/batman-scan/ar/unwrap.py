import json, struct, numpy as np, xatlas, time
exec(open('../vrfix/topo.py').read().split('if __name__')[0])
P,I=load('low.glb')[0]
t=time.time()
atlas=xatlas.Atlas(); atlas.add_mesh(P.astype(np.float32), I.astype(np.uint32))
co=xatlas.ChartOptions(); co.max_iterations=1
po=xatlas.PackOptions(); po.resolution=4096; po.padding=4; po.bilinear=True; po.blockAlign=True
atlas.generate(co,po)
vmap,idx,uv=atlas[0]
print('charts',atlas.chart_count,'atlas',atlas.width,atlas.height,'verts',len(vmap),'tris',len(idx),'utilisation %.2f'%atlas.utilization[0], '%.0f s'%(time.time()-t))
np.savez('low_uv.npz',P=P[vmap],I=idx,UV=uv,W=atlas.width,H=atlas.height)
