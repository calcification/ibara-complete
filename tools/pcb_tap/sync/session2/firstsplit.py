import sys, numpy as np
S=np.load(sys.argv[1]); VS=np.load('vscore2.npy')
def DV(r): v=r+301; return 301-sum(1 for d in (3596,8428,13260) if v>=d)
run=0
for r in range(2450,len(S)):
    v=r+DV(r); vv=int(VS[v,0])
    if VS[v,1]<0.03 or vv in {int(S[q]) for q in range(r-4,r+1)}: run=0
    else:
        run+=1
        if run==4: print(sys.argv[1],'exact to',r-4); break
else: print(sys.argv[1],'exact to end',len(S))
