import sys, numpy as np
exec(open('topo.py').read().split('if __name__')[0])
ms=load(sys.argv[1]); ms=[m for m in ms if len(m[1])>20000]
P=np.vstack([m[0] for m in ms]); off=np.cumsum([0]+[len(m[0]) for m in ms]); I=np.vstack([m[1]+off[k] for k,m in enumerate(ms)])
print(sys.argv[1], ' '.join(f'{t*1000:g}mm:{openfrac(P,I,t):.3f}' for t in (0,1e-3,4e-3,1e-2,2e-2)))
