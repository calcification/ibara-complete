import sys,os,numpy as np
from PIL import Image
gray,snapdir=sys.argv[1],sys.argv[2]; step=int(sys.argv[3]) if len(sys.argv)>3 else 1
V=np.memmap(gray,np.uint8,'r').reshape(-1,240,320)
def prep(x):
    x=np.asarray(x,float); gx=np.diff(x,axis=1)[:-1]; gy=np.diff(x,axis=0)[:,:-1]
    g=np.hypot(gx,gy); g-=g.mean(); return g/np.sqrt((g*g).sum())
for f in sorted(os.listdir(snapdir))[::step]:
    p=int(f[1:7]); v=int(f[9:15])
    if p<270 or v+12>=len(V): continue
    a=prep(Image.open(snapdir+'/'+f).convert('L').rotate(-90,expand=True))
    sc=sorted(((a*prep(V[v+k])).sum(),k) for k in range(-12,13))[::-1]
    print(p,v,sc[0][1],round(sc[0][0],3),round(sc[0][0]-sc[1][0],3))
