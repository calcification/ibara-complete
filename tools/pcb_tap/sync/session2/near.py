"""edges within W us of read time TAU (us, relative to vsync) for LA frames lo..hi"""
import sys, numpy as np
a=np.load('../la2/a.npy'); v=(a>>7)&1; e=np.flatnonzero(np.diff(v))+1; fall=e[v[e]==0]
tau,W,lo,hi=float(sys.argv[1]),float(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4])
x=a&0x3f; ee=np.flatnonzero(np.diff(x[fall[lo]-20000:fall[hi]]))+1+fall[lo]-20000
for t in ee:
    k=np.searchsorted(fall,t-tau,side='right')-1   # the frame whose read point follows... nearest read point
    rp=fall[k]+tau; d=t-rp
    if abs(d)>W:
        rp2=fall[k+1]+tau; d2=t-rp2
        if abs(d2)<abs(d): d=d2; k=k+1; rp=rp2
    if abs(d)<=W:
        ch=int(np.log2(int(x[t]^x[t-1]))); print('LA',k,'MAME',k+518,'UDLRAB'[ch],'P' if not (x[t]>>ch)&1 else 'R','%+.0f us from read point'%d)
