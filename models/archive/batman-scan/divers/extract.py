import json,struct,numpy as np,pickle
b=open('/home/user/wreck-models/full/Wareatea.glb','rb').read(); n=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+n]); B=b[20+n+8:]
def acc(i):
    a=J['accessors'][i]; bv=J['bufferViews'][a['bufferView']]; o=bv.get('byteOffset',0)+a.get('byteOffset',0)
    st=bv.get('byteStride',12); raw=np.frombuffer(B,np.uint8,a['count']*st if st else a['count']*12,o)
    return np.ndarray((a['count'],3),np.float32,B,o,(st,4)).astype(np.float64)
divers={0:[],1:[],2:[]}
for ni in J['nodes'][1]['children']:
    p=J['meshes'][J['nodes'][ni]['mesh']]['primitives'][0]
    V=acc(p['attributes']['POSITION']); N=acc(p['attributes']['NORMAL']); mat=J['materials'][p['material']]
    lab=np.where(V[:,0]<-5,0,np.where(V[:,0]<10,1,2))
    tri=lab.reshape(-1,3)[:,0]
    for k in range(3):
        m=np.repeat(tri==k,3)
        if m.any(): divers[k].append(dict(V=V[m],N=N[m],mat=mat))
for k in range(3):
    S=np.vstack([q['V'] for q in divers[k]])
    # main axis in xz (head-to-fins) and extents
    P=S[:,[0,2]]-S[:,[0,2]].mean(0); w,U=np.linalg.eigh(np.cov(P.T)); ax=U[:,1]
    t=P@ax; print('diver',k,'parts',len(divers[k]),'verts',len(S),'centre',S.mean(0).round(2),'y',S[:,1].min().round(2),S[:,1].max().round(2),'length %.2f'%np.ptp(t),'axis',ax.round(2))
pickle.dump(divers,open('divers.pkl','wb'))
