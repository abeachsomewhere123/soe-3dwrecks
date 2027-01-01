import numpy as np
from PIL import Image, ImageDraw
Vw=np.load('../../start/Vw.npy'); h=np.load('h.npy')
x,y,z=Vw.T; res=0.1
X0,X1,Z0,Z1=-12,12,-31,24
m=(x>X0)&(x<X1)&(z>Z0)&(z<Z1)
xi=((x[m]-X0)/res).astype(int); zi=((z[m]-Z0)/res).astype(int); hh=h[m]
W=int((X1-X0)/res); H=int((Z1-Z0)/res)
hm=np.full((H,W),-1.0); o=np.argsort(hh); hm[zi[o],xi[o]]=hh[o]
v=np.clip(hm/4.6,0,1); img=np.stack([v*255,v*230,v*180],-1).astype(np.uint8); img[hm<0]=(0,0,40)
im=Image.fromarray(img).resize((W*2,H*2)); d=ImageDraw.Draw(im)
for zz in range(-30,25,5):
    Y=(zz-Z0)/res*2; d.line([(0,Y),(W*2,Y)],fill=(255,0,0) if zz==0 else (90,90,90)); d.text((4,Y+2),str(zz),fill=(255,80,80))
for xx in range(-10,11,5):
    Xp=(xx-X0)/res*2; d.line([(Xp,0),(Xp,H*2)],fill=(90,90,90)); d.text((Xp+2,4),str(xx),fill=(255,80,80))
im.save('top_h.png'); print(im.size)
