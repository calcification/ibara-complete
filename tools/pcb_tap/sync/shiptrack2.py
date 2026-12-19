# per snapshot: ship x from RAM (+0x10), y by template search in a band; then crop that sprite and find it in the video
import sys,os,numpy as np
from PIL import Image
S,T=sys.argv[1],sys.argv[2]; K=int(sys.argv[3]); P0,P1=int(sys.argv[4]),int(sys.argv[5])
V=np.memmap(S+'/pcbm/v70.gray',np.uint8,'r').reshape(-1,240,320)
log={}
for l in open(T+'/log.txt'):
    r=l.split()
    if r[0].isdigit() and len(r)>=12 and r[6]=='0': log[int(r[2])]=r
fs={int(f[1:7]):f for f in os.listdir(T+'/snap')}
ref=np.asarray(Image.open(S+'/pcbm/d5/snap/'+fs.get(1003,'x') if 1003 in fs else S+'/pcbm/d5/snap/'+sorted(os.listdir(S+'/pcbm/d5/snap'))[0]).convert('L').rotate(-90,expand=True),float)
def ncc_search(img,tpl,x0,x1,y0,y1):
    th,tw=tpl.shape; t=tpl-tpl.mean(); t/=np.sqrt((t**2).sum())+1e-6; best=(-2,0,0)
    for y in range(max(0,y0),min(img.shape[0]-th,y1)):
        for x in range(max(0,x0),min(img.shape[1]-tw,x1)):
            w=img[y:y+th,x:x+tw]; z=w-w.mean(); n=np.sqrt((z**2).sum())+1e-6
            r=(z*t).sum()/n
            if r>best[0]: best=(r,x,y)
    return best
tpl0=ref[118:142,83:107]
res=[]
for p in sorted(fs):
    if p<P0 or p>P1 or (p+1) not in log: continue
    v=int(fs[p][9:15]); a=int(log[p+1][7])/65536
    m=np.asarray(Image.open(T+'/snap/'+fs[p]).convert('L').rotate(-90,expand=True),float)
    r,x,y=ncc_search(m,tpl0,int(a)-16,int(a)-8,0,216)
    spr=m[y:y+24,x:x+24]
    r2,vx,vy=ncc_search(V[v+K].astype(float),spr,x-30,x+31,y-30,y+31)
    res.append((p,round(a,1),x,y,round(r,2),vx-x,vy-y,round(r2,2)))
    print(*res[-1])
