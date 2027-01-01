import json, struct, numpy as np, io
from PIL import Image
exec(open('../vrfix/topo.py').read().split('if __name__')[0])  # load()
b=open('../vrfix/swapped.glb','rb').read(); jl=struct.unpack('<I',b[12:16])[0]; J=json.loads(b[20:20+jl]); bin0=20+jl+8
def acc(i):
    a=J['accessors'][i]; bv=J['bufferViews'][a['bufferView']]; n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
    dt={5126:np.float32,5123:np.uint16,5125:np.uint32}[a['componentType']]; it=np.dtype(dt).itemsize
    o=bin0+bv.get('byteOffset',0)+a.get('byteOffset',0); st=bv.get('byteStride') or n*it
    raw=np.frombuffer(b,np.uint8,(a['count']-1)*st+n*it,o); return np.lib.stride_tricks.as_strided(raw,(a['count'],n*it),(st,1)).copy().view(dt).reshape(a['count'],n)
chunks=[]
for mi,m in enumerate(J['meshes']):
    for p in m['primitives']:
        if 'indices' not in p or J['accessors'][p['indices']]['count']//3<20000: continue
        mat=J['materials'][p['material']]; tex=mat['pbrMetallicRoughness']['baseColorTexture']['index']
        src=J['textures'][tex].get('source', J['textures'][tex].get('extensions',{}).get('EXT_texture_webp',{}).get('source'))
        chunks.append(dict(mi=mi,P=acc(p['attributes']['POSITION']).astype(np.float64),T=acc(p['attributes']['TEXCOORD_0']).astype(np.float32),I=acc(p['indices']).ravel().astype(np.int64).reshape(-1,3),img=src))
print('wreck chunks',len(chunks))
P=np.vstack([c['P'] for c in chunks]); off=np.cumsum([0]+[len(c['P']) for c in chunks])
I=np.vstack([c['I']+off[k] for k,c in enumerate(chunks)]); fch=np.concatenate([np.full(len(c['I']),k) for k,c in enumerate(chunks)])
UV=np.vstack([c['T'] for c in chunks])
_,W=np.unique(P,axis=0,return_inverse=True); W=W.ravel(); U=np.zeros((W.max()+1,3)); U[W]=P
np.savez('hi.npz',U=U,F=W[I],Fc=I,P=P,UV=UV,fch=fch,img=np.array([c['img'] for c in chunks]),mesh=np.array([c['mi'] for c in chunks]))
# textures
for k,c in enumerate(chunks):
    im=J['images'][c['img']]; bv=J['bufferViews'][im['bufferView']]; o=bin0+bv.get('byteOffset',0)
    Image.open(io.BytesIO(b[o:o+bv['byteLength']])).convert('RGB').save(f'tex{k}.png')
print('welded verts',len(U),'faces',len(I))
# positions-only GLB for simplifying
F=W[I].astype(np.uint32); pos=U.astype(np.float32)
bufb=pos.tobytes()+F.tobytes()
j={'asset':{'version':'2.0'},'scenes':[{'nodes':[0]}],'scene':0,'nodes':[{'mesh':0}],'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1}]}],
 'buffers':[{'byteLength':len(bufb)}],'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':pos.nbytes,'target':34962},{'buffer':0,'byteOffset':pos.nbytes,'byteLength':F.nbytes,'target':34963}],
 'accessors':[{'bufferView':0,'componentType':5126,'count':len(pos),'type':'VEC3','min':pos.min(0).tolist(),'max':pos.max(0).tolist()},{'bufferView':1,'componentType':5125,'count':F.size,'type':'SCALAR'}]}
js=json.dumps(j).encode(); js+=b' '*((4-len(js)%4)%4)
open('merged.glb','wb').write(struct.pack('<III',0x46546C67,2,12+8+len(js)+8+len(bufb))+struct.pack('<II',len(js),0x4E4F534A)+js+struct.pack('<II',len(bufb),0x004E4942)+bufb)
