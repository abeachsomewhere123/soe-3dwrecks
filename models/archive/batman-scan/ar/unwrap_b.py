import json, struct, numpy as np, xatlas, time
exec(open('../vrfix/topo.py').read().split('if __name__')[0])
P,I=load('low.glb')[0]
t=time.time()
atlas=xatlas.Atlas(); atlas.add_mesh(P.astype(np.float32), I.astype(np.uint32))
co=xatlas.ChartOptions(); co.max_iterations=1; co.max_cost=6.0; co.normal_deviation_weight=1.0
po=xatlas.PackOptions(); po.resolution=4096; po.padding=4; po.bilinear=True; po.blockAlign=False
atlas.generate(co,po)
vmap,idx,uv=atlas[0]
print('B charts',atlas.chart_count,'atlas',atlas.width,atlas.height,'verts',len(vmap),'tris',len(idx),'utilisation %.2f'%atlas.utilization[0], '%.0f s'%(time.time()-t))
np.savez('low_uv_b.npz',P=P[vmap],I=idx,UV=uv,W=atlas.width,H=atlas.height)
