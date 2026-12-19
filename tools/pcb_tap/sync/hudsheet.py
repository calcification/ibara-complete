import sys,os,numpy as np
from PIL import Image
S,T,out=sys.argv[1],sys.argv[2],sys.argv[3]; want=[int(x) for x in sys.argv[4].split(',')]; K=int(sys.argv[5]) if len(sys.argv)>5 else -4
V=np.memmap(S+'/pcbm/v70.gray',np.uint8,'r').reshape(-1,240,320)
fs={int(f[1:7]):f for f in os.listdir(T+'/snap')}
cols=[]
for p in want:
    f=fs[p]; v=int(f[9:15])
    a=np.asarray(Image.open(T+'/snap/'+f).convert('L').rotate(-90,expand=True))[:120,300:320]
    b=np.array(V[v+K])[:120,300:320]
    cols+= [a,b,np.zeros((120,4),np.uint8)]
im=Image.fromarray(np.hstack(cols)).rotate(90,expand=True)
im=im.resize((im.width*3,im.height*3),Image.NEAREST); im.save(out)
