import sys,os,numpy as np
from PIL import Image
S,T,out=sys.argv[1],sys.argv[2],sys.argv[3]; want=[int(x) for x in sys.argv[4].split(',')]; K=int(sys.argv[5]); ncol=int(sys.argv[6]) if len(sys.argv)>6 else 3
V=np.memmap(S+'/pcbm/v70.gray',np.uint8,'r').reshape(-1,240,320)
fs={int(f[1:7]):f for f in os.listdir(T+'/snap')}
W,H=320,240; rows=(len(want)+ncol-1)//ncol
o=Image.new('L',(2*W*ncol+4*ncol,H*rows),255)
for i,p in enumerate(want):
    f=fs[p]; v=int(f[9:15])
    a=Image.open(T+'/snap/'+f).convert('L').rotate(-90,expand=True)
    b=Image.fromarray(np.array(V[v+K]))
    x=(i%ncol)*(2*W+4); y=(i//ncol)*H
    o.paste(a,(x,y)); o.paste(b,(x+W,y))
o.save(out)
