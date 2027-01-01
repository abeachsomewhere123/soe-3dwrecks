import numpy as np, json, sys
M=np.array([0.99972,0.02381,0.00057,0,-0.02381,0.99857,0.04785,0,0.00057,-0.04785,0.99885,0,-1.65961,0.06008,-17.63564,1]).reshape(4,4).T
Minv=np.linalg.inv(M); R=Minv[:3,:3]
ox,oz=float(sys.argv[1]),float(sys.argv[2]); bury=float(sys.argv[3]); yaw=float(sys.argv[4]) if len(sys.argv)>4 else None
c=np.array([0.0047,-0.0007,-1.996])
n=np.array([-c[0],1,-c[1]]); n/=np.linalg.norm(n)
f=np.array([-0.0917,0,-0.9958]) if yaw is None else np.array([-np.sin(np.radians(yaw)),0,-np.cos(np.radians(yaw))])
f=f-n*(f@n); f/=np.linalg.norm(f)
s=np.cross(f,n)
keel=np.array([ox, c[0]*ox+c[1]*oz+c[2]-bury, oz])
kn=Minv[:3,:3]@keel+Minv[:3,3]
r=lambda v:[round(float(x),4) for x in v]
print(json.dumps({'keel':r(kn),'forward':r(R@f),'up':r(R@n),'starboard':r(R@s)}))
