import json, struct, numpy as np, io
from PIL import Image
L=np.load('low_uv.npz'); P=L['P'].astype(np.float32); I=L['I'].astype(np.uint32); UV=L['UV'].astype(np.float32)
# smooth normals shared across UV seams (by position)
_,w=np.unique(P,axis=0,return_inverse=True); w=w.ravel(); t=P[I.astype(np.int64)].astype(np.float64)
fn=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]); acc=np.zeros((w.max()+1,3))
for j in range(3): np.add.at(acc,w[I[:,j]],fn)
N=acc[w]; N=(N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-12)).astype(np.float32)
png=io.BytesIO(); Image.open('atlas.png').save(png,'PNG'); png=png.getvalue()
parts=[P.tobytes(),N.tobytes(),UV.tobytes(),I.tobytes(),png]; offs=[]; o=0; blob=b''
for p in parts: offs.append(o); pad=(4-len(p)%4)%4; blob+=p+b'\0'*pad; o+=len(p)+pad
bv=[{'buffer':0,'byteOffset':offs[k],'byteLength':len(parts[k])} for k in range(5)]
j={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':'wreck'}],
 'meshes':[{'name':'wreck','primitives':[{'attributes':{'POSITION':0,'NORMAL':1,'TEXCOORD_0':2},'indices':3,'material':0}]}],
 'materials':[{'name':'wreck','pbrMetallicRoughness':{'metallicFactor':0,'baseColorTexture':{'index':0}}}],
 'textures':[{'source':0,'sampler':0}],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':33071,'wrapT':33071}],
 'images':[{'bufferView':4,'mimeType':'image/png'}],'buffers':[{'byteLength':len(blob)}],'bufferViews':bv,
 'accessors':[{'bufferView':0,'componentType':5126,'count':len(P),'type':'VEC3','min':P.min(0).tolist(),'max':P.max(0).tolist()},
  {'bufferView':1,'componentType':5126,'count':len(N),'type':'VEC3'},{'bufferView':2,'componentType':5126,'count':len(UV),'type':'VEC2'},
  {'bufferView':3,'componentType':5125,'count':I.size,'type':'SCALAR'}]}
js=json.dumps(j).encode(); js+=b' '*((4-len(js)%4)%4)
open('wreck.glb','wb').write(struct.pack('<III',0x46546C67,2,12+8+len(js)+8+len(blob))+struct.pack('<II',len(js),0x4E4F534A)+js+struct.pack('<II',len(blob),0x004E4942)+blob)
print('wreck.glb', len(P),'verts', len(I),'tris')
