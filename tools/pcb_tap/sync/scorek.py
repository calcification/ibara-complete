import sys,numpy as np
S,passes,log=sys.argv[1],sys.argv[2],sys.argv[3]
V=np.memmap(S+'/pcbm/v70.gray',np.uint8,'r').reshape(-1,240,320)
VM=[int(l.split()[0]) for l in open(passes)]
ev=[]; prev=None
for l in open(log):
    r=l.split()
    if not r[0].isdigit() or r[6]!='0': continue
    i=int(r[2]); sc=int(r[11])
    if prev is not None and sc!=prev and sc>0: ev.append((i,sc))
    prev=sc
reg=V[:len(V),40:72,309:318].astype(np.int16)
d=(np.abs(np.diff(reg,axis=0))>50).sum(axis=(1,2))
out=[]
for i,sc in ev:
    v=VM[i-1]
    if v+8>=len(d): break
    w=d[v-12:v+8]
    k=int(np.argmax(w))-12+1
    out.append((i,v,k,int(w.max()),sorted(w)[-2]))
for o in out: print(*o)
