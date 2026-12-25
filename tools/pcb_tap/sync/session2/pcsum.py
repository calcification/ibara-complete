import sys, numpy as np
for f in sys.argv[1:]:
    R=[l.split() for l in open(f)]
    e=[]; first=None
    for x in R:
        if x[5]=='-' or float(x[7])<0.75: continue
        d=abs(int(x[5])-1)+abs(int(x[6])); e.append((int(x[0]),d))
    E=np.array(e); bad=E[:,1]>=2
    fb=next((E[i,0] for i in range(len(E)-8) if bad[i:i+8].mean()>=0.75),None)
    print(f,'mean err %.2f'%E[:,1].mean(),'frac exact %.2f'%(E[:,1]==0).mean(),'first sustained off',fb)
