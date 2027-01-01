import json,struct,numpy as np,trimesh,math,sys
from scipy.optimize import least_squares
b=open('../cleanB.glb','rb').read(); n=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+n]); B=b[20+n+8:]
def acc(i):
    a=J['accessors'][i]; bv=J['bufferViews'][a['bufferView']]; o=bv.get('byteOffset',0)+a.get('byteOffset',0)
    d={5126:np.float32,5125:np.uint32,5123:np.uint16}[a['componentType']]; c={'SCALAR':1,'VEC3':3}[a['type']]
    x=np.frombuffer(B,d,a['count']*c,o); return x.reshape(-1,c) if c>1 else x
Vs=[];Fs=[];off=0
for m in J['meshes']:
    p=m['primitives'][0]; V=acc(p['attributes']['POSITION']); F=acc(p['indices']).astype(np.int64).reshape(-1,3)
    Vs.append(V); Fs.append(F+off); off+=len(V)
V=np.vstack(Vs).astype(np.float64); F=np.vstack(Fs)
M=np.array([0.99972,0.02381,0.00057,0,-0.02381,0.99857,0.04785,0,0.00057,-0.04785,0.99885,0,-1.65961,0.06008,-17.63564,1]).reshape(4,4).T
Vw=(M[:3,:3]@V.T).T+M[:3,3]
mesh=trimesh.Trimesh(Vw,F,process=False); np.save('Vw.npy',Vw); np.save('F.npy',F)
W,H,FOV=412,706,65.0
def basis(c,t):
    f=t-c; f/=np.linalg.norm(f); r=np.cross(f,[0,1,0]); r/=np.linalg.norm(r); u=np.cross(r,f); return f,r,u
def project(P,c,t):
    f,r,u=basis(c,t); d=P-c; z=d@f; th=np.tan(np.radians(FOV/2))
    return np.c_[W/2+(d@r)/z/th*(H/2), H/2-(d@u)/z/th*(H/2)]
def ray(px,c,t):
    f,r,u=basis(c,t); th=np.tan(np.radians(FOV/2))
    x=(px[0]-W/2)/(H/2)*th; y=-(px[1]-H/2)/(H/2)*th; d=f+x*r+y*u; return d/np.linalg.norm(d)
def cam(tg,dist,pitch,yaw):
    p=math.radians(pitch); y=math.radians(yaw); return np.array([tg[0]+dist*math.cos(p)*math.sin(y), tg[1]+dist*math.sin(p), tg[2]+dist*math.cos(p)*math.cos(y)]), np.array(tg,float)
cj,tj=cam((0,-1,6),23,32,14)
jpts={'pipe':(78,492),'peak':(240,160),'strip_bot':(265,645),'strip_top':(268,530),'boiler_rim':(35,435)}
upts={'pipe':(125,385),'peak':(210,75),'strip_bot':(305,520),'strip_top':(298,430),'boiler_rim':(58,340)}
P={}
for k,px in jpts.items():
    d=ray(px,cj,tj); loc,_,_=mesh.ray.intersects_location([cj],[d],multiple_hits=False); P[k]=loc[0]; print(k,loc[0].round(2))
names=list(P); X=np.array([P[k] for k in names]); U=np.array([upts[k] for k in names],float)
def fdir(yaw,pitch): return np.array([-np.cos(pitch)*np.sin(yaw), -np.sin(pitch), -np.cos(pitch)*np.cos(yaw)])
def res(q): c=q[:3]; return (project(X,c,c+fdir(q[3],q[4])*10)-U).ravel()
s=least_squares(res,np.r_[cj, math.radians(14), math.radians(32)]); c=s.x[:3]; f=fdir(s.x[3],s.x[4])
print('per-point px', np.hypot(*s.fun.reshape(-1,2).T).round(1), 'cam', c.round(2), 'yaw %.1f pitch %.1f'%(math.degrees(s.x[3]),math.degrees(s.x[4])))
loc,_,_=mesh.ray.intersects_location([c],[f],multiple_hits=False); t=loc[0]
print('target', t.round(2), 'dist %.2f'%np.linalg.norm(t-c))
json.dump([dict(name='s1',c=c.round(2).tolist(),t=t.round(2).tolist())],open('cams.json','w'))
