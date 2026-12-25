import sys, numpy as np, cv2
V=np.memmap('v2/v.gray',np.uint8,'r').reshape(-1,240,320)
M=np.load(sys.argv[1]); mlo=int(sys.argv[2]); vlo,vhi=int(sys.argv[3]),int(sys.argv[4]); step=int(sys.argv[5]) if len(sys.argv)>5 else 20
def prep(a):
    x=np.array([cv2.resize(f,(80,60),interpolation=cv2.INTER_AREA) for f in a],np.float32).reshape(len(a),-1)
    x-=x.mean(1,keepdims=True); n=np.linalg.norm(x,axis=1,keepdims=True); n[n==0]=1; return x/n
mv=prep(M); vv=prep(V[vlo:vhi]); C=vv@mv.T
for i in range(0,vhi-vlo,step):
    b=C[i].argmax(); print(vlo+i,'mame',mlo+b,'D(v-r)',vlo+i-mlo-b,'corr %.3f'%C[i,b])
